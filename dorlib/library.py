"""The library: one JSON file per book, and an SQLite index built from them.

    <data>/library.json        format version, the folders to scan, the book folder, virtual libraries
    <data>/books/<id>.json     the card, the reading place, notes: the only source of truth
    <data>/removed/<id>.json   cards of books taken out of the library
    <data>/backups/            copies made before the data format is upgraded and before a restore
    <data>/restoring/          a backup that is being put in place, see finish_restore()
    <data>/index.sqlite        list and search; can be deleted and is built again
    <data>/open.lock           held by the running program, see only_copy()

A book is recognized by the SHA-256 of its contents, never by its path.
The module does not depend on curses and never writes to a book file. The library's own copies of
books are made by bookfolder.py.
"""

import errno
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from collections import Counter, namedtuple
from contextlib import contextmanager
from functools import lru_cache
from operator import attrgetter

from . import bookinfo, config, notes as notes_
from .i18n import N_
from .query import compile_query, fold, quote

FORMAT = 1                  # version of the JSON files
INDEX = 6                   # version of the SQLite tables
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
CREATE TABLE files(sha TEXT PRIMARY KEY, book TEXT, size INTEGER);
CREATE TABLE locations(path TEXT, member TEXT, size INTEGER, mtime INTEGER, sha TEXT, book TEXT);
CREATE INDEX loc_path ON locations(path);
CREATE INDEX loc_book ON locations(book);
CREATE INDEX file_book ON files(book);
CREATE TABLE rejected(path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, problems TEXT);
CREATE TABLE unfinished(path TEXT PRIMARY KEY);
CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT);
"""


PATIENCE = 10               # seconds to wait for another running copy
COMMIT_EVERY = 1.0          # seconds: long work lets another running copy of the program in between
FULL_READ = 2000            # when more rows have changed, all of them are read again


class LibraryError(Exception):
    pass


class WriteError(LibraryError):
    """A card could not be saved: a full disk, no permission. Going on with other books makes no sense."""


def is_busy(e):
    """Is it another copy of the program that is writing right now, and not a damaged index?"""
    return isinstance(e, sqlite3.OperationalError) and ("locked" in str(e) or "busy" in str(e))


OPEN = N_("the library is already open in another window; close the program there first")


def only_copy(root=None):
    """Take the library for this running program. Raises LibraryError if another one has it. The system gives it free
    when the program ends in any way, so nothing is left to clean up. Return the open file: it has to be kept."""
    root = root or config.data_dir()
    try:
        os.makedirs(root, exist_ok=True)
        f = open(os.path.join(root, "open.lock"), "ab+")
    except OSError:
        return None             # Library() tells what is wrong with the folder
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            f.close()
            raise LibraryError(OPEN)
        # a network disk without locks: Library.alone() still keeps the copies apart
    return f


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
        n = float(pos["percent"]) if pos else 0.0
        return max(0.0, min(100.0, n)) if n == n else 0.0
    except (KeyError, TypeError, ValueError):
        return 0.0


def locations(rec):
    return [(f, loc) for f in rec["files"] for loc in f["locations"]]


def is_record(rec):
    """Enough structure to be shown and edited without surprises."""
    return (isinstance(rec, dict) and isinstance(rec.get("id"), str)
            and isinstance(rec.get("meta"), dict) and isinstance(rec.get("edits"), dict)
            and isinstance(rec.get("files"), list) and bool(rec["files"]) and isinstance(rec.get("format", 0), int)
            and all(isinstance(f, dict) and isinstance(f.get("sha256"), str)
                    and isinstance(f.get("locations"), list)
                    and all(isinstance(x, dict) and isinstance(x.get("path"), str) and isinstance(x.get("member"), str)
                            and _number(x.get("size")) and _number(x.get("mtime"))
                            for x in f["locations"]) for f in rec["files"]))


def _number(n):
    return isinstance(n, int) and -1 << 63 <= n < 1 << 63


def _strings(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else [v] if isinstance(v, str) and v else []


def mend(rec):
    """Put right the values of a wrong type: a card may have been edited by hand or by another program, and one
    such card must not stop the whole library."""
    for part in (rec["meta"], rec["edits"]):
        for f, v in list(part.items()):
            if f in bookinfo.LISTS or f == "sort":
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                    part[f] = _strings(v)
            elif f in bookinfo.FIELDS and not isinstance(v, str):
                if part is rec["edits"] and v is None:
                    del part[f]
                else:
                    part[f] = str(v) if isinstance(v, (int, float)) else ""
    tags = rec.get("tags")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        rec["tags"] = _strings(tags)
    for f in ("status", "note", "added", "opened"):
        if not isinstance(rec.get(f), str):
            rec[f] = "new" if f == "status" else ""
    rating = rec.get("rating")
    if type(rating) is not int or not 0 <= rating <= 5:
        rec["rating"] = max(0, min(5, int(rating))) if type(rating) is int else 0
    if not isinstance(rec.get("position"), dict):
        rec["position"] = None
    for kind in ("bookmarks", "highlights"):
        found = rec.get(kind)
        if found:
            rec[kind] = [n for n in found if notes_.is_note(n, kind)] if isinstance(found, list) else []
        else:
            rec[kind] = []
    for f in rec["files"]:
        if not isinstance(f.get("type"), str):
            f["type"] = ""
        if not _number(f.get("size")):
            f["size"] = 0
    return rec


# ---------------------------------------------------------------- the library
BUSY = N_("another copy of the program is busy with the library; wait until it has finished and try again")


class Library:
    def __init__(self, root=None, progress=None):
        self.root = root or config.data_dir()
        self.books_dir = os.path.join(self.root, "books")
        self.removed_dir = os.path.join(self.root, "removed")
        self.index_path = os.path.join(self.root, "index.sqlite")
        self.meta_path = os.path.join(self.root, "library.json")
        self.news = []              # [(event, argument)] for the plugins, see App.tell_plugins()
        self._removed = None        # (time of the folder, {sha256: id}), see _find_removed()
        self.broken = []            # names of card files that cannot be read
        self.db = None
        self._rows, self._dirty, self._version = None, set(), None      # see rows()
        self._committed = time.monotonic()
        self.finish_restore()
        os.makedirs(self.books_dir, exist_ok=True)
        os.makedirs(self.removed_dir, exist_ok=True)
        self._load_meta()
        self._open_index()
        try:
            self.sync(progress)
        except sqlite3.DatabaseError as e:
            if is_busy(e):
                self.db.close()
                raise LibraryError(BUSY)
            self._drop_index()
            self._open_index()
            self.sync(progress)

    def tick(self):
        """Long work calls this after every book: save the index now and then."""
        if time.monotonic() - self._committed >= COMMIT_EVERY:
            self.commit()

    def commit(self):
        self.db.commit()
        self._committed = time.monotonic()

    @contextmanager
    def alone(self, commit=True):
        """Another running copy of the program cannot write from here on: what it saves between our reading of a card
        and our saving of it would be lost. Without commit the caller commits later."""
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        finally:
            if commit:
                self.commit()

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
        self._check_folders()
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
            self._check_folders()

    def _check_folders(self):
        found = self.meta["folders"]
        self.meta["folders"] = [f for f in found if isinstance(f, dict) and isinstance(f.get("path"), str)] \
            if isinstance(found, list) else []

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
        first, n = base, 2
        while os.path.exists(base + ".tmp") or os.path.exists(base + ".zip"):
            base, n = "%s-%d" % (first, n), n + 1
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
        with self.alone():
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

    def disconnected(self):
        """Books were copied into the book folder, but now it is not there or empty: its disk is not connected. A new
        folder in its place would hide the trouble and spread the books over two disks."""
        try:
            if not self.book_folder or os.listdir(self.book_folder):
                return False
        except OSError:
            pass
        return any(self.is_own(dec(p)) for p, in self.db.execute("SELECT path FROM locations"))

    # ---------------------------------------------------------- restoring
    @property
    def restoring_dir(self):
        return os.path.join(self.root, "restoring")

    def finish_restore(self, or_undo=False):
        """Put the cards prepared by backup.Restore in place of the present ones.

        If the program is stopped halfway, the next start goes on from the same point. After an error (on Windows
        another program may hold a file) everything is moved back; or_undo: and the restoring is given up."""
        staged = self.restoring_dir
        ready = os.path.join(staged, "ready")
        if not os.path.exists(ready):
            return
        moved = []

        def move(a, b):
            config.replace(a, b)
            moved.append((a, b))
        try:
            for name in ("books", "removed"):
                new, old = os.path.join(staged, name), os.path.join(self.root, name)
                if os.path.isdir(new):
                    if os.path.isdir(old):
                        aside, n = os.path.join(staged, "old-" + name), 2
                        while os.path.exists(aside):        # the program was stopped here before
                            aside, n = os.path.join(staged, "old-%s-%d" % (name, n)), n + 1
                        move(old, aside)
                    move(new, old)
            if os.path.exists(os.path.join(staged, "library.json")):
                move(os.path.join(staged, "library.json"), self.meta_path)
        except OSError:
            for a, b in reversed(moved):
                config.replace(b, a)
            if or_undo:
                os.remove(ready)
            raise
        os.remove(ready)
        shutil.rmtree(staged, ignore_errors=True)

    def reopen(self):
        """Finish a restore and read everything again."""
        self._removed, self.news = None, []
        try:                                    # not deleted: another running copy of the program may use it
            with self.alone():
                for table, in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
                    self.db.execute("DELETE FROM %s" % table)
            self._rows = None
            self.close()
        except sqlite3.DatabaseError:
            self._drop_index()
        try:
            self.finish_restore(or_undo=True)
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
        with self.alone():
            self._reload_meta()
            for f in self.folders:
                if f["path"] == path:
                    f["texts"] = texts
                    break
            else:
                self.folders.append({"path": path, "texts": texts})
            self.save_meta()

    def drop_folder(self, path):
        with self.alone():
            self._reload_meta()
            self.meta["folders"] = [f for f in self.folders if f["path"] != path]
            self.save_meta()

    # ---------------------------------------------------------- index
    def _open_index(self):
        self._rows = None
        for attempt in (0, 1, 2):
            try:
                self.db = sqlite3.connect(self.index_path, timeout=PATIENCE)
                if self.db.execute("PRAGMA user_version").fetchone()[0] == INDEX:
                    return
                if self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0:
                    self.db.executescript("BEGIN IMMEDIATE;" + _SCHEMA + "PRAGMA user_version = %d; COMMIT;" % INDEX)
                    return
            except sqlite3.DatabaseError as e:
                if is_busy(e):
                    self.db.close()
                    raise LibraryError(BUSY)
                if attempt == 2:
                    raise
                if "already exists" in str(e):      # another copy has made it this very moment
                    self.db.close()
                    continue
            self._drop_index()

    def _drop_index(self):
        self._rows = None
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
            try:
                if rec is not None:
                    self._index(rec)
            except sqlite3.Error:
                raise
            except Exception:           # something in it that nobody has thought of
                rec = None
            if rec is None:
                self._unindex(book_id)
                self.broken.append(book_id + ".json")
            self.tick()
        self.commit()

    def _unindex(self, book_id):
        self._dirty.add(book_id)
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
        self.db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?, ?)",
                            [(f["sha256"], book_id, f.get("size") or 0) for f in rec["files"]])
        self.db.executemany("INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?)", [
            (enc(loc["path"]), enc(loc["member"]), loc["size"], loc["mtime"], f["sha256"], book_id)
            for f, loc in locs])

    def rows(self):
        """Every book as a Row. The rows are kept: after a change only the changed ones are read again."""
        version = self.db.execute("PRAGMA data_version").fetchone()[0]     # grows when another copy has written
        select = "SELECT %s FROM books" % ", ".join(Row._fields)
        if self._rows is None or version != self._version or len(self._dirty) > FULL_READ:
            self._rows = {r[0]: Row._make(r) for r in self.db.execute(select)}
        else:
            for book_id in self._dirty:
                r = self.db.execute(select + " WHERE id = ?", (book_id,)).fetchone()
                if r:
                    self._rows[book_id] = Row._make(r)
                else:
                    self._rows.pop(book_id, None)
        self._version, self._dirty = version, set()
        return list(self._rows.values())

    def mark_missing(self, lost):
        """The books of which no file is left; all the others have one."""
        self.db.execute("UPDATE books SET missing = 0 WHERE missing != 0")
        self.db.executemany("UPDATE books SET missing = 1 WHERE id = ?", [(i,) for i in lost])
        self._rows = None

    def total_size(self, ids=None):
        """Size of the books in bytes, unpacked."""
        wanted = None if ids is None else set(ids)
        return sum(n for i, n in self.db.execute("SELECT book, sum(size) FROM files GROUP BY book")
                   if wanted is None or i in wanted)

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
        return mend(rec)

    def save(self, rec, durable=True, commit=True, missing=None):
        try:
            config.write_atomic(self._path(rec["id"]), config.dump_json(rec), durable)
        except OSError as e:
            raise WriteError(str(e))
        self._index(rec, missing)
        if commit:
            self.commit()

    def update(self, book_id, change, durable=True, commit=True):
        """Read the card again, let change(record) edit it, and save it."""
        with self.alone(commit):
            rec = self.get(book_id)
            if rec is None:
                raise LibraryError("the card cannot be read: %s" % self._path(book_id))
            change(rec)
            self.save(rec, durable, commit)
            return rec

    def update_many(self, ids, change):
        """The same for many books: for title, done, total in lib.update_many(...). It may be stopped halfway:
        what is done stays. change() returns False if there is nothing to save."""
        ids = list(ids)
        try:
            for n, book_id in enumerate(ids):
                with self.alone(commit=False):
                    rec = self.get(book_id)
                    if rec is None:
                        if len(ids) == 1:
                            raise LibraryError("the card cannot be read: %s" % self._path(book_id))
                        continue
                    if change(rec) is not False:
                        self.save(rec, durable=len(ids) == 1, commit=False)
                self.tick()
                yield value(rec, "title"), n + 1, len(ids)
        finally:
            self.commit()

    def add(self, info, sha, size, loc, durable=True, commit=True, change=None):
        """Add a book, or a new location of a known one. Return (id, "new"/"known"/"restored").
        change(record, is it new) can add something before the card is saved."""
        with self.alone(commit):
            return self._add(info, sha, size, loc, durable, commit, change)

    def _add(self, info, sha, size, loc, durable, commit, change):
        book_id = self.find_sha(sha)
        if book_id:
            rec = self.get(book_id)
            if rec is not None:
                self._add_location(rec, sha, loc)
                if change:
                    change(rec, False)
                self.save(rec, durable, commit)
                return book_id, "known"
        rec = self._find_removed(sha)
        removed = rec and os.path.join(self.removed_dir, rec["id"] + ".json")
        how = "restored" if rec else "new"
        if rec:
            self._add_location(rec, sha, loc)
        else:
            rec = new_record(info, sha, size, loc)
        base, n = rec["id"], 2
        # its first version may live on under this id; an empty file is what a power failure has left
        while os.path.exists(self._path(rec["id"])) and os.path.getsize(self._path(rec["id"])):
            rec["id"] = "%s-%d" % (base, n)
            n += 1
        if change:
            change(rec, how == "new")
        self.save(rec, durable or how == "restored", commit)
        if removed:                             # not before the card is safe at its new place
            os.remove(removed)
            self._removed = None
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

    def refresh(self, book_id, info, durable=True, commit=True):
        """Take the facts from the book file again. What the user wrote stays."""
        def change(rec):
            rec["meta"] = {k: info[k] for k in bookinfo.FIELDS + ("sort",)}
            rec["tags"] = rec["tags"] + [t for t in info["tags"] if t not in rec["tags"]]
            rec["rating"] = rec["rating"] or info["rating"]
        return self.update(book_id, change, durable, commit)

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
    @staticmethod
    def tag_change(add=(), remove=(), rename=None):
        """The function for update_many() that edits the tags. rename: (old, new)."""
        def change(rec):
            tags = [rename[1] if rename and t == rename[0] else t for t in rec["tags"]]
            tags = list(dict.fromkeys([t for t in tags if t not in remove] + list(add)))
            if tags == rec["tags"]:
                return False
            rec["tags"] = tags
        return change

    def change_tags(self, ids, add=(), remove=(), rename=None):
        """Edit the tags of several books at once."""
        for _step in self.update_many(ids, self.tag_change(add, remove, rename)):
            pass

    # ---------------------------------------------------------- virtual libraries
    @property
    def virtual(self):
        """[{"name": ..., "query": ...}]: saved searches that work as separate libraries."""
        found = self.meta.get("virtual")
        return [v for v in found if isinstance(v, dict) and isinstance(v.get("name"), str) and v["name"]
                and isinstance(v.get("query"), str)] if isinstance(found, list) else []

    def set_virtual(self, name, query, old=None):
        """Add a virtual library, or change the one called old (or name)."""
        with self.alone():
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
        with self.alone():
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

    def remove(self, book_id, commit=True):
        """Take a book out of the library. The card is kept aside; the book file is not touched."""
        with self.alone(commit):
            self._remove(book_id)
        if not commit:
            self.tick()

    def _remove(self, book_id):
        rec, new_id, n = self.get(book_id), book_id, 2

        def taken():
            """Has another book been removed under this id? A card keeps its id when the contents of the file change."""
            aside = self.get(new_id, self.removed_dir)
            return aside and not {f["sha256"] for f in aside["files"]} & {f["sha256"] for f in rec["files"]}
        while rec and taken():
            new_id, n = "%s-%d" % (book_id, n), n + 1
        if new_id != book_id:
            rec["id"] = new_id
            config.write_atomic(os.path.join(self.removed_dir, rec["id"] + ".json"), config.dump_json(rec))
            os.remove(self._path(book_id))
        else:
            os.replace(self._path(book_id), os.path.join(self.removed_dir, book_id + ".json"))
        self._removed = None
        self._unindex(book_id)

    def restore(self, book_id):
        with self.alone():
            if not os.path.exists(self._path(book_id)):
                rec = self.get(book_id, self.removed_dir)
                if rec and not any(self.find_sha(f["sha256"]) for f in rec["files"]):
                    os.replace(os.path.join(self.removed_dir, book_id + ".json"), self._path(book_id))
                    self._removed = None
                    self._index(rec)
                    self.db.execute("DELETE FROM rejected")     # its file may have been moved meanwhile
                    return True
        return False

    def _find_removed(self, sha):
        # a scan asks this for every new book, so the cards are read again only after a change
        stamp = os.stat(self.removed_dir).st_mtime_ns
        if self._removed is None or self._removed[0] != stamp:
            self._removed = stamp, {f["sha256"]: rec["id"] for rec in self.removed() for f in rec["files"]}
        book_id = self._removed[1].get(sha)
        return self.get(book_id, self.removed_dir) if book_id else None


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


@lru_cache(maxsize=1 << 18)
def _keys(sort, series, number, title, lang):
    return fold(sort), fold(series), number_key(number), title_key(title, lang)


def sort_rows(rows, key, reverse=False):
    """Sort by a column; ties go by author, series and title. Empty values are always last."""
    def tie(r):
        return _keys(r.sort, r.series, r.number, r.title, r.lang)
    primary = {
        "author": lambda r: tie(r)[0], "title": lambda r: tie(r)[3],
        "series": lambda r: tie(r)[1], "format": lambda r: r.format,
        "percent": lambda r: r.percent, "rating": lambda r: r.rating, "ai": lambda r: r.ai, "year": lambda r: r.year,
        "status": lambda r: STATUSES.index(r.status) + 1 if r.status in STATUSES else 0,
        "added": lambda r: r.added, "opened": lambda r: r.opened,
    }.get(key) or (lambda r: tie(r)[0])
    out = sorted(rows, key=tie)
    if key != "author" or reverse:
        out.sort(key=primary, reverse=reverse != (key in _NEWEST_FIRST))
    full, empty = [], []
    for r in out:
        (full if primary(r) else empty).append(r)
    return full + empty


def filter_rows(rows, query):
    test = compile_query(query)
    return [r for r in rows if test(r)] if test else list(rows)


CATEGORIES = ("tags", "genres", "author", "series", "lang", "format", "status", "rating")


def categories(rows):
    """{category: [(value, number of books, query)]} for the panel with tags."""
    count = {}
    for c in CATEGORIES:
        many = {"tags": "\n", "genres": "\n", "author": ", "}.get(c)
        found = count[c] = {}
        # most books share their values with others, so every combination is taken apart once
        for value_, n in Counter(map(attrgetter("authors" if c == "author" else c), rows)).items():
            for v in value_.split(many) if many else (value_,):
                if v:
                    found[v] = found.get(v, 0) + n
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
