"""The library: one JSON file per book, and an SQLite index built from them.

    <data>/library.json        format version, the folders to scan, the book folder, virtual libraries
    <data>/books/<id>.json     the card, the reading place, notes: the only source of truth
    <data>/removed/<id>.json   cards of books taken out of the library
    <data>/backups/            copies made before the data format is upgraded and before a restore
    <data>/restoring/          a backup that is being put in place, see finish_restore()
    <data>/index.sqlite        list and search; can be deleted and is built again

A book is recognized by the SHA-256 of its contents, never by its path.
The module does not depend on curses and never writes to a book file. The library's own copies of
books are made by bookfolder.py.
"""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import time
from collections import namedtuple

from . import bookinfo, config, notes as notes_
from .query import compile_query, fold, quote

FORMAT = 1                  # version of the JSON files
INDEX = 5                   # version of the SQLite tables
# version -> function(record) that turns a record of that version into the next one
MIGRATIONS = {}

STATUSES = ("new", "reading", "finished", "paused")
EDITABLE = bookinfo.FIELDS
PERSONAL = ("tags", "rating", "status", "note")

Row = namedtuple("Row", "id title authors sort series number year format percent status rating "
                        "added opened missing drm search tags genres lang publisher isbn note files notes comments "
                        "ai fame age")

_SCHEMA = """
CREATE TABLE books(id TEXT PRIMARY KEY, title TEXT, authors TEXT, sort TEXT, series TEXT,
  number TEXT, year TEXT, format TEXT, percent REAL, status TEXT, rating INTEGER, added TEXT,
  opened TEXT, missing INTEGER, drm INTEGER, search TEXT, tags TEXT, genres TEXT, lang TEXT, publisher TEXT,
  isbn TEXT, note TEXT, files TEXT, notes INTEGER, comments TEXT,
  ai INTEGER, fame INTEGER, age TEXT, json_mtime INTEGER, json_size INTEGER);
CREATE TABLE files(sha TEXT PRIMARY KEY, book TEXT);
CREATE TABLE locations(path TEXT, member TEXT, size INTEGER, mtime INTEGER, sha TEXT, book TEXT);
CREATE INDEX loc_path ON locations(path);
CREATE INDEX loc_book ON locations(book);
CREATE INDEX file_book ON files(book);
CREATE TABLE rejected(path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, problems TEXT);
CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT);
"""


class LibraryError(Exception):
    pass


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256(data):
    return hashlib.sha256(data).hexdigest()


_YO = str.maketrans("\u0451\u0401", "\u0435\u0435")


def fold_same_length(text):
    """Like fold(), but every character stays at its position."""
    low = text.lower()
    if len(low) != len(text):
        low = "".join(c.lower() if len(c.lower()) == 1 else c for c in text)
    return low.translate(_YO).replace("\u00a0", " ")


# A path can hold undecodable bytes, which SQLite refuses to store as text: it is stored as a BLOB.
def enc(path):
    try:
        path.encode("utf-8")
        return path
    except UnicodeEncodeError:
        return path.encode("utf-8", "surrogatepass")


def dec(key):
    return key.decode("utf-8", "surrogatepass") if isinstance(key, bytes) else key


def _text(s):
    return s.encode("utf-8", "replace").decode("utf-8")


# ---------------------------------------------------------------- records
def new_record(info, sha, size, location):
    meta = {f: info[f] for f in bookinfo.FIELDS}
    meta["sort"] = info["sort"]
    return {
        "format": FORMAT, "id": sha[:32], "added": now(), "opened": "",
        "meta": meta, "edits": {},
        "status": "new", "rating": info.get("rating") or 0, "tags": list(info.get("tags") or []), "note": "",
        "files": [{"sha256": sha, "size": size, "type": info["format"], "drm": info["drm"],
                   "locations": [location]}],
        "position": None, "bookmarks": [], "highlights": [], "corrections": [],
    }


def location(path, member, size, mtime):
    return {"path": path, "member": member or "", "size": size, "mtime": mtime}


def value(rec, field):
    """A card field: the user's correction if there is one, otherwise what the file says."""
    if field in rec["edits"]:
        return rec["edits"][field]
    if field in rec["meta"]:
        return rec["meta"][field]
    return rec.get(field, [] if field in bookinfo.LISTS or field == "tags" else "")


def set_value(rec, field, new):
    if field not in EDITABLE:
        rec[field] = new
    elif new == rec["meta"].get(field):
        rec["edits"].pop(field, None)
    else:
        rec["edits"][field] = new


def authors_text(rec):
    return ", ".join(value(rec, "authors"))


def sort_name(rec):
    if "authors" in rec["edits"]:
        return ", ".join(bookinfo.surname_first(a) for a in rec["edits"]["authors"])
    return ", ".join(rec["meta"].get("sort") or rec["meta"].get("authors") or [])


def percent(rec):
    pos = rec.get("position")
    try:
        return float(pos["percent"]) if pos else 0.0
    except (KeyError, TypeError, ValueError):
        return 0.0


def locations(rec):
    return [(f, loc) for f in rec["files"] for loc in f["locations"]]


def is_record(rec):
    """Enough structure to be shown and edited without surprises."""
    return (isinstance(rec, dict) and isinstance(rec.get("id"), str)
            and isinstance(rec.get("meta"), dict) and isinstance(rec.get("edits"), dict)
            and isinstance(rec.get("files"), list) and bool(rec["files"])
            and all(isinstance(f, dict) and isinstance(f.get("sha256"), str)
                    and isinstance(f.get("locations"), list)
                    and all(isinstance(x, dict) and isinstance(x.get("path"), str) and isinstance(x.get("member"), str)
                            and isinstance(x.get("size"), int) and isinstance(x.get("mtime"), int)
                            for x in f["locations"]) for f in rec["files"]))


# ---------------------------------------------------------------- the library
class Library:
    def __init__(self, root=None, progress=None):
        self.root = root or config.data_dir()
        self.books_dir = os.path.join(self.root, "books")
        self.removed_dir = os.path.join(self.root, "removed")
        self.index_path = os.path.join(self.root, "index.sqlite")
        self.meta_path = os.path.join(self.root, "library.json")
        self.news = []              # [(event, argument)] for the plugins, see App.tell_plugins()
        self._removed = None        # (time of the folder, {sha256: id}), see _take_removed()
        self.broken = []            # names of card files that cannot be read
        self.db = None
        self.finish_restore()
        os.makedirs(self.books_dir, exist_ok=True)
        os.makedirs(self.removed_dir, exist_ok=True)
        self._load_meta()
        self._open_index()
        try:
            self.sync(progress)
        except sqlite3.DatabaseError:
            self._drop_index()
            self._open_index()
            self.sync(progress)

    def close(self):
        if self.db is not None:
            self.db.commit()
            self.db.close()
            self.db = None

    # ---------------------------------------------------------- library.json
    def _load_meta(self):
        self.meta = {"format": FORMAT, "folders": []}
        try:
            with open(self.meta_path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return self.save_meta()
        except (OSError, ValueError) as e:
            # never overwrite something we could not read
            raise LibraryError("%s: %s" % (self.meta_path, e))
        version = data.get("format", 0) if isinstance(data, dict) else 0
        if not isinstance(version, int) or version > FORMAT:
            raise LibraryError("the library was made by a newer version of Dornix Library")
        self.meta.update(data)
        if version < FORMAT:
            self._upgrade(version)

    def _reload_meta(self):
        """Take what another running copy of the program has changed, before a change of our own."""
        try:
            with open(self.meta_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("format") == FORMAT and isinstance(data.get("folders"), list):
            self.meta = data

    def save_meta(self):
        config.write_atomic(self.meta_path, config.dump_json(self.meta))

    def _upgrade(self, version):
        self.backup("before-format-%d" % FORMAT)
        for folder in (self.books_dir, self.removed_dir):
            for name in sorted(os.listdir(folder)):
                if not name.endswith(".json"):
                    continue
                path = os.path.join(folder, name)
                try:
                    with open(path, encoding="utf-8") as f:
                        rec = json.load(f)
                    v = rec.get("format", version)
                    while v < FORMAT:
                        rec = MIGRATIONS[v](rec)
                        v += 1
                        rec["format"] = v
                except (OSError, ValueError, AttributeError):
                    continue        # an unreadable card stays as it is
                config.write_atomic(path, config.dump_json(rec))
        self.meta["format"] = FORMAT
        self.save_meta()

    def backup(self, label):
        """Copy the cards (not the books) into one ZIP archive. Return its path."""
        base = os.path.join(self.root, "backups", "%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), label))
        os.makedirs(os.path.dirname(base), exist_ok=True)
        tmp = base + ".tmp"
        os.makedirs(tmp)
        try:
            for d in ("books", "removed"):
                shutil.copytree(os.path.join(self.root, d), os.path.join(tmp, d))
            shutil.copy2(self.meta_path, tmp)
            return shutil.make_archive(base, "zip", tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------------------------------------------------------- the book folder
    @property
    def book_folder(self):
        """The folder with the library's own copies of books, or "" if it was never chosen."""
        path = self.meta.get("book_folder")
        return path if isinstance(path, str) else ""

    @property
    def copy_books(self):
        """Copy new books into the book folder? None: the user was not asked yet."""
        on = self.meta.get("copy_books")
        return on if isinstance(on, bool) else None

    @property
    def keep_originals(self):
        """True: the user does not want to be asked about deleting the originals."""
        return self.meta.get("keep_originals") is True

    def set_option(self, **options):
        """book_folder, copy_books, keep_originals."""
        self._reload_meta()
        self.meta.update(options)
        self.save_meta()

    def is_own(self, path):
        """Is the file in the book folder?"""
        if not self.book_folder:
            return False
        for real in (os.path.abspath, os.path.realpath):
            root = os.path.normcase(real(self.book_folder)).rstrip(os.sep) + os.sep
            if os.path.normcase(real(path)).startswith(root):
                return True
        return False

    # ---------------------------------------------------------- restoring
    @property
    def restoring_dir(self):
        return os.path.join(self.root, "restoring")

    def finish_restore(self):
        """Put the cards prepared by backup.Restore in place of the present ones.

        If the program is stopped halfway, the next start goes on from the same point."""
        staged = self.restoring_dir
        ready = os.path.join(staged, "ready")
        if not os.path.exists(ready):
            return
        for name in ("books", "removed"):
            new, old = os.path.join(staged, name), os.path.join(self.root, name)
            if os.path.isdir(new):
                if os.path.isdir(old):
                    config.replace(old, os.path.join(staged, "old-" + name))
                config.replace(new, old)
        if os.path.exists(os.path.join(staged, "library.json")):
            config.replace(os.path.join(staged, "library.json"), self.meta_path)
        os.remove(ready)
        shutil.rmtree(staged, ignore_errors=True)

    def reopen(self):
        """Finish a restore and read everything again."""
        self._drop_index()
        self._removed, self.news = None, []
        try:
            self.finish_restore()
        finally:
            os.makedirs(self.books_dir, exist_ok=True)
            os.makedirs(self.removed_dir, exist_ok=True)
            self._load_meta()
            self._open_index()
            self.sync()

    @property
    def folders(self):
        """[{"path": ..., "texts": bool}]: folders to scan; texts - take TXT, HTML and MD too."""
        return self.meta["folders"]

    def set_folder(self, path, texts=True):
        path = os.path.abspath(path)
        self._reload_meta()
        for f in self.folders:
            if f["path"] == path:
                f["texts"] = texts
                break
        else:
            self.folders.append({"path": path, "texts": texts})
        self.save_meta()

    def drop_folder(self, path):
        self._reload_meta()
        self.meta["folders"] = [f for f in self.folders if f["path"] != path]
        self.save_meta()

    # ---------------------------------------------------------- index
    def _open_index(self):
        for attempt in (0, 1):
            try:
                self.db = sqlite3.connect(self.index_path, timeout=10)
                if self.db.execute("PRAGMA user_version").fetchone()[0] == INDEX:
                    return
                if self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0:
                    self.db.executescript(_SCHEMA + "PRAGMA user_version = %d;" % INDEX)
                    return
            except sqlite3.DatabaseError:
                if attempt:
                    raise
            self._drop_index()

    def _drop_index(self):
        if self.db is not None:
            self.db.close()
            self.db = None
        for ext in ("", "-journal"):
            try:
                os.remove(self.index_path + ext)
            except OSError:
                pass

    def sync(self, progress=None):
        """Bring the index up to date with the JSON files (copied, restored, edited elsewhere)."""
        known = {i: (m, s) for i, m, s in self.db.execute("SELECT id, json_mtime, json_size FROM books")}
        self.broken = []
        todo, seen = [], set()
        with os.scandir(self.books_dir) as it:
            for e in it:
                if not e.name.endswith(".json"):
                    continue
                book_id = e.name[:-5]
                seen.add(book_id)
                st = os.stat(e.path)        # DirEntry.stat() can be stale on Windows
                if known.get(book_id) != (st.st_mtime_ns, st.st_size):
                    todo.append(book_id)
        for book_id in set(known) - seen:
            self._unindex(book_id)
        for n, book_id in enumerate(todo):
            if progress and n % 100 == 0:
                progress(n, len(todo))
            rec = self.get(book_id)
            if rec is None:
                self._unindex(book_id)
                self.broken.append(book_id + ".json")
            else:
                self._index(rec)
        self.db.commit()

    def _unindex(self, book_id):
        for table, col in (("books", "id"), ("files", "book"), ("locations", "book")):
            self.db.execute("DELETE FROM %s WHERE %s = ?" % (table, col), (book_id,))

    def _index(self, rec, missing=None):
        from . import ai            # it needs this module itself
        book_id = rec["id"]
        st = os.stat(self._path(book_id))
        self._unindex(book_id)
        locs = locations(rec)
        if missing is None:
            missing = not any(os.path.exists(loc["path"]) for _f, loc in locs)
        title, authors, series = value(rec, "title"), authors_text(rec), value(rec, "series")
        tags, genres = rec.get("tags") or [], value(rec, "genres")
        names = "\n".join(os.path.basename(loc["member"] or loc["path"]) for _f, loc in locs)
        search = "\n".join([title, authors, series, " ".join(tags), " ".join(genres), names])
        found = notes_.of_record(rec)
        opinion = ai.of_record(rec)
        comments = "\n".join(notes_.caption(n) + "\n" + notes_.quote(n) for n in found)
        self.db.execute("INSERT INTO books VALUES (%s)" % ",".join("?" * 30), (
            book_id, _text(title), _text(authors), _text(sort_name(rec)), _text(series),
            _text(value(rec, "number")), _text(value(rec, "year")), rec["files"][0].get("type", ""),
            percent(rec), rec.get("status", "new"), rec.get("rating") or 0, rec.get("added", ""),
            rec.get("opened") or "", int(missing), int(any(f.get("drm") for f in rec["files"])),
            _text(fold(search)), _text("\n".join(tags)), _text("\n".join(genres)), _text(value(rec, "lang")),
            _text(value(rec, "publisher")), _text(value(rec, "isbn")), _text(rec.get("note") or ""), _text(names),
            len(found), _text(comments), opinion.get("score") or 0, opinion.get("fame") or 0,
            str(opinion.get("age", "")), st.st_mtime_ns, st.st_size))
        self.db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?)",
                            [(f["sha256"], book_id) for f in rec["files"]])
        self.db.executemany("INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?)", [
            (enc(loc["path"]), enc(loc["member"]), loc["size"], loc["mtime"], f["sha256"], book_id)
            for f, loc in locs])

    def rows(self):
        return [Row(*r) for r in self.db.execute("SELECT %s FROM books" % ", ".join(Row._fields))]

    def find_sha(self, sha):
        r = self.db.execute("SELECT book FROM files WHERE sha = ?", (sha,)).fetchone()
        return r[0] if r else None

    # ---------------------------------------------------------- cards
    def _path(self, book_id):
        return os.path.join(self.books_dir, book_id + ".json")

    def get(self, book_id, folder=None):
        try:
            with open(os.path.join(folder or self.books_dir, book_id + ".json"), encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            return None
        if not is_record(rec) or rec["id"] != book_id or rec.get("format", 0) > FORMAT:
            return None
        return rec

    def save(self, rec, durable=True, commit=True, missing=None):
        config.write_atomic(self._path(rec["id"]), config.dump_json(rec), durable)
        self._index(rec, missing)
        if commit:
            self.db.commit()

    def update(self, book_id, change):
        """Read the card again, let change(record) edit it, and save it."""
        rec = self.get(book_id)
        if rec is None:
            raise LibraryError("the card cannot be read: %s" % self._path(book_id))
        change(rec)
        self.save(rec)
        return rec

    def add(self, info, sha, size, loc, durable=True, commit=True):
        """Add a book, or a new location of a known one. Return (id, "new"/"known"/"restored")."""
        book_id = self.find_sha(sha)
        if book_id:
            rec = self.get(book_id)
            if rec is not None:
                self._add_location(rec, sha, loc)
                self.save(rec, durable, commit)
                return book_id, "known"
        rec = self._take_removed(sha)
        how = "restored" if rec else "new"
        if rec:
            self._add_location(rec, sha, loc)
        else:
            rec = new_record(info, sha, size, loc)
        base, n = rec["id"], 2
        while os.path.exists(self._path(rec["id"])):    # its first version lives on under this id
            rec["id"] = "%s-%d" % (base, n)
            n += 1
        self.save(rec, durable, commit)
        self.news.append(("added", rec["id"]))
        return rec["id"], how

    @staticmethod
    def _add_location(rec, sha, loc):
        for f in rec["files"]:
            if f["sha256"] == sha:
                same = [i for i, x in enumerate(f["locations"])
                        if (x["path"], x["member"]) == (loc["path"], loc["member"])]
                if same:
                    f["locations"][same[0]] = loc       # the order stays: the library's own copy is the first
                else:
                    f["locations"].append(loc)

    def replace_contents(self, book_id, old_sha, info, sha, size, loc):
        """A new version of the file: the card and the notes move over to it."""
        def change(rec):
            for f in rec["files"]:
                if f["sha256"] == old_sha:
                    f.setdefault("previous", []).append(old_sha)
                    own = [x["path"] for x in f["locations"] if x["path"] != loc["path"] and self.is_own(x["path"])]
                    if own:                     # bookfolder.Copier removes them when the new version is copied
                        f["old_copies"] = (f.get("old_copies") or []) + own
                    f.update(sha256=sha, size=size, type=info["format"], drm=info["drm"], locations=[loc])
            rec["meta"] = {k: info[k] for k in bookinfo.FIELDS + ("sort",)}
        return self.update(book_id, change)

    def refresh(self, book_id, info):
        """Take the facts from the book file again. What the user wrote stays."""
        def change(rec):
            rec["meta"] = {k: info[k] for k in bookinfo.FIELDS + ("sort",)}
            rec["tags"] = rec["tags"] + [t for t in info["tags"] if t not in rec["tags"]]
            rec["rating"] = rec["rating"] or info["rating"]
        return self.update(book_id, change)

    # ---------------------------------------------------------- notes
    def save_note(self, book_id, note):
        """Add a bookmark or a highlight, or replace the one with the same id."""
        kind = "bookmarks" if "place" in note else "highlights"
        note = {k: v for k, v in note.items() if k != "book"}

        def change(rec):
            found = rec.setdefault(kind, [])
            for i, old in enumerate(found):
                if old["id"] == note["id"]:
                    found[i] = note
                    return
            found.append(note)
        rec = self.update(book_id, change)
        self.news.append(("note", (book_id, note)))
        return rec

    def drop_note(self, book_id, note_id):
        def change(rec):
            for kind in ("bookmarks", "highlights"):
                rec[kind] = [n for n in rec.get(kind) or [] if n["id"] != note_id]
        return self.update(book_id, change)

    # ---------------------------------------------------------- tags
    def change_tags(self, ids, add=(), remove=(), rename=None):
        """Edit the tags of several books at once. rename: (old, new)."""
        for book_id in ids:
            def change(rec):
                tags = [rename[1] if rename and t == rename[0] else t for t in rec["tags"]]
                rec["tags"] = list(dict.fromkeys([t for t in tags if t not in remove] + list(add)))
            rec = self.get(book_id)
            if rec is not None:
                before = list(rec["tags"])
                change(rec)
                if rec["tags"] != before:
                    self.save(rec, durable=False, commit=False)
        self.db.commit()

    # ---------------------------------------------------------- virtual libraries
    @property
    def virtual(self):
        """[{"name": ..., "query": ...}]: saved searches that work as separate libraries."""
        return [v for v in self.meta.get("virtual") or [] if isinstance(v, dict) and v.get("name")]

    def set_virtual(self, name, query, old=None):
        """Add a virtual library, or change the one called old (or name)."""
        self._reload_meta()
        out, new = [], {"name": name, "query": query}
        for v in self.virtual:
            if v["name"] in (old or name, name):
                if new:
                    out.append(new)
                new = None
            else:
                out.append(v)
        self.meta["virtual"] = out + ([new] if new else [])
        self.save_meta()

    def drop_virtual(self, name):
        self._reload_meta()
        self.meta["virtual"] = [v for v in self.virtual if v["name"] != name]
        self.save_meta()

    # ---------------------------------------------------------- removing
    def removed(self):
        out = []
        for name in sorted(os.listdir(self.removed_dir)):
            rec = self.get(name[:-5], self.removed_dir) if name.endswith(".json") else None
            if rec:
                out.append(rec)
        return out

    def remove(self, book_id):
        """Take a book out of the library. The card is kept aside; the book file is not touched."""
        os.replace(self._path(book_id), os.path.join(self.removed_dir, book_id + ".json"))
        self._removed = None
        self._unindex(book_id)
        self.db.commit()

    def restore(self, book_id):
        if not os.path.exists(self._path(book_id)):
            rec = self.get(book_id, self.removed_dir)
            if rec and not any(self.find_sha(f["sha256"]) for f in rec["files"]):
                os.replace(os.path.join(self.removed_dir, book_id + ".json"), self._path(book_id))
                self._removed = None
                self._index(rec)
                self.db.execute("DELETE FROM rejected")     # its file may have been moved meanwhile
                self.db.commit()
                return True
        return False

    def _take_removed(self, sha):
        # a scan asks this for every new book, so the cards are read again only after a change
        stamp = os.stat(self.removed_dir).st_mtime_ns
        if self._removed is None or self._removed[0] != stamp:
            self._removed = stamp, {f["sha256"]: rec["id"] for rec in self.removed() for f in rec["files"]}
        book_id = self._removed[1].get(sha)
        rec = self.get(book_id, self.removed_dir) if book_id else None
        if rec:
            os.remove(os.path.join(self.removed_dir, book_id + ".json"))
            self._removed = None
        return rec


_NUM = re.compile(r"\d+(?:\.\d+)?")


def number_key(text):
    m = _NUM.search(text or "")
    return float(m.group()) if m else 0.0


SORTS = ("author", "title", "series", "format", "percent", "status", "rating", "ai", "year", "added", "opened")
_NEWEST_FIRST = ("percent", "rating", "ai", "added", "opened")


_ARTICLES = {
    "en": re.compile(r"(?:the|an?)\s+(?=\S)"), "fr": re.compile(r"(?:(?:les?|la|une?|des)\s+|l['\u2019])(?=\S)"),
    "de": re.compile(r"(?:der|die|das|eine?)\s+(?=\S)"), "es": re.compile(r"(?:el|l[ao]s?|un[ao]?)\s+(?=\S)"),
    "it": re.compile(r"(?:(?:il|l[aeo]|i|gli|un[ao]?)\s+|l['\u2019])(?=\S)"),
}
_THE = re.compile(r"the\s+(?=\S)")


def title_key(title, lang):
    """The title for sorting, as in library catalogues: without the article at the start."""
    title = fold(title).lstrip("\u00ab\u201c\u201e\"'(\u2026. ") or fold(title)
    m = _ARTICLES.get(lang[:2].lower(), _THE).match(title)
    return title[m.end():] if m else title


def sort_rows(rows, key, reverse=False):
    """Sort by a column; ties go by author, series and title. Empty values are always last."""
    def tie(r):
        return fold(r.sort), fold(r.series), number_key(r.number), title_key(r.title, r.lang)
    primary = {
        "author": lambda r: fold(r.sort), "title": lambda r: title_key(r.title, r.lang),
        "series": lambda r: fold(r.series), "format": lambda r: r.format,
        "percent": lambda r: r.percent, "rating": lambda r: r.rating, "ai": lambda r: r.ai, "year": lambda r: r.year,
        "status": lambda r: STATUSES.index(r.status) + 1 if r.status in STATUSES else 0,
        "added": lambda r: r.added, "opened": lambda r: r.opened,
    }.get(key) or (lambda r: fold(r.sort))
    out = sorted(rows, key=tie)
    out.sort(key=primary, reverse=reverse != (key in _NEWEST_FIRST))
    return [r for r in out if primary(r)] + [r for r in out if not primary(r)]


def filter_rows(rows, query):
    test = compile_query(query)
    return [r for r in rows if test(r)] if test else list(rows)


CATEGORIES = ("tags", "genres", "author", "series", "lang", "format", "status", "rating")


def categories(rows):
    """{category: [(value, number of books, query)]} for the panel with tags."""
    count = {c: {} for c in CATEGORIES}
    for r in rows:
        values = {"tags": r.tags.split("\n"), "genres": r.genres.split("\n"), "author": r.authors.split(", "),
                  "series": [r.series], "lang": [r.lang], "format": [r.format], "status": [r.status],
                  "rating": [r.rating]}
        for c, vals in values.items():
            for v in vals:
                if v:
                    count[c][v] = count[c].get(v, 0) + 1
    out = {}
    for c, found in count.items():
        field = {"tags": "tag", "genres": "genre"}.get(c, c)
        if c == "rating":
            out[c] = [(v, found[v], "rating:%d" % v) for v in sorted(found, reverse=True)]
        elif c == "status":
            out[c] = [(v, found[v], "status:" + v) for v in STATUSES if v in found]
        else:
            out[c] = [(v, found[v], quote(field, v)) for v in sorted(found, key=fold)]
    return out
