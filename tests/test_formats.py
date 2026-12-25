"""Facts from the formats that have a card but no reader yet, and from calibre's metadata.opf."""

import io
import struct
import zlib

import pytest

from dorlib import bookinfo
from dorlib.books import BookError
from dorlib.library import Library
from dorlib.scan import Scanner
from samples import PNG, epub, fb2


def mobi(title="Гиперион", drm=0, **exth):
    records = b"".join(struct.pack(">II", kind, len(v) + 8) + v for kind, v in exth.pop("records", []))
    n = exth.pop("count", 0)
    name = title.encode("utf-8")
    head = bytearray(232)
    head[0:4] = b"MOBI"
    struct.pack_into(">I", head, 4, 232)
    struct.pack_into(">I", head, 12, 65001)
    struct.pack_into(">I", head, 92, 1)             # the first picture is record 1
    struct.pack_into(">I", head, 112, 0x40)
    ex = b"EXTH" + struct.pack(">II", 12 + len(records), n) + records
    struct.pack_into(">II", head, 68, 16 + 232 + len(ex), len(name))
    rec0 = struct.pack(">HHIHHHH", 1, 0, 0, 0, 4096, drm, 0) + bytes(head) + ex + name
    start = 78 + 16
    pdb = b"\0" * 60 + b"BOOKMOBI" + b"\0" * 8 + struct.pack(">H", 2)
    pdb += struct.pack(">II", start, 0) + struct.pack(">II", start + len(rec0), 0)
    return pdb + rec0 + PNG


def test_mobi():
    data = mobi(count=7, records=[
        (100, "Simmons, Dan".encode()), (101, b"Doubleday"), (103, b"<p>Seven pilgrims.</p>"),
        (104, b"9780385249492"), (105, b"Science Fiction; Classics"), (106, b"1989-05-26"), (201, b"\0\0\0\0")])
    i = bookinfo.read("x.azw3", data)
    assert (i["title"], i["authors"], i["sort"]) == ("Гиперион", ["Dan Simmons"], ["Simmons Dan"])
    assert (i["publisher"], i["isbn"], i["year"]) == ("Doubleday", "9780385249492", "1989")
    assert (i["genres"], i["annotation"], i["drm"]) == (["Science Fiction", "Classics"], "Seven pilgrims.", False)
    assert bookinfo.cover("x.mobi", data) == ("png", PNG)
    assert bookinfo.read("x.mobi", mobi(drm=2))["drm"]
    with pytest.raises(BookError):
        bookinfo.read("x.mobi", b"not a book at all" * 20)
    with pytest.raises(BookError):
        bookinfo.read("x.mobi", data[:300])


def test_pdf():
    plain = (b"%PDF-1.4\n1 0 obj\n<< /Title (War \\(and\\) Peace) /Author (Leo Tolstoy; A. Maude) "
             b"/Keywords (War, Classics) >>\nendobj\ntrailer << /Info 1 0 R >>")
    i = bookinfo.read("x.pdf", plain)
    assert (i["title"], i["authors"]) == ("War (and) Peace", ["Leo Tolstoy", "A. Maude"])
    assert i["genres"] == ["War", "Classics"]
    title = b"<FEFF" + "Мир".encode("utf-16-be").hex().encode() + b">"
    body = b"7 0 9 30 " + b"<< /Producer (x) >>".ljust(30) + b"<< /Title " + title + b" >>"
    packed = zlib.compress(body)
    new = b"%PDF-1.5\n3 0 obj\n<< /Type /ObjStm /N 2 /First 9 >>\nstream\n" + packed + \
        b"\nendstream\nendobj\n<< /Type /XRef /Info 9 0 R >>"
    assert bookinfo.read("x.pdf", new)["title"] == "Мир"
    xmp = (b"%PDF-1.4 <x:xmpmeta xmlns:x='adobe:ns:meta/' xmlns:dc='http://purl.org/dc/elements/1.1/' "
           b"xmlns:r='http://www.w3.org/1999/02/22-rdf-syntax-ns#'><dc:title><r:Alt><r:li>Walden</r:li></r:Alt>"
           b"</dc:title><dc:creator><r:Seq><r:li>H. D. Thoreau</r:li></r:Seq></dc:creator></x:xmpmeta>")
    i = bookinfo.read("x.pdf", xmp)
    assert (i["title"], i["authors"]) == ("Walden", ["H. D. Thoreau"])
    # a file made from a Word document has no real title
    word = b"%PDF-1.4\n1 0 obj << /Title (Microsoft Word - ch1.doc) >> endobj /Info 1 0 R"
    assert bookinfo.read("Lem - Solaris.pdf", word)["title"] == "Solaris"
    with pytest.raises(BookError):
        bookinfo.read("x.pdf", b"<html>")


def test_rtf_with_long_tables_before_the_facts():
    data = b"{\\rtf1\\ansi\\ansicpg1251{\\fonttbl" + b"{\\f1 Arial;}" * 20000 + b"}{\\info{\\title Far}{\\author Ann B}}}"
    i = bookinfo.read("x.rtf", data)
    assert (i["title"], i["authors"]) == ("Far", ["Ann B"])


def test_rtf_and_the_rest():
    i = bookinfo.read("x.rtf", b"{\\rtf1\\ansi\\ansicpg1251{\\info{\\title \\'cc\\'e8\\'f0}{\\author \\u1051?\\u1077?\\u1084?}}}")
    assert (i["title"], i["authors"]) == ("Мир", ["Лем"])
    assert bookinfo.read("Lem - Solaris.djvu", b"AT&TFORM....DJVM")["authors"] == ["Lem"]
    with pytest.raises(BookError):
        bookinfo.read("x.djvu", b"nothing")


OPF = """<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:opf="http://www.idpf.org/2007/opf"><dc:title>Hyperion</dc:title>
<dc:creator opf:file-as="Simmons, Dan" opf:role="aut">Dan Simmons</dc:creator><dc:language>eng</dc:language>
<dc:description>&lt;p&gt;Seven pilgrims.&lt;/p&gt;</dc:description>
<dc:subject>SF</dc:subject><dc:subject>Favourite</dc:subject><meta name="calibre:series" content="Hyperion Cantos"/>
<meta name="calibre:series_index" content="1.0"/><meta name="calibre:rating" content="8.0"/></metadata></package>"""


def test_calibre_library(tmp_path):
    book = tmp_path / "books" / "Dan Simmons" / "Hyperion (1)"
    book.mkdir(parents=True)
    (book / "Hyperion - Dan Simmons.epub").write_bytes(epub("Wrong title"))
    (book / "metadata.opf").write_text(OPF, encoding="utf-8")
    lib = Library(str(tmp_path / "data"))
    lib.set_folder(str(tmp_path / "books"))
    s = Scanner(lib)
    assert list(s.run()) and not s.problems
    row, = lib.rows()
    assert (row.title, row.sort, row.series, row.number) == ("Hyperion", "Simmons Dan", "Hyperion Cantos", "1")
    assert (row.tags, row.rating, row.lang) == ("SF\nFavourite", 4, "en")
    assert lib.get(row.id)["meta"]["annotation"] == "Seven pilgrims."
    lib.close()


def test_a_damaged_opf_does_no_harm(tmp_path):
    (tmp_path / "metadata.opf").write_text("<package><metadata>", encoding="utf-8")
    path = str(tmp_path / "x.fb2")
    assert bookinfo.sidecar(path, bookinfo.read(path, fb2()))["title"] == "Повести"


def test_what_converters_write_is_not_a_fact():
    i = bookinfo.read("x.epub", epub())
    i["authors"], i["sort"] = ["Unknown", "Debian <list@debian.org>"], ["Unknown", "Unknown"]
    i["annotation"], i["lang"] = "unknown", "rus"
    bookinfo._tidy(i)
    assert (i["authors"], i["sort"], i["annotation"], i["lang"]) == (["Debian"], ["Debian"], "", "ru")


def test_markdown_front_matter():
    i = bookinfo.read("x.md", b"---\ntitle: \"Walden\"\nauthor: H. D. Thoreau\ndate: 1854-08-09\n---\n# Economy\n")
    assert (i["title"], i["authors"], i["year"]) == ("Walden", ["H. D. Thoreau"], "1854")


def test_any_damage_is_a_book_error():
    """Whatever is wrong inside an archive, a scan goes on and the program stays open."""
    import zipfile
    from dorlib import bookinfo, books
    from samples import epub
    whole = epub()
    for method in (zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(whole)) as a, zipfile.ZipFile(out, "w", method) as b:
            for i in a.infolist():
                b.writestr(i.filename, a.read(i))
        data = out.getvalue()
        assert books.load("a.epub", data=data).damaged == 0
        for at in range(40, len(data) - 30, 23):
            bad = data[:at] + b"\xff" * 12 + data[at + 12:]
            for fn in (bookinfo.read, bookinfo.cover, lambda n, d: books.load(n, data=d)):
                try:
                    fn("a.epub", bad)
                except books.BookError as e:
                    assert str(e)


def test_a_cover_with_a_spoiled_end_is_shown():
    from dorlib import bookinfo
    data = fb2()
    at = data.index(b"</binary>")
    for cut in (1, 2, 3, 5):
        found = bookinfo.cover("a.fb2", data[:at - cut] + data[at:])
        assert found and found[0] == "png" and PNG.startswith(found[1][:-2])
    assert bookinfo.cover("a.fb2", data) == ("png", PNG)
