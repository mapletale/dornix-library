"""What must not happen in a library that somebody has collected for years: a card, a file, a second copy of the
program or a sudden end of it that stops everything else."""

import errno
import json
import os
import random
import sqlite3
import subprocess
import sys
import time

import pytest

from dorlib import backup, bookfolder, bookinfo, books, card, config, layout, library, scan
from dorlib.library import Library, LibraryError, WriteError
from dorlib.scan import Scanner
from samples import fb2, zbytes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def lib(tmp_path):
    made = Library(str(tmp_path / "data"))
    yield made
    made.close()


@pytest.fixture
def folder(tmp_path, lib):
    d = tmp_path / "books"
    d.mkdir()
    lib.set_folder(str(d))
    return d


def run_scan(lib):
    s = Scanner(lib)
    for _p in s.run():
        pass
    return s


def many(folder, n):
    for i in range(n):
        (folder / ("%03d.fb2" % i)).write_bytes(fb2("Book %03d" % i, last="Author%d" % (i % 7)))


# ---------------------------------------------------------------- strange cards
def spoil(path, *where, value=None):
    rec = json.loads(path.read_text(encoding="utf-8"))
    part = rec
    for key in where[:-1]:
        part = part[key]
    part[where[-1]] = value
    path.write_text(json.dumps(rec), encoding="utf-8")


@pytest.mark.parametrize("where, value", [
    (("meta", "title"), None), (("meta", "title"), 1984), (("meta", "authors"), None), (("meta", "authors"), [1, None]),
    (("meta", "sort"), [None]), (("meta", "lang"), None), (("edits", "title"), None), (("edits", "genres"), "sf"),
    (("tags",), None), (("tags",), [1]), (("tags",), "sf"), (("status",), ["x"]), (("rating",), "5"), (("rating",), 99),
    (("note",), 5), (("added",), None), (("position",), "x"), (("position",), {"percent": float("nan")}),
    (("bookmarks",), [1]), (("highlights",), [{"id": "x"}]), (("highlights",), {"a": 1}), (("files", 0, "type"), None),
    (("files", 0, "size"), 1 << 70), (("files", 0, "locations", 0, "size"), 1 << 70), (("format",), "1"),
    (("assessment",), [1])])
def test_a_strange_card_does_not_stop_the_library(lib, folder, tmp_path, where, value):
    many(folder, 2)
    run_scan(lib)
    book_id = next(r.id for r in lib.rows() if r.title == "Book 000")
    lib.close()
    path = tmp_path / "data" / "books" / (book_id + ".json")
    spoil(path, *where, value=value)
    text = path.read_bytes()
    lib = Library(str(tmp_path / "data"))
    rows = lib.rows()
    assert "Book 001" in [r.title for r in rows] and len(rows) + len(lib.broken) == 2
    for key in library.SORTS:
        library.sort_rows(rows, key)
    library.categories(rows)
    rec = lib.get(book_id)
    if rec:
        for field, _name in card.FIELDS:
            assert isinstance(card.shown(rec, field), str)
            layout.links(rec, field)
        assert "%3d%%" % library.percent(rec) == "  0%"
    assert path.read_bytes() == text        # looking at a card does not change it
    lib.close()


def test_an_incomplete_note_is_filled_in():
    place = {"chapter": 0, "block": 1, "start": 2}
    rec = {"id": "x", "meta": {}, "edits": {}, "files": [], "bookmarks": [{"id": "a", "place": place}],
           "highlights": [{"id": "b", "parts": [place], "percent": None}, {"id": "c", "parts": []}]}
    library.mend(rec)
    assert rec["bookmarks"][0]["name"] == "" and [n["id"] for n in rec["highlights"]] == ["b"]
    assert (rec["highlights"][0]["comment"], rec["highlights"][0]["percent"]) == ("", 0)


@pytest.mark.parametrize("more", [
    {"virtual": [{"name": "x"}, {"name": "ok", "query": "a"}]}, {"virtual": {"a": 1}}, {"folders": ["/tmp", {}]},
    {"folders": None}])
def test_strange_settings_of_the_library(tmp_path, more):
    root = tmp_path / "data"
    root.mkdir()
    (root / "library.json").write_text(json.dumps(dict({"format": 1, "folders": []}, **more)))
    lib = Library(str(root))
    assert [v["name"] for v in lib.virtual] in ([], ["ok"]) and run_scan(lib).complete
    lib.close()


# ---------------------------------------------------------------- scanning
KILLED = """
import os, sys
sys.path.insert(0, %r)
from dorlib import library, scan
lib = library.Library(sys.argv[1])
real, calls = lib.add, []
def add(*args, **kw):
    calls.append(1)
    if len(calls) == int(sys.argv[2]):
        os._exit(9)
    return real(*args, **kw)
lib.add = add
for _p in scan.Scanner(lib).run():
    pass
"""


@pytest.mark.parametrize("at", [2, 7, 12])
def test_an_archive_is_read_to_the_end_after_a_crash(lib, folder, tmp_path, at):
    (folder / "many.zip").write_bytes(zbytes({"%d.fb2" % i: fb2("T%02d" % i) for i in range(12)}))
    lib.close()
    code = subprocess.call([sys.executable, "-c", KILLED % ROOT, str(tmp_path / "data"), str(at)])
    assert code == 9
    lib = Library(str(tmp_path / "data"))
    assert len(lib.rows()) == at - 1
    s = run_scan(lib)
    assert (len(lib.rows()), s.added, s.known) == (12, 13 - at, 0)
    s = run_scan(lib)                       # and once is enough
    assert (s.added, s.known) == (0, 0) and not lib.db.execute("SELECT * FROM unfinished").fetchall()
    lib.close()


def test_a_large_archive_is_not_read_as_a_whole(lib, folder, monkeypatch):
    data = zbytes({"%d.fb2" % i: fb2("T%d" % i, text=os.urandom(3000).hex()) for i in range(9)})
    (folder / "many.zip").write_bytes(data)
    monkeypatch.setattr(scan, "MAX_SIZE", len(data) // 2)
    s = Scanner(lib)
    steps = list(s.run())
    assert s.added == 9 and s.problems == []
    assert len([p for p in steps if "many.zip: " in p]) == 8        # the progress is shown inside of it


def test_an_archive_can_be_stopped_and_continued(lib, folder):
    (folder / "many.zip").write_bytes(zbytes({"%d.fb2" % i: fb2("T%d" % i) for i in range(9)}))
    s = Scanner(lib)
    run = s.run()
    while s.added < 4:
        next(run)
    run.close()
    assert not s.complete and len(lib.rows()) == 4
    assert run_scan(lib).added == 5
    path = str(folder / "many.zip")
    s = Scanner(lib)
    s.add_file(path)                        # by hand: say that they are all here
    assert (s.added, s.known, s.problems) == (0, 9, []) and s.last_id


def test_pipes_are_not_read(lib, folder):
    if not hasattr(os, "mkfifo"):
        pytest.skip("no pipes here")
    os.mkfifo(str(folder / "pipe.txt"))
    many(folder, 1)
    s = run_scan(lib)
    assert (s.added, s.problems) == (1, [])


def test_one_strange_file_does_not_stop_the_scan(lib, folder, monkeypatch):
    many(folder, 5)
    real = scan.facts

    def facts(path, *args):
        if path.endswith("002.fb2"):
            raise MemoryError("too much")
        return real(path, *args)
    monkeypatch.setattr(scan, "facts", facts)
    s = run_scan(lib)
    assert s.added == 4 and [(os.path.basename(p), why) for p, why in s.problems] == [("002.fb2", "MemoryError: too much")]


def test_a_full_disk_stops_the_scan_at_once(lib, folder, monkeypatch):
    many(folder, 5)
    real, written = config.write_atomic, []

    def write(path, data, durable=True):
        written.append(path)
        if len(written) > 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(path, data, durable)
    monkeypatch.setattr(config, "write_atomic", write)
    with pytest.raises(WriteError, match="No space left"):
        run_scan(lib)
    assert len(written) == 3 and len(lib.rows()) == 2
    monkeypatch.setattr(config, "write_atomic", real)
    assert run_scan(lib).added == 3


def test_a_card_that_a_power_failure_left_empty_is_made_again(lib, folder, tmp_path):
    many(folder, 1)
    run_scan(lib)
    book_id = lib.rows()[0].id
    lib.close()
    (tmp_path / "data" / "books" / (book_id + ".json")).write_bytes(b"")
    lib = Library(str(tmp_path / "data"))
    assert lib.broken and not lib.rows()
    assert run_scan(lib).added == 1 and [r.id for r in lib.rows()] == [book_id]
    lib.close()


def test_no_control_characters_in_a_card():
    info = bookinfo.read("x.fb2", fb2("Bad\x1b[2J \x9btitle", codec="utf-8"))
    assert info["title"].isprintable() and "title" in info["title"]


# ---------------------------------------------------------------- two copies of the program
def test_a_second_copy_waits_and_harms_nothing(lib, folder, tmp_path, monkeypatch):
    many(folder, 3)
    run_scan(lib)
    monkeypatch.setattr(library, "PATIENCE", 0.2)
    lib.db.execute("UPDATE books SET rating = rating")              # the first copy is in the middle of its work
    (tmp_path / "data" / "books" / ("f" * 32 + ".json")).write_text("{}")     # and there is something to write
    with pytest.raises(LibraryError, match="another copy"):
        Library(str(tmp_path / "data"))
    lib.commit()
    other = Library(str(tmp_path / "data"))
    assert len(lib.rows()) == len(other.rows()) == 3
    book_id = lib.rows()[0].id
    other.update(book_id, lambda rec: rec.update(rating=4))
    assert [r.rating for r in lib.rows() if r.id == book_id] == [4]
    lib.remove(book_id)
    assert book_id not in [r.id for r in other.rows()]
    other.close()


def test_only_one_copy_opens_a_library(tmp_path):
    root = str(tmp_path / "data")
    script = ("import sys; from dorlib import library\n"
              "try: f = library.only_copy(sys.argv[1])\n"
              "except library.LibraryError as e: print(e); sys.exit(3)\n"
              "print('open', flush=True); sys.stdin.read(1)")
    env = dict(os.environ, PYTHONPATH=ROOT)

    def start():
        return subprocess.Popen([sys.executable, "-c", script, root], env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, universal_newlines=True)
    first = start()
    assert first.stdout.readline().strip() == "open"
    started = time.time()
    out, _err = start().communicate(timeout=30)
    assert "already open" in out and time.time() - started < 8
    with pytest.raises(LibraryError, match="already open"):
        library.only_copy(root)
    library.only_copy(str(tmp_path / "another")).close()
    first.kill()                                    # nothing is left behind by a sudden end
    first.communicate()
    for _attempt in range(50):
        try:
            library.only_copy(root).close()
            break
        except LibraryError:
            time.sleep(0.1)
    else:
        raise AssertionError("the library stays locked")


def test_two_copies_do_not_undo_each_other(lib, folder, tmp_path, monkeypatch):
    """What one copy saves while the other is between reading and saving the same card would be lost."""
    many(folder, 2)
    run_scan(lib)
    book_id = lib.rows()[0].id
    monkeypatch.setattr(library, "PATIENCE", 0.1)
    other = Library(str(tmp_path / "data"))

    def change(rec):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.update(book_id, lambda r: r.update(note="lost"))
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.remove(book_id)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.set_virtual("lost", "x")
        rec["rating"] = 5
    lib.update(book_id, change)
    for _step in lib.update_many([book_id], change):
        pass
    other.update(book_id, lambda r: r.update(note="kept"))
    assert (lib.get(book_id)["rating"], lib.get(book_id)["note"]) == (5, "kept")
    with pytest.raises(ZeroDivisionError):
        lib.update(book_id, lambda rec: 1 // 0)
    other.set_virtual("mine", "x")                  # an error does not leave the library locked
    other.close()


def test_restoring_while_another_copy_is_open(lib, folder, tmp_path):
    many(folder, 4)
    run_scan(lib)
    for _step in backup.Backup(lib, {}, str(tmp_path / "b.zip")).run():
        pass
    other = Library(str(tmp_path / "data"))
    lib.remove(lib.rows()[0].id)
    assert len(other.rows()) == 3
    archive = backup.Archive(str(tmp_path / "b.zip"))
    r = backup.Restore(lib, archive, {})
    for _step in r.run():
        pass
    r.finish()
    archive.close()
    assert len(lib.rows()) == len(other.rows()) == 4
    book_id = other.rows()[0].id
    other.update(book_id, lambda rec: rec.update(note="after"))
    assert [row.note for row in lib.rows() if row.id == book_id] == ["after"]
    other.close()


def test_long_work_lets_the_others_in(lib, folder, monkeypatch):
    many(folder, 6)
    commits = []
    monkeypatch.setattr(library, "COMMIT_EVERY", 0)
    monkeypatch.setattr(lib, "commit", lambda real=lib.commit: commits.append(1) or real())
    run_scan(lib)
    assert len(commits) >= 6


# ---------------------------------------------------------------- the list
def test_rows_that_are_kept_are_the_same_as_in_the_index(lib, folder, tmp_path):
    many(folder, 40)
    run_scan(lib)
    rnd, ids = random.Random(3), [r.id for r in lib.rows()]
    for step in range(120):
        i, what = rnd.choice(ids), rnd.randrange(6)
        if what < 3 and lib.get(i):
            lib.update(i, lambda rec: rec.update(rating=rnd.randrange(6)))
        elif what == 3 and lib.get(i):
            lib.remove(i)
        elif what == 4:
            lib.restore(i)
        elif what == 5:
            lib.change_tags(rnd.sample(ids, 5), add=[rnd.choice("abc")], remove=[rnd.choice("abc")])
        if step % 3 == 0:
            db = sqlite3.connect(lib.index_path)
            assert sorted(lib.rows()) == sorted(db.execute("SELECT %s FROM books" % ", ".join(library.Row._fields)))
            db.close()


def test_changing_many_cards_can_be_stopped(lib, folder):
    many(folder, 10)
    run_scan(lib)
    steps = lib.update_many([r.id for r in lib.rows()], lib.tag_change(add=["new"]))
    for _i in range(5):
        next(steps)
    steps.close()
    assert sum(r.tags == "new" for r in lib.rows()) == 5
    assert library.categories(lib.rows())["tags"] == [("new", 5, 'tag:"=new"')]
    assert lib.total_size() == sum(os.path.getsize(str(p)) for p in folder.iterdir())


def test_the_card_of_many_books():
    def rec(n):
        return {"meta": {"title": "T%d" % n, "authors": ["A"], "genres": []}, "edits": {"year": "1"} if n == 7 else {},
                "files": [{}], "tags": [], "status": "new", "rating": 0, "note": ""}
    c = card.Card(type("App", (), {"ui": None}), [])
    c.take(map(rec, range(150)))
    assert (c.count, len(c.titles), c.edited) == (150, card.SHOWN_TITLES, {"year"})
    assert (c._common("authors"), c._common("title"), c._common("year")) == (("A", True), ("", False), ("", False))


# ---------------------------------------------------------------- book folder, texts
def test_one_book_that_cannot_be_copied_does_not_stop_the_others(lib, folder, tmp_path, monkeypatch):
    many(folder, 4)
    run_scan(lib)
    lib.set_option(book_folder=str(tmp_path / "own"))
    real = bookfolder.store

    def store(root, rec, *args):
        if rec["meta"]["title"] == "Book 001":
            raise OSError(errno.ENAMETOOLONG, "File name too long")
        return real(root, rec, *args)
    monkeypatch.setattr(bookfolder, "store", store)
    c = bookfolder.Copier(lib, [r.id for r in lib.rows()])
    for _step in c.run():
        pass
    assert len(c.copied) == 3 and c.failed == [("Book 001", "File name too long")]


def test_the_list_of_an_archive_is_read_once(lib, folder, tmp_path, monkeypatch):
    (folder / "many.zip").write_bytes(zbytes({"%d.fb2" % i: fb2("T%d" % i) for i in range(9)}))
    run_scan(lib)
    lib.set_option(book_folder=str(tmp_path / "own"))
    opened, real = [], scan.zipfile.ZipFile
    monkeypatch.setattr(scan.zipfile, "ZipFile", lambda *a, **kw: opened.append(a) or real(*a, **kw))
    ids = [r.id for r in lib.rows()]
    c = bookfolder.Copier(lib, ids)
    for _step in c.run():
        pass
    assert len(c.copied) == 9 and len(opened) == 1 and scan.KeepOpen.z is None
    o = bookfolder.Originals(lib, ids)
    for _step in o.delete():
        pass
    assert o.deleted == 1 and not (folder / "many.zip").exists() and scan.KeepOpen.z is None


def test_a_long_text_without_paragraphs_opens_quickly():
    start = time.time()
    book = books.load("x.txt", data=("слово " * 12 + "\n").encode("utf-8") * 40000)
    assert sum(len(t) for ch in book.chapters for _k, t in ch.blocks) > 2000000 and time.time() - start < 8
    assert books.join_lines(["по-", "новому", "и", "- так", "а-", "Б"]) == "по-новому и - так а- Б"
