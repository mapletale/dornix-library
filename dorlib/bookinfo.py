"""Facts about a book for its card, taken from the file without reading its text.

read(name, data) returns a dict with the FIELDS below (empty when unknown) plus
"format", "drm", "sort" (authors as "Surname Name", used for sorting), "tags" and "rating".
sidecar(path, info) adds what calibre or the user wrote into a metadata.opf file next to the book.
cover(name, data) returns (extension, bytes) or None.
"""

import base64
import html
import os
import posixpath
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib
from urllib.parse import unquote

from . import books, encodings, genres
from .books import BookError, DAMAGED, clean, _bytes_io, _child, _children, _local, _parse_xml, _plain, _xml_text
from .i18n import N_
from .registry import registry

FIELDS = ("title", "authors", "series", "number", "year", "lang", "publisher", "isbn",
          "genres", "annotation")
LISTS = ("authors", "genres")

# books that get a card but are opened in another program for now
EXTERNAL_BOOKS = (".pdf", ".mobi", ".azw", ".azw3", ".prc", ".djvu", ".djv", ".cbz", ".cbr", ".chm")
EXTERNAL_TEXTS = (".rtf", ".doc")
EXTERNAL_EXTS = EXTERNAL_BOOKS + EXTERNAL_TEXTS
_MAGIC = {"djvu": b"AT&TFORM", "doc": b"\xd0\xcf\x11\xe0", "rtf": b"{\\rtf", "chm": b"ITSF"}
# three-letter language codes, as calibre and library catalogues write them
_LANGS = dict(p.split(":") for p in (
    "eng:en rus:ru fre:fr fra:fr ger:de deu:de spa:es ita:it jpn:ja ukr:uk pol:pl por:pt chi:zh zho:zh "
    "cze:cs ces:cs lat:la gre:el ell:el bel:be bul:bg swe:sv dut:nl nld:nl fin:fi hun:hu tur:tr kor:ko "
    "heb:he ara:ar srp:sr hrv:hr rum:ro ron:ro nor:no dan:da est:et lav:lv lit:lt geo:ka kat:ka").split())
_JUNK = {"unknown", "untitled", "none", "n/a"}

_FONT_ONLY = ("http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC")
_TAG = re.compile(r"<[^>]+>")
_YEAR = re.compile(r"(?<!\d)(\d{4})(?!\d)")


def empty():
    return {f: ([] if f in LISTS else "") for f in FIELDS}


def format_of(name):
    """'War and Peace.FB2' -> 'fb2'."""
    low = name.lower()
    ext = low.rsplit(".", 1)[-1] if "." in low else ""
    return {"text": "txt", "markdown": "md", "htm": "html", "xhtml": "html", "djv": "djvu",
            "prc": "mobi", "azw": "mobi"}.get(ext, ext)


def stem(name):
    return re.sub(r"(\.fb2)?\.[^.\s]{1,8}$", "", posixpath.basename(name.replace("\\", "/")), flags=re.I)


def from_name(name):
    """Author, series and title guessed from a file name: 'Author - Series 02 - Title.txt'."""
    out = empty()
    text = clean(stem(name).replace("_", " "))
    parts = [p.strip() for p in re.split(r"\s+[-\u2013\u2014]\s+", text) if p.strip()]
    if len(parts) >= 2:
        out["authors"] = [p.strip() for p in re.split(r"[;,&]\s*", parts[0]) if p.strip()]
        if len(parts) >= 3:
            m = re.match(r"^[\[(]?(.*?)[\s#]*(\d{1,3})[\])]?$", parts[1])
            if m and m.group(1):
                out["series"], out["number"] = m.group(1).strip(), str(int(m.group(2)))
                parts.pop(1)
        out["title"] = " - ".join(parts[1:])
    else:
        out["title"] = text or name
    return out


def language(code):
    """'eng' -> 'en'; other codes and names stay as they are."""
    return _LANGS.get(code.strip().lower(), code.strip())


def is_external(fmt):
    """Can the format only be opened in another program?"""
    return "." + fmt in EXTERNAL_EXTS and not registry.format_for("." + fmt)


def is_known(fmt):
    """Is there anything at all that can open the format? A plugin may have been switched off."""
    return "." + fmt in books.BOOK_EXTS + books.TEXT_EXTS + EXTERNAL_EXTS or bool(registry.format_for("." + fmt))


def surname_first(name):
    """'Leo Tolstoy' -> 'Tolstoy Leo'; a name that already has a comma keeps its order."""
    if "," in name:
        return clean(name.replace(",", " "))
    words = name.split()
    return " ".join(words[-1:] + words[:-1])


def read(name, data):
    """Facts about the book. Raises BookError if the file is damaged or is not a book."""
    fmt = format_of(name)
    info = empty()
    info["sort"], info["tags"], info["rating"] = [], [], 0
    drm, own = False, registry.format_for(name)
    try:
        if own:
            _by_plugin(own, name, data, info)
        elif fmt == "fb2":
            _fb2(data, info)
        elif fmt == "epub":
            drm = _epub(data, info)
        elif fmt == "docx":
            _office(data, info, "word/document.xml", "docProps/core.xml")
        elif fmt == "odt":
            _office(data, info, "content.xml", "meta.xml")
        elif fmt in ("mobi", "azw3"):
            drm = _mobi(data, info)
        elif fmt == "pdf":
            _pdf(data, info)
        elif is_external(fmt):
            if not data.startswith(_MAGIC.get(fmt, b"")):
                raise BookError(N_("the contents do not match the file type"))
            if fmt == "rtf":
                _rtf(data, info)
        else:
            _text(data, fmt, info)
    except BookError:
        raise
    except DAMAGED as e:
        raise BookError("damaged file: %s" % (e or type(e).__name__))
    _tidy(info)
    guess = from_name(name)
    if not info["title"]:
        info["title"] = guess["title"]
        if not info["authors"]:
            info["authors"] = guess["authors"]
            info["sort"] = list(guess["authors"])     # file names mostly start with the surname
            if not info["series"]:
                info["series"], info["number"] = guess["series"], guess["number"]
    if len(info["sort"]) != len(info["authors"]):
        info["sort"] = [surname_first(a) for a in info["authors"]]
    info["format"] = fmt
    info["drm"] = drm
    return info


def _by_plugin(own, name, data, info):
    """The facts a plugin has found, of the right types whatever it returned."""
    if not own.facts:
        return
    try:
        found = own.facts(name, data) or {}
        for f in FIELDS + ("tags",):
            v = found.get(f)
            if f in LISTS + ("tags",):
                info[f] = [str(x) for x in ([v] if isinstance(v, str) else v or [])]
            elif v is not None:
                info[f] = str(v)
    except BookError:
        raise
    except (Exception, SystemExit) as e:
        raise BookError("%s: %s" % (own.owner.name, own.owner.failed(e, own.name)))
    info["year"] = _year(info["year"])


_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]+")


def _tidy(info):
    """Remove what converters write when they know nothing."""
    for f, v in info.items():
        if isinstance(v, str):
            info[f] = _CONTROL.sub(" ", v)
        elif isinstance(v, list):
            info[f] = [_CONTROL.sub(" ", x) for x in v]
    pairs = list(zip(info["authors"], info["sort"])) if len(info["sort"]) == len(info["authors"]) else [
        (a, "") for a in info["authors"]]
    info["authors"], info["sort"] = [], []
    for author, sort in pairs:
        author = clean(re.sub(r"\s*<[^<>\s]+@[^<>\s]+>", "", author))
        if author and author.lower() not in _JUNK and author not in info["authors"]:
            sort = clean(re.sub(r"\s*<[^<>\s]+@[^<>\s]+>", "", sort))
            info["authors"].append(author)
            info["sort"].append(sort if sort and sort.lower() not in _JUNK else surname_first(author))
    info["genres"] = [g for g in dict.fromkeys(clean(g) for g in info["genres"]) if g]
    for f in FIELDS:
        if f not in LISTS:
            info[f] = info[f].strip()
            if info[f].lower() in _JUNK:
                info[f] = ""
    info["lang"] = language(info["lang"])
    if re.search(r"<\w+[^>]*>", info["annotation"]):
        info["annotation"] = _strip_html(info["annotation"])


def _year(text):
    m = _YEAR.search(text or "")
    return m.group(1) if m else ""


def _strip_html(text):
    text = re.sub(r"(?i)<(br|/p|/div|/li)\b[^>]*>", "\n", text)
    lines = [clean(l) for l in html.unescape(_TAG.sub("", text)).split("\n")]
    return "\n".join(l for l in lines if l)


# ---------------------------------------------------------------- FB2
def _fb2_head(data):
    """The <description> of an FB2 file as an element tree, without parsing the book."""
    end = data.find(b"</description>")
    if end < 0:
        text = _xml_text(data)              # UTF-16, or a file without a description
        end = text.find("</description>")
        if end < 0:
            return None, text
        head = text[:end]
    else:
        head = _xml_text(data[:end])
    head += "</description></FictionBook>"
    try:
        return _parse_xml(None, head), head
    except ET.ParseError:
        return None, head


def _fb2(data, info):
    if b"<body" not in data and "<body" not in _xml_text(data):
        raise BookError(N_("no text found"))
    root, head = _fb2_head(data)
    if root is None:
        # broken XML: at least the title and the author, like the reader does
        info["title"] = clean(html.unescape(_TAG.sub("", books.between(head, "<book-title>", "</book-title>"))))
        author = clean(html.unescape(_TAG.sub(" ", books.between(head, "<author>", "</author>"))))
        info["authors"] = [author] if author else []
        return
    desc = _child(root, "description")
    ti, pi = _child(desc, "title-info"), _child(desc, "publish-info")
    info["title"] = _plain(_child(ti, "book-title"))
    for a in _children(ti, "author"):
        first, middle, last, nick = (_plain(_child(a, n)) for n in
                                     ("first-name", "middle-name", "last-name", "nickname"))
        name = " ".join(p for p in (first, middle, last) if p) or nick
        if name:
            info["authors"].append(name)
            info["sort"].append(" ".join(p for p in (last, first, middle) if p) or nick)
    info["genres"] = [genres.name(_plain(g)) for g in _children(ti, "genre")
                      if _plain(g).lower() not in genres.EMPTY]
    info["lang"] = _plain(_child(ti, "lang"))
    ann = _child(ti, "annotation")
    if ann is not None:
        info["annotation"] = "\n".join(t for t in (_plain(p) for p in ann) if t) or _plain(ann)
    for src in (ti, pi):
        seq = _child(src, "sequence")
        if seq is not None and seq.get("name") and not info["series"]:
            info["series"] = seq.get("name")
            info["number"] = seq.get("number") or ""
    info["publisher"] = _plain(_child(pi, "publisher"))
    info["isbn"] = _plain(_child(pi, "isbn"))
    date = _child(ti, "date")
    info["year"] = _year(_plain(_child(pi, "year"))) or (
        _year(date.get("value")) or _year(_plain(date)) if date is not None else "")


def _fb2_cover(data):
    root, _head = _fb2_head(data)
    page = _child(_child(_child(root, "description"), "title-info"), "coverpage")
    ref = ""
    for img in page if page is not None else []:
        ref = next((v for k, v in img.attrib.items() if k.endswith("href")), "").lstrip("#")
        if ref:
            break
    if not ref:
        return None
    rx = rb"<binary\b(?=[^>]*\bid\s*=\s*[\"']" + re.escape(ref.encode("utf-8")) + rb"[\"'])[^>]*>(.*?)</binary>"
    m = re.search(rx, data, re.S)
    if not m:
        return None
    digits = re.sub(rb"[^A-Za-z0-9+/]", b"", m.group(1))
    digits = digits[:len(digits) - (len(digits) % 4 == 1)]      # a picture with a spoiled end can still be shown
    return _image(base64.b64decode(digits + b"=" * (-len(digits) % 4)))


# ---------------------------------------------------------------- EPUB
def _opf(z):
    names = set(z.namelist())
    path = None
    if "META-INF/container.xml" in names:
        for el in _parse_xml(z.read("META-INF/container.xml")).iter():
            if _local(el.tag) == "rootfile" and el.get("full-path"):
                path = el.get("full-path")
                break
    if not path:
        path = next((n for n in names if n.lower().endswith(".opf")), None)
        if not path:
            raise BookError(N_("not an EPUB: no package file"))
    return path, _parse_xml(z.read(path))


def _has_drm(z):
    if "META-INF/encryption.xml" not in z.namelist():
        return False
    try:
        root = _parse_xml(z.read("META-INF/encryption.xml"))
    except ET.ParseError:
        return True
    # scrambled fonts are not a protection of the text
    return any(_local(e.tag) == "EncryptionMethod" and e.get("Algorithm") not in _FONT_ONLY
               for e in root.iter())


def _epub(data, info):
    with zipfile.ZipFile(_bytes_io(data)) as z:
        _package(_opf(z)[1], info)
        return _has_drm(z)


def _package(opf, info):
    """Facts from an OPF package: the one inside an EPUB or a metadata.opf file."""
    meta = _child(opf, "metadata")
    refines = {}
    for el in meta.iter() if meta is not None else []:
        if _local(el.tag) == "meta" and el.get("refines"):
            key = (el.get("refines").lstrip("#"), el.get("property"))
            refines[key] = clean("".join(el.itertext()))
    for el in meta.iter() if meta is not None else []:
        t = _local(el.tag)
        text = clean("".join(el.itertext()))
        attr = {_local(k): v for k, v in el.attrib.items()}
        if t == "meta":
            if attr.get("name") == "calibre:series":
                info["series"] = attr.get("content", "")
            elif attr.get("name") == "calibre:series_index":
                info["number"] = re.sub(r"\.0+$", "", attr.get("content", ""))
            elif attr.get("name") == "calibre:rating":
                try:
                    info["rating"] = max(0, min(5, round(float(attr.get("content", "0")) / 2)))
                except ValueError:
                    pass
            elif attr.get("property") == "belongs-to-collection" and not info["series"]:
                info["series"] = text
                info["number"] = refines.get((attr.get("id"), "group-position"), "")
        elif not text:
            continue
        elif t == "title" and not info["title"]:
            info["title"] = text
        elif t == "creator" and text not in info["authors"]:
            role = attr.get("role") or refines.get((attr.get("id"), "role")) or "aut"
            if role == "aut":
                info["authors"].append(text)
                info["sort"].append(clean((attr.get("file-as") or refines.get(
                    (attr.get("id"), "file-as")) or surname_first(text)).replace(",", " ")))
        elif t == "language" and not info["lang"]:
            info["lang"] = text
        elif t == "publisher" and not info["publisher"]:
            info["publisher"] = text
        elif t == "date" and not info["year"]:
            info["year"] = _year(text)
        elif t == "subject":
            info["genres"].append(text)
        elif t == "description" and not info["annotation"]:
            info["annotation"] = _strip_html("".join(el.itertext()))
        elif t == "identifier" and not info["isbn"]:
            digits = re.sub(r"(?i)^(urn:)?isbn:?|[\s-]", "", text)
            if attr.get("scheme", "").upper() == "ISBN" or \
                    re.fullmatch(r"97[89]\d{10}|\d{9}[\dXx]", digits):
                info["isbn"] = re.sub(r"(?i)^(urn:)?isbn:?", "", text)


def _epub_cover(data):
    with zipfile.ZipFile(_bytes_io(data)) as z:
        path, opf = _opf(z)
        base = posixpath.dirname(path)
        cover_id = next((el.get("content") for el in opf.iter()
                         if _local(el.tag) == "meta" and el.get("name") == "cover"), None)
        best = None
        for el in opf.iter():
            if _local(el.tag) != "item" or not (el.get("media-type") or "").startswith("image/"):
                continue
            rank = (3 if "cover-image" in (el.get("properties") or "").split() else
                    2 if cover_id and el.get("id") == cover_id else
                    1 if "cover" in (el.get("id", "") + el.get("href", "")).lower() else 0)
            if rank and (best is None or rank > best[0]):
                best = (rank, el.get("href", ""))
        if best is None:
            return None
        return _image(z.read(posixpath.normpath(posixpath.join(base, unquote(best[1])))))


def sidecar_path(path):
    """The file with facts next to a book: "<book>.opf" or, in a calibre library, metadata.opf. Or None."""
    base = os.path.splitext(path)[0]
    own = base[:-4] if base.lower().endswith(".fb2") else base
    return next((p for p in (own + ".opf", os.path.join(os.path.dirname(path), "metadata.opf"))
                 if os.path.isfile(p)), None)


def sidecar(path, info):
    """Take the facts from sidecar_path(). They win over what the book itself says; subjects become tags."""
    found = sidecar_path(path)
    if not found:
        return info
    more = empty()
    more["sort"], more["tags"], more["rating"] = [], [], 0
    try:
        with open(found, "rb") as f:
            _package(_parse_xml(f.read(1 << 22)), more)
    except (BookError,) + DAMAGED:
        return info
    _tidy(more)
    more["tags"], more["genres"] = more["genres"], []
    if more["tags"]:
        info["genres"] = []             # the tags of calibre were made from them
    if more["authors"]:
        info["sort"] = more["sort"]
    if not more["series"]:
        more["number"] = ""
    for f in FIELDS + ("tags", "rating"):
        if more[f]:
            info[f] = more[f]
    return info


# ---------------------------------------------------------------- DOCX, ODT
def _office(data, info, content, meta):
    with zipfile.ZipFile(_bytes_io(data)) as z:
        z.getinfo(content)
        try:
            root = _parse_xml(z.read(meta))
        except DAMAGED:
            return
    for el in root.iter():
        t, text = _local(el.tag), clean(el.text or "")
        if not text:
            continue
        if t == "title":
            info["title"] = text
        elif t in ("creator", "initial-creator") and not info["authors"]:
            info["authors"] = [text]
        elif t == "description":
            info["annotation"] = text
        elif t == "language":
            info["lang"] = text


# ---------------------------------------------------------------- MOBI, AZW3
def _palm(data):
    """The first record of a MOBI file, all record offsets and the EXTH facts {type: [bytes]}."""
    if data[60:68] != b"BOOKMOBI":
        raise BookError(N_("the contents do not match the file type"))
    count = struct.unpack_from(">H", data, 76)[0]
    starts = [struct.unpack_from(">I", data, 78 + 8 * i)[0] for i in range(count)] + [len(data)]
    if max(starts) > len(data):
        raise BookError("damaged file: the end is missing")
    rec = data[starts[0]:starts[1]]
    exth = {}
    if rec[16:20] == b"MOBI" and struct.unpack_from(">I", rec, 128)[0] & 0x40:
        pos = 16 + struct.unpack_from(">I", rec, 20)[0]
        if rec[pos:pos + 4] == b"EXTH":
            n = struct.unpack_from(">I", rec, pos + 8)[0]
            pos += 12
            for _i in range(n):
                kind, size = struct.unpack_from(">II", rec, pos)
                if size < 8:
                    break
                exth.setdefault(kind, []).append(rec[pos + 8:pos + size])
                pos += size
    return rec, starts, exth


def _mobi(data, info):
    try:
        rec, _starts, exth = _palm(data)
        codec = "utf-8" if rec[16:20] == b"MOBI" and struct.unpack_from(">I", rec, 28)[0] == 65001 else "cp1252"

        def get(kind):
            return [html.unescape(v.decode(codec, "replace")).strip() for v in exth.get(kind, [])]

        def first(kind):
            return (get(kind) or [""])[0]
        title = first(503)
        if not title and rec[16:20] == b"MOBI":
            at, size = struct.unpack_from(">II", rec, 84)
            title = rec[at:at + size].decode(codec, "replace")
        info["title"] = title
        info["authors"] = [a.strip() for v in get(100) for a in re.split(r"[;&]", v)]
        info["authors"] = [" ".join(reversed(a.split(", "))) if a.count(", ") == 1 else a for a in info["authors"]]
        info["publisher"], info["annotation"] = first(101), first(103)
        info["isbn"], info["year"], info["lang"] = first(104), _year(first(106)), first(524)
        info["genres"] = [g.strip() for v in get(105) for g in re.split(r"[;,]", v)]
        return struct.unpack_from(">H", rec, 12)[0] != 0
    except struct.error as e:
        raise BookError("damaged file: %s" % e)


def _mobi_cover(data):
    try:
        rec, starts, exth = _palm(data)
        if 201 not in exth:
            return None
        i = struct.unpack_from(">I", rec, 108)[0] + struct.unpack(">I", exth[201][0])[0]
        return _image(data[starts[i]:starts[i + 1]])
    except (struct.error, IndexError):
        return None


# ---------------------------------------------------------------- PDF
_PDF_ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"", b"f": b""}


def _pdf_string(dic, key):
    """The value of /key in the source of a PDF dictionary: (text) or <hex>."""
    m = re.search(rb"/" + key + rb"\s*(?:\(((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*)\)|<([0-9A-Fa-f\s]*)>)", dic, re.S)
    if not m:
        return ""
    if m.group(2) is not None:
        digits = re.sub(rb"\s", b"", m.group(2))
        raw = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode("ascii"))
    else:
        def unescape(e):
            c = e.group(1)
            if c[:1] in b"01234567":
                return bytes([int(c, 8) & 255])
            return b"" if c in (b"\n", b"\r\n", b"\r") else _PDF_ESC.get(c, c)
        raw = re.sub(rb"\\([0-7]{1,3}|\r\n|.)", unescape, m.group(1), flags=re.S)
    if raw[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return raw.decode("utf-16", "replace")
    return raw[3:].decode("utf-8", "replace") if raw[:3] == b"\xef\xbb\xbf" else raw.decode("latin-1")


def _pdf_object(data, num):
    m = None
    for m in re.finditer(rb"(?<!\d)" + num + rb"\s+\d+\s+obj\b(.{0,20000}?)endobj", data, re.S):
        pass
    if m:
        return m.group(1)
    # newer files keep small objects in compressed streams
    for m in re.finditer(rb"<<([^\0]{0,400}?/ObjStm[^\0]{0,400}?)>>\s*stream\r?\n", data):
        n, first = re.search(rb"/N\s+(\d+)", m.group(1)), re.search(rb"/First\s+(\d+)", m.group(1))
        if not n or not first:
            continue
        try:
            text = zlib.decompressobj().decompress(data[m.end():], 1 << 24)
        except zlib.error:
            continue
        head = text[:int(first.group(1))].split()
        if num in head[::2]:
            i = head[::2].index(num)
            at = [int(x) + int(first.group(1)) for x in head[1::2]] + [len(text)]
            return text[at[i]:at[i + 1]]
    return b""


def _pdf(data, info):
    if b"%PDF-" not in data[:1024]:
        raise BookError(N_("the contents do not match the file type"))
    start = data.rfind(b"<x:xmpmeta")
    end = data.find(b"</x:xmpmeta>", start)
    if 0 <= start < end:
        try:
            _xmp(_parse_xml(data[start:end + 12]), info)
        except ET.ParseError:
            pass
    refs = re.findall(rb"/Info\s+(\d+)\s+\d+\s+R", data)
    if refs and b"/Encrypt" not in data:
        dic = _pdf_object(data, refs[-1])
        info["title"] = info["title"] or clean(_pdf_string(dic, b"Title"))
        if not info["authors"]:
            info["authors"] = [clean(a) for a in re.split(r"[;&]", _pdf_string(dic, b"Author"))]
        info["annotation"] = info["annotation"] or clean(_pdf_string(dic, b"Subject"))
        if not info["genres"]:
            info["genres"] = [clean(g) for g in re.split(r"[;,]", _pdf_string(dic, b"Keywords"))]
    # the name of the source file is not a title
    if re.search(r"(?i)^microsoft (word|powerpoint)|\.(docx?|indd|qxd|pdf|tex|dvi|rtf)$", info["title"]):
        info["title"] = ""


def _xmp(root, info):
    def items(el):
        found = [clean(li.text or "") for li in el.iter() if _local(li.tag) == "li"]
        return [x for x in found if x] or [x for x in [clean("".join(el.itertext()))] if x]
    for el in root.iter():
        t = _local(el.tag)
        if t not in ("title", "creator", "description", "subject", "publisher", "isbn", "series", "series_index",
                     "language", "date"):
            continue
        got = items(el)
        if not got:
            continue
        if t in ("title", "publisher", "isbn"):
            info[t] = info[t] or got[0]
        elif t == "creator":
            info["authors"] = info["authors"] or got
        elif t == "subject":
            info["genres"] = info["genres"] or got
        elif t == "description":
            info["annotation"] = info["annotation"] or got[0]
        elif t == "language":
            info["lang"] = info["lang"] or got[0]
        elif t == "date":
            info["year"] = info["year"] or _year(got[0])
        elif t == "series":
            value = next((clean(v.text or "") for v in el.iter() if _local(v.tag) == "value"), "")
            info["series"] = value or info["series"]
        elif t == "series_index":
            info["number"] = re.sub(r"\.0+$", "", got[0])


# ---------------------------------------------------------------- RTF
def _rtf(data, info):
    start = max(0, data.find(b"{\\info"))       # after the tables of fonts and styles, which can be long
    head = data[start:start + 65536].decode("latin-1")
    m = re.search(r"\\ansicpg(\d+)", data[:4096].decode("latin-1"))
    codec = "cp" + m.group(1) if m else "cp1252"

    def get(word):
        m = re.search(r"\{\\%s ((?:[^{}\\]|\\.)*)\}" % word, head, re.S)
        if not m:
            return ""
        text = re.sub(r"\\u(-?\d+) ?(?:\\'[0-9a-fA-F]{2}|\?)?", lambda u: chr(int(u.group(1)) % 65536), m.group(1))
        text = re.sub(r"(?:\\'[0-9a-fA-F]{2})+", lambda h: bytes.fromhex(
            h.group().replace("\\'", "")).decode(codec, "replace"), text)
        return clean(re.sub(r"\\([\\{}])", r"\1", text))
    info["title"], info["annotation"] = get("title"), get("subject")
    info["authors"] = [clean(a) for a in re.split(r"[;&]", get("author"))]


# ---------------------------------------------------------------- TXT, HTML, Markdown
def _text(data, fmt, info):
    head = data[:16384]
    utf16 = head[:2] in (b"\xff\xfe", b"\xfe\xff")
    if b"\0" in head and not utf16:
        raise BookError(N_("not a text file"))
    if not data.strip():
        raise BookError(N_("no text found"))
    if utf16:
        head = head[:len(head) // 2 * 2]
    codec = encodings.detect(head if len(data) <= len(head) else data)
    text = encodings.decode(head, codec)[0].replace("\r\n", "\n").replace("\r", "\n")
    if fmt == "html":
        m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
        info["title"] = clean(html.unescape(m.group(1))) if m else ""
        m = re.search(r"<html[^>]*\blang\s*=\s*[\"']?([\w-]+)", text, re.I)
        info["lang"] = m.group(1) if m else ""
        for tag in re.findall(r"<meta\b[^>]*>", text, re.I):
            a = {k.lower(): v for k, _q, v in re.findall(r"([\w-]+)\s*=\s*([\"'])(.*?)\2", tag, re.S)}
            value = clean(html.unescape(a.get("content", "")))
            if a.get("name", "").lower() == "author" and value:
                info["authors"] = [value]
            elif a.get("name", "").lower() == "description":
                info["annotation"] = value
    elif fmt == "md":
        front = re.match(r"---\n(.*?)\n(?:---|\.\.\.)\n", text, re.S)
        for key, value in re.findall(r"(?m)^(title|author|lang|language|date):[ \t]*(\S.*)$",
                                     front.group(1) if front else ""):
            value = clean(value.strip().strip("\"'"))
            if key == "author":
                info["authors"] = [value]
            else:
                info[{"language": "lang", "date": "year"}.get(key, key)] = _year(value) if key == "date" else value
        m = re.search(r"^#\s+(.+?)\s*#*$", text, re.M)
        info["title"] = info["title"] or (clean(books._md_inline(m.group(1))) if m else "")
    elif "PROJECT GUTENBERG" in text.upper():
        for key, field in (("Title", "title"), ("Author", "authors"), ("Language", "lang")):
            m = re.search(r"^%s:\s*(.+)$" % key, text, re.M)
            if m:
                info[field] = [clean(m.group(1))] if field in LISTS else clean(m.group(1))


# ---------------------------------------------------------------- cover
def _image(data):
    for magic, ext in ((b"\xff\xd8", "jpg"), (b"\x89PNG", "png"), (b"GIF8", "gif"), (b"BM", "bmp")):
        if data.startswith(magic):
            return ext, data
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", data
    return None             # only real pictures are handed to another program


def cover(name, data):
    """The cover picture as (extension, bytes), or None."""
    fmt, own = format_of(name), registry.format_for(name)
    if own:
        try:
            found = own.cover(name, data) if own.cover else None
            return _image(found) if isinstance(found, bytes) else None
        except (Exception, SystemExit) as e:
            own.owner.failed(e, "cover")
            return None
    try:
        if fmt == "fb2":
            return _fb2_cover(data)
        if fmt == "epub":
            return _epub_cover(data)
        if fmt in ("mobi", "azw3"):
            return _mobi_cover(data)
        if fmt in ("docx", "odt"):
            with zipfile.ZipFile(_bytes_io(data)) as z:
                for n in z.namelist():
                    if n.lower().startswith(("docprops/thumbnail.", "thumbnails/thumbnail.")):
                        return _image(z.read(n))
    except DAMAGED + (BookError,):
        pass
    return None
