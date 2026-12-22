"""Dictionaries: every format, damaged files, forms of words, the FreeDict catalogue."""

import gzip
import hashlib
import io
import os
import struct
import tarfile
import zipfile

import pytest

from dorlib import dictionaries, net, wordforms

ENTRIES = {"book": "книга", "go": "идти, ехать", "look up": "искать в словаре", "mouse": "мышь",
           "running": "бег", "run": "бежать", "Ice cream": "мороженое"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "LOCALAPPDATA", "APPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    return tmp_path


def stardict(d, name="eng-rus", entries=ENTRIES, types="m", packed=False, syn=(), wide=False, texts=None):
    index, data = b"", b""
    for w, t in sorted(entries.items()):
        raw = t if isinstance(t, bytes) else t.encode("utf-8")
        index += w.encode("utf-8") + b"\0" + struct.pack(">QI" if wide else ">II", len(data), len(raw))
        data += raw
    info = "StarDict's dict ifo file\nversion=2.4.2\nbookname=English - Russian\nwordcount=%d\nidxfilesize=%d\n" % (
        len(entries), len(index)) + ("sametypesequence=%s\n" % types if types else "") + ("idxoffsetbits=64\n" if wide else "")
    (d / (name + ".ifo")).write_bytes(info.encode("utf-8"))
    if packed:
        (d / (name + ".idx.gz")).write_bytes(gzip.compress(index))
        (d / (name + ".dict.dz")).write_bytes(gzip.compress(data))
    else:
        (d / (name + ".idx")).write_bytes(index)
        (d / (name + ".dict")).write_bytes(data)
    if syn:
        (d / (name + ".syn")).write_bytes(b"".join(w.encode("utf-8") + b"\0" + struct.pack(">I", i) for w, i in syn))
    return str(d / (name + ".ifo"))


def words(found):
    return [w for w, _t in found]


# ---------------------------------------------------------------- formats
@pytest.mark.parametrize("kw", [{}, {"packed": True}, {"wide": True}])
def test_stardict(tmp_path, kw):
    d = dictionaries.add(stardict(tmp_path, **kw))
    assert (d.name, d.source, d.target, d.words) == ("English - Russian", "en", "ru", 7)
    assert d.look_up("Book") == [("book", "книга")] and d.look_up("nothing") == []
    assert [x.name for x in dictionaries.installed()[0]] == ["English - Russian"]


def test_stardict_fields_and_synonyms(tmp_path):
    entries = {"a": b"tei\0mletter", "b": b"h<b>bold</b><ul><li>one<li>two &amp; three</ul>\0W\0\0\0\2xx" + b"mend"}
    d = dictionaries.add(stardict(tmp_path, entries=entries, types="", syn=[("alpha", 0)]))
    assert d.look_up("alpha") == [("alpha", "[ei]\nletter")]
    assert d.look_up("b") == [("b", "bold\n\u2022 one\n\u2022 two & three\nend")]


def test_articles_of_freedict():
    text = ('<div>/<font color="gray">a</font>/, /<font>b</font>/, /c/, /d/, /e/<br>\n<div><font class="grammar">verb</font></div>'
            '<ol><li><ol><li><div>go</div></li><li><div>start</div></li></ol><div>to move</div></li>'
            '<li><div>say &lt;x&gt;</div></li></ol></div>')
    assert dictionaries.plain(text, "h") == "/a/, /b/, /c/\nverb\n1. go, start\n   to move\n2. say <x>"
    assert dictionaries.plain("<ol><li>one", "h") == "one" and dictionaries.plain("</ol></li>a", "h") == "a"


def number(n):
    s = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    out = s[n % 64]
    while n >= 64:
        n //= 64
        out = s[n % 64] + out
    return out


def test_dictd(tmp_path):
    data, index = b"", []
    for w, t in [("00-database-short", "00-database-short\nEnglish-French"), ("house", "house /haus/ <n>\n1. maison\n   demeure"),
                 ("horse", "horse\ncheval")]:
        raw = t.encode("utf-8")
        index.append("%s\t%s\t%s" % (w, number(len(data)), number(len(raw))))
        data += raw
    (tmp_path / "eng-fra.index").write_text("\n".join(index))
    (tmp_path / "eng-fra.dict.dz").write_bytes(gzip.compress(data))
    d = dictionaries.add(str(tmp_path / "eng-fra.index"))
    assert (d.name, d.source, d.target, d.words) == ("English-French", "en", "fr", 2)
    assert d.look_up("houses") == [("house", "1. maison\n   demeure")] and d.look_up("horse")[0][1] == "cheval"


@pytest.mark.parametrize("codec", ["utf-16", "utf-8-sig", "utf-8"])
def test_dsl(tmp_path, codec):
    text = ('#NAME "Mine (En-Ru)"\n#INDEX_LANGUAGE "English"\n#CONTENTS_LANGUAGE "Russian"\n\n'
            "colo{u}(u)r\ncolouring\n\t[b]1.[/b] [trn]цвет[/trn] [s]x.wav[/s]\n\t[m2][ex]~ blind[/ex] <<shade>>[/m]\n"
            "a\\(b\\)\n\t\\[skob\\]\n")
    (tmp_path / "x.dsl").write_bytes(text.encode(codec))
    (tmp_path / "x_abrv.dsl").write_bytes(b"#NAME \"no\"\na\n\tb\n")
    d = dictionaries.add(str(tmp_path / "x.dsl"))
    assert (d.name, d.source, d.target) == ("Mine (En-Ru)", "en", "ru")
    assert "1. цвет" in d.look_up("color")[0][1] and "blind shade" in d.look_up("colour")[0][1]
    assert d.look_up("a(b)")[0][1] == "[skob]"


@pytest.mark.parametrize("ending", [".tar.xz", ".tar.bz2", ".tar.gz", ".zip"])
def test_archives(tmp_path, ending):
    src = tmp_path / "src"
    src.mkdir()
    stardict(src)
    path = str(tmp_path / ("x" + ending))
    if ending == ".zip":
        with zipfile.ZipFile(path, "w") as z:
            for f in src.iterdir():
                z.write(str(f), "../../" + f.name)          # a name that leads out is only a name
    else:
        with tarfile.open(path, "w:" + ending[5:]) as t:
            t.add(str(src), "../eng-rus")
    d = dictionaries.add(path)
    assert d.look_up("book") and not (tmp_path.parent / "eng-rus.ifo").exists()


def test_damaged_files_leave_nothing(tmp_path):
    good = stardict(tmp_path)
    cases = {"empty.ifo": b"", "text.ifo": b"hello", "a.dsl": b"hello", "b.index": b"a\t!\t?", "c.zip": b"PK", "d.tar.xz": b"xx",
             "alone.ifo": b"StarDict's dict ifo file\nbookname=x\n"}
    (tmp_path / "b.dict").write_bytes(b"")
    for name, data in cases.items():
        (tmp_path / name).write_bytes(data)
        with pytest.raises(dictionaries.DictError) as e:
            dictionaries.add(str(tmp_path / name))
        assert str(e.value)
    with open(good[:-4] + ".idx", "rb") as f:
        index = f.read()
    for cut in range(0, len(index), 7):                      # cut anywhere: a part of the words or a clear error
        (tmp_path / "eng-rus.idx").write_bytes(index[:cut])
        try:
            dictionaries.add(good)
        except dictionaries.DictError:
            pass
    assert all(n.endswith(".sqlite") for n in os.listdir(dictionaries.folder()))


def test_stopped_import_and_a_damaged_dictionary(tmp_path):
    with pytest.raises(net.Cancelled):
        dictionaries.add(stardict(tmp_path), lambda done, total: True)
    assert os.listdir(dictionaries.folder()) == []
    with open(os.path.join(dictionaries.folder(), "bad.sqlite"), "wb") as f:
        f.write(b"x" * 5000)
    dictionaries.add(stardict(tmp_path))
    good, bad = dictionaries.installed()
    assert len(good) == 1 and [n for n, _why in bad] == ["bad.sqlite"]


# ---------------------------------------------------------------- searching
def test_forms_of_words(tmp_path):
    d = dictionaries.add(stardict(tmp_path))
    assert words(d.look_up("books")) == ["book"] and words(d.look_up("went")) == ["go"]
    assert words(d.look_up("mice")) == ["mouse"] and words(d.look_up("ice  CREAM")) == ["Ice cream"]
    assert words(d.look_up("running")) == ["running", "run"]        # the word itself is first
    assert d.similar("boook")[0] == "book" and d.similar("zzz") == []


@pytest.mark.parametrize("lang, pairs", [
    ("en", "children:child better:good stopped:stop cities:city taken:take wolves:wolf making:make lying:lie"),
    ("ru", "книгами:книга пошёл:пойти людей:человек красивого:красивый читала:читать детьми:ребёнок столы:стол"),
    ("fr", "chevaux:cheval allait:aller belles:beau mangeons:manger yeux:œil finissait:finir était:être"),
])
def test_base_forms(lang, pairs):
    for pair in pairs.split():
        form, base = pair.split(":")
        assert wordforms.key(base) in list(wordforms.irregular(wordforms.key(form))) + list(
            wordforms.lemmas(wordforms.key(form), lang)), pair


# ---------------------------------------------------------------- FreeDict
def test_catalogue():
    class Fetch:
        answer = [
            {"name": "eng-rus", "headwords": "64670", "releases": [
                {"platform": "src", "URL": "https://x/src.tar.xz", "date": "2030-01-01"},
                {"platform": "stardict", "URL": "https://x/old.tar.xz", "date": "2020-01-01", "size": "1"},
                {"platform": "stardict", "URL": "https://x/new.tar.xz", "date": "2024-01-01", "size": "9", "checksum": "ab  x"}]},
            {"name": "swe-eng", "releases": []}, {"software": {}}, 5]

        def json(self, url):
            return self.answer
    d, = dictionaries.catalogue(Fetch())
    assert (d["id"], d["url"], d["size"], d["sha512"], d["words"]) == ("eng-rus", "https://x/new.tar.xz", 9, "ab", 64670)
    Fetch.answer = {"error": 1}
    with pytest.raises(net.NetError):
        dictionaries.catalogue(Fetch())


def test_download_is_checked(tmp_path, monkeypatch):
    data = b"x" * 200000

    class Answer(io.BytesIO):
        headers = {"Content-Length": str(len(data))}
    sent = {"body": data}
    monkeypatch.setattr(net.urllib.request, "urlopen", lambda req, timeout: Answer(sent["body"]))
    path = str(tmp_path / "f")
    f = net.Fetch()
    f.download("https://x/f", path, hashlib.sha512(data).hexdigest().upper())
    with open(path, "rb") as g:
        assert g.read() == data
    for bad in (dict(sha512="00"), dict(progress=lambda done, total: True)):
        with pytest.raises((net.NetError, net.Cancelled)):
            f.download("https://x/f", path, **bad)
        assert not os.path.exists(path)
    sent["body"] = data[:1000]
    with pytest.raises(net.NetError):
        f.download("https://x/f", path)
