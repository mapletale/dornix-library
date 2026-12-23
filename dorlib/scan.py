"""Finding books on disk: folders, single files, ZIP archives with several books.

The files are only read. A file whose size and time did not change is not read again.
"""

import json
import os
import stat
import zipfile
from collections import namedtuple

from . import bookinfo, config, dlbook
from .books import BOOK_EXTS, DAMAGED, TEXT_EXTS, BookError
from .i18n import N_
from .registry import registry
from .library import dec, enc, location, locations, sha256

MAX_SIZE = 512 * 1024 * 1024        # larger files are reported instead of read into memory
SINGLE = tuple(e for e in BOOK_EXTS if e != ".fb2.zip")

BACKUP = "dorlib-backup.json"         # the member that makes a ZIP archive a backup, see backup.py

Changed = namedtuple("Changed", "book title sha info new_sha size loc")


def wanted(name, texts=True):
    low = name.lower()
    return low.endswith(SINGLE + bookinfo.EXTERNAL_BOOKS + registry.extensions() + (".zip", dlbook.EXT)) or (
        texts and low.endswith(TEXT_EXTS + bookinfo.EXTERNAL_TEXTS))


def is_backup(path):
    """A backup of a library holds books too, but it is not a place where books live."""
    if not path.lower().endswith(".zip"):
        return False
    try:
        with zipfile.ZipFile(path) as z:
            return BACKUP in z.NameToInfo
    except DAMAGED + (OSError,):
        return False


def member_name(info):
    """Name of a file in a ZIP. Old Russian archives hold names in CP866, some programs write UTF-8
    without saying so."""
    if info.flag_bits & 0x800 or info.filename.isascii():
        return info.filename
    for codec in ("utf-8", "cp866"):
        try:
            return info.filename.encode("cp437").decode(codec)
        except UnicodeError:
            continue
    return info.filename


def _members(z, texts):
    files = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
    books = [i for i in files if i.filename.lower().endswith(SINGLE + registry.extensions())]
    if not books and texts:
        # only plain texts: an archive with HTML or MD files is mostly a site or a program
        books = [i for i in files if i.filename.lower().endswith((".txt", ".text"))]
    return books


class KeepOpen:
    """with KeepOpen(): read_member() leaves the last archive open. Reading the list of files of an archive with
    a hundred thousand books takes longer than reading a book from it."""

    depth, stamp, z = 0, None, None

    def __enter__(self):
        KeepOpen.depth += 1
        return self

    def __exit__(self, *_exc):
        KeepOpen.depth -= 1
        if not KeepOpen.depth:
            self.close()

    @staticmethod
    def close():
        """Before the archive is deleted: Windows does not delete an open file."""
        z, KeepOpen.z, KeepOpen.stamp = KeepOpen.z, None, None
        if z:
            z.close()

    @staticmethod
    def get(path):
        st = os.stat(path)
        stamp = path, st.st_size, st.st_mtime_ns
        if KeepOpen.stamp != stamp:
            KeepOpen.close()
            KeepOpen.z, KeepOpen.stamp = zipfile.ZipFile(path), stamp
        return KeepOpen.z


def read_member(path, member):
    """(name, bytes) of a book; member is its name inside a ZIP archive, or ''."""
    if not member:
        with open(path, "rb") as f:
            return os.path.basename(path), f.read()
    if KeepOpen.depth:
        return _read_member(KeepOpen.get(path), member)
    with zipfile.ZipFile(path) as z:
        return _read_member(z, member)


def _read_member(z, member):
    info = z.getinfo(member)
    if info.file_size > MAX_SIZE:
        raise BookError(N_("the file is too large"))
    return member_name(info), z.read(info)


def facts(path, member, name=None, data=None):
    """Facts about a book from the file and from the metadata.opf next to it."""
    if data is None:
        name, data = read_member(path, member)
    info = bookinfo.read(name, data)
    return info if member else bookinfo.sidecar(path, info)


def open_file(path, texts=True):
    """Yield (member, name, data or error text) for every book in a file. Of an archive only one book at a time is in
    the memory, so its own size does not matter."""
    name = os.path.basename(path)
    single = dlbook.is_dlbook(name)
    if not single and not name.lower().endswith(".zip"):
        yield ("", name, N_("the file is too large")) if os.path.getsize(path) > MAX_SIZE else (
            ("",) + read_member(path, ""))
        return
    try:
        z = zipfile.ZipFile(path)
    except OSError:
        raise
    except DAMAGED as e:
        yield "", name, "damaged file: %s" % e
        return
    with z:
        if BACKUP in z.NameToInfo:
            return
        try:
            found = [z.getinfo(dlbook.member(z))] if single else _members(z, texts)
        except BookError as e:
            yield "", name, str(e)
            return
        for info in found:
            shown = member_name(info)
            try:
                if info.file_size > MAX_SIZE:
                    raise BookError(N_("the file is too large"))
                data = z.read(info)
            except Exception as e:          # zlib, encryption, unknown compression...
                data = str(e) or type(e).__name__
            yield info.filename, shown, data


def count_books(path):
    """How many books are in an archive."""
    with zipfile.ZipFile(path) as z:
        return len(_members(z, True))


class Scanner:
    """Usage: for path in scanner.run(): show progress. Stop iterating to cancel.

    After that: added, known, restored (numbers), problems [(path, reason)],
    changed [Changed]: files whose contents are different now, see resolve();
    books [id]: what was added or got a new version.
    """

    def __init__(self, lib):
        self.lib = lib
        self.added = self.known = self.restored = self.total = self.done = 0
        self.problems = []
        self.changed = []
        self.missing = 0
        self.last_id = None
        self.books = []
        self.complete = False
        self.by_hand = False        # add_file(): a book that is known already is reported too

    # ---------------------------------------------------------- folders
    def run(self, folders=None):
        """Scan the folders of the library (or the given ones)."""
        folders = self.lib.folders if folders is None else folders
        files, seen = [], set()
        for folder in folders:
            if not os.path.isdir(folder["path"]):
                self.problems.append((folder["path"], N_("the folder is not available")))
                continue
            for base, dirs, names in os.walk(folder["path"], onerror=self._no_folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for n in sorted(names):
                    p = os.path.join(base, n)
                    if not n.startswith(".") and wanted(n, folder.get("texts", True)) and p not in seen:
                        seen.add(p)
                        files.append((p, folder.get("texts", True)))
                yield base
        self.total = len(files)
        self._load_known()
        try:
            for path, texts in files:
                yield path
                yield from self._file(path, texts)
                self.done += 1
                self.lib.tick()
            with self.lib.alone():
                self._check_missing()
            self.complete = True
        finally:
            self.lib.commit()
            if self.books:
                config.flush_disk()

    def _no_folder(self, e):
        self.problems.append((e.filename, e.strerror or str(e)))

    def _load_known(self):
        db = self.lib.db
        # a plugin that reads a new format, or a new version of it: look into what was passed over before
        formats = json.dumps(sorted([f.owner.id, f.owner.version, f.extensions] for f in registry.formats if f.owner))
        old = db.execute("SELECT value FROM state WHERE key = 'formats'").fetchone()
        again = formats != (old[0] if old else "[]")
        if again:
            db.execute("DELETE FROM rejected")
            db.execute("INSERT OR REPLACE INTO state VALUES ('formats', ?)", (formats,))
        self.stamps, self.where, self.removed_stamps = {}, {}, set()
        removed = self.lib.removed()
        for path, member, size, mtime, sha, book in db.execute("SELECT * FROM locations"):
            if not again or not member:
                self.stamps.setdefault(path, set()).add((size, mtime))
            self.where[path, member] = (sha, book, (size, mtime))
        for path, in db.execute("SELECT path FROM unfinished"):
            self.stamps[path] = None        # the program was closed in the middle of this archive
        self.removed_shas = {f["sha256"] for rec in removed for f in rec["files"]}
        for rec in removed:
            for _f, loc in locations(rec):
                self.removed_stamps.add((enc(loc["path"]), (loc["size"], loc["mtime"])))
        self.rejected = {p: ((s, m), json.loads(why))
                         for p, s, m, why in db.execute("SELECT * FROM rejected")}
        self.read_paths = {}

    def _file(self, path, texts, again=False):
        """Yields the path and the name of every book of an archive but the first, to show the progress.
        again: read the file even if it has not changed."""
        db = self.lib.db
        try:
            st = os.stat(path)
        except OSError as e:
            self.problems.append((path, e.strerror or str(e)))
            return
        if not stat.S_ISREG(st.st_mode):
            return                          # a pipe or a device: reading it may never end
        stamp, key = (st.st_size, st.st_mtime_ns), enc(path)
        old = self.rejected.get(key)
        if old and old[0] == stamp and not again:
            self.problems.extend((path + m, why) for m, why in old[1])
            return
        if not old and not again and (self.stamps.get(key) == {stamp} or (
                key not in self.stamps and (key, stamp) in self.removed_stamps)):
            return
        bad, members, pending, retry = [], set(), False, False
        found = open_file(path, texts)
        try:
            book, after = next(found, None), next(found, None)
        except OSError as e:
            self.problems.append((path, e.strerror or str(e)))
            return
        if after:       # written before the first card: if the program is closed now, the next scan goes on here
            db.execute("INSERT OR REPLACE INTO unfinished VALUES (?)", (key,))
            self.lib.commit()
        while book:
            member, name, data = book
            if members:
                yield path + ": " + name
            members.add(enc(member))
            suffix = ": " + name if member else ""
            if isinstance(data, str):
                bad.append((suffix, data))
            else:
                try:
                    pending |= self._book(path, member, name, data, stamp)
                except BookError as e:
                    bad.append((suffix, str(e)))
                    retry |= bool(registry.format_for(name))    # the author of the plugin may mend it
            self.lib.tick()
            book, after = after, next(found, None) if after else None
        self.read_paths[key] = members
        self.problems.extend((path + m, why) for m, why in bad)
        db.execute("DELETE FROM unfinished WHERE path = ?", (key,))
        db.execute("DELETE FROM rejected WHERE path = ?", (key,))
        if retry:
            stamp = 0, 0                    # never matches: the file is read at every scan
        if not pending and (bad or not db.execute("SELECT 1 FROM locations WHERE path = ?", (key,)).fetchone()):
            db.execute("INSERT INTO rejected VALUES (?, ?, ?, ?)",
                       (key,) + stamp + (json.dumps([[_plain(m), _plain(w)] for m, w in bad]),))

    def _book(self, path, member, name, data, stamp):
        """Returns True if the contents changed and the user has to decide."""
        sha = sha256(data)
        loc = location(path, member, *stamp)
        old_sha, old_book, old_stamp = self.where.get((enc(path), enc(member)), (None, None, None))
        owner = self.lib.find_sha(sha)
        if owner and (old_sha, old_book, old_stamp) == (sha, owner, stamp) and not self.by_hand:
            return False                    # nothing new: the rest of the archive had to be read
        card = dlbook.card(path) if dlbook.is_dlbook(path) else None
        if sha in self.removed_shas and not owner:
            return False                    # the user took this book out of the library
        info = None
        if not owner:
            try:
                info = facts(path, member, name, data)
            except BookError:
                raise
            except Exception as e:          # one strange file must not stop the scan of all the others
                raise BookError("%s: %s" % (type(e).__name__, e))
        if old_book and old_sha != sha:
            rec = self.lib.get(old_book)
            if rec is not None:
                others = [x for f, x in _locs(rec, old_sha)
                          if (x["path"], x["member"]) != (path, member) and os.path.exists(x["path"])
                          and (self.lib.is_own(path) or not self.lib.is_own(x["path"]))]
                if owner is None and not others:
                    title = rec["edits"].get("title") or rec["meta"].get("title") or name
                    self.changed.append(Changed(old_book, title, old_sha, info, sha, len(data), loc))
                    return True
                self._forget(old_book, old_sha, path, member)
        # the card and the notes of a DLBOOK file come with the book
        self.last_id, how = self.lib.add(info, sha, len(data), loc, durable=False, commit=False, change=card and (
            lambda rec, fresh: dlbook.join(rec, card, fresh)))
        if how != "known":
            self.books.append(self.last_id)
        self._count(how)
        return False

    def _forget(self, book_id, sha, path, member):
        def change(rec):
            for f in rec["files"]:
                if f["sha256"] == sha:
                    f["locations"] = [x for x in f["locations"] if (x["path"], x["member"]) != (path, member)]
        if self.lib.get(book_id):
            self.lib.update(book_id, change, durable=False, commit=False)

    def _count(self, how):
        name = "added" if how == "new" else how
        setattr(self, name, getattr(self, name) + 1)

    def _check_missing(self):
        """Mark books whose files are gone; forget old places of files that were moved."""
        waiting = {(c.loc["path"], c.loc["member"]) for c in self.changed}
        alive, dead, away = set(), {}, self.lib.disconnected()
        exists = {}
        for path, member, book in self.lib.db.execute("SELECT path, member, book FROM locations").fetchall():
            if path in self.read_paths:
                ok = member in self.read_paths[path]
            else:
                if path not in exists:
                    exists[path] = os.path.exists(dec(path))
                ok = exists[path]
            if ok:
                alive.add(book)
            else:
                dead.setdefault(book, set()).add((path, member))
        for book, gone in dead.items():
            if book not in alive:
                continue
            rec = self.lib.get(book)
            if rec is None:
                continue
            for f in rec["files"]:
                f["locations"] = [x for x in f["locations"]
                                  if (enc(x["path"]), enc(x["member"])) not in gone
                                  or (x["path"], x["member"]) in waiting or away and self.lib.is_own(x["path"])]
            self.lib.save(rec, durable=False, commit=False, missing=False)
        lost = [b for b, in self.lib.db.execute("SELECT id FROM books").fetchall() if b not in alive]
        self.lib.mark_missing(lost)
        self.missing = len(lost)

    def resolve(self, change, keep):
        """keep: the card and the notes move to the new contents; otherwise it is another book."""
        if keep:
            self.lib.replace_contents(change.book, change.sha, change.info, change.new_sha,
                                      change.size, change.loc)
            self.books.append(change.book)
            return
        self._forget(change.book, change.sha, change.loc["path"], change.loc["member"])
        book_id, how = self.lib.add(change.info, change.new_sha, change.size, change.loc)
        self.books.append(book_id)
        self._count(how)

    # ---------------------------------------------------------- one file
    def add_file(self, path):
        """Add the books of one file the user pointed at. A removed book comes back."""
        path = os.path.abspath(path)
        self._load_known()
        self.removed_shas, self.by_hand = set(), True
        os.stat(path)                       # a missing file is an error for the caller
        if not wanted(path):
            raise BookError(N_("this format is not supported yet"))
        if is_backup(path):
            raise BookError(N_("this is a backup of a library: Library, Restore from a backup"))
        for _name in self._file(path, True, again=True):
            pass
        self.lib.commit()
        if path not in [p[:len(path)] for p, _why in self.problems] and not self.read_paths.get(enc(path)):
            self.problems.append((path, N_("no book inside the archive")))


def _locs(rec, sha):
    return [(f, x) for f in rec["files"] if f["sha256"] == sha for x in f["locations"]]


def _plain(s):
    return s.encode("utf-8", "replace").decode("utf-8")
