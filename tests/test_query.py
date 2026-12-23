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
