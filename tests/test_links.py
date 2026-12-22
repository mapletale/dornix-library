"""Footnotes and links: they are found, and the text is the same as without them."""

import pytest

from dorlib import books
from samples import zbytes
from test_books import EPUB_FILES, FB2

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def links(book):
    return {book.chapters[ci].blocks[bi][1][a:b] if bi >= 0 else book.chapters[ci].title[a:b]:
            where if isinstance(where, str) else books.note_text(book, where)
            for (ci, bi), found in book.links.items() for a, b, where in found}


def clean(book):
    texts = [t for ch in book.chapters for _k, t in ch.blocks] + [ch.title or "" for ch in book.chapters]
    return not any(books._MARK.search(t) for t in texts)


def test_fb2():
    b = books.load("a.fb2", FB2.encode("utf-8") if isinstance(FB2, str) else FB2)
    assert links(b) == {"[1]": ["1. Текст сноски."]} and clean(b)
    assert any("сноской[1]." in t for ch in b.chapters for _k, t in ch.blocks)


def test_epub_across_files():
    files = dict(EPUB_FILES)
    name, other = "OEBPS/text/ch1.xhtml", "OEBPS/text/ch2.xhtml"
    files[name] = files[name].replace("</body>", """<p>One<a id="r1" href="%s#n1"><sup>1</sup></a> and
      <a href="https://example.org/x">a site</a>, two <sup><a href="%s#n2"> 2 </a></sup>,
      see <a href="%s">the other chapter</a> or <a href="#nowhere">nothing</a>.</p></body>""" % (
        (other.rsplit("/", 1)[-1],) * 3))
    files[other] = files[other].replace("</body>", """<p id="n1"><a href="%s#r1">1</a> First note.</p><p>Goes on.</p>
      <aside id="n2"><p>Second note.</p></aside></body>""" % name.rsplit("/", 1)[-1])
    b = books.load("a.epub", zbytes(files))
    got = links(b)
    assert got["[1]"] == ["1 First note.", "Goes on."] and got["[2]"] == ["Second note."]
    assert got["a site"] == "https://example.org/x" and "nothing" not in got and got["the other chapter"]
    assert clean(b)
    assert any(t.startswith("One[1] and a site, two [2], see the other") for ch in b.chapters for _k, t in ch.blocks)
    assert b.chapters[-2].title == "Chapter Two"          # titles of the contents have no marks


def test_html_and_markdown():
    b = books.load("a.html", b"<body><h1>T</h1><p>Word<sup><a href='#f'>*</a></sup> end x<sup>10</sup></p>"
                             b"<p><a name='f'>*</a> The note</p></body>")
    assert links(b) == {"*": ["* The note"]} and clean(b)
    b = books.load("a.md", b"# A\n\nText[^1] and[^long]; [^none].\n\n[^1]: First *one*\ncontinued\n\n"
                           b"[^long]: Second\n\n    more\n\n# B\n\nEnd\n")
    assert links(b) == {"[1]": ["1. First one continued"], "[long]": ["long. Second", "more"]}
    assert [c.title for c in b.chapters] == ["A", "B", "Notes"] and clean(b)
    assert b.chapters[0].blocks[0][1] == "Text[1] and[long]; [^none]."


@pytest.mark.parametrize("part", ["footnote", "endnote"])
def test_docx(part):
    doc = "<w:document %s><w:body><w:p><w:r><w:t>Text</w:t><w:%sReference w:id='7'/><w:t>.</w:t></w:r></w:p></w:body></w:document>"
    note = "<w:%ss %s><w:%s w:id='7'><w:p><w:r><w:t>A note</w:t></w:r></w:p></w:%s></w:%ss>"
    b = books.load("a.docx", zbytes({"word/document.xml": doc % (W, part),
                                     "word/%ss.xml" % part: note % (part, W, part, part, part)}))
    assert b.chapters[0].blocks[0][1] == "Text[1]." and links(b) == {"[1]": ["1. A note"]} and clean(b)


def test_odt():
    from test_books import test_odt as sample
    assert sample
    text = ('<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
            'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text><text:p>Word<text:note>'
            '<text:note-citation>i</text:note-citation><text:note-body><text:p>A note</text:p></text:note-body>'
            '</text:note>.</text:p></office:text></office:body></office:document-content>')
    b = books.load("a.odt", zbytes({"content.xml": text}))
    assert b.chapters[0].blocks[0][1] == "Word[1]." and links(b) == {"[1]": ["1. A note"]}


def test_private_characters_of_the_book_stay():
    b = books.load("a.txt", "Text \U000F0000 and \U00100000.".encode("utf-8"))
    assert b.chapters[0].blocks[0][1] == "Text \U000F0000 and \U00100000."
