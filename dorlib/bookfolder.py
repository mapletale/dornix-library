"""The book folder: the library's own copies of books, <author>/<file name>.

Copier makes the copies, Originals deletes the files they were made from. A copy is read back and compared
before the card learns about it, and compared once more before an original is deleted.
The module does not depend on curses.
"""

import errno
import os
import re
import unicodedata
import zipfile

from . import bookinfo, config, library, scan
from .books import DAMAGED, BookError
from .dlbook import is_dlbook
from .i18n import N_

_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_RESERVED = re.compile(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|\Z)")     # names Windows does not allow

_NO_ROOM = [getattr(errno, n) for n in ("ENOSPC", "EROFS", "EDQUOT") if hasattr(errno, n)]
UNREADABLE = (OSError, KeyError, BookError) + DAMAGED


def safe_name(name, limit=100):
    """A name that every system accepts, or ""."""
    name = unicodedata.normalize("NFC", name.encode("utf-8", "replace").decode("utf-8"))
    name = " ".join(_BAD.sub("_", name).split())[:limit]
    while len(name.encode("utf-8")) > 2 * limit:
        name = name[:-1]
    name = name.strip(" .")
    return "_" + name if _RESERVED.match(name) else name


def place(rec, name):
    """(folder, file name without the extension, extension) for a book. The file keeps its own name: for a text
    without a title inside, the name is where the facts come from."""
    stem, ext = os.path.splitext(re.split(r"[\\/]", name)[-1])
    author = library.sort_name(rec).split(", ")[0]
    return safe_name(author, 60) or "Unknown", safe_name(stem) or "book", safe_name(ext.lstrip("."), 10)


def same_contents(path, sha):
    try:
        with open(path, "rb") as f:
            return library.sha256(f.read()) == sha
    except OSError:
        return False


def store(root, rec, name, data, sha, facts=None):
    """Write a book into the folder without replacing anything. Return (path, True if the file is new)."""
    folder, stem, ext = place(rec, name)
    folder = os.path.join(root, folder)
    ext, n, base = ext and "." + ext, 2, stem
    while True:
        path, opf = os.path.join(folder, stem + ext), os.path.join(folder, stem + ".opf")
        if os.path.isfile(path) and os.path.getsize(path) == len(data) and same_contents(path, sha):
            return path, False
        if not os.path.lexists(path) and not os.path.lexists(opf):
            break
        stem, n = "%s (%d)" % (base, n), n + 1
    config.write_atomic(path, data)
    if not same_contents(path, sha):
        os.remove(path)
        raise OSError("the copy differs from the book: %s" % path)
    if facts:
        config.write_atomic(opf, facts)
    return path, True


def discard(path):
    """Delete a copy together with its facts, and the folder of the author if nothing is left there."""
    os.remove(path)
    opf = os.path.splitext(path)[0] + ".opf"
    if os.path.isfile(opf):
        os.remove(opf)
    try:
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass


def own_location(path):
    st = os.stat(path)
    return library.location(path, "", st.st_size, st.st_mtime_ns)


def read_source(f):
    """(name, data, facts from the file next to it) of a book from any of its places, or None."""
    for loc in f["locations"]:
        try:
            name, data = scan.read_member(loc["path"], loc["member"])
        except UNREADABLE:
            continue
        if library.sha256(data) != f["sha256"]:
            continue
        facts, side = None, None if loc["member"] else bookinfo.sidecar_path(loc["path"])
        if side:
            try:
                with open(side, "rb") as opf:
                    facts = opf.read(1 << 22)
            except OSError:
                pass
        return name, data, facts
    return None


def without_copy(lib, ids=None):
    """Ids of the books that have a file, but not in the book folder."""
    files = {}
    for book, sha, path in lib.db.execute("SELECT book, sha, path FROM locations"):
        files.setdefault((book, sha), []).append(library.dec(path))
    out = {}
    wanted = None if ids is None else set(ids)
    for (book, _sha), paths in files.items():
        if (wanted is None or book in wanted) and book not in out:
            there = [p for p in paths if os.path.exists(p)]
            if there and not any(lib.is_own(p) for p in there):
                out[book] = True
    return [i for i in ids if i in out] if ids is not None else list(out)


class Copier:
    """for title, done, total in copier.run(): show progress. Stop iterating to cancel: what is copied stays.

    After that: copied [id], failed [(path, reason)]."""

    def __init__(self, lib, ids):
        self.lib, self.ids = lib, ids
        self.copied, self.failed = [], []
        self.total = lib.total_size(ids)

    def run(self):
        done = in_a_row = 0
        try:
            with scan.KeepOpen():
                for book_id in self.ids:
                    rec = self.lib.get(book_id)
                    if rec is None:
                        continue
                    yield library.value(rec, "title"), done, self.total
                    try:
                        if self._copy(rec):
                            self.copied.append(book_id)
                        in_a_row = 0
                    except OSError as e:        # one book with a strange name must not stop the others
                        in_a_row += 1
                        if e.errno in _NO_ROOM or in_a_row == 10:
                            raise
                        self.failed.append((library.value(rec, "title"), e.strerror or str(e)))
                    done += sum(f.get("size") or 0 for f in rec["files"])
                    self.lib.tick()
        finally:
            self.lib.commit()

    def _copy(self, rec):
        made = {}
        for f in rec["files"]:
            if any(self.lib.is_own(x["path"]) and os.path.exists(x["path"]) for x in f["locations"]):
                continue
            found = read_source(f)
            if not found:
                self.failed += [(x["path"], N_("the file is missing or has changed")) for x in f["locations"][:1]]
                continue
            made[f["sha256"]] = store(self.lib.book_folder, rec, found[0], found[1], f["sha256"], found[2])[0]
        if not made:
            return False
        with self.lib.alone(commit=False):
            rec = self.lib.get(rec["id"])       # copying takes time: another copy of the program may have changed it
            if rec is None:
                return False
            for f in rec["files"]:
                path = made.get(f["sha256"])
                if path:
                    f["locations"] = [own_location(path)] + [x for x in f["locations"] if x["path"] != path]
            old = [(p, f.get("previous") or []) for f in rec["files"] for p in f.pop("old_copies", [])]
            self.lib.save(rec, durable=False, commit=False)
        for path, shas in old:                  # copies of the version that the user has replaced
            if self.lib.is_own(path) and any(same_contents(path, sha) for sha in shas) and not self._used(path):
                try:
                    discard(path)
                except OSError:
                    pass
        return True

    def _used(self, path):
        return self.lib.db.execute("SELECT 1 FROM locations WHERE path = ?", (library.enc(path),)).fetchone()


CALIBRE = N_("they belong to a calibre library, which needs them")
ARCHIVE = N_("the archives hold other files too")
PACKED = N_(".dlbook files are kept: they hold notes")


def in_calibre(path, known):
    """Is the file inside a calibre library? known: {folder: answer}, filled on the way."""
    folder = os.path.dirname(os.path.abspath(path))
    if folder not in known:
        up = os.path.dirname(folder)
        known[folder] = os.path.isfile(os.path.join(folder, "metadata.db")) or (
            up != folder and in_calibre(folder, known))
    return known[folder]


class Originals:
    """The files outside the book folder from which the books were copied.

    paths: those that can be deleted, size: how much they take, kept {reason: [path]}: those that cannot.
    under: only the files in this folder, the book folder of before; it is tidied up after them."""

    def __init__(self, lib, ids, under=None):
        self.lib, self.under = lib, under
        self.paths, self.kept, self.size = [], {}, 0
        self.deleted, self.failed = 0, []
        calibre, seen = {}, set()
        for rec in map(lib.get, ids):
            for _f, loc in library.locations(rec) if rec else []:
                path = loc["path"]
                if path in seen or lib.is_own(path) or not os.path.isfile(path) or (
                        under and not os.path.abspath(path).startswith(os.path.abspath(under) + os.sep)):
                    continue
                seen.add(path)
                why = CALIBRE if in_calibre(path, calibre) else PACKED if is_dlbook(path) else \
                    ARCHIVE if loc["member"] and not self._only_books(path) else None
                if why:
                    self.kept.setdefault(why, []).append(path)
                else:
                    self.paths.append(path)
                    self.size += os.path.getsize(path)

    def _books(self, path):
        """{(member, id)} of an archive or a single file, as the index knows them."""
        return {(library.dec(m), b) for m, b in self.lib.db.execute(
            "SELECT member, book FROM locations WHERE path = ?", (library.enc(path),))}

    def _only_books(self, path):
        """Is everything in the archive in the library?"""
        try:
            with zipfile.ZipFile(path) as z:
                names = {i.filename for i in z.infolist() if not i.is_dir()}
        except UNREADABLE:
            return False
        return names <= {m for m, _b in self._books(path)}

    def delete(self):
        """for path, done, total in originals.delete(): ... Every file is compared with its copy first."""
        try:
            for n, path in enumerate(self.paths):
                yield path, n, len(self.paths)
                try:
                    with scan.KeepOpen(), self.lib.alone(commit=False):
                        why = self._delete(path)
                except UNREADABLE as e:
                    why = getattr(e, "strerror", None) or str(e)
                if why:
                    self.failed.append((path, why))
                else:
                    self.deleted += 1
                self.lib.tick()
        finally:
            self.lib.commit()

    def _delete(self, path):
        recs = {}
        for member, book_id in self._books(path):
            rec = recs[book_id] = recs.get(book_id) or self.lib.get(book_id)
            for f in rec["files"] if rec else []:
                if any((x["path"], x["member"]) == (path, member) for x in f["locations"]):
                    break
            else:
                return N_("the file is missing or has changed")
            copies = [x["path"] for x in f["locations"] if self.lib.is_own(x["path"])]
            if not any(same_contents(c, f["sha256"]) and not os.path.samefile(c, path) for c in copies):
                return N_("there is no good copy in the book folder")
            if library.sha256(scan.read_member(path, member)[1]) != f["sha256"]:
                return N_("the file is missing or has changed")
        if not recs or zipfile.is_zipfile(path) and any(m for m, _b in self._books(path)) \
                and not self._only_books(path):
            return N_("the file is missing or has changed")
        for rec in recs.values():               # on the disk for sure before the original goes
            self.lib.save(rec, commit=False, missing=False)
        if self.lib.is_own(path):
            return N_("the file is missing or has changed")
        scan.KeepOpen.close()
        discard(path) if self.under else os.remove(path)
        for rec in recs.values():
            for f in rec["files"]:
                f["locations"] = [x for x in f["locations"] if x["path"] != path]
            self.lib.save(rec, durable=False, commit=False, missing=False)
        return None
