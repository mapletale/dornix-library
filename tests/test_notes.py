"""Notes: they stay at the same words, survive a new version of the book, and travel in a DLBOOK file."""

import hashlib
import json
import zipfile

import pytest

from dorlib import books, dlbook, library, notes, reader, scan
from samples import LONG, fb2, zbytes

NOW = "2026-01-02T03:04:05Z"
PARAS = ["The first paragraph, with a few words.", "He said: \u201cGood morning\u201d\u2014and left. " + LONG.strip(),
         "The last one."]


def book(paras=PARAS):
    return books.load("a.txt", "\n\n".join(["Chapter 1"] + paras).encode("utf-8"))


def text_at(b, note):
    return ["%s" % b.chapters[c].blocks[i][1][x:y] for c, i, x, y in notes.places(b, note)]


def test_words():
    t = PARAS[1]
    found = [t[a:b] for a, b in notes.words(t)][:6]
    assert found == ["He", "said:", "\u201cGood", "morning\u201d\u2014", "and", "left."]
    a, b = notes.words(t)[2]
    assert t[slice(*notes.core(t, a, b))] == "Good"
    t = "A fox[1], a dog.[12] [3]"
    assert [t[slice(*notes.core(t, a, b))] for a, b in notes.words(t)] == ["A", "fox", "a", "dog", "3"]
    assert notes.words("... !") == [(0, 3), (4, 5)] and notes.words("") == []


def test_highlight_over_paragraphs_and_layouts():
    b = book()
    n = notes.new_highlight(b, (0, 0, 4), (0, 2, 8), "green", "why", NOW)
    assert text_at(b, n) == [PARAS[0][4:], PARAS[1], "The last"]
    assert n["chapter"] == "Chapter 1" and 0 < n["percent"] < 20
    for width in (24, 40, 66):
        for justify in (False, True):
            shown = []
            for e in reader.layout(b, width, justify):
                if (e.ci, e.bi) == (0, 2) and e.style != "blank":
                    shown += [w for _x, p, w in e.words() if p < 8]
            assert shown == ["The", "last"]


def test_a_new_version_of_the_book():
    b = book()
    n = notes.new_highlight(b, (0, 1, 9), (0, 1, 60), "blue", "", NOW)
    mark = notes.new_bookmark(b, (0, 2, 0), "end", NOW)
    quote = PARAS[1][9:60]
    moved = book(["A new preface.", "One more."] + PARAS)
    assert text_at(moved, n) == [quote] and notes.places(moved, mark) == [(0, 4, 0, 0)]
    fixed = book([PARAS[0], PARAS[1].replace("morning", "mourning"), PARAS[2]])     # a misprint inside the quote
    assert text_at(fixed, n) == [fixed.chapters[0].blocks[1][1][9:61]]
    other = book(["Nothing in common."])
    assert notes.places(other, n) == [] and notes.places(other, mark) == []


def test_merge_and_damaged_data():
    b = book()
    n = notes.new_highlight(b, (0, 0, 0), (0, 0, 3), "pink", "old", NOW)
    later = dict(n, comment="new", changed="2027-01-01T00:00:00Z")
    assert notes.merge([n], [later]) == [later] and notes.merge([later], [n]) == [later]
    assert notes.checked([n], "highlights") == [n]
    bad = [None, 1, {}, {"id": "x"}, dict(n, parts=[]), dict(n, parts=[{"chapter": "0"}]), dict(n, id=5)]
    assert notes.checked(bad, "highlights") == [] and notes.checked({"a": 1}, "bookmarks") == []
    assert notes.checked([dict(n, color="red\x1b[2J")], "highlights")[0]["color"] == ""


def test_markdown():
    b = book()
    found = [notes.new_bookmark(b, (0, 0, 0), "start", NOW),
             notes.new_highlight(b, (0, 0, 0), (0, 0, 9), "yellow", "a *star*\n# no", NOW)]
    md = notes.markdown("T_1", "A. Writer", "House, 1999", "Good.", found,
                        {"note": "About", "bookmark": "Bookmark", "comment": "comment", "yellow": "yellow"})
    assert md.startswith("# T\\_1\n\nA. Writer\n\nHouse, 1999\n\n## About\n\nGood.\n\n## Chapter 1\n\n**Bookmark**: start")
    assert "> The first\n\na \\*star\\*\n\\# no\n\n*yellow, 2026-01-02, 1%*\n" in md


@pytest.fixture
def lib(tmp_path, monkeypatch):
    lib = library.Library(str(tmp_path / "lib"))
    yield lib
    lib.close()


def test_dlbook_there_and_back(lib, tmp_path):
    path = tmp_path / "p.fb2"
    path.write_bytes(fb2(text=LONG))
    s = scan.Scanner(lib)
    s.add_file(str(path))
    data = path.read_bytes()
    b = books.load("p.fb2", data)
    n = notes.new_highlight(b, (0, 0, 0), (0, 0, 20), "orange", "мой комментарий", NOW)
    lib.save_note(s.last_id, n)
    lib.save_note(s.last_id, notes.new_bookmark(b, (0, 0, 5), "тут", NOW))
    lib.update(s.last_id, lambda r: r.update(note="Хорошая книга", tags=["t"], rating=4, status="reading"))
    row = lib.rows()[0]
    assert row.notes == 2 and [r.id for r in library.filter_rows(lib.rows(), "comment:комментарий notes:any")] == [row.id]
    packed = tmp_path / "out" / "книга.dlbook"
    packed.parent.mkdir()
    dlbook.write(str(packed), lib.get(s.last_id), "p.fb2", data, ("png", b"x"), personal=False)
    with zipfile.ZipFile(packed) as z:
        assert sorted(z.namelist()) == ["book/p.fb2", "card.json", "cover.png", "dlbook.json"]
        assert str(tmp_path) not in z.read("card.json").decode("utf-8")
        assert z.read("book/p.fb2") == data
    assert hashlib.sha256(path.read_bytes()).hexdigest() == lib.get(s.last_id)["files"][0]["sha256"]

    other = library.Library(str(tmp_path / "other"))
    try:
        other.set_folder(str(packed.parent))
        for _i in range(2):
            s2 = scan.Scanner(other)
            list(s2.run())
            assert not s2.problems
        assert len(other.rows()) == 1
        rec = other.get(other.rows()[0].id)
        assert rec["highlights"] == [n] and rec["bookmarks"][0]["name"] == "тут"
        assert (rec["note"], rec["tags"], rec["rating"], rec["status"]) == ("Хорошая книга", ["t"], 0, "new")
        name, got = scan.read_member(rec["files"][0]["locations"][0]["path"], rec["files"][0]["locations"][0]["member"])
        assert text_at(books.load(name, got), rec["highlights"][0]) == [b.chapters[0].blocks[0][1][:20]]
        # the same book again, with one more note on each side
        other.save_note(rec["id"], notes.new_bookmark(b, (0, 0, 9), "mine", NOW))
        scan.Scanner(other).add_file(str(packed))
        rec = other.get(rec["id"])
        assert [m["name"] for m in rec["bookmarks"]] == ["тут", "mine"] and rec["note"] == "Хорошая книга"
    finally:
        other.close()


@pytest.mark.parametrize("files,why", [
    ({"x": "1"}, "damaged file"),
    ({"dlbook.json": '{"dlbook": 2, "book": "book/a.txt"}', "book/a.txt": "x"}, "newer version"),
    ({"dlbook.json": '{"dlbook": 1, "book": "book/a.txt"}'}, "damaged file"),
    ({"dlbook.json": '[1]'}, "damaged file"),
    ({"dlbook.json": '{"dlbook": 1, "book": "book/a.txt"}', "book/a.txt": "Some text.", "card.json": "{"}, "damaged"),
])
def test_damaged_dlbook(lib, tmp_path, files, why):
    path = tmp_path / "a.dlbook"
    path.write_bytes(zbytes(files))
    s = scan.Scanner(lib)
    s.add_file(str(path))
    assert why in s.problems[0][1]
    assert lib.rows() == []


def test_strange_card_in_dlbook(lib, tmp_path):
    path = tmp_path / "a.dlbook"
    card = {"meta": {"title": 5, "authors": "x", "year": "1999"}, "edits": [], "tags": {"a": 1}, "note": 7, "rating": 99,
            "status": "hacked", "position": {"chapter": 0}, "bookmarks": [1], "highlights": None}
    path.write_bytes(zbytes({"dlbook.json": '{"dlbook": 1, "book": "book/a.txt"}', "book/a.txt": "Some text here.",
                             "card.json": json.dumps(card)}))
    s = scan.Scanner(lib)
    s.add_file(str(path))
    rec = lib.get(s.last_id)
    assert not s.problems and rec["meta"]["year"] == "1999" and rec["meta"]["title"] == "a"
    assert (rec["rating"], rec["status"], rec["note"], rec["highlights"], rec["position"]) == (0, "new", "", [], None)
