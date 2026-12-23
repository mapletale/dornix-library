import pytest

from dorlib.library import Row, categories, filter_rows


def row(id, title, authors="", tags="", genres="", series="", year="", rating=0, status="new", lang="", percent=0):
    search = "\n".join((title, authors, series, tags, genres)).casefold().replace("ё", "е")
    return Row(id, title, authors, authors, series, "", year, "epub", percent, status, rating, "", "", 0, 0,
               search, tags, genres, lang, "", "", "", "", 0, "", 0, 0, "")


ROWS = [
    row("war", "War and Peace", "Leo Tolstoy", "classic\nto read", "War prose", year="1869", rating=5, lang="en"),
    row("sol", "Солярис", "Станислав Лем", "sf", year="1961", rating=4, status="finished", lang="ru"),
    row("omen", "Good Omens", "Terry Pratchett, Neil Gaiman", "fantasy\nhumor", year="1990", percent=40),
    row("dune", "Dune: Messiah", "Frank Herbert", "sf\nclassic", series="Dune"),
    row("elka", "Ёлка", "Михаил Зощенко"),
]


@pytest.mark.parametrize("query,found", [
    ("", "war sol omen dune elka"),
    ("war", "war"), ("peace tolstoy", "war"), ('"and peace"', "war"), ("елка", "elka"), ("ЁЛКА", "elka"),
    ("dune: mess", "dune"),                 # an unknown field name is ordinary text
    ("tag:sf", "sol dune"), ("tag:cla", "war dune"), ('tag:"=war prose"', "war"), ("tag:=cla", ""),
    ("tag:sf tag:classic", "dune"), ("tag:sf OR tag:fantasy", "sol omen dune"),
    ("(tag:sf OR tag:fantasy) -status:finished", "omen dune"), ("NOT tag:sf", "war omen elka"),
    ("tag:none", "elka"), ("-tag:any", "elka"), ("series:any", "dune"),
    ("rating:>=4", "war sol"), ("rating:5", "war"), ("rating:none", "omen dune elka"),
    ("year:1900..1970", "sol"), ("year:<1900", "war"), ("year:1961..", "sol omen"),
    ("read:>0", "omen"), ('author:"=Neil Gaiman"', "omen"), ("author:лем", "sol"), ("lang:ru", "sol"),
    # half-typed queries do not limit the list and never fail
    ("tag:", "war sol omen dune elka"), ("(", "war sol omen dune elka"), (")", "war sol omen dune elka"),
    ("(tag:sf", "sol dune"), ("tag:sf OR", "sol dune"), ('tag:"sf', "sol dune"), ("rating:>", "war sol omen dune elka"),
    ("NOT", "war sol omen dune elka"), ("- war", ""), ("tag:sf)", "sol dune"), ('"', "war sol omen dune elka"),
])
def test_query(query, found):
    assert [r.id for r in filter_rows(ROWS, query)] == found.split()


def test_categories():
    cats = categories(ROWS)
    assert [(v, n) for v, n, _q in cats["tags"]] == [("classic", 2), ("fantasy", 1), ("humor", 1), ("sf", 2),
                                                     ("to read", 1)]
    for found in cats.values():
        for value, n, query in found:
            assert len(filter_rows(ROWS, query)) == n, (value, query)


def test_values_with_commas_and_quotation_marks():
    from dorlib.query import quote
    rows = [row("a", "A", 'Martin Luther King, Jr., Philip "Phil" Dick'), row("b", "B", "King, Stephen")]
    for name, found in (("Martin Luther King, Jr.", "a"), ('Philip "Phil" Dick', "a"), ("King, Stephen", "b"), ("King", "b")):
        assert [r.id for r in filter_rows(rows, quote("author", name))] == found.split(), name


def test_links_of_a_card_find_the_card(tmp_path):
    from dorlib import ai, layout, library
    lib = library.Library(str(tmp_path / "lib"))
    info = {"title": "T", "authors": ["A, Jr.", "B"], "sort": [], "genres": ["sci-fi"], "series": 'The "S"', "year": "c. 1961",
            "lang": "en", "publisher": "Faber & Faber", "number": "", "isbn": "", "annotation": "", "format": "fb2", "drm": False}
    rec = library.new_record(info, "0" * 64, 1, library.location(str(tmp_path / "x.fb2"), "", 1, 1))
    rec.update(tags=["to read"], rating=4, status="paused", assessment=ai.new({"score": 7, "fame": 3, "age": 0}))
    lib.save(rec)
    seen = 0
    for field in ("authors", "genres", "series", "year", "lang", "publisher", "tags", "rating", "status", "format", "ai"):
        for text, query in layout.links(rec, field):
            assert text and len(filter_rows(lib.rows(), query)) == 1, query
            seen += 1
    assert seen == 14
    lib.close()
