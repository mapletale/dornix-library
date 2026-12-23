"""The book folder, deleting the originals, the backup and restoring. Real files in a temporary folder."""

import hashlib
import json
import os
import shutil
import zipfile

import pytest

from dorlib import backup, bookfolder, config, library, plugins, scan
from dorlib.library import Library
from samples import LONG, epub, fb2, zbytes


@pytest.fixture(autouse=True)
def places(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: str(tmp_path / "cfg"))
    monkeypatch.setattr(config, "default_book_folder", lambda: str(tmp_path / "default"))


@pytest.fixture
def lib(tmp_path):
    made = Library(str(tmp_path / "data"))
    made.set_option(book_folder=str(tmp_path / "own"), copy_books=True)
    yield made
    made.close()


@pytest.fixture
def folder(tmp_path, lib):
    d = tmp_path / "from"
    d.mkdir()
    lib.set_folder(str(d))
    return d


def scan_(lib):
    s = scan.Scanner(lib)
    for _p in s.run():
        pass
    return s


def copy(lib, ids=None):
    c = bookfolder.Copier(lib, bookfolder.without_copy(lib, ids))
    for _step in c.run():
        pass
    return c


def delete(lib, ids=None):
    o = bookfolder.Originals(lib, [r.id for r in lib.rows()] if ids is None else ids)
    for _step in o.delete():
        pass
    return o


def recs(lib):
    return {library.value(r, "title"): r for r in (lib.get(row.id) for row in lib.rows())}


def paths(rec):
    return [loc["path"] for _f, loc in library.locations(rec)]


def tree(d):
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())


def back_up(lib, path, **kw):
    b = backup.Backup(lib, dict(config.DEFAULTS, google_key="SECRET-KEY", theme="dark"), str(path), **kw)
    for _step in b.run():
        pass
    return b


def restore(lib, path, **kw):
    a = backup.Archive(str(path))
    try:
        r = backup.Restore(lib, a, dict(config.DEFAULTS), **kw)
        for _step in r.run():
            pass
        r.finish()
        return r
    finally:
        a.close()


# ---------------------------------------------------------------- copying
def test_copies_are_exact_and_the_library_reads_them(lib, folder, tmp_path):
    (folder / "p.fb2").write_bytes(fb2())
    (folder / "t.epub").write_bytes(epub())
    (folder / "Лем С. - Солярис.txt").write_text(LONG, encoding="cp1251")
    (folder / "pack.zip").write_bytes(zbytes({"in/a.fb2": fb2("One"), "in/b.fb2": fb2("Two")}))
    s = scan_(lib)
    assert len(s.books) == 5
    c = copy(lib, s.books)
    assert (sorted(c.copied), c.failed) == (sorted(s.books), [])
    assert tree(tmp_path / "own") == ["Writer A/t.epub", "Лем С/Лем С. - Солярис.txt", "Пушкин Александр/a.fb2",
                                      "Пушкин Александр/b.fb2", "Пушкин Александр/p.fb2"]
    for rec in recs(lib).values():
        first = paths(rec)[0]
        assert lib.is_own(first)
        with open(first, "rb") as f:
            assert library.sha256(f.read()) == rec["files"][0]["sha256"]
    assert bookfolder.without_copy(lib) == [] and copy(lib).copied == []
    again = scan_(lib)                                  # the copies do not confuse the next scan
    assert (again.added, again.known, again.changed, again.missing) == (0, 0, [], 0)


def test_equal_names_do_not_replace_each_other(lib, folder, tmp_path):
    for n in range(3):
        (folder / str(n)).mkdir()
        (folder / str(n) / "book.fb2").write_bytes(fb2("Book %d" % n))
    scan_(lib)
    copy(lib)
    assert tree(tmp_path / "own") == ["Пушкин Александр/book (2).fb2", "Пушкин Александр/book (3).fb2",
                                      "Пушкин Александр/book.fb2"]
    assert len({paths(r)[0] for r in recs(lib).values()}) == 3


@pytest.mark.parametrize("name,safe", [
    ("a/b:c?.txt", "a_b_c_.txt"), ("CON", "_CON"), ("nul.fb2", "_nul.fb2"), ("..", ""), (" x. ", "x"), ("\udcff", "_"),
    ("Я" * 300, "Я" * 100), ("書" * 300, "書" * 66), ("Contact", "Contact")])
def test_safe_names(name, safe):
    assert bookfolder.safe_name(name) == safe


def test_facts_of_calibre_come_along(lib, folder, tmp_path):
    (folder / "t.epub").write_bytes(epub())
    (folder / "metadata.opf").write_text("""<package xmlns="http://www.idpf.org/2007/opf"><metadata
        xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>From calibre</dc:title><dc:subject>mytag</dc:subject>
        </metadata></package>""")
    scan_(lib)
    copy(lib)
    own = paths(recs(lib)["From calibre"])[0]
    assert scan.facts(own, "")["title"] == "From calibre" and scan.facts(own, "")["tags"] == ["mytag"]


def test_a_new_version_of_the_original_replaces_the_copy(lib, folder, tmp_path):
    f = folder / "a.fb2"
    f.write_bytes(fb2("Old"))
    scan_(lib)
    copy(lib)
    lib.update(lib.rows()[0].id, lambda r: r.update(note="mine"))
    f.write_bytes(fb2("New", text="longer text"))
    s = scan_(lib)
    assert len(s.changed) == 1                          # the copy does not hide the question
    s.resolve(s.changed[0], True)
    copy(lib, s.books)
    rec = recs(lib)["New"]
    assert rec["note"] == "mine" and tree(tmp_path / "own") == ["Пушкин Александр/a (2).fb2"]
    assert "old_copies" not in rec["files"][0]
    # "another book": the old one lives on in its copy
    f.write_bytes(fb2("Third"))
    s = scan_(lib)
    s.resolve(s.changed[0], False)
    copy(lib, s.books)
    assert sorted(recs(lib)) == ["New", "Third"] and scan_(lib).missing == 0


def test_a_removed_book_keeps_its_copy(lib, folder, tmp_path):
    (folder / "a.fb2").write_bytes(fb2("A"))
    scan_(lib)
    copy(lib)
    delete(lib)
    book_id = lib.rows()[0].id
    lib.remove(book_id)
    assert len(tree(tmp_path / "own")) == 1
    b = back_up(lib, tmp_path / "b.zip")
    assert len(b.files) == 1                            # nobody else has this file
    assert lib.restore(book_id) and not lib.rows()[0].missing


# ---------------------------------------------------------------- deleting the originals
def test_originals_are_deleted_and_the_books_stay(lib, folder, tmp_path):
    (folder / "a.fb2").write_bytes(fb2("A"))
    (folder / "same.fb2").write_bytes(fb2("A"))
    (folder / "pack.zip").write_bytes(zbytes({"b.fb2": fb2("B"), "c.fb2": fb2("C")}))
    scan_(lib)
    copy(lib)
    o = delete(lib)
    assert (o.deleted, o.failed, o.kept) == (3, [], {}) and tree(folder) == []
    assert all(len(paths(r)) == 1 and lib.is_own(paths(r)[0]) for r in recs(lib).values())
    s = scan_(lib)
    assert (len(lib.rows()), s.missing) == (3, 0)


def test_originals_that_somebody_needs_are_kept(lib, folder, tmp_path):
    (folder / "calibre" / "Author" / "Book (1)").mkdir(parents=True)
    (folder / "calibre" / "metadata.db").write_bytes(b"x")
    (folder / "calibre" / "Author" / "Book (1)" / "a.fb2").write_bytes(fb2("A"))
    (folder / "mixed.zip").write_bytes(zbytes({"b.fb2": fb2("B"), "photo.jpg": "x"}))
    (folder / "broken.zip").write_bytes(zbytes({"c.fb2": fb2("C"), "bad.epub": "x"}))
    before = tree(folder)
    scan_(lib)
    assert len(copy(lib).copied) == 3
    o = delete(lib)
    assert o.paths == [] and tree(folder) == before
    assert {w: len(p) for w, p in o.kept.items()} == {bookfolder.CALIBRE: 1, bookfolder.ARCHIVE: 2}


def test_an_original_is_kept_if_anything_is_wrong(lib, folder, tmp_path):
    for n in "abcd":
        (folder / (n + ".fb2")).write_bytes(fb2(n.upper()))
    scan_(lib)
    copy(lib)
    own = {t: paths(r)[0] for t, r in recs(lib).items()}
    o = bookfolder.Originals(lib, [r.id for r in lib.rows()])
    with open(own["A"], "ab") as f:                     # the copy is spoiled
        f.write(b"x")
    os.remove(own["B"])                                 # the copy is gone
    (folder / "c.fb2").write_bytes(fb2("Newer C"))      # the original was edited meanwhile
    for _step in o.delete():
        pass
    assert (o.deleted, len(o.failed)) == (1, 3) and tree(folder) == ["a.fb2", "b.fb2", "c.fb2"]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need rights on Windows")
def test_the_same_file_by_another_way_is_not_an_original(lib, tmp_path):
    (tmp_path / "own" / "X").mkdir(parents=True)
    (tmp_path / "own" / "X" / "a.fb2").write_bytes(fb2("A"))
    (tmp_path / "link").symlink_to(tmp_path / "own")
    lib.set_folder(str(tmp_path / "link"))
    scan_(lib)
    assert bookfolder.without_copy(lib) == []
    assert delete(lib).paths == [] and tree(tmp_path / "own") == ["X/a.fb2"]
    # a link inside the book folder that leads outside is not a copy
    (tmp_path / "real.fb2").write_bytes(fb2("B"))
    (tmp_path / "own" / "X" / "b.fb2").symlink_to(tmp_path / "real.fb2")
    s = scan.Scanner(lib)
    s.add_file(str(tmp_path / "own" / "X" / "b.fb2"))
    s.add_file(str(tmp_path / "real.fb2"))
    assert delete(lib).deleted == 0 and (tmp_path / "real.fb2").exists()


def test_moving_to_another_folder(lib, folder, tmp_path):
    (folder / "a.fb2").write_bytes(fb2("A"))
    (folder / "b.epub").write_bytes(epub("B"))
    (folder / "b.opf").write_text("<package/>")
    scan_(lib)
    copy(lib)
    old = tmp_path / "own"
    lib.set_option(book_folder=str(tmp_path / "new"))
    ids = [r.id for r in lib.rows()]
    copy(lib, ids)
    o = bookfolder.Originals(lib, ids, under=str(old))
    for _step in o.delete():
        pass
    assert o.deleted == 2 and list(old.iterdir()) == []
    assert tree(tmp_path / "new") == ["Writer A/b.epub", "Writer A/b.opf", "Пушкин Александр/a.fb2"]
    assert tree(folder) == ["a.fb2", "b.epub", "b.opf"]


# ---------------------------------------------------------------- backup
def full(lib, folder):
    (folder / "a.fb2").write_bytes(fb2("A"))
    (folder / "t.epub").write_bytes(epub())
    (folder / "pack.zip").write_bytes(zbytes({"b.fb2": fb2("B"), "c.fb2": fb2("C")}))
    scan_(lib)
    a = recs(lib)["A"]["id"]
    lib.update(a, lambda r: (r.update(note="mine", tags=["x"], rating=5), library.set_value(r, "year", "1900")))
    lib.remove(recs(lib)["C"]["id"])
    lib.set_virtual("X only", "tag:x")
    return a


def test_to_another_computer(lib, folder, tmp_path):
    a = full(lib, folder)
    copy(lib, [a])
    lib.update(a, lambda r: r.update(assessment={"score": 8, "date": "2026-12-23"}))
    b = back_up(lib, tmp_path / "b.zip")
    assert (b.books, b.missing, len(b.files)) == (3, [], 3) and not list(tmp_path.glob("*.part"))
    lib.close()
    for d in ("data", "own", "from"):
        shutil.rmtree(str(tmp_path / d))
    there = Library(str(tmp_path / "data"))
    r = restore(there, tmp_path / "b.zip")
    assert (r.books, len(r.written), r.missing) == (3, 3, [])
    found = recs(there)
    assert (found["A"]["note"], found["A"]["rating"], library.value(found["A"], "year")) == ("mine", 5, "1900")
    assert found["A"]["assessment"]["score"] == 8 and max(row.ai for row in there.rows()) == 8
    for rec in found.values():
        path, = paths(rec)
        assert there.is_own(path) and path.startswith(str(tmp_path / "default"))
        with open(path, "rb") as f:
            assert library.sha256(f.read()) == rec["files"][0]["sha256"]
    assert [v["name"] for v in there.virtual] == ["X only"] and there.copy_books is True
    assert [library.value(x, "title") for x in there.removed()] == ["C"]
    assert not any(row.missing for row in there.rows())
    there.close()


def test_on_the_same_computer_files_in_place_are_not_written_again(lib, folder, tmp_path):
    a = full(lib, folder)
    copy(lib)
    before = tree(tmp_path / "own")
    back_up(lib, tmp_path / "b.zip")
    lib.update(a, lambda r: r.update(note="spoiled"))
    (folder / "z.fb2").write_bytes(fb2("Later"))
    scan_(lib)
    r = restore(lib, tmp_path / "b.zip")
    assert r.written == [] and tree(tmp_path / "own") == before
    assert sorted(recs(lib)) == ["A", "B", "The Tale"] and recs(lib)["A"]["note"] == "mine"
    assert (folder / "z.fb2").exists()
    r = restore(lib, r.saved)                           # and back again
    assert sorted(recs(lib)) == ["A", "B", "Later", "The Tale"] and recs(lib)["A"]["note"] == "spoiled"


def test_a_saved_library_is_not_written_over(lib, folder, tmp_path, monkeypatch):
    full(lib, folder)
    back_up(lib, tmp_path / "b.zip")
    monkeypatch.setattr(backup.time, "strftime", lambda *_a: "20260101-000000")     # all in the same second
    first = restore(lib, tmp_path / "b.zip").saved
    data = open(first, "rb").read()
    second = restore(lib, first).saved
    assert second != first and open(first, "rb").read() == data


def test_missing_files_and_cards_only(lib, folder, tmp_path):
    full(lib, folder)
    (folder / "t.epub").unlink()
    b = back_up(lib, tmp_path / "b.zip")
    assert b.missing == ["The Tale"]
    small = back_up(lib, tmp_path / "small.zip", with_files=False)
    assert small.missing == [] and small.files == {}
    (folder / "a.fb2").unlink()
    r = restore(lib, tmp_path / "small.zip")
    assert sorted(r.missing) == ["A", "The Tale"] and len(lib.rows()) == 3


def test_secrets_stay_at_home(lib, tmp_path):
    (tmp_path / "cfg" / "plugins").mkdir(parents=True)
    (tmp_path / "cfg" / "plugins" / "own.py").write_text("API = 1\ndef setup(api):\n    pass\n")
    p = plugins.Plugin(str(tmp_path / "cfg" / "plugins" / "own.py"))
    p.options = [{"key": "token", "label": "t", "default": "", "secret": True}]
    p.settings = plugins.Settings(p)
    p.settings["token"], p.settings["city"] = "SECRET-TOKEN", "Paris"
    (tmp_path / "data" / "dictionaries").mkdir()
    (tmp_path / "data" / "dictionaries" / "en-ru.sqlite").write_bytes(b"dictionary")
    back_up(lib, tmp_path / "b.zip", loaded=[p])
    with zipfile.ZipFile(str(tmp_path / "b.zip")) as z:
        everything = b"".join(z.read(n) for n in z.namelist())
    assert b"SECRET" not in everything and b"Paris" in everything
    shutil.rmtree(str(tmp_path / "cfg"))
    os.remove(str(tmp_path / "data" / "dictionaries" / "en-ru.sqlite"))
    r = restore(lib, tmp_path / "b.zip")                # the library only
    assert r.settings is None and not (tmp_path / "cfg").exists()
    assert (tmp_path / "data" / "dictionaries" / "en-ru.sqlite").read_bytes() == b"dictionary"
    r = restore(lib, tmp_path / "b.zip", settings=True)
    assert r.settings["theme"] == "dark" and "google_key" not in r.settings
    assert (tmp_path / "cfg" / "plugins" / "own.py").exists()


def test_a_stopped_backup_or_restore_changes_nothing(lib, folder, tmp_path):
    full(lib, folder)
    b = backup.Backup(lib, dict(config.DEFAULTS), str(tmp_path / "b.zip"))
    steps = b.run()
    next(steps), next(steps)
    steps.close()
    assert not list(tmp_path.glob("b.zip*"))
    back_up(lib, tmp_path / "b.zip")
    for f in folder.iterdir():
        f.unlink()
    before = tree(tmp_path / "data" / "books")
    a = backup.Archive(str(tmp_path / "b.zip"))
    r = backup.Restore(lib, a, dict(config.DEFAULTS))
    steps = r.run()
    next(steps), next(steps), next(steps)
    assert r.written
    steps.close()
    a.close()
    assert tree(tmp_path / "data" / "books") == before and not (tmp_path / "data" / "restoring").exists()
    assert tree(tmp_path / "own") == []


@pytest.mark.parametrize("done", [0, 1, 2, 3])
def test_a_crash_while_restoring_is_mended_at_the_next_start(lib, folder, tmp_path, monkeypatch, done):
    full(lib, folder)
    back_up(lib, tmp_path / "b.zip")
    for row in lib.rows():
        lib.remove(row.id)
    real, count = config.replace, [0]

    def replace(a, b):
        if "restoring" in a + b:
            count[0] += 1
            if count[0] > done:
                raise KeyboardInterrupt
        return real(a, b)
    a = backup.Archive(str(tmp_path / "b.zip"))
    r = backup.Restore(lib, a, dict(config.DEFAULTS))
    for _step in r.run():
        pass
    a.close()
    with open(os.path.join(lib.restoring_dir, "ready"), "wb"):
        pass
    monkeypatch.setattr(config, "replace", replace)
    with pytest.raises(KeyboardInterrupt):
        lib.finish_restore()
    monkeypatch.setattr(config, "replace", real)
    lib.close()
    again = Library(str(tmp_path / "data"))
    assert sorted(recs(again)) == ["A", "B", "The Tale"] and len(again.removed()) == 1
    assert not os.path.exists(again.restoring_dir)
    again.close()


def rewrite(src, dst, change):
    with zipfile.ZipFile(str(src)) as z, zipfile.ZipFile(str(dst), "w") as out:
        files = {n: z.read(n) for n in z.namelist()}
        change(files)
        for n, data in files.items():
            out.writestr(n, data)


def test_bad_archives_are_refused(lib, folder, tmp_path):
    full(lib, folder)
    good, bad = tmp_path / "b.zip", tmp_path / "bad.zip"
    back_up(lib, good)
    for f in folder.iterdir():
        f.unlink()
    before = {n: (tmp_path / "data" / "books" / n).read_bytes() for n in tree(tmp_path / "data" / "books")}

    def spoil_book(files):
        n = next(n for n in files if n.startswith("files/"))
        files[n] += b"x"

    def newer(files):
        files["dorlib-backup.json"] = files["dorlib-backup.json"].replace(b'"dorlib_backup": 1', b'"dorlib_backup": 9')
    for change in (spoil_book, newer, lambda files: files.pop("dorlib-backup.json"),
                   lambda files: files.update({"library/library.json": b"[]"})):
        rewrite(good, bad, change)
        with pytest.raises(backup.BackupError):
            restore(lib, bad)
        assert before == {n: (tmp_path / "data" / "books" / n).read_bytes() for n in tree(tmp_path / "data" / "books")}
        assert tree(tmp_path / "own") == []
    bad.write_bytes(good.read_bytes()[:1000])
    with pytest.raises(backup.BackupError):
        backup.Archive(str(bad))


def test_an_archive_cannot_write_outside(lib, folder, tmp_path):
    full(lib, folder)
    back_up(lib, tmp_path / "b.zip")

    def evil(files):
        head = json.loads(files["dorlib-backup.json"].decode())
        sha, member = next(iter(head["files"].items()))
        files["files/../../../evil.fb2"] = files.pop(member)
        head["files"][sha] = "files/../../../evil.fb2"
        files["dorlib-backup.json"] = json.dumps(head).encode()
        for n in ("library/dictionaries/../../../evil", "library/books/../../../evil.json",
                  "settings/plugins/../../../evil", "settings/plugins/..\\..\\evil", "settings/plugins/C:evil"):
            files[n] = b"evil"
    rewrite(tmp_path / "b.zip", tmp_path / "evil.zip", evil)
    for f in folder.iterdir():
        f.unlink()
    restore(lib, tmp_path / "evil.zip", settings=True)
    outside = [p for p in tmp_path.parent.rglob("*evil*") if p.name != "evil.zip" and p.is_file()]
    assert all(str(p).startswith(str(tmp_path / "own")) for p in outside), outside


def test_a_backup_is_not_scanned_as_books(lib, folder, tmp_path):
    full(lib, folder)
    back_up(lib, folder / "b.zip")
    s = scan_(lib)
    assert (s.added, s.known, s.problems) == (0, 0, [])
    with pytest.raises(scan.BookError):
        scan.Scanner(lib).add_file(str(folder / "b.zip"))


def test_book_files_do_not_change(lib, folder, tmp_path):
    full(lib, folder)
    digest = {p: hashlib.sha256((folder / p).read_bytes()).hexdigest() for p in tree(folder)}
    copy(lib)
    back_up(lib, tmp_path / "b.zip")
    restore(lib, tmp_path / "b.zip")
    assert digest == {p: hashlib.sha256((folder / p).read_bytes()).hexdigest() for p in tree(folder)}


# ---------------------------------------------------------------- a disk that is not connected
def test_a_disk_that_is_away_for_a_while(lib, folder, tmp_path):
    """Neither the folder that is scanned nor the book folder: cards, places and copies are as before when it is back."""
    a = full(lib, folder)
    copy(lib, [a])
    before = recs(lib)
    for away in (folder, tmp_path / "own"):
        for empty in (False, True):                     # the place of a disk is often an empty folder
            os.rename(str(away), str(tmp_path / "away"))
            if empty:
                away.mkdir()
            s = scan_(lib)
            assert s.added == 0 and {k: r["note"] for k, r in recs(lib).items()} == {
                k: r["note"] for k, r in before.items()}
            assert lib.disconnected() is (away != folder)
            if empty:
                away.rmdir()
            os.rename(str(tmp_path / "away"), str(away))
            s = scan_(lib)
            assert (s.added, s.missing, len(lib.rows())) == (0, 0, 3)
            assert not lib.disconnected()
    now = recs(lib)
    for title, rec in before.items():
        assert dict(now[title], files=0) == dict(rec, files=0)
        assert {x for x in paths(now[title])} == {x for x in paths(rec)}


def test_two_removed_books_with_one_id(lib, folder, tmp_path):
    """The card has moved to a new version of the file, then the old version came back as another book."""
    (folder / "a.fb2").write_bytes(fb2("A", text="old"))
    scan_(lib)
    a = recs(lib)["A"]["id"]
    lib.update(a, lambda r: r.update(note="first"))
    (folder / "a.fb2").write_bytes(fb2("A", text="the new version"))
    s = scan_(lib)
    s.resolve(s.changed[0], True)
    lib.remove(a)
    (folder / "b.fb2").write_bytes(fb2("A", text="old"))
    scan_(lib)
    lib.update(a, lambda r: r.update(note="second"))
    kept = (tmp_path / "data" / "books" / (a + ".json")).read_bytes()
    for _again in range(2):                             # the second time: stopped before the card was deleted
        lib.remove(a)
        assert sorted(r["note"] for r in lib.removed()) == ["first", "second"] and not lib.rows()
        (tmp_path / "data" / "books" / (a + ".json")).write_bytes(kept)
        lib.sync()
