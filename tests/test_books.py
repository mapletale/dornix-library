"""Reading mode: book formats and page layout."""

import io
import zipfile

import pytest

from dorlib import anchors, books
from dorlib.reader import Reader, layout, paginate, TITLE_PAGE
from dorlib.textutil import display_width

LONG = ("Мы стояли в местечке. Жизнь армейского офицера известна. Утром ученье, манеж; "
        "обед у полкового командира или в трактире; вечером пунш и карты. ") * 3

FB2 = """<?xml version="1.0" encoding="windows-1251"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink">
 <description><title-info>
  <author><first-name>Александр</first-name><last-name>Пушкин</last-name></author>
  <book-title>Повести</book-title>
  <coverpage><image l:href="#cover.jpg"/></coverpage>
 </title-info></description>
 <body>
  <title><p>Александр Пушкин</p><p>Повести</p></title>
  <epigraph><p>Эпиграф к книге.</p><text-author>Автор эпиграфа</text-author></epigraph>
  <section><title><p>Выстрел</p></title>
   <section><title><p>Глава I</p></title>
    <p>%(long)s</p>
    <image l:href="#pic1.png"/>
    <empty-line/><empty-line/><empty-line/>
    <p>Второй абзац со сноской<a l:href="#n1" type="note">1</a>.</p>
    <subtitle>* * *</subtitle>
    <p><image l:href="#pic2.png"/></p>
    <poem><stanza><v>На берегу пустынных волн</v><v>Стоял он, дум великих полн</v></stanza>
          <stanza><v>И вдаль глядел.</v></stanza></poem>
   </section>
   <section><title><p>Глава II</p></title><p>Короткая глава.</p></section>
  </section>
  <section><title><p>Метель</p></title><p>Текст &amp; метели.</p></section>
 </body>
 <body name="notes"><section id="n1"><title><p>1</p></title><p>Текст сноски.</p></section></body>
 <binary id="pic1.png" content-type="image/png">iVBORw0KGgo=</binary>
</FictionBook>
""" % {"long": LONG}


def zbytes(files):
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return bio.getvalue()


def all_text(book):
    return "\n".join([c.title or "" for c in book.chapters] +
                     [t for c in book.chapters for _k, t in c.blocks])


def test_fb2_cp1251_structure():
    b = books.load("book.fb2", data=FB2.encode("cp1251"))
    assert b.title == "Повести" and b.author == "Александр Пушкин"
    titles = [c.title for c in b.chapters]
    assert titles[-3:] == ["Выстрел", "Метель", "Notes"]
    shot = b.chapters[titles.index("Выстрел")]
    kinds = [k for k, _t in shot.blocks]
    assert ("h", "Глава I") in shot.blocks and ("h", "Глава II") in shot.blocks
    assert "sep" in kinds
    assert ("v", "    На берегу пустынных волн") in shot.blocks
    assert any(t == "Второй абзац со сноской[1]." for _k, t in shot.blocks)
    assert b.chapters[-1].blocks == [("p", "1. Текст сноски.")]
    assert b.chapters[0].blocks[:2] == [("q", "Эпиграф к книге."), ("a", "Автор эпиграфа")]
    assert "Текст & метели." in all_text(b)
    # pictures and empty lines leave no holes: never two breaks in a row
    for c in b.chapters:
        for (k1, _a), (k2, _b) in zip(c.blocks, c.blocks[1:]):
            assert not (k1 in ("gap", "sep") and k2 in ("gap", "sep")), c.blocks


def test_fb2_zip_and_lying_encoding():
    data = FB2.encode("utf-8")      # says windows-1251, really UTF-8
    b = books.load("book.fb2.zip", data=zbytes({"book.fb2": data}))
    assert b.title == "Повести"
    assert "Короткая глава." in all_text(b)


def test_fb2_broken_xml_is_still_read():
    bad = FB2.replace("Текст &amp; метели.", "Текст & метели &nbsp;и &custom; ещё.")
    b = books.load("bad.fb2", data=bad.encode("cp1251"))
    assert "Текст & метели" in all_text(b)


EPUB_FILES = {
    "mimetype": "application/epub+zip",
    "META-INF/container.xml": """<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
      <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>""",
    "OEBPS/content.opf": """<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">
      <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>The Tale</dc:title><dc:creator>A. Writer</dc:creator></metadata>
      <manifest><item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>
        <item id="c1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
        <item id="c2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>
        <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
        <item id="img" href="img/a.jpg" media-type="image/jpeg"/></manifest>
      <spine><itemref idref="cover"/><itemref idref="c1"/><itemref idref="c2"/></spine></package>""",
    "OEBPS/nav.xhtml": """<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>
      <nav epub:type="toc"><ol><li><a href="text/ch1.xhtml">Chapter One</a></li>
      <li><a href="text/ch2.xhtml#part2">Chapter Two</a></li></ol></nav></body></html>""",
    "OEBPS/cover.xhtml": """<html><body><div><img src="img/a.jpg" alt="cover"/></div></body></html>""",
    "OEBPS/text/ch1.xhtml": """<html><head><title>x</title><style>p{}</style></head><body>
      <h1>Chapter One</h1><p>It was a <i>dark</i> and stormy&nbsp;night<sup><a href="#fn1">1</a></sup>.</p>
      <div class="pic"><img src="../img/a.jpg"/></div><p></p><p>
      Second    paragraph
      spans lines.</p><p class="poem">Line one<br/>Line two<br/>Line three</p><hr/>
      <blockquote><p>A quote.</p></blockquote></body></html>""",
    "OEBPS/text/ch2.xhtml": """<html><body><p>Before the part.</p><section id="part2"><h2>Chapter Two</h2>
      <p>Text of two.</p><h2>Chapter Three</h2><p>Text of three.</p></section></body></html>""",
}


def test_epub_spine_toc_and_cleanup():
    b = books.load("tale.epub", data=zbytes(EPUB_FILES))
    assert (b.title, b.author) == ("The Tale", "A. Writer")
    titles = [c.title for c in b.chapters]
    assert titles == ["Chapter One", "Chapter Two", "Chapter Three"], titles
    one = b.chapters[0].blocks
    assert one[0] == ("p", "It was a dark and stormy\u00a0night[1].")
    assert ("p", "Second paragraph spans lines.") in one
    assert ("v", "  Line one") in one and ("v", "  Line three") in one
    assert ("q", "A quote.") in one and ("sep", "") in one
    # the text before the anchor of chapter two stays at the end of chapter one
    assert ("p", "Before the part.") in one
    assert "cover" not in all_text(b)


DOCX_DOC = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Part one</w:t></w:r></w:p>
<w:p><w:r><w:t xml:space="preserve">Hello </w:t></w:r><w:r><w:t>world.</w:t></w:r></w:p>
<w:p><w:r><w:drawing/></w:r></w:p>
<w:p><w:r><w:t>Roses are red</w:t><w:br/><w:t>violets are blue</w:t></w:r></w:p>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Part two</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>a</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>b</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""
DOCX_STYLES = """<?xml version="1.0"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:style w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>"""


def test_docx():
    b = books.load("d.docx", data=zbytes({"word/document.xml": DOCX_DOC, "word/styles.xml": DOCX_STYLES}))
    assert [c.title for c in b.chapters] == ["Part one", "Part two"]
    assert b.chapters[0].blocks[0] == ("p", "Hello world.")
    assert ("v", "  Roses are red") in b.chapters[0].blocks
    assert b.chapters[1].blocks == [("p", "a | b")]


ODT = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0">
<office:body><office:text>
<text:h text:outline-level="1">Глава</text:h>
<text:p>Слово<text:s text:c="2"/>и <text:span>ещё</text:span><text:note><text:note-citation>1</text:note-citation><text:note-body><text:p>сноска</text:p></text:note-body></text:note>.</text:p>
<text:p><draw:frame><draw:image/></draw:frame></text:p>
<text:list><text:list-item><text:p>Пункт</text:p></text:list-item></text:list>
</office:text></office:body></office:document-content>"""


def test_odt():
    b = books.load("d.odt", data=zbytes({"content.xml": ODT}))
    assert b.chapters[0].title == "Глава"
    assert b.chapters[0].blocks == [("p", "Слово и ещё[1]."), ("p", "Пункт")]


def test_txt_hard_wrapped_cp1251():
    import textwrap
    paras = [LONG, "Второй абзац. " * 12, "Третий абзац по-\nобыкновенному. " * 6]
    out = ["ВЫСТРЕЛ", "", "Глава I", ""]
    for p in paras:
        out += textwrap.wrap(p, 66, initial_indent="     ")
    out += ["", "Глава II", ""] + textwrap.wrap(LONG, 66, initial_indent="     ")
    b = books.load("book.txt", data="\r\n".join(out).encode("cp1251"))
    assert [c.title for c in b.chapters] == ["ВЫСТРЕЛ", "Глава II"]
    blocks = b.chapters[0].blocks
    assert blocks[0] == ("h", "Глава I")
    assert [k for k, _t in blocks] == ["h", "p", "p", "p"]
    assert blocks[1][1] == LONG.strip()


def test_txt_one_line_per_paragraph_and_verse():
    text = "Глава 1\n\n" + "\n".join([LONG] * 3) + "\n\n* * *\n\n" + LONG
    b = books.load("a.txt", data=text.encode("utf-8"))
    assert b.chapters[0].title == "Глава 1"
    assert [k for k, _t in b.chapters[0].blocks] == ["p", "p", "p", "sep", "p"]


def test_markdown():
    md = ("# Book\n\nIntro *text* with [a link](http://x) and ![pic](a.png).\n\n"
          "## One\n\n- item **bold**\n- item two\n\n> quoted\n\n---\n\n## Two\n\n```\ncode\n```\n")
    b = books.load("r.md", data=md.encode())
    assert b.title == "Book"
    assert [c.title for c in b.chapters] == [None, "One", "Two"]
    assert b.chapters[0].blocks == [("p", "Intro text with a link and .")]
    assert ("p", "\u2022 item bold") in b.chapters[1].blocks
    assert ("q", "quoted") in b.chapters[1].blocks
    assert ("v", "    code") in b.chapters[2].blocks


def test_html():
    h = "<html><head><title>T</title><script>var x</script></head><body><h1>A</h1><p>one</p><h1>B</h1><p>two</p></body></html>"
    b = books.load("p.html", data=h.encode())
    assert b.title == "T" and [c.title for c in b.chapters] == ["A", "B"]


def test_not_a_book():
    with pytest.raises(books.BookError):
        books.load("x.epub", data=b"PK\x03\x04garbage")
    with pytest.raises(books.BookError):
        books.load("e.txt", data=b"\n\n  \n")


# ---------------------------------------------------------------- layout
def source(book, e):
    ch = book.chapters[e.ci]
    return ch.title if e.bi == -1 else ch.blocks[e.bi][1]


@pytest.mark.parametrize("width,height", [(30, 10), (63, 32), (12, 3)])
def test_layout_and_pages(width, height):
    b = books.load("book.fb2", data=FB2.encode("cp1251"))
    entries = layout(b, width)
    pages = paginate(entries, height)
    for e in entries:
        assert e.x + display_width(e.text) <= max(width, 10), e
    seen = set()
    for a, z in pages:
        assert z - a <= height
        assert a == z or entries[a].style != "blank", "page starts with a blank line"
        assert z == a or entries[z - 1].style != "blank"
        seen.update(range(a, z))
        for e1, e2 in zip(entries[a:z], entries[a + 1:z]):
            assert not (e1.style == "blank" and e2.style == "blank")
    text = [entries[i] for i in seen if entries[i].style != "blank"]
    assert len(text) == sum(1 for e in entries if e.style != "blank")      # nothing lost
    starts = {a for a, _z in pages}
    for ci, ch in enumerate(b.chapters):
        if ch.title:
            assert next(i for i, e in enumerate(entries) if e.ci == ci) in starts
    assert entries[0].ci == TITLE_PAGE


CJK = "\u65e5\u672c\u8a9e\u306e\u6587\u7ae0 " * 9 + "e\u0301t\u00e9 " * 20 + "x" * 200


@pytest.mark.parametrize("justify", [False, True])
@pytest.mark.parametrize("width", [10, 24, 41, 66, 120])
def test_every_word_knows_its_place_in_the_source(width, justify):
    """The base of highlights and corrections: positions do not depend on the layout."""
    fb2 = books.load("book.fb2", data=FB2.encode("cp1251"))
    other = books.load("a.txt", data=(LONG + "\n" + CJK).encode())
    for book in (fb2, other):
        covered = {}
        for e in layout(book, width, justify):
            if e.style in ("blank", "sep") or e.ci == TITLE_PAGE:
                continue
            src = source(book, e)
            line = " " * e.x + e.text
            for x, pos, word in e.words():
                assert src[pos:pos + len(word)] == word
                assert display_width(line[:line.index(word)]) <= x
                covered.setdefault((e.ci, e.bi), set()).update(range(pos, pos + len(word)))
        for ci, ch in enumerate(book.chapters):
            for bi, (kind, text) in enumerate(ch.blocks):
                want = {i for i, c in enumerate(text) if not c.isspace()}
                assert covered.get((ci, bi), set()) == want, (kind, text[:40])


def test_drawn_columns_match_words():
    b = books.load("a.txt", data=(LONG * 2).encode())
    for e in layout(b, 40, justify=True):
        line = " " * e.x + e.text
        for x, _pos, word in e.words():
            assert line[x:x + len(word)] == word


def test_justify_keeps_width():
    b = books.load("a.txt", data=(LONG * 2).encode())
    lines = [e for e in layout(b, 40, justify=True) if e.style == "text"]
    assert all(e.x + len(e.text) <= 40 for e in lines)
    assert sum(1 for e in lines if e.x + len(e.text) == 40) >= len(lines) // 2


# ---------------------------------------------------------------- places
def test_place_survives_changes_of_the_text():
    b = books.load("book.fb2", data=FB2.encode("cp1251"))
    ci = [c.title for c in b.chapters].index("\u041c\u0435\u0442\u0435\u043b\u044c")
    a = anchors.make(b, ci, 0, 8)
    assert a["exact"].startswith("\u043c\u0435\u0442\u0435\u043b\u0438")
    assert anchors.resolve(b, a) == (ci, 0, 8)
    b.chapters[ci].blocks.insert(0, ("p", "A new paragraph."))
    b.chapters.insert(0, books.Chapter("New", [("p", "text")]))
    assert anchors.resolve(b, a) == (ci + 1, 1, 8)
    b.chapters[ci + 1].blocks[1] = ("p", "something else")
    assert anchors.resolve(b, a) is None


def test_place_prefers_the_same_context():
    b = books.Book("t", "", [books.Chapter(None, [("p", "one yes two"), ("p", "three yes four")])])
    a = anchors.make(b, 0, 1, 6, 9)
    b.chapters[0].blocks.insert(0, ("p", "zero yes nought"))
    assert anchors.resolve(b, a) == (0, 2, 6)


def test_page_stays_when_the_window_changes():
    class UI:
        app = None
    r = Reader(UI(), books.load("a.txt", data=(LONG * 60).encode()), cfg={})
    r._relayout(24, 80)
    r._turn(7)
    first, page = r.pos, r.page
    for size in ((50, 200), (10, 30), (30, 61)):
        r._relayout(*size)
        a, b = r.pages[r.page][0], r.pages[min(len(r.pages) - 1, r.page + r.two)][1]
        assert r._keys[a] <= first < r._keys[b]
    r._relayout(24, 80)
    assert (r.pos, r.page) == (first, page)
    place = r.place()
    assert Reader(UI(), r.book, place).pos == first


@pytest.mark.parametrize("codec", ["cp1251", "koi8_r", "cp866", "utf-8", "utf-16"])
def test_old_russian_encodings(codec):
    b = books.load("a.txt", data=LONG.encode(codec))
    assert b.chapters[0].blocks[0][1] == LONG.strip()


def test_markdown_keeps_what_is_literal():
    for text, plain in [
            ("a `<name>@<version>` b", "a <name>@<version> b"), ("``a`b`` and `*x*`", "a`b and *x*"),
            ("\\<commit\\> \\*not\\* \\\\", "<commit> *not* \\"), ("`&lt;` &lt;b&gt;", "&lt; <b>"),
            ("[Fix#1][Patch by B] z", "[Fix#1][Patch by B] z"), ("1 < b and c > 2", "1 < b and c > 2"),
            ("see <http://x.org/a_b_c>", "see http://x.org/a_b_c"), ("x<br/>*it* <!-- no -->**y**", "x it y"),
            ("one ` two", "one ` two")]:
        assert [b[1] for b in books.load("x.md", ("# T\n\n" + text).encode()).chapters[0].blocks] == [plain]
    book = books.load("x.md", b"# T\n\n[text][A] and [b][]\n\n[a]: http://x.org 'Title'\n[B]: <y>\n\nend")
    assert [b[1] for b in book.chapters[0].blocks] == ["text and b", "end"]


# ---------------------------------------------------------------- nothing is lost
@pytest.mark.parametrize("empty", ["<title/>", '<script src="x.js"/>', "<style/>", '<SCRIPT src="x.js" />'])
def test_a_page_goes_on_after_an_empty_tag_in_its_head(empty):
    files = dict(EPUB_FILES)
    page = files["OEBPS/text/ch1.xhtml"]
    files["OEBPS/text/ch1.xhtml"] = page.replace("<title>x</title>", empty)
    assert files["OEBPS/text/ch1.xhtml"] != page
    whole, b = (books.load("tale.epub", data=zbytes(f)) for f in (EPUB_FILES, files))
    assert [(c.title, c.blocks) for c in b.chapters] == [(c.title, c.blocks) for c in whole.chapters]


def test_an_empty_tag_in_the_text_hides_nothing():
    b = books.load("p.html", data=b"<body><p>one</p><object data='x'/><p>two</p><svg><title/><path/></svg><p>three</p></body>")
    assert [t for _k, t in b.chapters[0].blocks] == ["one", "two", "three"]


def test_a_few_broken_bytes_do_not_close_an_fb2():
    data = FB2.replace("windows-1251", "utf-8").encode("utf-8")
    at = data.index("Короткая глава.".encode("utf-8"))
    b = books.load("a.fb2", data=data[:at] + b"\xd0 " + data[at:])
    assert "\ufffd Короткая глава." in all_text(b)
    assert len(b.chapters) == len(books.load("a.fb2", data=data).chapters)


def test_no_inner_marks_are_left_in_the_text():
    broken = "<FictionBook><body><section id='s'><title><p id='t'>One</p></title><p id='n'>Text <a href='#n'>1</a></p></body>"
    b = books.load("a.fb2", data=broken.encode())
    assert not any(books._MARK.search(t) for c in b.chapters for t in [c.title or ""] + [t for _k, t in c.blocks])
    assert b.links
    b = books.load("a.md", data=b"# Book[^1]\n\n## One\n\ntext\n\n[^1]: note\n")
    assert b.title == "Book[1]"
