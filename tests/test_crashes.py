"""The program is stopped, or the disk fails, at every single step of everything that writes to the disk. After that
the library must open, every card must be as it was before or as it was to be after, and no book may be lost."""

import builtins
import errno
import gc
import io
import itertools
import json
import os
import shutil

import pytest

from dorlib import backup, bookfolder, config, dlbook, library, scan
from dorlib.library import Library
from samples import epub, fb2, zbytes

WRITING = ("open", "write", "mkdir", "fsync")


class Killed(BaseException):
    pass


class File:
    """A file open for writing whose every write is a step."""

    def __init__(self, f, disk, path):
        self._f, self._disk, self._path = f, disk, path
        disk.files.append(f)

    def write(self, data):
        half = data[:len(data) // 2]
        self._disk.step("write", self._path, lambda: (self._f.write(half), self._f.flush()))
        return self._f.write(data)

    def __getattr__(self, name):
        return getattr(self._f, name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()

    def __iter__(self):
        return iter(self._f)


class Disk:
    """Counts the steps that change something under root. At step number stop: kill - nothing more reaches the disk;
    otherwise the error is raised there, once or from then on (forever, only for what needs room on the disk).
    look() is called before every step."""

    def __init__(self, monkeypatch, root, stop=None, error=None, forever=False, look=None):
        self.root, self.stop, self.error, self.forever, self.look = str(root), stop, error, forever, look
        self.n, self.dead, self.files, self.log = 0, False, [], []
        for name, kind in (("replace", "replace"), ("remove", "remove"), ("unlink", "remove"), ("rmdir", "rmdir"),
                           ("mkdir", "mkdir")):
            monkeypatch.setattr(os, name, self._wrap(getattr(os, name), kind))
        real_sync, real_open, real_commit = os.fsync, builtins.open, Library.commit
        monkeypatch.setattr(os, "fsync", lambda fd: (self.step("fsync", ""), real_sync(fd))[1])

        def open_(path, mode="r", *args, **kw):
            if isinstance(path, int) or not set(mode) & set("wax+") or not self._mine(path):
                return real_open(path, mode, *args, **kw)
            self.step("open", path)
            return File(real_open(path, mode, *args, **kw), self, path)
        monkeypatch.setattr(builtins, "open", open_)
        monkeypatch.setattr(io, "open", open_)

        def commit(lib):
            if self.dead:
                raise Killed
            real_commit(lib)
        monkeypatch.setattr(Library, "commit", commit)

    def _mine(self, path):
        return os.path.abspath(os.fsdecode(path)).startswith(self.root)

    def _wrap(self, real, kind):
        def call(path, *args, **kw):
            if kw.get("dir_fd") is None and self._mine(path):
                if kind != "mkdir" or not os.path.isdir(path):
                    self.step(kind, path)
            elif self.dead:
                raise Killed
            return real(path, *args, **kw)
        return call

    def step(self, kind, path, halfway=None):
        if self.dead:
            raise Killed
        self.n += 1
        self.log.append((kind, str(path)[len(self.root):]))
        if self.look:
            self.look()
        if self.stop is None or self.n < self.stop:
            return
        if self.error is None:
            if halfway:
                halfway()
            self.dead = True
            raise Killed
        if self.n == self.stop or self.forever and kind in WRITING:
            raise OSError(self.error, os.strerror(self.error), str(path))


# ---------------------------------------------------------------- the library and what is done with it
def scan_(lib, keep=True):
    s = scan.Scanner(lib)
    for _p in s.run():
        pass
    for change in s.changed:
        s.resolve(change, keep)
    return s


def copy(lib):
    c = bookfolder.Copier(lib, bookfolder.without_copy(lib))
    for _step in c.run():
        pass


def ids(lib):
    return {library.value(rec, "title"): rec["id"] for rec in map(lib.get, [r.id for r in lib.rows()])}


def mine(n):
    """What the user has written into a card."""
    place = {"chapter": 0, "block": 0, "start": n, "end": n + 3, "quote": "abc"}
    return {"note": "note %d" % n, "tags": ["tag%d" % n], "rating": n % 5 + 1, "status": "paused",
            "edits": {"year": str(1900 + n)}, "position": dict(place, percent=n),
            "assessment": {"score": 8, "date": "2026-12-23"},
            "bookmarks": [{"id": "b%d" % n, "name": "here", "place": place, "created": "x", "changed": "",
                           "chapter": "One", "percent": 1}],
            "highlights": [{"id": "h%d" % n, "color": "yellow", "comment": "yes", "parts": [place], "created": "x",
                            "changed": "", "chapter": "One", "percent": 1}]}


def make(root):
    """A library with edited cards, a removed one, copies of some books and changed files."""
    d = root / "from"
    d.mkdir(parents=True)
    (d / "a.fb2").write_bytes(fb2("A"))
    (d / "t.epub").write_bytes(epub())
    (d / "pack.zip").write_bytes(zbytes({"b.fb2": fb2("B"), "c.fb2": fb2("C")}))
    (d / "gone.fb2").write_bytes(fb2("Gone"))
    (d / "v.fb2").write_bytes(fb2("Version", text="old"))
    lib = Library(str(root / "data"))
    lib.set_option(book_folder=str(root / "own"), copy_books=True)
    lib.set_folder(str(d))
    scan_(lib)
    found = ids(lib)
    assert len(found) == 6
    for n, name in enumerate(sorted(found)):
        lib.update(found[name], lambda rec: rec.update(mine(n)))
    lib.set_virtual("V", "tag:tag1")
    lib.remove(found["Gone"])
    (d / "v.fb2").write_bytes(fb2("Version", text="new and longer"))
    (d / "new.fb2").write_bytes(fb2("New"))
    (d / "two.zip").write_bytes(zbytes({"x.fb2": fb2("X"), "y.fb2": fb2("Y")}))
    lib.close()


def pack(root, title):
    lib = Library(str(root / "data"))
    rec = lib.get(ids(lib)[title])
    f = rec["files"][0]
    dlbook.write(str(root / "from" / (title + ".dlbook")), dict(rec, note="from afar"), "x.fb2", bookfolder.read_source(f)[1])
    lib.close()


def back_up(lib, path, **kw):
    for _step in backup.Backup(lib, dict(config.DEFAULTS), str(path), **kw).run():
        pass


def restore(lib, path):
    a = backup.Archive(str(path))
    try:
        r = backup.Restore(lib, a, dict(config.DEFAULTS))
        for _step in r.run():
            pass
        r.finish()
    finally:
        a.close()


def before_copying(root):
    make(root)
    lib = Library(str(root / "data"))
    scan_(lib)
    lib.close()


def before_deleting(root):
    before_copying(root)
    lib = Library(str(root / "data"))
    copy(lib)
    lib.close()


def before_restoring(root):
    """The backup is made, then all is changed: other notes, a lost book, a removed one."""
    before_deleting(root)
    lib = Library(str(root / "data"))
    back_up(lib, root / "b.zip")
    found = ids(lib)
    lib.update(found["A"], lambda rec: rec.update(note="later", tags=[]))
    for _f, loc in library.locations(lib.get(found["B"])):
        if not loc["member"]:
            os.remove(loc["path"])
    os.remove(str(root / "from" / "pack.zip"))
    lib.remove(found["X"])
    lib.set_virtual("W", "tag:tag2")
    lib.close()


def before_copying_again(root):
    """A book has changed after it was copied: the old copy is to be replaced."""
    before_deleting(root)
    (root / "from" / "a.fb2").write_bytes(fb2("A", text="the second edition"))
    lib = Library(str(root / "data"))
    scan_(lib)
    lib.close()


def before_removing(root):
    """Two different books that had one id: the card has moved to a new version, then the old one was found again."""
    make(root)
    lib = Library(str(root / "data"))
    scan_(lib)
    lib.remove(ids(lib)["Version"])
    (root / "from" / "old.fb2").write_bytes(fb2("Version", text="old"))
    scan_(lib)
    lib.update(ids(lib)["Version"], lambda rec: rec.update(mine(9)))
    lib.close()


def with_dlbook(root):
    make(root)
    pack(root, "A")


def edits(lib, _root):
    found = ids(lib)
    lib.update(found["A"], lambda rec: rec.update(note="changed", rating=1))
    lib.save_note(found["A"], mine(7)["highlights"][0])
    lib.drop_note(found["A"], "b0")
    lib.change_tags(found.values(), add=("all",), remove=("tag2",))
    lib.set_virtual("V", "tag:all")
    lib.set_folder(str(_root / "more"), False)
    lib.remove(found["B"])


def bring_back(lib, root):
    for rec in lib.removed():
        lib.restore(rec["id"])


def add_removed(lib, root):
    scan.Scanner(lib).add_file(str(root / "from" / "gone.fb2"))


def delete(lib, _root):
    for _step in bookfolder.Originals(lib, [r.id for r in lib.rows()]).delete():
        pass


def rebuild(lib, _root):
    lib._drop_index()
    lib._open_index()
    lib.sync()


def upgrade(_lib, root):
    Library(str(root / "data")).close()


WORK = {
    "scan": (make, lambda lib, root: scan_(lib)),
    "scan, another book": (make, lambda lib, root: scan_(lib, False)),
    "scan with a dlbook": (with_dlbook, lambda lib, root: scan_(lib)),
    "edits": (make, edits),
    "bring back": (make, bring_back),
    "add a removed book": (make, add_removed),
    "copy": (before_copying, lambda lib, root: copy(lib)),
    "copy again": (before_copying_again, lambda lib, root: copy(lib)),
    "remove": (before_removing, lambda lib, root: [lib.remove(i) for t, i in ids(lib).items() if t == "Version"]),
    "delete": (before_deleting, delete),
    "back up": (before_deleting, lambda lib, root: back_up(lib, root / "b.zip")),
    "restore": (before_restoring, lambda lib, root: restore(lib, root / "b.zip")),
    "rebuild": (make, rebuild),
    "upgrade": (make, upgrade),
}
USERS = ("note", "tags", "rating", "status", "edits", "position", "bookmarks", "highlights", "assessment")


def cards(root):
    """{sha256 of the file: what the user has written} from the disk, not from the index."""
    out, previous = {}, {}
    for folder in ("removed", "books"):
        d = root / "data" / folder
        for p in sorted(d.iterdir()) if d.is_dir() else ():
            if p.suffix == ".json":
                rec = json.loads(p.read_text(encoding="utf-8"))
                own = json.dumps({k: rec.get(k) for k in USERS}, sort_keys=True)
                for f in rec["files"]:
                    out[f["sha256"]] = own
                    previous.update((sha, own) for sha in f.get("previous") or [])
    return dict(previous, **out)            # an old version can be in the library as another book


def contents(root):
    """SHA-256 of every book on the disk, also inside archives."""
    out = set()
    for d in ("from", "own", "default"):
        for base, _dirs, names in os.walk(str(root / d)):
            for n in names:
                if ".tmp" not in n and not n.endswith(".opf"):
                    out |= {library.sha256(data) for _m, _n, data in scan.open_file(os.path.join(base, n))
                            if isinstance(data, bytes)}
    return out


def check(root, before, after, seen, books, name):
    """seen {sha256: every state of the card on the way from before to after}"""
    lib = Library(str(root / "data"))
    try:
        assert lib.broken == []
        now = cards(root)
        if name == "restore":
            assert now in (before, after)
        lost = [sha[:6] for sha in before if sha not in now]
        assert not lost or now == after, "cards are lost"
        assert all(own in seen[sha] for sha, own in now.items() if sha in before), "a card is neither old nor new"
        assert contents(root) >= books, "books are lost"
        rows = {r.id: r for r in lib.rows()}
        assert set(rows) == {p.stem for p in (root / "data" / "books").glob("*.json")}
        for i, r in rows.items():
            rec = lib.get(i)
            assert (r.rating, r.tags) == (rec["rating"], "\n".join(rec["tags"]))
        return lib
    except BaseException:
        lib.close()
        raise


@pytest.fixture(scope="module")
def ready(tmp_path_factory):
    """Every library is made once and then copied. Paths are inside the cards, so all the work is in one folder."""
    made, root = {}, tmp_path_factory.mktemp("work") / "w"

    def get(prepare):
        if prepare not in made:
            shutil.rmtree(str(root), ignore_errors=True)
            prepare(root)
            made[prepare] = str(tmp_path_factory.mktemp("ready") / "x")
            shutil.copytree(str(root), made[prepare])
        reset(made[prepare], root)
        return root, made[prepare]
    return get


def reset(source, root):
    gc.collect()                            # Windows does not delete a file that a dead generator holds open
    shutil.rmtree(str(root), ignore_errors=True)
    shutil.copytree(source, str(root))      # copies the times too


@pytest.mark.parametrize("how", ["killed", "full disk", "one error"])
@pytest.mark.parametrize("name", list(WORK))
def test_stopped_at_every_step(name, how, ready, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: str(tmp_path / "cfg"))
    monkeypatch.setattr(config, "default_book_folder", lambda: str(tmp_path / "default"))
    monkeypatch.setattr(config, "flush_disk", lambda: None)
    monkeypatch.setattr(library, "COMMIT_EVERY", 0)
    monkeypatch.setattr(library, "now", lambda: "2026-12-23T00:00:00Z")
    error = {"killed": None, "full disk": errno.ENOSPC, "one error": errno.EACCES}[how]
    prepare, work = WORK[name]
    root, source = ready(prepare)
    if name == "upgrade":
        monkeypatch.setattr(library, "FORMAT", 2)
        monkeypatch.setitem(library.MIGRATIONS, 1, lambda rec: dict(rec, new_field=1))
    before, books = cards(root), contents(root)
    if name == "restore":
        books = set()                       # taken from the archive again if they are not there
    seen = {sha: {own} for sha, own in before.items()}

    def look():
        for sha, own in cards(root).items():
            seen.setdefault(sha, set()).add(own)

    def start():
        return Library(str(root / "data")) if name != "upgrade" else None
    lib = start()
    with monkeypatch.context() as m:
        disk = Disk(m, root, look=look)
        work(lib, root)
    if lib:
        lib.close()
    look()
    after, steps = cards(root), disk.n
    books &= contents(root)                 # "copy again" deletes the copy of the old version
    assert steps or name == "rebuild"
    problems = []
    for stop in range(1, steps + 1):
        reset(source, root)
        lib = start()
        stopped = None
        with monkeypatch.context() as m:
            disk = Disk(m, root, stop, error, how == "full disk")
            try:
                work(lib, root)
            except Killed as e:
                stopped = repr(e)[:60]         # not the error itself: it keeps files open
            except (OSError, library.LibraryError, backup.BackupError) as e:
                stopped = repr(e)[:60]
                if how != "killed" and lib:     # the program runs on after the message
                    m.undo()
                    lib.commit()
            for f in disk.files:
                f.close()
        try:
            if how == "killed" and lib and lib.db:
                lib.db.rollback()           # what was not committed is not there after a real end either
                lib.db.close()
            elif lib:
                lib.close()
            check(root, before, after, seen, books, name).close()
            again = Library(str(root / "data"))
            try:
                if name not in ("edits", "back up"):
                    work(again, root)
                    if name != "restore":
                        assert cards(root) == after, "the second attempt ends otherwise"
            finally:
                again.close()
            check(root, after, after, seen, books, name).close()
        except Exception as e:
            problems.append((stop, disk.log[stop - 1:stop], stopped, "%s: %s" % (type(e).__name__, str(e)[:120])))
    assert not problems, "%d of %d: %s" % (len(problems), steps, "\n".join(
        str(p) for p in itertools.islice(problems, 12)))
