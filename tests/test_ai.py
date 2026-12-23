import json

import pytest

from dorlib import ai, bridge, dlbook, keys, library
from samples import epub
from dorlib import bookinfo

GOOD = {"id": "x", "title": "Solaris", "author": "Stanislaw Lem", "knowledge": "good", "score": 9, "fame": 5,
        "verdict": "A classic: {strange} and [calm].", "age": 14, "tags": ["ocean", "space"],
        "similar": [{"title": "Roadside Picnic", "author": "Strugatsky", "why": "contact"}]}


def record(title="Solaris", **more):
    info = dict(bookinfo.read("a.epub", epub(title)), format="epub", drm=False)
    rec = library.new_record(info, "ab" * 32, 10, library.location("/home/me/secret/a.epub", "", 10, 1))
    rec.update(more)
    return rec


def one(text):
    found, cut = ai.answers(text)
    assert len(found) == 1
    return ai.new(found[0]), cut


def test_request_holds_facts_only():
    rec = record(tags=["my private tag"], note="my private note", rating=5)
    rec["edits"]["annotation"] = "Text ``` with a fence. " + "word " * 2000
    text = ai.request([rec], "ru")
    assert "my private" not in text and "/home" not in text and "secret" not in text
    assert "Solaris" in text and "in Russian" in text and '"id": "%s"' % ai.ref(rec["id"]) in text
    assert text.count("```") == 2 and len(text) < 7000
    with pytest.raises(ValueError, match="request itself"):
        ai.answers(text)
    both = ai.request([rec, record("Eden")])
    assert "each of the 2 books" in both and "Eden" in both and "in English" in both


def test_every_key_of_the_request_is_read():
    asked = {l.split('"')[1] for l in ai.PROMPT.split("\n") if l.startswith('  "')}
    assert asked == ai.KEYS


@pytest.mark.parametrize("change", [
    lambda s: s,
    lambda s: "Sure! {Here} it is [1]:\n```json\n" + s + "\n```\nAnything else?",
    lambda s: "[" + s + "]",
    lambda s: '{"books": [' + s + "]}",
    lambda s: '{"answer": ' + s + "}",
    lambda s: s.replace('"', "\u201c"),                              # curly quotes, all the same
    lambda s: s.replace(': "', ": \u201c").replace('",', "\u201d,"),
    lambda s: s.replace("}]", "},]").replace("\n}", ",\n}"),          # commas too many
    lambda s: s.replace('"score"', '// a comment\n"score"'),
    lambda s: s.replace(" ", "\u00a0"),
    lambda s: s.replace("\n", "\r\n"),
    lambda s: s.replace(": 9", ': "9/10"').replace(": 14", ': "14+"'),
    lambda s: s + "\n" + ai.request([record()]) + "\n" + s,          # the whole chat
])
def test_answers_as_chats_give_them(change):
    a, cut = one(change(json.dumps(GOOD, indent=1)))
    assert (a["score"], a["fame"], a["age"], a["tags"], cut) == (9, 5, 14, ["ocean", "space"], False)
    assert a["verdict"] == GOOD["verdict"] and a["similar"] == GOOD["similar"]


def test_broken_answers():
    a, cut = one('{"score": 7, "verdict": "He said "go", and\n   left", "strengths": ["a", "b"')
    assert a["verdict"] == 'He said "go", and left' and a["strengths"] == ["a", "b"] and cut
    text = json.dumps(GOOD, indent=1)
    for n in range(len(text)):                      # cut off anywhere: never a crash
        try:
            for raw in ai.answers(text[:n])[0]:
                ai.page(ai.new(raw), 40)
        except ValueError:
            pass
    for junk in ("", "{", "[[[[" * 5000, '{"a": ' * 3000, "{ [ \"x" * 5000, "just words", "[1, 2]", '{"title": "x"}'):
        with pytest.raises(ValueError):
            ai.answers(junk)


def test_several_books_and_a_second_try():
    b = [dict(GOOD, id=i, score=s) for i, s in (("a", 1), ("b", 2), ("a", 3))]
    found, _cut = ai.answers("\n\n".join(map(json.dumps, b)))
    assert [(x["id"], x["score"]) for x in found] == [("b", 2), ("a", 3)]


def test_values_are_checked():
    a = ai.new({"score": 11, "fame": True, "age": -3, "knowledge": "Yes", "verdict": "a\x1b[2J\x07b\u202e", "summary": None,
                "awards": "Hugo; Nebula", "tags": ["#Sea", "sea", "deep space, mood", 5, None, ["x"]], "number": 3,
                "similar": ["Eden", {"author": "no title"}, 7, None], "difficulty": {"a": 1}, "model": ["m"], "other": 1})
    assert a == {"date": a["date"], "verdict": "a [2J b", "awards": ["Hugo", "Nebula"],
                 "tags": ["sea", "deep space", "mood", "5", "x"], "similar": [{"title": "Eden"}, {"title": "7"}],
                 "model": "m"}
    assert ai.new({"age": 0})["age"] == 0 and ai.short(ai.new({"age": 0})) == "0+"
    assert ai.new({"score": 8.5})["score"] == 9 and "score" not in ai.new({"score": 1e300})
    assert len(ai.new({"verdict": "x" * 99999})["verdict"]) < 2000
    for width in (10, 40):
        text = ai.page(ai.new(dict(GOOD, verdict="word " * 50 + "y" * 100)), width)
        assert all(len(l) <= width for l in text.split("\n") if not l.startswith("## "))


def test_offers_never_replace_what_is_there():
    rec = record(tags=["Ocean"])
    a = ai.new(dict(GOOD, series="S", number=2, first_published=1961, genres=["sf"]))
    assert ai.offers(rec, a) == [("tags", "space")]
    rec["meta"].update(series="", number="", year="", genres=[])
    assert ai.offers(rec, a) == [("series", "S"), ("number", "2"), ("year", "1961"), ("genres", ["sf"]), ("tags", "space")]


def test_which_book():
    assert ai.about({"title": "SOLARIS (novel)"}, record()) and not ai.about({"title": "Eden"}, record())
    assert ai.about({"title": "\u0421\u043e\u043b\u044f\u0440\u0438\u0441", "original_title": "Solaris"}, record())
    assert not ai.about({}, record())


def test_index_search_plugins_and_dlbook(tmp_path):
    lib = library.Library(str(tmp_path / "lib"))
    rec = record()
    lib.save(rec)
    lib.update(rec["id"], lambda r: r.update(assessment=ai.new(dict(GOOD, age=0))))
    for query, n in (("ai:>=9", 1), ("ai:<9", 0), ("ai:any", 1), ("fame:5", 1), ("age:<=12", 1), ("age:none", 0)):
        assert len(library.filter_rows(lib.rows(), query)) == n, query
    lib.save(dict(rec, assessment={"fame": 77, "score": "x", "similar": 5}))      # edited by hand, wrongly
    assert lib.rows()[0].fame == 0 and not library.filter_rows(lib.rows(), "age:<=12")
    rec["assessment"] = ai.new(GOOD)
    card = bridge.card(rec)
    assert card["assessment"]["score"] == 9 and bridge.card(record())["assessment"] == {}
    path = str(tmp_path / "a.dlbook")
    dlbook.write(path, dict(rec, assessment=dict(rec["assessment"], fame=99, evil="x")), "a.epub", b"data")
    got = dlbook.card(path)
    assert got["assessment"]["score"] == 9 and not {"fame", "evil"} & set(got["assessment"])
    fresh = record()
    dlbook.join(fresh, got, True)
    assert fresh["assessment"]["score"] == 9
    lib.close()


class Window:
    def __init__(self, waiting):
        self.waiting = list(waiting)

    def timeout(self, _ms):
        pass

    def get_wch(self):
        if not self.waiting:
            raise keys.curses.error()
        return self.waiting.pop(0)


def read_all(text):
    reader, out = keys.KeyReader(Window(text)), []
    while True:
        k = reader.read(0)
        if k is None:
            return out
        out.append(k)


def test_paste_in_the_windows_console(monkeypatch):
    monkeypatch.setattr(keys.sys, "platform", "win32")
    text = '{\r\n  "score": 8,\r\n\t"tags": []\r\n}'
    assert read_all(text) == [("Paste", text.replace("\r\n", "\n"))]
    monkeypatch.setitem(keys._BASE, 0x211, "C-Enter")
    assert read_all([x for c in text for x in ([0x211] if c == "\n" else [c])]) == [("Paste", text.replace("\r\n", "\n"))]
    assert read_all("ab\r") == ["a", "b", "Enter"]                     # fast typing is not a paste
    assert read_all("ab\x1b") == ["a", "b", "Esc"]
    assert read_all([*("word " * 9), keys.curses.KEY_UP]) == [("Paste", "word " * 9), "Up"]
    assert read_all("\ud83d\ude00" * 20) == [("Paste", "\U0001f600" * 20)]
