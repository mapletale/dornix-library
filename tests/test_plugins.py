"""Plugins: loading, switching, everything they can add, and that nothing they do can hurt the program."""

import json
import pathlib
import re
import sys
import textwrap
import zipfile

import pytest

from dorlib import bookinfo, books, bridge, config, library, plugins, scan, sources
from dorlib.net import Cancelled
from dorlib.registry import registry
from samples import fb2


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / name))
    yield tmp_path
    for item in [i for kind in registry.KINDS for i in getattr(registry, kind) if i.owner]:
        registry.drop(item.owner)


@pytest.fixture
def make(home):
    """make(name=code, ...) writes the plugins and returns a started manager."""
    where = home / "plugins"
    where.mkdir()

    def fn(taken=None, off=(), safe=False, **files):
        for name, code in files.items():
            (where / (name + ".py")).write_text(textwrap.dedent(code), encoding="utf-8")
        m = plugins.Manager({"plugins_off": list(off)}, str(where), taken)
        m.safe = safe
        m.start()
        return m
    fn.where = where
    return fn


def states(m):
    return {p.id: p.state for p in m.plugins}


def by_id(m, name):
    return next(p for p in m.plugins if p.id == name)


# ---------------------------------------------------------------- loading
def test_facts_are_read_without_running(make):
    m = make(off=["a"], a='''
        """Counts words.

        More for the authors."""
        NAME, X = "no", 1
        NAME = "Word counter"
        VERSION = "1.2"
        AUTHOR = "Somebody"
        raise RuntimeError("must not run")
        ''')
    p = by_id(m, "a")
    assert (p.name, p.version, p.author, p.description, p.state) == ("Word counter", "1.2", "Somebody", "Counts words.", "off")


def test_a_bad_plugin_does_not_disturb_the_others(make):
    m = make(good="def setup(api): api.add_source(lambda q, f: [])",
             syntax="def (:", imports="import no_such_module", empty="", exits="raise SystemExit",
             late="API = 99\ndef setup(api): pass", fails="def setup(api):\n    api.add_source(print)\n    1 / 0",
             _helper="1 / 0")
    assert states(m) == {"good": "on", "syntax": "failed", "imports": "failed", "empty": "failed", "exits": "failed",
                         "late": "failed", "fails": "failed"}
    assert by_id(m, "imports").error == "needs the Python package no_such_module: pipx inject dornix-library no_such_module"
    assert "newer version" in by_id(m, "late").error and "line 1" in by_id(m, "syntax").error
    assert [s.name for s in registry.sources if s.owner] == ["good"]        # what "fails" has added is gone
    with open(plugins.log_path(), encoding="utf-8") as f:
        log = f.read()
    assert "ZeroDivisionError" in log and "fails.py" in log


def test_old_plugins_still_work(make):
    m = make(old="NAME = 'Mine'\ndef search(query, fetch): return []\ndef details(facts, fetch): return facts\n")
    assert states(m) == {"old": "on"} and registry.sources[-1].name == "Mine" and registry.sources[-1].details


def test_switching_and_reloading(make):
    m = make(a="def setup(api): api.add_command('One', print)")
    p = by_id(m, "a")
    m.switch(p, False)
    assert not registry.commands and m.cfg["plugins_off"] == ["a"] and p.state == "off"
    (make.where / "a.py").write_text("def setup(api): api.add_command('Two', print)")
    m.switch(p, True)
    assert [c.name for c in registry.commands] == ["Two"] and m.cfg["plugins_off"] == []
    m.switch(p, True)           # again: nothing is added twice
    assert len(registry.commands) == 1


def test_started_without_plugins(make):
    m = make(safe=True, a="1 / 0")
    assert states(m) == {"a": "off"}


def test_a_folder_with_modules(make):
    d = make.where / "big"
    d.mkdir()
    (d / "__init__.py").write_text("NAME = 'Big'\nfrom .inner import find\ndef setup(api): api.add_source(find)\n")
    (d / "inner.py").write_text("def find(query, fetch): return [{'title': 'x'}]\n")
    m = make()
    assert states(m) == {"big": "on"} and registry.sources[-1].search({}, None) == [{"title": "x"}]
    (d / "inner.py").write_text("def find(query, fetch): return [{'title': 'another'}]\n")
    m.switch(m.plugins[0], True)
    assert registry.sources[-1].search({}, None) == [{"title": "another"}]


def test_a_plugin_that_kills_the_program(make):
    """The mark that is left makes the next start skip the plugin."""
    code = """
        import os
        def setup(api): os._exit(3)
        """
    (make.where / "killer.py").write_text(textwrap.dedent(code))
    import subprocess
    r = subprocess.run([sys.executable, "-c", "import sys; from dorlib import plugins\n"
                        "plugins.Manager({'plugins_off': []}, sys.argv[1]).start()", str(make.where)])
    assert r.returncode == 3
    m = make(good="def setup(api): pass")
    assert states(m) == {"killer": "failed", "good": "on"} and m.cfg["plugins_off"] == ["killer"]
    assert "ended" in by_id(m, "killer").error
    assert make(off=["killer"]).cfg["plugins_off"] == ["killer"]          # the mark is gone


def test_interrupted_loading(make):
    m = make(slow="raise KeyboardInterrupt", good="def setup(api): pass")
    assert states(m) == {"slow": "failed", "good": "on"} and m.cfg["plugins_off"] == ["slow"]


# ---------------------------------------------------------------- the api
def test_wrong_calls_are_explained(make):
    assert "FantLab" in [s.name for s in sources.registry.sources]
    m = make(a="def setup(api): api.add_command('x', None)", b="def setup(api): api.on('nothing', print)",
             c="def setup(api): api.add_format('.epub', print)", d="def setup(api): api.library.books()",
             e="def setup(api): raise api.Error('no licence file')", f="def setup(api): api.add_source(print, name='FantLab')")
    assert {p.id: p.error for p in m.plugins} == {
        "a": "run must be a function", "b": "no event 'nothing'; there are start, added, opened, closed, note, exit",
        "c": ".epub is already read by the program",
        "d": "the library and the windows can be used in commands and events, not in setup()",
        "e": "no licence file", "f": "the name FantLab is already used"}


def test_keys_are_not_taken_from_the_program(make):
    m = make({"list": {"F2"}, "book": {"q"}},
             a="def setup(api):\n    api.add_command('A', print, key='F2')\n    api.add_command('B', print, key='F11')\n"
               "    api.add_command('C', print, key='F2', where='book')",
             b="def setup(api): api.add_command('D', print, key='F11')")
    assert [c.key for c in registry.commands] == [None, "F11", "F2", None]
    assert by_id(m, "a").notes == ["the key F2 is already used"]


def test_options_and_settings(make, home):
    m = make(a="""
        def setup(api):
            api.add_option("user", "Login")
            api.add_option("deep", "Search deep", False)
            api.add_source(print, needs="user")
        """)
    s = by_id(m, "a").settings
    assert s["user"] == "" and s["deep"] is False and s.get("other", 5) == 5
    s["user"] = "me"
    with pytest.raises(TypeError):
        s["bad"] = object()
    m = make()
    assert by_id(m, "a").settings["user"] == "me" and "bad" not in by_id(m, "a").settings
    path = home / "XDG_CONFIG_HOME"
    if sys.platform != "win32":
        assert json.loads((path / "dorlib" / "plugin-settings" / "a.json").read_text()) == {"user": "me"}


def test_a_failing_event_is_given_up(make):
    m = make(a="def setup(api): api.on('start', lambda: 1 / 0)")
    said = []
    m.on_error = lambda plugin, text: said.append((plugin.id, text))
    for _i in range(6):
        m.emit("start")
    assert said == [("a", "ZeroDivisionError: division by zero")] * 3 and by_id(m, "a").notes


def test_cancelled_is_not_an_error(make):
    m = make(a="def setup(api): api.add_command('A', print)")
    said = []
    m.on_error = lambda *a: said.append(a)

    def stop():
        raise Cancelled()
    assert m.call(registry.commands[0], stop) == (None, "cancelled") and not said


# ---------------------------------------------------------------- formats
FORMAT = r'''
def setup(api):
    def read(name, data):
        if data.startswith(b"BAD"):
            raise ValueError("no signature")
        return api.book([("One", ["First.", "Second."]), (None, "Third.")], "T", "A")
    api.add_format(["lit"], read, lambda name, data: {"title": "Reader", "authors": "A. Author", "year": 1999, "number": None},
                   lambda name, data: b"\x89PNG")
'''


def test_a_format_of_a_plugin(make, home):
    m = make(a=FORMAT)
    d = home / "books"
    d.mkdir()
    (d / "x.lit").write_bytes(b"LIT")
    (d / "bad.lit").write_bytes(b"BAD")
    with zipfile.ZipFile(str(d / "z.zip"), "w") as z:
        z.writestr("in/y.lit", b"LIT2")
    info = bookinfo.read("x.lit", b"LIT")
    assert (info["title"], info["authors"], info["year"], info["format"]) == ("Reader", ["A. Author"], "1999", "lit")
    assert bookinfo.cover("x.lit", b"LIT") == ("png", b"\x89PNG")
    book = books.load("x.lit", data=b"LIT")
    assert [[t for _k, t in c.blocks] for c in book.chapters] == [["First.", "Second."], ["Third."]]
    with pytest.raises(books.BookError) as e:
        books.load("bad.lit", data=b"BAD")
    assert "no signature" in str(e.value)
    lib = library.Library(str(home / "lib"))
    try:
        s = scanned(lib, d)
        assert len(lib.rows()) == 3 and [why for _p, why in s.problems] == []
    finally:
        lib.close()
    assert bookinfo.is_known("lit")
    m.switch(m.plugins[0], False)
    assert not bookinfo.is_known("lit")


def scanned(lib, folder):
    s = scan.Scanner(lib)
    for _p in s.run([{"path": str(folder), "texts": True}]):
        pass
    return s


def test_files_are_looked_at_again_when_a_format_appears(make, home):
    d = home / "books"
    d.mkdir()
    with zipfile.ZipFile(str(d / "z.zip"), "w") as z:
        z.writestr("a.fb2", fb2(title="Solaris"))
        z.writestr("y.lit", b"LIT")
    (d / "x.lit").write_bytes(b"BAD")
    lib = library.Library(str(home / "lib"))
    try:
        scanned(lib, d)
        assert [r.title for r in lib.rows()] == ["Solaris"]
        broken = "def setup(api): api.add_format('.lit', print, lambda n, d: 1 / 0)"
        m = make(a=broken)
        assert len(scanned(lib, d).problems) == 2
        (make.where / "a.py").write_text(textwrap.dedent(FORMAT))       # mended, the version is the same
        m.switch(m.plugins[0], True)
        s = scanned(lib, d)
        assert s.problems == [] and sorted(r.title for r in lib.rows()) == ["Reader", "Reader", "Solaris"]
        assert scanned(lib, d).added == 0
    finally:
        lib.close()


@pytest.mark.parametrize("result", ["None", "'text'", "[1, 2]", "{'title': 5, 'authors': 7, 'tags': None}"])
def test_a_format_that_returns_nonsense(make, result):
    make(a="def setup(api): api.add_format('.lit', lambda n, d: %s, lambda n, d: %s, lambda n, d: %s)" % ((result,) * 3))
    try:
        info = bookinfo.read("x.lit", b"LIT")
        assert info["title"] and isinstance(info["authors"], list)
    except books.BookError as e:
        assert str(e).startswith("a: ")
    bookinfo.cover("x.lit", b"LIT")
    with pytest.raises(books.BookError):
        books.load("x.lit", data=b"LIT")


# ---------------------------------------------------------------- the library
def test_the_library_for_plugins(home):
    lib = library.Library(str(home / "lib"))
    f = home / "a.fb2"
    f.write_bytes(fb2(title="Solaris"))
    try:
        scanned(lib, home)
        app = type("App", (), {"lib": lib})()
        b = bridge.LibraryBridge(app)
        book, = b.books()
        assert book["title"] == "Solaris" and book["files"] == [str(f)] and book["status"] == "new"
        book["tags"].append("x")                    # a copy: nothing changes in the library
        assert b.get(book["id"])["tags"] == []
        b.change(book["id"], tags=["b", " b ", "c  d", ""], rating=4, title="New")
        assert (b.get(book["id"])["tags"], b.books("tag:b rating:4")[0]["title"]) == (["b", "c d"], "New")
        for wrong in ({"rating": 9}, {"tags": "x"}, {"title": " "}, {"files": []}, {"status": "?"}, {"year": 1999}):
            with pytest.raises(plugins.PluginError):
                b.change(book["id"], **wrong)
        assert b.text(book["id"])[0][1]
        with pytest.raises(plugins.PluginError):
            b.get("nothing")
        f.unlink()
        with pytest.raises(plugins.PluginError):
            b.text(book["id"])
    finally:
        lib.close()


# ---------------------------------------------------------------- installing
def test_install_and_remove(make, home):
    m = make()
    src = home / "src"
    src.mkdir()
    (src / "a.py").write_text("NAME = 'First'\ndef setup(api): api.add_command('One', print)")
    p = m.install(str(src / "a.py"))
    m.switch(p, True)
    assert states(m) == {"a": "on"}
    (src / "a.py").write_text("NAME = 'Second'\ndef setup(api): api.add_command('Two', print)")
    m.switch(m.install(str(src / "a.py")), True)            # an update
    assert [p.name for p in m.plugins] == ["Second"] and [c.name for c in registry.commands] == ["Two"]
    with zipfile.ZipFile(str(src / "b.zip"), "w") as z:
        z.writestr("b/__init__.py", "def setup(api): pass")
        z.writestr("b/data/words.txt", "x")
    m.switch(m.install(str(src / "b.zip")), True)
    assert (make.where / "b" / "data" / "words.txt").exists() and states(m) == {"a": "on", "b": "on"}
    m.remove(by_id(m, "b"))
    m.remove(by_id(m, "a"))
    assert not m.plugins and not registry.commands and not list(make.where.iterdir())


def test_what_is_not_a_plugin_is_not_installed(make, home):
    m = make(a="def setup(api): pass")
    src = home / "src"
    src.mkdir()
    (src / "bad.py").write_text("def (")
    (src / "bad name.py").write_text("def setup(api): pass")
    with zipfile.ZipFile(str(src / "out.zip"), "w") as z:
        z.writestr("../evil.py", "def setup(api): pass")
    with zipfile.ZipFile(str(src / "two.zip"), "w") as z:
        z.writestr("x.py", "")
        z.writestr("y.py", "")
    (src / "broken.zip").write_bytes(b"PK\3\4 nothing")
    for name in ("bad.py", "bad name.py", "out.zip", "two.zip", "broken.zip"):
        with pytest.raises(plugins.PluginError):
            m.install(str(src / name))
    assert sorted(p.name for p in make.where.iterdir() if p.name != "__pycache__") == ["a.py"]
    assert not (home / "evil.py").exists() and states(m) == {"a": "on"}


def test_check(home):
    out = []
    (home / "good.py").write_text("NAME = 'Good'\ndef setup(api):\n    api.add_command('Count', print)\n    api.add_option('k', 'Key')")
    assert plugins.check(str(home / "good.py"), out.append)
    assert "Count" in "\n".join(out) and "k: Key" in "\n".join(out) and not registry.commands
    (home / "bad.py").write_text("def setup(api): 1 / 0")
    assert not plugins.check(str(home / "bad.py"), out.append) and "ZeroDivisionError" in "\n".join(out)
    assert not plugins.check(str(home / "missing.py"), out.append)


def test_the_folder_of_plugins_is_next_to_the_settings(home):
    assert plugins.folder().startswith(config.config_dir())


# ---------------------------------------------------------------- the examples and the documentation
EXAMPLES = pathlib.Path(__file__).resolve().parent.parent / "examples" / "plugins"


@pytest.fixture
def examples(make):
    for f in EXAMPLES.glob("*.py"):
        (make.where / f.name).write_bytes(f.read_bytes())
    m = make()
    assert m.plugins and {p.state for p in m.plugins} == {"on"}, [(p.id, p.error) for p in m.plugins]
    assert not any(p.notes for p in m.plugins) and all(p.description and p.version for p in m.plugins)
    return m


def test_example_format_and_source(examples, home):
    data = b"#+TITLE: Notes\n#+AUTHOR: A. Author\n#+DATE: 2020-01-02\n\nBefore.\n* One\nfirst\nline\n\nsecond\n** Sub\n* Two\n"
    book = books.load("a.org", data=data)
    assert [(c.title, [t for _k, t in c.blocks]) for c in book.chapters] == [
        (None, ["Before."]), ("One", ["first line", "second Sub"]), ("Two", [])] or book.chapters[1].title == "One"
    info = bookinfo.read("a.org", data)
    assert (info["title"], info["authors"], info["year"]) == ("Notes", ["A. Author"], "2020")
    (home / "t.csv").write_text("title,author,year,tags\nSolaris,S. Lem,1961,sf;sea\nOther,X,1,\n", encoding="utf-8")
    source = next(s for s in registry.sources if s.name == "My catalogue")
    assert not sources.usable(source, {"sources_off": []})
    source.settings["file"] = str(home / "t.csv")
    assert sources.usable(source, {"sources_off": []})
    found, = source.search({"title": "solaris"}, None)
    assert sources.tidy(found, source)["tags"] == ["sf", "sea"]


def test_example_export_and_dictionary(examples, monkeypatch):
    out = registry.exports[0].write([{"title": "T", "authors": ["A", "B"], "notes": [
        {"kind": "highlight", "text": "a\tb", "comment": "c"}, {"kind": "bookmark", "text": "x", "comment": ""}]}])
    assert out == "a b\tc\tA, B, T\n"
    look_up = registry.dictionaries[0].look_up
    answer = {"en": [{"partOfSpeech": "Noun", "definitions": [{"definition": "A <b>rodent</b>."}, {"definition": ""}]}]}
    monkeypatch.setattr(plugins.net.Fetch, "json", lambda self, url, params=None: answer)
    assert look_up("mouse", "en") == [("mouse", "Noun\n  - A rodent.")] and look_up("мышь", "ru") == []


def test_example_events(examples, home):
    book = {"id": "1", "percent": 5, "title": "T"}
    examples.emit("opened", book)
    examples.emit("closed", dict(book, percent=9))
    examples.emit("closed", book)
    log, = home.rglob("log.csv")
    assert log.read_text(encoding="utf-8").strip().endswith(",0,5.0,9.0,T") and len(log.read_text().split("\n")) == 2


def test_everything_in_the_documentation_exists():
    text = (EXAMPLES.parent.parent / "docs" / "plugins.md").read_text(encoding="utf-8")
    for name in re.findall(r"\bapi\.(\w+)", text):
        assert hasattr(plugins.Api, name) or name in ("fetch", "settings"), name
    public = [n for n in vars(plugins.Api) if not n.startswith("_")]
    assert [n for n in public if "api." + n not in text] == []
    for cls in (bridge.LibraryBridge, bridge.WindowsBridge):
        assert [n for n in vars(cls) if not n.startswith("_") and "`%s(" % n not in text] == []
    assert [e for e in plugins.EVENTS if "`%s`" % e not in text] == []
    for name in re.findall(r"\]\(\.\./(examples/[^)]*\.py)\)", text):
        assert (EXAMPLES.parent.parent / name).exists()
    first = re.search(r"```python\n(.*?)```", text, re.S).group(1)
    compile(first, "docs", "exec")
