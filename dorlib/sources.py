"""Searching for facts about a book on the internet: the built-in sources, and the ones plugins add.

A source is an item of the registry with name, search(query, fetch) -> [facts], and details(facts, fetch)
-> facts, which may be None and is called for the chosen result.

query has the keys title, author, isbn and year. facts is a dict with any of the keys title, authors
(list), series, number, year, lang, publisher, isbn, tags (list), annotation; other keys are kept
for details(). Nothing is sent anywhere until the user asks to search.
"""

import html
import re
import threading

from .bookinfo import language
from .net import Fetch
from .plugins import explain
from .query import fold
from .registry import registry

TEXTS = ("title", "series", "number", "year", "lang", "publisher", "isbn", "annotation")
LISTS = ("authors", "tags")
MAX_TAGS = 6


def _plain(text):
    """Text without HTML and the [tags] of forums."""
    text = re.sub(r"(?i)<(br|/p|/div|/li)\b[^>]*>", "\n", str(text or ""))
    text = re.sub(r"<[^>]+>|\[/?[a-z]+(?:=[^\]]*)?\]", "", text)
    lines = [" ".join(l.split()) for l in html.unescape(text).split("\n")]
    return "\n".join(l for l in lines if l)


# ---------------------------------------------------------------- Open Library
def _ol_search(query, fetch):
    fields = "key,title,author_name,first_publish_year,language,subject,publisher,isbn"
    if query["isbn"]:
        params = {"q": "isbn:" + re.sub(r"[^0-9Xx]", "", query["isbn"])}
    else:
        params = {"title": query["title"]}
        if query["author"]:
            params["author"] = query["author"]
    out = []
    for d in fetch.json("https://openlibrary.org/search.json", dict(params, fields=fields, limit=10)).get("docs") or []:
        one = {k: (d.get(k) or [""])[0] if len(d.get(k) or []) == 1 else "" for k in ("language", "publisher", "isbn")}
        out.append({
            "title": d.get("title"), "authors": d.get("author_name"), "year": d.get("first_publish_year"),
            "lang": one["language"], "publisher": one["publisher"], "isbn": one["isbn"] or query["isbn"],
            # subjects such as "nyt:..." or "Accessible book" are marks of the site
            "tags": [s for s in d.get("subject") or [] if ":" not in s and "=" not in s
                     and not s.lower().startswith("open library") and s.lower() not in ("accessible book", "protected daisy", "in library", "fiction")],
            "key": d.get("key")})
    return out


def _ol_details(facts, fetch):
    if str(facts.get("key") or "").startswith("/works/"):
        text = fetch.json("https://openlibrary.org%s.json" % facts["key"]).get("description")
        # what follows the line is a list of sources and links
        text = _plain(text.get("value") if isinstance(text, dict) else text)
        facts["annotation"] = re.split(r"\n-{5,}", text)[0]
    return facts


# ---------------------------------------------------------------- FantLab
def _fl_search(query, fetch):
    words = " ".join(w for w in (query["title"], query["author"]) if w)
    if not words:
        return []
    got = fetch.json("https://api.fantlab.ru/search-works", {"q": words, "page": 1, "onlymatches": 1})
    if isinstance(got, dict):
        got = got.get("matches") or []
    return [{"title": d.get("rusname") or d.get("name"),
             "authors": _names(d.get("all_autor_rusname") or d.get("all_autor_name")),
             "year": d.get("year"), "key": d.get("work_id")} for d in got[:10]]


def _names(text):
    return [n.strip() for n in _plain(text).split(",") if n.strip()]


def _fl_details(facts, fetch):
    if not facts.get("key"):
        return facts
    d = fetch.json("https://api.fantlab.ru/work/%d/extended" % int(facts["key"]))
    facts["annotation"] = _plain(d.get("work_description"))
    people = [a.get("name") for a in d.get("authors") or [] if a.get("name")]
    facts["authors"] = people or facts.get("authors")
    tags = []
    for group in (d.get("classificatory") or {}).get("genre_group") or []:
        # the other groups describe the plot, the place and the age of the reader
        if not str(group.get("label")).startswith("\u0416\u0430\u043d\u0440"):
            continue
        for g in group.get("genre") or []:
            tags.append(g.get("label"))
    facts["tags"] = tags
    saga = next((s for s in d.get("work_root_saga") or [] if s.get("work_type") == "\u0426\u0438\u043a\u043b"), None)
    if saga:
        facts["series"] = saga.get("work_name")
    return facts


# ---------------------------------------------------------------- Google Books
def _gb_search(query, fetch):
    if query["isbn"]:
        q = "isbn:" + re.sub(r"[^0-9Xx]", "", query["isbn"])
    else:
        q = 'intitle:"%s"' % query["title"].replace('"', "")
        if query["author"]:
            q += ' inauthor:"%s"' % query["author"].replace('"', "")
    params = {"q": q, "maxResults": 10, "printType": "books"}
    if fetch.cfg.get("google_key"):
        params["key"] = fetch.cfg["google_key"]
    out = []
    for item in fetch.json("https://www.googleapis.com/books/v1/volumes", params).get("items") or []:
        v = item.get("volumeInfo") or {}
        ids = {i.get("type"): i.get("identifier") for i in v.get("industryIdentifiers") or []}
        out.append({
            "title": ". ".join(t for t in (v.get("title"), v.get("subtitle")) if t),
            "authors": v.get("authors"), "year": v.get("publishedDate"), "lang": v.get("language"),
            "publisher": v.get("publisher"), "isbn": ids.get("ISBN_13") or ids.get("ISBN_10"),
            "tags": [t.strip() for c in v.get("categories") or [] for t in c.split("/")],
            "annotation": v.get("description")})
    return out


registry.add("sources", name="Open Library", search=_ol_search, details=_ol_details, needs=None, settings=None)
registry.add("sources", name="FantLab", search=_fl_search, details=_fl_details, needs=None, settings=None)
registry.add("sources", name="Google Books", search=_gb_search, details=None, needs="google_key", settings=None)


def settings(source, cfg):
    """Where the source keeps its key: a plugin has settings of its own."""
    return cfg if source.settings is None else source.settings


def usable(source, cfg):
    """Is the source switched on, and does it have the key it needs?"""
    return source.name not in cfg["sources_off"] and (
        not source.needs or bool(settings(source, cfg).get(source.needs)))


def tidy(facts, source):
    """Facts of the right types whatever the source returned; None if there is no title."""
    if not isinstance(facts, dict) or not facts.get("title"):
        return None
    out = dict(facts)
    for f in TEXTS:
        v = facts.get(f)
        out[f] = _plain(v) if f == "annotation" else " ".join(_plain("" if v is None else v).split())
    for f in LISTS:
        v = facts.get(f) or []
        v = [v] if isinstance(v, str) else v
        out[f] = list(dict.fromkeys(x for x in (" ".join(_plain(i).split()) for i in v) if x))
    out["tags"] = out["tags"][:MAX_TAGS]
    m = re.search(r"(?<!\d)\d{4}(?!\d)", out["year"])
    out["year"] = m.group() if m else ""
    out["lang"] = language(out["lang"])
    out["source"] = source.name
    return out


def _failure(source, e):
    owner = getattr(source, "owner", None)
    return owner.failed(e, "search") if owner else explain(e)


def _words(text):
    return {w for w in re.findall(r"\w+", fold(text)) if len(w) > 1}


class Job:
    """Work in the background: the sources are asked at the same time, the program stays alive.

    After done(): results, errors [(source name, reason)]."""

    def __init__(self, calls, query=None):
        """calls: [(source, function without arguments that returns a list of facts)]"""
        self._query = query
        self._lock = threading.Lock()
        self._found = [[] for _c in calls]
        self.errors = []
        self.left = [s.name for s, _f in calls]
        for i, (source, fn) in enumerate(calls):
            threading.Thread(target=self._run, args=(i, source, fn), daemon=True).start()

    def _run(self, i, source, fn):
        found, error = [], None
        try:
            found = [f for f in (tidy(x, source) for x in fn() or []) if f]
        except (Exception, SystemExit) as e:
            error = _failure(source, e)
        with self._lock:
            self._found[i] = found
            if error:
                self.errors.append((source.name, error))
            self.left.remove(source.name)

    def done(self):
        with self._lock:
            return not self.left

    @property
    def results(self):
        """The best of every source first; before them the same title and the same author."""
        with self._lock:
            longest = max([len(f) for f in self._found] or [0])
            out = [f[i] for i in range(longest) for f in self._found if i < len(f)]
        return sorted(out, key=self._distance) if self._query else out

    def _distance(self, facts):
        title, author = _words(self._query["title"]), _words(self._query["author"])
        people = [_words(a) for a in facts["authors"]]
        return ((title != _words(facts["title"])) + (not title <= _words(facts["title"]))
                + 2 * (bool(author) and not any(author & p for p in people)),
                facts["year"] != self._query.get("year"))


def search(sources, query, cfg):
    fetch = Fetch(cfg)
    return Job([(s, lambda s=s: s.search(dict(query), fetch)) for s in sources], query)


def details(sources, facts, cfg):
    source = next((s for s in sources if s.name == facts["source"]), None)
    if source is None or not source.details:
        return None
    return Job([(source, lambda: [source.details(dict(facts), Fetch(cfg))])])
