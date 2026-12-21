"""Facts about a book for its card, taken from the file without reading the whole text.

read(name, data) returns a dict with the FIELDS below (empty when unknown) plus
"format", "drm" and "sort" (authors as "Surname Name", used for sorting).
cover(name, data) returns (extension, bytes) or None.
"""

import base64
import html
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import unquote

from . import books, encodings
from .books import BookError, clean, _bytes_io, _child, _children, _local, _parse_xml, _plain, _xml_text
from .i18n import N_

FIELDS = ("title", "authors", "series", "number", "year", "lang", "publisher", "isbn",
          "genres", "annotation")
LISTS = ("authors", "genres")

_FONT_ONLY = ("http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC")
_TAG = re.compile(r"<[^>]+>")
_YEAR = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_DAMAGED = (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, LookupError, EOFError,
            NotImplementedError, RuntimeError, OSError)


def empty():
    return {f: ([] if f in LISTS else "") for f in FIELDS}


def format_of(name):
    """'War and Peace.FB2' -> 'fb2'."""
    low = name.lower()
    ext = low.rsplit(".", 1)[-1] if "." in low else ""
    return {"text": "txt", "markdown": "md", "htm": "html", "xhtml": "html"}.get(ext, ext)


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
    info["sort"] = []
    drm = False
    try:
        if fmt == "fb2":
            _fb2(data, info)
        elif fmt == "epub":
            drm = _epub(data, info)
        elif fmt == "docx":
            _office(data, info, "word/document.xml", "docProps/core.xml")
        elif fmt == "odt":
            _office(data, info, "content.xml", "meta.xml")
        else:
            _text(data, fmt, info)
    except BookError:
        raise
    except _DAMAGED as e:
        raise BookError("damaged file: %s" % (e or type(e).__name__))
    for f in FIELDS:
        info[f] = [clean(x) for x in info[f] if clean(x)] if f in LISTS else info[f].strip()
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
        m = re.search(r"<book-title>(.*?)</book-title>", head, re.S)
        info["title"] = clean(html.unescape(_TAG.sub("", m.group(1)))) if m else ""
        m = re.search(r"<author>(.*?)</author>", head, re.S)
        author = clean(html.unescape(_TAG.sub(" ", m.group(1)))) if m else ""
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
    info["genres"] = [_plain(g) for g in _children(ti, "genre")]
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
    return _image(base64.b64decode(m.group(1))) if m else None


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
        _path, opf = _opf(z)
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
        return _has_drm(z)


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


# ---------------------------------------------------------------- DOCX, ODT
def _office(data, info, content, meta):
    with zipfile.ZipFile(_bytes_io(data)) as z:
        z.getinfo(content)
        try:
            root = _parse_xml(z.read(meta))
        except (KeyError, ET.ParseError):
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
        m = re.search(r"^#\s+(.+?)\s*#*$", text, re.M)
        info["title"] = clean(books._md_inline(m.group(1))) if m else ""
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
    fmt = format_of(name)
    try:
        if fmt == "fb2":
            return _fb2_cover(data)
        if fmt == "epub":
            return _epub_cover(data)
        if fmt in ("docx", "odt"):
            with zipfile.ZipFile(_bytes_io(data)) as z:
                for n in z.namelist():
                    if n.lower().startswith(("docprops/thumbnail.", "thumbnails/thumbnail.")):
                        return _image(z.read(n))
    except _DAMAGED + (BookError,):
        pass
    return None
