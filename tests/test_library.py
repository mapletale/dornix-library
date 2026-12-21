"""Cards, the index, scanning. Everything here works on real files in a temporary folder."""

import hashlib
import json
import os
import shutil
import time

import pytest

from dorlib import bookinfo, library
from dorlib.books import BookError
from dorlib.library import Library, LibraryError, filter_rows, sort_rows, value
from dorlib.scan import Scanner, read_member
from samples import PNG, LONG, epub, fb2, zbytes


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


def scan(lib):
    s = Scanner(lib)
    for _p in s.run():
        pass
    assert s.complete
    return s


def titles(lib):
    return sorted(r.title for r in lib.rows())


def only(lib):
    row, = lib.rows()
    return lib.get(row.id)


# ---------------------------------------------------------------- facts from files
@pytest.mark.parametrize("codec", ["cp1251", "koi8_r", "cp866", "utf-8", "utf-16"])
def test_fb2_info(codec):
    i = bookinfo.read("x.fb2", fb2(codec=codec))
    assert (i["title"], i["authors"], i["sort"]) == ("Повести", ["Александр Пушкин"], ["Пушкин Александр"])
    assert (i["series"], i["number"], i["year"], i["lang"]) == ("Повести Белкина", "2", "1978", "ru")
    assert (i["publisher"], i["isbn"], i["genres"]) == ("Наука", "5-02-000000-1", ["prose_classic"])
    assert i["annotation"] == "Об этой книге.\nЕщё строка."


def test_broken_fb2_still_has_title():
    i = bookinfo.read("x.fb2", fb2(extra="<bad>").replace(b"</book-title>", b" &amp; <i></book-title>"))
    assert i["title"].startswith("Повести") and i["authors"] == ["Александр Пушкин"]


def test_epub_info_and_covers():
    i = bookinfo.read("x.epub", epub())
    assert (i["title"], i["authors"], i["sort"]) == ("The Tale", ["A. Writer"], ["Writer A."])
    assert (i["series"], i["number"], i["year"], i["isbn"]) == ("Tales", "3", "2001", "9780306406157")
    assert (i["annotation"], i["genres"], i["drm"]) == ("About it", ["Fairy tales"], False)
    assert bookinfo.cover("x.epub", epub()) == ("png", PNG)
    assert bookinfo.cover("x.fb2", fb2()) == ("png", PNG)
    assert bookinfo.cover("x.txt", b"text") is None


@pytest.mark.parametrize("name,authors,series,number,title", [
    ("Tolstoy Leo - War and Peace.txt", ["Tolstoy Leo"], "", "", "War and Peace"),
    ("Лем_С. - Ийон Тихий 03 - Мир на Земле.txt", ["Лем С."], "Ийон Тихий", "3", "Мир на Земле"),
    ("just-a-name.txt", [], "", "", "just-a-name"),
    ("Mr. Smith.txt", [], "", "", "Mr. Smith"),
])
def test_facts_from_the_file_name(name, authors, series, number, title):
    i = bookinfo.read(name, b"text")
    assert (i["authors"], i["series"], i["number"], i["title"]) == (authors, series, number, title)


# ---------------------------------------------------------------- scanning
def test_scan_formats_archives_and_damaged_files(lib, folder):
    (folder / "sub").mkdir()
    (folder / "sub" / "p.fb2").write_bytes(fb2())
    (folder / "t.epub").write_bytes(epub())
    (folder / "drm.epub").write_bytes(epub("Locked", drm=True))
    (folder / "two.zip").write_bytes(zbytes({"a.fb2": fb2("One"), "b.fb2": fb2("Two"), "readme.txt": "x"}))
    (folder / "one.fb2.zip").write_bytes(zbytes({"c.fb2": fb2("Three")}))
    (folder / "bad.epub").write_bytes(epub()[:500])
    (folder / "bad.zip").write_bytes(b"PK\x03\x04 garbage")
    (folder / "empty.txt").write_bytes(b"\n")
    (folder / "bin.txt").write_bytes(bytes(range(256)))
    (folder / "photo.jpg").write_bytes(b"\xff\xd8")
    (folder / "Лем С. - Солярис.txt").write_bytes(("Глава 1\n\n" + LONG).encode("koi8_r"))
    s = scan(lib)
    assert titles(lib) == ["Locked", "One", "The Tale", "Three", "Two", "Повести", "Солярис"]
    assert sorted(os.path.basename(p) for p, _w in s.problems) == ["bad.epub", "bad.zip", "bin.txt", "empty.txt"]
    assert [r.title for r in lib.rows() if r.drm] == ["Locked"]
    again = scan(lib)
    assert (again.added, again.known, len(again.problems)) == (0, 0, 4)


def test_second_scan_reads_only_new_files(lib, folder, monkeypatch):
    from dorlib import scan as scan_module
    (folder / "a.fb2").write_bytes(fb2("A"))
    (folder / "bad.epub").write_bytes(b"PK")
    (folder / "site.zip").write_bytes(zbytes({"index.html": "<p>x</p>"}))
    scan(lib)
    (folder / "b.fb2").write_bytes(fb2("B"))
    opened = []
    real = scan_module.open_file
    monkeypatch.setattr(scan_module, "open_file", lambda p, t: opened.append(os.path.basename(p)) or real(p, t))
    scan(lib)
    assert opened == ["b.fb2"] and titles(lib) == ["A", "B"]


def test_text_files_can_be_left_out(lib, folder):
    (folder / "readme.md").write_text("# Read me")
    (folder / "a.fb2").write_bytes(fb2("A"))
    lib.set_folder(str(folder), texts=False)
    scan(lib)
    assert titles(lib) == ["A"]


def test_same_file_is_shown_once_and_moves_keep_the_card(lib, folder):
    (folder / "a.fb2").write_bytes(fb2())
    (folder / "copy.fb2").write_bytes(fb2())
    (folder / "packed.fb2.zip").write_bytes(zbytes({"x.fb2": fb2()}))
    scan(lib)
    rec = only(lib)
    assert len(library.locations(rec)) == 3
    lib.update(rec["id"], lambda r: r.update(note="mine"))
    (folder / "copy.fb2").unlink()
    (folder / "packed.fb2.zip").unlink()
    (folder / "new").mkdir()
    (folder / "a.fb2").rename(folder / "new" / "renamed.fb2")
    s = scan(lib)
    rec = only(lib)
    assert rec["note"] == "mine" and s.missing == 0
    assert [loc["path"] for _f, loc in library.locations(rec)] == [str(folder / "new" / "renamed.fb2")]


def test_missing_file_keeps_the_card_and_returns(lib, folder):
    f = folder / "a.fb2"
    f.write_bytes(fb2())
    scan(lib)
    f.unlink()
    assert scan(lib).missing == 1 and lib.rows()[0].missing
    f.write_bytes(fb2())
    scan(lib)
    assert not lib.rows()[0].missing


@pytest.mark.parametrize("keep", [True, False])
def test_changed_contents(lib, folder, keep):
    f = folder / "a.fb2"
    f.write_bytes(fb2("Old", text="one"))
    scan(lib)
    old = only(lib)
    lib.update(old["id"], lambda r: (r.update(note="mine"), library.set_value(r, "year", "1999")))
    f.write_bytes(fb2("New title", text="one two"))
    s = scan(lib)
    assert len(s.changed) == 1 and titles(lib) == ["Old"]       # nothing happens without an answer
    s = scan(lib)
    assert len(s.changed) == 1                                  # and the question is asked again
    s.resolve(s.changed[0], keep)
    if keep:
        rec = only(lib)
        assert (rec["id"], rec["note"], value(rec, "title"), value(rec, "year")) == (
            old["id"], "mine", "New title", "1999")
        assert rec["files"][0]["previous"] == [old["files"][0]["sha256"]]
        # the old contents come back as a file of its own: another card, no clash
        (folder / "b.fb2").write_bytes(fb2("Old", text="one"))
        scan(lib)
        assert titles(lib) == ["New title", "Old"]
    else:
        assert titles(lib) == ["New title", "Old"]
        assert {r.title: r.missing for r in lib.rows()} == {"New title": 0, "Old": 0} or scan(lib).missing == 1
    assert scan(lib).changed == []


def test_edits_win_over_the_file(lib, folder):
    f = folder / "a.fb2"
    f.write_bytes(fb2())
    scan(lib)
    book_id = only(lib)["id"]
    lib.update(book_id, lambda r: library.set_value(r, "title", "My title"))
    os.utime(str(f), (1, 1))
    scan(lib)
    assert value(only(lib), "title") == "My title" and titles(lib) == ["My title"]
    lib.update(book_id, lambda r: library.set_value(r, "title", "Повести"))
    assert only(lib)["edits"] == {}


def test_removed_book_does_not_come_back_by_itself(lib, folder):
    f = folder / "a.fb2"
    f.write_bytes(fb2())
    scan(lib)
    rec = lib.update(only(lib)["id"], lambda r: r.update(note="mine"))
    lib.remove(rec["id"])
    assert f.exists() and lib.rows() == []
    f.rename(folder / "b.fb2")
    scan(lib)
    assert lib.rows() == []
    s = Scanner(lib)
    s.add_file(str(folder / "b.fb2"))
    assert (s.restored, only(lib)["note"], lib.removed()) == (1, "mine", [])
    lib.remove(rec["id"])
    assert lib.restore(rec["id"]) and only(lib)["note"] == "mine"


def test_cancelled_scan_marks_nothing_missing(lib, folder):
    for n in range(5):
        (folder / ("%d.fb2" % n)).write_bytes(fb2(str(n)))
    scan(lib)
    (folder / "4.fb2").unlink()
    s = Scanner(lib)
    run = s.run()
    next(run), next(run)
    run.close()
    assert not s.complete and not any(r.missing for r in lib.rows())


def test_add_file_problems(lib, tmp_path):
    s = Scanner(lib)
    f = tmp_path / "a.pdf"
    f.write_bytes(b"%PDF")
    with pytest.raises(BookError):
        s.add_file(str(f))
    z = tmp_path / "z.zip"
    z.write_bytes(zbytes({"a.jpg": "x"}))
    s.add_file(str(z))
    assert s.problems == [(str(z), "no book inside the archive")]


@pytest.mark.skipif(os.name == "nt", reason="names are always Unicode on Windows")
def test_undecodable_file_name(lib, folder):
    path = os.path.join(os.fsencode(str(folder)), "Книга.fb2".encode("cp1251"))
    try:
        with open(path, "wb") as f:
            f.write(fb2())
    except OSError:
        pytest.skip("the file system does not allow such names")
    scan(lib)
    assert (scan(lib).known, lib.rows()[0].missing) == (0, 0)
    loc = library.locations(only(lib))[0][1]
    assert read_member(loc["path"], "")[1] == fb2()


# ---------------------------------------------------------------- data files
def test_index_is_rebuilt_from_json(lib, folder, tmp_path):
    (folder / "a.fb2").write_bytes(fb2("A"))
    (folder / "b.fb2").write_bytes(fb2("B"))
    scan(lib)
    before = sorted(lib.rows())
    lib.close()
    index = tmp_path / "data" / "index.sqlite"
    index.unlink()
    lib = Library(str(tmp_path / "data"))
    assert sorted(lib.rows()) == before
    lib.close()
    index.write_bytes(b"this is not a database" * 100)
    lib = Library(str(tmp_path / "data"))
    assert sorted(lib.rows()) == before
    lib.close()


def test_cards_copied_or_edited_elsewhere_are_noticed(lib, folder, tmp_path):
    (folder / "a.fb2").write_bytes(fb2("A"))
    scan(lib)
    rec = only(lib)
    lib.close()
    path = tmp_path / "data" / "books" / (rec["id"] + ".json")
    rec["edits"]["title"] = "Edited on another computer"
    path.write_text(json.dumps(rec), encoding="utf-8")
    (path.parent / "broken.json").write_text("{", encoding="utf-8")
    lib = Library(str(tmp_path / "data"))
    assert titles(lib) == ["Edited on another computer"] and lib.broken == ["broken.json"]
    assert (path.parent / "broken.json").exists()
    lib.close()


def test_newer_or_unreadable_library_is_not_touched(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    for text in ('{"format": 99, "folders": []}', "{broken"):
        (root / "library.json").write_text(text)
        with pytest.raises(LibraryError):
            Library(str(root))
        assert (root / "library.json").read_text() == text


def test_upgrade_makes_a_backup(lib, folder, tmp_path, monkeypatch):
    (folder / "a.fb2").write_bytes(fb2("A"))
    scan(lib)
    lib.close()
    monkeypatch.setattr(library, "FORMAT", 2)
    monkeypatch.setitem(library.MIGRATIONS, 1, lambda rec: dict(rec, upgraded=True))
    lib = Library(str(tmp_path / "data"))
    assert only(lib)["upgraded"] and only(lib)["format"] == 2
    archive, = (tmp_path / "data" / "backups").iterdir()
    shutil.unpack_archive(str(archive), str(tmp_path / "old"))
    old, = (tmp_path / "old" / "books").iterdir()
    assert json.loads(old.read_text(encoding="utf-8"))["format"] == 1
    lib.close()


def test_book_files_never_change(lib, folder):
    (folder / "a.fb2").write_bytes(fb2())
    (folder / "z.zip").write_bytes(zbytes({"a.txt": LONG}))
    digest = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    scan(lib)
    for r in lib.rows():
        lib.update(r.id, lambda rec: (library.set_value(rec, "title", "x"), rec.update(rating=5)))
        lib.remove(r.id)
        lib.restore(r.id)
    scan(lib)
    assert digest == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}


# ---------------------------------------------------------------- the list
def test_filter_and_sort(lib, folder):
    for title, last in (("Ёлка", "Яшин"), ("Берег", "Абрамов"), ("елка в лесу", "Мей")):
        (folder / (title + ".fb2")).write_bytes(fb2(title, last=last))
    scan(lib)
    rows = lib.rows()
    assert {r.title for r in filter_rows(rows, "ЕЛКА")} == {"Ёлка", "елка в лесу"}
    assert [r.title for r in filter_rows(rows, "ёлка мей")] == ["елка в лесу"]
    assert [r.title for r in sort_rows(rows, "author")] == ["Берег", "елка в лесу", "Ёлка"]
    assert [r.title for r in sort_rows(rows, "title", True)] == ["елка в лесу", "Ёлка", "Берег"]
    for key in library.SORTS:
        assert len(sort_rows(rows, key)) == 3


def test_ten_thousand_cards(tmp_path):
    root = tmp_path / "data"
    lib = Library(str(root))
    info = bookinfo.read("x.fb2", fb2())
    for n in range(10000):
        info["title"], info["authors"] = "Книга %d" % n, ["Имя Фамилия%d" % (n % 700)]
        info["sort"] = info["authors"]
        lib.add(info, hashlib.sha256(b"%d" % n).hexdigest(), 1, library.location("/x/%d" % n, "", 1, 1),
                durable=False, commit=False)
    lib.close()
    t = time.perf_counter()
    lib = Library(str(root))
    rows = lib.rows()
    opened = time.perf_counter() - t
    t = time.perf_counter()
    found = sort_rows(filter_rows(rows, "фамилия99 книга"), "author")
    filtered = time.perf_counter() - t
    lib.close()
    print("open %.2f s, filter %.3f s" % (opened, filtered))
    assert len(rows) == 10000 and len(found) == 15
    assert opened < 5 and filtered < 0.5        # generous: CI machines are slow
