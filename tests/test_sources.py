"""Sources of facts. The answers are made by hand after the documentation of the sites:
the tests never use the network."""

import json
import time
import types

import pytest

from dorlib import sources


class FakeFetch:
    def __init__(self, answers, **cfg):
        self.answers, self.cfg, self.asked = answers, cfg, []

    def json(self, url, params=None):
        self.asked.append((url, params))
        return json.loads(json.dumps(self.answers[url]))


def by_name(name):
    return next(s for s in sources.BUILT_IN if s.NAME == name)


QUERY = {"title": "Solaris", "author": "Stanisław Lem", "isbn": ""}


def test_open_library():
    fetch = FakeFetch({
        "https://openlibrary.org/search.json": {"docs": [
            {"key": "/works/OL1W", "title": "Solaris", "author_name": ["Stanisław Lem"], "first_publish_year": 1961,
             "language": ["pol", "eng"], "subject": ["Science fiction", "nyt:x=1", "Accessible book"],
             "isbn": ["1", "2"]}, {"key": "/works/OL2W", "title": "Solaris", "language": ["rus"]}]},
        "https://openlibrary.org/works/OL1W.json": {
            "description": {"type": "/type/text", "value": "An ocean that thinks.\n----------\nAlso in: x"}}})
    source = by_name("Open Library")
    found = [sources.tidy(f, source) for f in source.search(QUERY, fetch)]
    assert (found[0]["title"], found[0]["authors"], found[0]["year"]) == ("Solaris", ["Stanisław Lem"], "1961")
    # of many editions nobody knows which one this is
    assert (found[0]["lang"], found[0]["isbn"], found[0]["tags"]) == ("", "", ["Science fiction"])
    assert found[1]["lang"] == "ru" and found[1]["authors"] == []
    assert source.details(found[0], fetch)["annotation"] == "An ocean that thinks."
    source.search(dict(QUERY, isbn="978-0-15-602760-1"), fetch)
    assert fetch.asked[-1][1]["q"] == "isbn:9780156027601"


def test_fantlab():
    fetch = FakeFetch({
        "https://api.fantlab.ru/search-works": [
            {"work_id": "3104", "rusname": "Солярис", "name": "Solaris", "all_autor_rusname": "Станислав Лем", "year": 1961}],
        "https://api.fantlab.ru/work/3104/extended": {
            "work_description": "[b]Океан[/b] планеты.<br>Он думает.", "authors": [{"name": "Станислав Лем"}],
            "classificatory": {"genre_group": [{"label": "Жанры/поджанры", "genre": [{"label": "Фантастика"}]},
                                               {"label": "Возраст", "genre": [{"label": "Любой"}]}]},
            "work_root_saga": [{"work_name": "Цикл Лема", "work_type": "Цикл"}]}})
    source = by_name("FantLab")
    found = sources.tidy(source.search(QUERY, fetch)[0], source)
    assert (found["title"], found["authors"], found["year"]) == ("Солярис", ["Станислав Лем"], "1961")
    full = sources.tidy(source.details(found, fetch), source)
    assert (full["annotation"], full["tags"], full["series"]) == ("Океан планеты.\nОн думает.", ["Фантастика"], "Цикл Лема")


def test_google_books():
    fetch = FakeFetch({"https://www.googleapis.com/books/v1/volumes": {"items": [{"volumeInfo": {
        "title": "Solaris", "authors": ["Stanislaw Lem"], "publishedDate": "2002-11-20", "publisher": "Harcourt",
        "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9780156027601"}], "language": "en",
        "categories": ["Fiction / Science Fiction / General"], "description": "<b>A classic</b>"}}]}}, google_key="k")
    source = by_name("Google Books")
    f = sources.tidy(source.search(QUERY, fetch)[0], source)
    assert (f["year"], f["isbn"], f["annotation"]) == ("2002", "9780156027601", "A classic")
    assert f["tags"] == ["Fiction", "Science Fiction", "General"] and fetch.asked[0][1]["key"] == "k"
    assert not sources.usable(source, {"sources_off": []})
    assert sources.usable(source, {"sources_off": [], "google_key": "k"})


def test_plugins(tmp_path):
    (tmp_path / "good.py").write_text("NAME = 'Mine'\ndef search(query, fetch): return []\n")
    (tmp_path / "broken.py").write_text("import no_such_module\n")
    (tmp_path / "empty.py").write_text("")
    (tmp_path / "exits.py").write_text("raise SystemExit\n")
    (tmp_path / "_helper.py").write_text("1 / 0\n")
    found, bad = sources.load(str(tmp_path))
    assert [s.NAME for s in found][-1] == "Mine" and len(found) == len(sources.BUILT_IN) + 1
    assert [n for n, _why in bad] == ["broken.py", "empty.py", "exits.py"]


def test_one_bad_source_does_not_spoil_the_others():
    def job(*fns):
        j = sources.Job([(types.SimpleNamespace(NAME="s%d" % i), f) for i, f in enumerate(fns)])
        end = time.time() + 5
        while not j.done() and time.time() < end:
            time.sleep(0.01)
        assert j.done()
        return j
    j = job(lambda: [{"title": "a"}, {"title": "b"}], lambda: 1 / 0, lambda: [{"title": "c", "year": None}, 5, {}],
            lambda: None)
    assert [f["title"] for f in j.results] == ["a", "c", "b"]
    assert [n for n, _why in j.errors] == ["s1"]


def test_only_web_addresses(tmp_path):
    with pytest.raises(sources.SourceError):
        sources.Fetch({})("file:///etc/passwd")


def test_same_title_and_author_first():
    found = [{"title": "About Solaris", "authors": ["Someone"]}, {"title": "Solaris", "authors": ["Someone"]},
             {"title": "Solaris. Eden", "authors": ["S. Lem"]}, {"title": "SOLARIS", "authors": ["Lem Stanis\u0142aw"]}]
    j = sources.Job([(types.SimpleNamespace(NAME="x"), lambda: found)], QUERY)
    while not j.done():
        time.sleep(0.01)
    assert [f["title"] for f in j.results] == ["SOLARIS", "Solaris. Eden", "Solaris", "About Solaris"]


def test_a_dropped_connection_is_tried_again(monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(req)
        raise ConnectionResetError(104, "reset")
    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    with pytest.raises(sources.SourceError):
        sources.Fetch({})("https://example.org")
    assert len(calls) == 2
    # no names, addresses or libraries in the request
    assert "@" not in calls[0].get_header("User-agent")
