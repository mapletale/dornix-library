"""Offline dictionaries: importing, downloading from FreeDict, and looking words up.

A dictionary of any format is turned into one SQLite file in the "dictionaries" folder of the library:

    meta(key, value)            name, source, target (languages), about, format
    articles(id, text)          plain text of an article
    words(key, word, article)   headwords; key is wordforms.key(word)

Formats: StarDict (.ifo), DSL of ABBYY Lingvo (.dsl, .dsl.dz), dictd (.index), and archives with them.
The module does not depend on curses.
"""

import gzip
import html
import os
import re
import shutil
import sqlite3
import struct
import tarfile
import tempfile
import zipfile

from . import config, net, wordforms
from .books import DAMAGED
from .i18n import N_
from .wordforms import key

CATALOGUE = "https://freedict.org/freedict-database.json"
FORMAT = 1
MAX_SIZE = 1 << 30              # a dictionary that is larger when unpacked is refused
MOST = 4                        # headwords shown for one word
LANGUAGES = {                   # ISO 639-3 (and what else is met) -> (ISO 639-1, the name in the language itself)
    "eng": ("en", "English"), "rus": ("ru", "Русский"), "fra": ("fr", "Français"), "deu": ("de", "Deutsch"),
    "spa": ("es", "Español"), "ita": ("it", "Italiano"), "por": ("pt", "Português"), "pol": ("pl", "Polski"),
    "nld": ("nl", "Nederlands"), "swe": ("sv", "Svenska"), "nor": ("no", "Norsk"), "dan": ("da", "Dansk"),
    "fin": ("fi", "Suomi"), "ces": ("cs", "Čeština"), "slk": ("sk", "Slovenčina"), "hun": ("hu", "Magyar"),
    "tur": ("tr", "Türkçe"), "ell": ("el", "Ελληνικά"), "bul": ("bg", "Български"), "ukr": ("uk", "Українська"),
    "hrv": ("hr", "Hrvatski"), "srp": ("sr", "Српски"), "slv": ("sl", "Slovenščina"), "lat": ("la", "Latina"),
    "lit": ("lt", "Lietuvių"), "lav": ("lv", "Latviešu"), "est": ("et", "Eesti"), "ron": ("ro", "Română"),
    "cat": ("ca", "Català"), "ara": ("ar", "العربية"), "heb": ("he", "עברית"), "jpn": ("ja", "日本語"),
    "zho": ("zh", "中文"), "kor": ("ko", "한국어"), "hin": ("hi", "हिन्दी"), "san": ("sa", "Saṃskṛta"),
    "gle": ("ga", "Gaeilge"), "gla": ("gd", "Gàidhlig"), "cym": ("cy", "Cymraeg"), "bre": ("br", "Brezhoneg"),
    "isl": ("is", "Íslenska"), "afr": ("af", "Afrikaans"), "swh": ("sw", "Kiswahili"), "kur": ("ku", "Kurdî"),
    "ind": ("id", "Bahasa Indonesia"), "epo": ("eo", "Esperanto"), "oci": ("oc", "Occitan"), "mkd": ("mk", "Македонски"),
    "bel": ("be", "Беларуская"), "kat": ("ka", "ქართული"), "hye": ("hy", "Հայերեն"), "nob": ("no", "Bokmål"),
}
_SHORT = {two: three for three, (two, _n) in reversed(list(LANGUAGES.items()))}
_NAMES = {"english": "en", "russian": "ru", "french": "fr", "german": "de", "spanish": "es", "italian": "it",
          "ukrainian": "uk", "polish": "pl", "portuguese": "pt", "latin": "la", "germannewspelling": "de",
          "spanishmodernsort": "es", "spanishtraditionalsort": "es", "dutch": "nl", "turkish": "tr"}
_PAIR = re.compile(r"(?<![a-z])([a-z]{2,3})[-_ ]([a-z]{2,3})(?![a-z])", re.I)


class DictError(Exception):
    """The text is shown to the user."""


class _Missing(DictError):
    pass


def folder():
    return os.path.join(config.data_dir(), "dictionaries")


def language(code):
    """"eng" or "en" -> "en"; "" if it is not a language."""
    code = code.lower()
    return LANGUAGES[code][0] if code in LANGUAGES else code if code in _SHORT else ""


def language_name(code):
    code = code.lower()
    return LANGUAGES.get(_SHORT.get(code, code), ("", code))[1]


def pair(name):
    """Languages from a name such as "freedict-eng-rus": ("en", "ru"), or ("", "")."""
    for m in _PAIR.finditer(name):
        found = language(m.group(1)), language(m.group(2))
        if all(found):
            return found
    return "", ""


# ---------------------------------------------------------------- the text of an article
_BREAK = re.compile(r"(?i)<(?:br|hr|p|/p|div|/div|/li|/tr|/dd|/dt|/h\d|ar|/k|/def|dtrn)\b[^>]*>")
_TAG = re.compile(r"</?[A-Za-z!?][^>]*>")


_LIST = re.compile(r"(?i)<(/?)(ol|ul|li)\b[^>]*>")


def _lists(text):
    """HTML lists as lines: "1. ..." and what belongs to an item under it. An <ol> of short items, as FreeDict writes
    synonyms, becomes one line."""
    top = [[""], "", None]                  # [items as HTML without lists, tag of the list, the list around it]
    now, pos = top, 0
    for m in _LIST.finditer(text):
        now[0][-1] += text[pos:m.start()]
        pos, tag = m.end(), m.group(2).lower()
        if not m.group(1):
            if tag == "li":
                now[0].append("")
            else:
                now = [[""], tag, now]
        elif tag != "li" and now[2]:
            now[2][0][-1] += _list(now[0], now[1])
            now = now[2]
    now[0][-1] += text[pos:]
    while now[2]:                           # a list that is not closed
        now[2][0][-1] += _list(now[0], now[1])
        now = now[2]
    return "\n".join(now[0])


def _list(items, tag):
    out = []
    for i in items:
        lines = [l.rstrip() for l in _TAG.sub("", _BREAK.sub("\n", i)).split("\n") if l.strip()]
        if lines:
            out.append(lines)
    if tag == "ol" and all(len(i) == 1 and len(i[0]) < 40 for i in out):
        line = [" ".join(i[0].split()) for i in out]
        if sum(map(len, line)) < 100:
            return "\n%s\n" % ("; " if any(" " in l for l in line) else ", ").join(line)
    lines = []
    for n, i in enumerate(out, 1):
        sign = "\u2022 " if tag == "ul" else "%d. " % n if len(out) > 1 else ""
        lines += [(sign if k == 0 else " " * len(sign)) + l for k, l in enumerate(i)]
    return "\n%s\n" % "\n".join(lines)


def plain(text, kind="m"):
    """An article as plain lines. kind is the letter of StarDict."""
    if kind in "ghxkw":
        text = re.sub(r"(?is)<(style|script)\b.*?</\1>", "", text)
        if kind == "h":
            text = _lists(re.sub(r"(?i)</t[dh]>", "  ", re.sub(r"\s*\n\s*", " ", text)))
        text = html.unescape(_TAG.sub("", _BREAK.sub("\n", text)))
    out = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        lead = len(line) - len(line.lstrip(" \t"))
        line = " ".join(line.split())
        if line and line != "\u2022":
            out.append((0 if kind == "g" else lead, line))
    least = min([lead for lead, _l in out] or [0])
    if out and kind == "h":                 # FreeDict can give ten pronunciations
        out[0] = out[0][0], re.sub(r"^((?:/[^/]+/, ){3}).*/$", lambda m: m.group(1)[:-2], out[0][1])
    return "\n".join(" " * min(6, lead - least) + line for lead, line in out)


# ---------------------------------------------------------------- StarDict
def _open(path):
    """Bytes of a file that may be compressed: x.idx, x.idx.gz, x.dict.dz."""
    for p in (path, path + ".gz", path + ".dz"):
        if os.path.exists(p):
            with open(p, "rb") as f:
                head = f.read(2)
                f.seek(0)
                if head != b"\x1f\x8b":
                    return f.read(MAX_SIZE)
                with gzip.GzipFile(fileobj=f) as g:
                    data = g.read(MAX_SIZE)
                return data
    raise _Missing(os.path.basename(path))


def _stardict(path):
    """(facts, generator of ([headwords], text), number of articles)"""
    with open(path, "rb") as f:
        lines = f.read(1 << 20).decode("utf-8-sig", "replace").splitlines()
    if not lines or not lines[0].startswith("StarDict's dict ifo file"):
        raise DictError(N_("this is not a dictionary"))
    info = dict(l.split("=", 1) for l in lines[1:] if "=" in l)
    base = path[:-4]
    index, data = _open(base + ".idx"), _open(base + ".dict")
    try:
        extra = _open(base + ".syn")
    except _Missing:
        extra = b""
    wide = info.get("idxoffsetbits", "32").strip() == "64"
    size, fmt = (12, ">QI") if wide else (8, ">II")
    types = info.get("sametypesequence", "").strip()

    def entries():
        pos = 0
        while pos < len(index):
            end = index.find(b"\0", pos)
            if end < 0 or end + 1 + size > len(index):
                break
            yield index[pos:end].decode("utf-8", "replace"), struct.unpack_from(fmt, index, end + 1)
            pos = end + 1 + size
    found = list(entries())
    if not found:
        raise DictError(N_("the dictionary is empty"))
    more, pos = {}, 0
    while pos < len(extra):
        end = extra.find(b"\0", pos)
        if end < 0 or end + 5 > len(extra):
            break
        more.setdefault(struct.unpack_from(">I", extra, end + 1)[0], []).append(extra[pos:end].decode("utf-8", "replace"))
        pos = end + 5

    def articles():
        for i, (word, (at, n)) in enumerate(found):
            yield [word] + more.get(i, []), _fields(data[at:at + n], types)
    facts = {"name": info.get("bookname", "").strip(), "about": "\n".join(x for x in (
        plain(info.get("description", ""), "h"), info.get("author", ""), info.get("website", "")) if x)}
    return facts, articles(), len(found)


def _fields(raw, types):
    """The text of an article that consists of typed fields."""
    out, pos, left = [], 0, types
    while pos < len(raw) and (left or not types):
        if types:
            kind, left = left[0], left[1:]
            last = not left
        else:
            kind, last = chr(raw[pos]), False
            pos += 1
        if kind.isupper():                      # pictures and sounds
            if last:
                break
            if pos + 4 > len(raw):
                break
            pos += 4 + struct.unpack_from(">I", raw, pos)[0]
            continue
        end = len(raw) if last else raw.find(b"\0", pos)
        end = len(raw) if end < 0 else end
        text = raw[pos:end].decode("utf-8", "replace").strip("\0")
        pos = end + 1
        if kind == "t":                         # transcription
            out.append("[%s]" % text.strip("[]/ "))
        elif kind != "r":
            out.append(plain(text, kind if kind in "ghxkw" else "m"))
    return "\n".join(x for x in out if x)


# ---------------------------------------------------------------- dictd
def _number(text):
    n = 0
    for c in text:
        n = n * 64 + "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".index(c)
    return n


def _dictd(path):
    index = _open(path).decode("utf-8", "replace")
    data = _open(path[:-6] + ".dict")
    found, facts = [], {"name": "", "about": ""}
    for line in index.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        try:
            at, n = _number(parts[1].strip()), _number(parts[2].strip())
        except ValueError:
            raise DictError(N_("this is not a dictionary"))
        if parts[0].startswith(("00-database", "00database")):
            text = data[at:at + n].decode("utf-8", "replace")
            if "short" in parts[0]:
                facts["name"] = next((l.strip() for l in reversed(text.split("\n")) if l.strip()), "")
            elif "info" in parts[0]:
                facts["about"] = plain(text)
            continue
        found.append((parts[3] if len(parts) > 3 else parts[0], at, n))
    if not found:
        raise DictError(N_("the dictionary is empty"))

    def articles():
        for word, at, n in found:
            text = data[at:at + n].decode("utf-8", "replace")
            first, _nl, rest = text.partition("\n")
            yield [word], plain(rest if rest.strip() and key(first.split("/")[0].split("<")[0]) == key(word) else text)
    return facts, articles(), len(found)


# ---------------------------------------------------------------- DSL
_DSL_TAG = re.compile(r"(?<!\\)\[/?[^\]\[]*\]")
_DSL_SOUND = re.compile(r"(?<!\\)\[s\].*?\[/s\]", re.S)


def _dsl_text(data):
    for bom, codec in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"), (b"\xef\xbb\xbf", "utf-8-sig")):
        if data.startswith(bom):
            return data[:len(data) // 2 * 2 if codec == "utf-16" else None].decode(codec, "replace")
    if data[1:2] == b"\0":
        return data[:len(data) // 2 * 2].decode("utf-16-le", "replace")
    from . import encodings
    return encodings.decode(data)[0]


def _dsl_words(line):
    """A headword as people type it: without {marks}; what is in brackets may be left out."""
    line = re.sub(r"\{[^}]*\}", "", line)
    line = re.sub(r"\\(.)", lambda m: chr(0xE000 + ord(m.group(1)) % 0x1000), line)
    full, short = re.sub(r"[()]", "", line), re.sub(r"\([^)]*\)", "", line)
    back = [re.sub("[\ue000-\uefff]", lambda m: chr(ord(m.group()) - 0xE000), " ".join(w.split())) for w in (full, short)]
    return [w for w in dict.fromkeys(back) if w]


def _dsl(path):
    text = _dsl_text(_open(path))
    head, lines = {}, text.splitlines()
    for line in lines[:50]:
        m = re.match(r'#(\w+)\s+"?(.*?)"?\s*\Z', line.lstrip("\ufeff"))
        if m:
            head[m.group(1).upper()] = m.group(2)
    if not head:
        raise DictError(N_("this is not a dictionary"))
    total = sum(1 for l in lines if l and l[0] not in "#\t ")

    def articles():
        words, body = [], []

        def done():
            t = _DSL_TAG.sub("", _DSL_SOUND.sub("", "\n".join(body)))
            t = re.sub(r"<<(.*?)>>", r"\1", re.sub(r"\{\{.*?\}\}", "", t, flags=re.S))
            t = t.replace("~", re.sub(r"\\", "", words[0])) if words else t
            t = plain(re.sub(r"\\(.)", r"\1", t))
            return [x for w in words for x in _dsl_words(w)], t
        for line in lines:
            if line[:1] in ("\t", " "):
                body.append(re.sub(r"^\s*\[m(\d)\]", lambda m: " " * int(m.group(1)), line.strip()))
            elif line.strip() and line[0] != "#":
                if body:
                    yield done()
                    words, body = [], []
                words.append(line.strip())
        if words and body:
            yield done()
    facts = {"name": head.get("NAME", ""), "about": "",
             "source": _NAMES.get(head.get("INDEX_LANGUAGE", "").lower(), ""),
             "target": _NAMES.get(head.get("CONTENTS_LANGUAGE", "").lower(), "")}
    return facts, articles(), max(1, total)


# ---------------------------------------------------------------- importing
_ARCHIVES = (".tar.xz", ".tar.gz", ".tar.bz2", ".tgz", ".txz", ".tbz2", ".tar", ".zip")
_READERS = ((".ifo", _stardict), (".dsl", _dsl), (".dsl.dz", _dsl), (".index", _dictd))
FILES = tuple(e for e, _r in _READERS) + _ARCHIVES


def accepts(name):
    return name.lower().endswith(FILES)


def _unpack(path, target):
    """Files of an archive, without their folders: a name cannot lead out of the target."""
    total = 0

    def save(name, size, stream):
        nonlocal total
        total += size
        if total > MAX_SIZE:
            raise DictError(N_("the file is too large"))
        name = re.sub(r'[\\:*?"<>|]', "_", os.path.basename(name.replace("\\", "/")))
        if name.strip("."):
            with stream, open(os.path.join(target, name), "wb") as f:
                shutil.copyfileobj(stream, f)
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if not i.is_dir():
                    save(i.filename, i.file_size, z.open(i))
        return
    with tarfile.open(path) as t:
        for m in t:
            if m.isfile():
                save(m.name, m.size, t.extractfile(m))


def _find(path):
    found = [os.path.join(path, n) for n in sorted(os.listdir(path)) if n.lower().endswith(tuple(e for e, _r in _READERS))
             and not n.lower().endswith("_abrv.dsl")]
    if not found:
        raise DictError(N_("there is no dictionary in the archive"))
    return found[0]


def add(path, progress=None, name="", source="", target=""):
    """Import a dictionary. progress(done, all) returns True to stop. Return the Dictionary."""
    tmp = tempfile.mkdtemp(prefix="dorlib-")
    try:
        if path.lower().endswith(_ARCHIVES):
            _unpack(path, tmp)
            path = _find(tmp)
        reader = next((r for e, r in _READERS if path.lower().endswith(e)), None)
        if reader is None:
            raise DictError(N_("this is not a dictionary"))
        facts, articles, total = reader(path)
        stem = re.sub(r"\.(ifo|dsl|dsl\.dz|index)$", "", os.path.basename(path), flags=re.I)
        name = name or facts["name"] or stem
        guess = pair(stem) if all(pair(stem)) else pair(name)
        source = source or facts.get("source") or guess[0]
        target = target or facts.get("target") or guess[1]
        return _store(articles, total, dict(name=name, about=facts["about"], source=source, target=target), stem, progress)
    except _Missing as e:
        raise DictError("no file %s next to it" % e)
    except DAMAGED + (tarfile.TarError, ImportError) as e:      # ImportError: Python without lzma
        raise DictError(str(e) or type(e).__name__)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _store(articles, total, meta, stem, progress):
    os.makedirs(folder(), exist_ok=True)
    base = re.sub(r"[^\w.-]+", "_", stem)[:80].strip("._") or "dictionary"
    path = os.path.join(folder(), base + ".sqlite")
    tmp = "%s.%d.tmp" % (path, os.getpid())
    db = sqlite3.connect(tmp)
    try:
        # the file is made anew if anything goes wrong, there is nothing to protect
        db.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF; CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
                         "CREATE TABLE articles(id INTEGER PRIMARY KEY, text TEXT);"
                         "CREATE TABLE words(key TEXT, word TEXT, article INTEGER);")
        n = words = 0
        for heads, text in articles:
            if n % 2000 == 0 and progress and progress(n, total):
                raise net.Cancelled()
            n += 1
            heads = [h for h in dict.fromkeys(" ".join(_valid(h).split()) for h in heads) if h]
            if not text or not heads:
                continue
            words += 1
            db.execute("INSERT INTO articles VALUES (?, ?)", (n, _valid(text)))
            db.executemany("INSERT INTO words VALUES (?, ?, ?)", [(key(h), h, n) for h in heads])
        if not words:
            raise DictError(N_("the dictionary is empty"))
        db.execute("CREATE INDEX words_key ON words(key)")
        meta = dict(meta, words=str(words), format=str(FORMAT))
        db.executemany("INSERT INTO meta VALUES (?, ?)", [(k, _valid(v)) for k, v in meta.items()])
        db.commit()
        db.close()
        os.replace(tmp, path)
    finally:
        db.close()
        if os.path.exists(tmp):
            os.remove(tmp)
    return Dictionary(path)


def _valid(s):
    return s.encode("utf-8", "replace").decode("utf-8")


# ---------------------------------------------------------------- looking up
class Dictionary:
    """An imported dictionary. The file is opened for every search, so threads and deleting are no trouble."""

    def __init__(self, path):
        self.path = path
        self.id = os.path.basename(path)[:-7]
        meta = dict(self._ask("SELECT key, value FROM meta"))
        if meta.get("format") != str(FORMAT):
            raise DictError(N_("this is not a dictionary"))
        self.name, self.about = meta.get("name") or self.id, meta.get("about", "")
        self.source, self.target = meta.get("source", ""), meta.get("target", "")
        self.words = int(meta.get("words", 0))

    def _ask(self, sql, args=()):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            return db.execute(sql, args).fetchall()
        except sqlite3.DatabaseError as e:
            raise DictError(str(e))
        finally:
            db.close()

    def exact(self, keys):
        """{key: [(headword, text)]} for the keys that are there."""
        out = {}
        keys = list(dict.fromkeys(keys))[:500]
        for k, word, text in self._ask(
                "SELECT w.key, w.word, a.text FROM words w JOIN articles a ON a.id = w.article WHERE w.key IN (%s) "
                "ORDER BY w.article" % ",".join("?" * len(keys)), keys):
            if (word, text) not in out.setdefault(k, []):
                out[k].append((word, text))
        return out

    def look_up(self, word, lang=""):
        """[(headword, text)]: the word itself, then the words it can be a form of."""
        k = key(word)
        if not k:
            return []
        forms = [k]
        for l in [self.source] if self.source else guess(word, lang):
            forms += [f for f in wordforms.lemmas(k, l) if f not in forms]
        found = self.exact(forms)
        best = [f for f in forms if f in found]
        best = best[:1] + sorted(best[1:], key=lambda f: -_common(f, k)) if best[:1] == [k] else \
            sorted(best, key=lambda f: -_common(f, k))
        irregular = [f for f in wordforms.irregular(k) if f in found]
        best = [f for f in best if f == k] + irregular + [f for f in best if f != k and f not in irregular]
        return [a for f in best[:MOST] for a in found[f]]

    def similar(self, word, count=30):
        """Headwords that begin like the word, for the case when it is not there."""
        k = key(word)
        for n in range(len(k), max(2, len(k) // 2) - 1, -1):
            head = k[:n]
            found = [w for w, in self._ask(
                "SELECT word FROM words WHERE key >= ? AND key < ? ORDER BY key LIMIT ?", (head, head + "\U0010ffff", count))]
            if found:
                return list(dict.fromkeys(found))
        return []


def _common(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def guess(word, lang=""):
    """Languages a word may belong to, by its letters and the language of the book."""
    lang = lang.lower()[:2]
    if wordforms.script(word) == "cyr":
        return ["ru"]
    return [lang] if lang in ("en", "fr") else ["en", "fr"] if lang in ("", "ru") else [lang]


def installed():
    """(dictionaries sorted by name, [(file, reason)] of the damaged ones)"""
    out, bad = [], []
    try:
        names = sorted(n for n in os.listdir(folder()) if n.endswith(".sqlite"))
    except OSError:
        names = []
    for n in names:
        try:
            out.append(Dictionary(os.path.join(folder(), n)))
        except (DictError, ValueError, sqlite3.Error) as e:
            bad.append((n, str(e)))
    return sorted(out, key=lambda d: d.name.lower()), bad


# ---------------------------------------------------------------- FreeDict
def catalogue(fetch):
    """[{"id", "source", "target", "words", "url", "size", "sha512", "version"}] of what can be downloaded."""
    out = []
    found = fetch.json(CATALOGUE)
    for d in found if isinstance(found, list) else []:
        if not isinstance(d, dict) or not isinstance(d.get("name"), str) or d["name"].count("-") != 1:
            continue
        releases = [r for r in d.get("releases") or [] if isinstance(r, dict) and r.get("platform") == "stardict"
                    and str(r.get("URL", "")).startswith("https://")]
        if not releases:
            continue
        r = max(releases, key=lambda r: str(r.get("date", "")))
        a, b = d["name"].split("-")
        out.append({"id": d["name"], "source": a, "target": b, "words": _int(d.get("headwords")), "url": r["URL"],
                    "size": _int(r.get("size")), "sha512": str(r.get("checksum") or "").split(" ")[0],
                    "version": str(r.get("version") or "")})
    if not out:
        raise net.NetError(N_("the answer cannot be understood"))
    return out


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0
