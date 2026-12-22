"""Book files for the tests."""

import base64

from test_books import EPUB_FILES, FB2, LONG, zbytes

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def fb2(title="Повести", first="Александр", last="Пушкин", text="Короткий текст.", codec="cp1251", extra=""):
    name = {"cp1251": "windows-1251", "koi8_r": "koi8-r", "cp866": "cp866"}.get(codec, codec)
    return ("""<?xml version="1.0" encoding="%s"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink">
<description><title-info><genre>prose_classic</genre>
<author><first-name>%s</first-name><last-name>%s</last-name></author>
<book-title>%s</book-title><annotation><p>Об этой книге.</p><p>Ещё строка.</p></annotation>
<date value="1831-01-01">1831</date><coverpage><image l:href="#cover.png"/></coverpage><lang>ru</lang>
<sequence name="Повести Белкина" number="2"/></title-info>
<publish-info><publisher>Наука</publisher><year>1978</year><isbn>5-02-000000-1</isbn></publish-info>%s
</description><body><section><title><p>Глава 1</p></title><p>%s</p></section></body>
<binary id="cover.png" content-type="image/png">%s</binary></FictionBook>""" % (
        name, first, last, title, extra, text, base64.b64encode(PNG).decode())).encode(codec)


def epub(title="The Tale", drm=False, **meta):
    files = dict(EPUB_FILES)
    more = """<dc:language>en</dc:language><dc:publisher>House</dc:publisher><dc:date>2001-05-06</dc:date>
      <dc:identifier>urn:isbn:9780306406157</dc:identifier><dc:subject>Fairy tales</dc:subject>
      <dc:description>&lt;p&gt;About &lt;b&gt;it&lt;/b&gt;&lt;/p&gt;</dc:description>
      <meta name="calibre:series" content="Tales"/><meta name="calibre:series_index" content="3.0"/></metadata>"""
    opf = files["OEBPS/content.opf"].replace("The Tale", title).replace("</metadata>", more)
    files["OEBPS/content.opf"] = opf.replace('media-type="image/jpeg"', 'media-type="image/jpeg" properties="cover-image"')
    files["OEBPS/img/a.jpg"] = PNG
    if drm:
        files["META-INF/encryption.xml"] = (
            '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
            'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
            '<enc:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
            '</enc:EncryptedData></encryption>')
    return zbytes(files)


__all__ = ["PNG", "fb2", "epub", "FB2", "LONG", "zbytes"]
