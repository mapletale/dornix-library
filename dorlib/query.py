"""The search language of the list, close to the one of calibre.

    tolstoy war                 both words, in any of the main fields
    "war and peace"             the exact phrase
    tag:history                 a tag or a genre that contains the word
    tag:"=War prose"            exactly this tag
    rating:>=4  year:1860..1870 numbers
    tag:none  series:any        the field is empty, is filled
    notes:any  comment:word     books with bookmarks, highlights, comments; a word in them
    ai:>=8  fame:>=4  age:<=12  the opinion of an AI: score, how well known (1-5), age of the reader
    -status:finished            everything except
    tag:sf OR tag:fantasy       either; capital letters, "or" is an ordinary word
    (tag:sf OR tag:fantasy) author:lem

A query being typed is never an error: what is not finished yet does not limit the list.
"""

import re

# name in a query -> attribute of a library row
FIELDS = {
    "title": "title", "author": "authors", "authors": "authors", "series": "series", "tag": "tags",
    "tags": "tags", "genre": "genres", "lang": "lang", "language": "lang", "publisher": "publisher",
    "isbn": "isbn", "format": "format", "status": "status", "rating": "rating", "year": "year",
    "read": "percent", "number": "number", "note": "note", "file": "files", "added": "added",
    "opened": "opened", "notes": "notes", "comment": "comments", "missing": "missing", "drm": "drm",
    "ai": "ai", "fame": "fame", "age": "age",
}
NUMBERS = ("rating", "year", "percent", "number", "notes", "ai", "fame", "age")
MANY = ("tags", "genres", "authors")            # several values, one per line
_TOKEN = re.compile(r'\s*(?:([()])|(-)?(?:(\w+):)?(?:"([^"]*)"?|([^\s()"]+|(?<=:)(?=[\s()]|$))))')
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def fold(text):
    return text.casefold().replace("\u0451", "\u0435")


def quote(field, value):
    """The query that finds exactly this value."""
    return '%s:"=%s"' % (field, value.replace('"', ""))


def _number(text):
    m = _NUMBER.search(str(text))
    return float(m.group()) if m else None


def _numeric(attr, value):
    m = re.match(r"(>=|<=|>|<|=)?(.*)$", value)
    op, rest = m.group(1) or "=", m.group(2)
    lo, dots, hi = rest.partition("..")
    lo, hi = _number(lo), _number(hi) if dots else None
    if lo is None:
        return None

    def test(row):
        n = _number(getattr(row, attr))
        if n is None and attr == "age" or not n and attr not in ("percent", "age"):
            return False                # no year, no rating
        n = n or 0.0
        if dots:
            return lo <= n and (hi is None or n <= hi)
        return {"=": n == lo, ">": n > lo, "<": n < lo, ">=": n >= lo, "<=": n <= lo}[op]
    return test


def _term(field, value):
    """A test for one word, or None if it does not limit anything (yet)."""
    if not field:
        word = fold(value)
        return (lambda row: word in row.search) if word.strip() else None
    attr, low = FIELDS[field], fold(value).strip()
    if not low or low == "=":
        return None
    if attr in ("missing", "drm"):
        yes = low in ("yes", "true", "1", "any")
        return lambda row: bool(getattr(row, attr)) == yes
    if low in ("none", "any", "false", "true"):
        want = low in ("any", "true")
        if attr == "tags":
            return lambda row: bool(row.tags or row.genres) == want
        return lambda row: bool(getattr(row, attr)) == want
    if attr in NUMBERS:
        return _numeric(attr, low)
    exact = low.startswith("=")
    word = low[1:] if exact else low

    def test(row):
        text = getattr(row, attr)
        if attr == "tags":
            text += "\n" + row.genres
        text = fold(text).replace('"', "")       # a phrase in a query cannot hold quotation marks
        if attr == "authors" and exact:         # a name can have a comma too: "King, Jr."
            return ", %s, " % word in ", %s, " % text
        return word in text.split("\n") if exact else word in text
    return test


def _all(tests):
    tests = [t for t in tests if t]
    if len(tests) < 2:
        return tests[0] if tests else None
    return lambda row: all(t(row) for t in tests)


def _any(tests):
    if len(tests) == 1:
        return tests[0]
    tests = [t for t in tests if t]
    return (lambda row: any(t(row) for t in tests)) if tests else None


def _not(test):
    return (lambda row: not test(row)) if test else None


def _tokens(text):
    """[(kind, value)]: kind is "(", ")", "or", "not" or "test"."""
    out, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            pos += 1
            continue
        pos = m.end()
        paren, minus, field, phrase, word = m.groups()
        if paren:
            out.append((paren, None))
            continue
        plain = phrase is None and not minus and not field
        if plain and word in ("OR", "NOT", "AND"):
            if word != "AND":
                out.append((word.lower(), None))
            continue
        value = phrase if phrase is not None else word or ""
        if field and field.lower() not in FIELDS:
            field, value = None, field + ":" + value        # "Dune:" is part of a title
        if minus and value in ("", "-"):
            minus, value = None, value and "-" + value      # a lone dash
        if minus:
            out.append(("not", None))
        out.append(("test", _term(field and field.lower(), value)))
    return out


def compile_query(text):
    """A function row -> bool, or None if the query does not limit anything."""
    tokens = _tokens(text)
    pos = 0

    def either():
        nonlocal pos
        parts = [every()]
        while pos < len(tokens) and tokens[pos][0] == "or":
            pos += 1
            parts.append(every())
        return _any(parts)

    def every():
        tests = []
        while pos < len(tokens) and tokens[pos][0] not in (")", "or"):
            tests.append(one())
        return _all(tests)

    def one():
        nonlocal pos
        kind, test = tokens[pos]
        pos += 1
        if kind == "not":
            return _not(one()) if pos < len(tokens) and tokens[pos][0] not in (")", "or") else None
        if kind == "(":
            test = either()
            if pos < len(tokens):
                pos += 1                # the closing bracket
        return test

    tests = []
    while pos < len(tokens):
        tests.append(either())
        if pos < len(tokens):
            pos += 1                    # a bracket that was never opened
    return _all(tests)
