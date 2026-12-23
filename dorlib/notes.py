"""Bookmarks, highlights and comments of a book.

They live in the card (JSON), never in the book file:

    bookmark   {"id", "created", "changed", "name", "chapter", "percent", "place": anchor}
    highlight  {"id", "created", "changed", "color", "comment", "chapter", "percent",
                "parts": [anchor of the piece in each paragraph]}

A highlight without a color is a comment on a whole paragraph. The anchors (see anchors.py) keep the
quote and the text around it, so a note finds its place again when the text of the book moves; if it
does not, the note is still kept and shown as one without a place.

The module does not depend on curses.
"""

import re
import uuid

from . import anchors

COLORS = ("yellow", "green", "blue", "pink", "orange", "purple")
WORD = re.compile(r"[^\s\u2014]+\u2014*|\u2014+")       # a dash without spaces also divides words
_CORE = re.compile(r"\w(?:.*\w)?", re.S)
_REF = re.compile(r"\[\w{1,4}\]\W*\Z")
MAX_NOTES = 100000


# ---------------------------------------------------------------- words
def words(text):
    """[(start, end)] of the pieces of a paragraph the cursor stops at: those with a letter or a digit."""
    found = [m.span() for m in WORD.finditer(text)]
    return [(a, b) for a, b in found if _CORE.search(text, a, b)] or found


def without_ref(text, a, b):
    """The end of a word without the number of a footnote after it: "fox[1]"."""
    m = _REF.search(text, a, b)
    return m.start() if m and m.start() > a else b


def core(text, a, b):
    """The word itself, without the quotes and commas around it."""
    b = without_ref(text, a, b)
    m = _CORE.search(text, a, b)
    return m.span() if m else (a, b)


# ---------------------------------------------------------------- making
def _about(book, pos):
    """The title of the chapter and the percent of the text before the place."""
    ci = pos[0]
    chapter = next((book.chapters[c].title for c in range(ci, -1, -1) if book.chapters[c].title), "")
    before = total = 0
    for c, b, text in anchors.blocks(book):
        if (c, b) < tuple(pos[:2]):
            before += len(text)
        total += len(text)
    return {"chapter": chapter, "percent": round((before + pos[2]) * 100.0 / max(1, total), 1)}


def _new(book, pos, now, **fields):
    note = {"id": uuid.uuid4().hex[:16], "created": now, "changed": now}
    note.update(_about(book, pos), **fields)
    return note


def new_bookmark(book, pos, name, now):
    return _new(book, pos, now, name=name, place=anchors.make(book, *pos))


def new_highlight(book, start, end, color, comment, now):
    """start and end: (chapter, block, character); end is not included."""
    parts = []
    for ci, bi, text in anchors.blocks(book):
        if not start[:2] <= (ci, bi) <= end[:2]:
            continue
        a = start[2] if (ci, bi) == start[:2] else 0
        b = end[2] if (ci, bi) == end[:2] else len(text)
        if a < b:
            parts.append(anchors.make(book, ci, bi, a, b))
    return _new(book, start, now, color=color, comment=comment, parts=parts)


# ---------------------------------------------------------------- finding
def places(book, note):
    """[(chapter, block, start, end)] of a note in the book as it is now; [] if they are lost."""
    if "place" in note:
        pos = anchors.resolve(book, note["place"]) or anchors.resolve_range(book, note["place"])
        return [pos[:3] + (pos[2],)] if pos else []
    return [p for p in (anchors.resolve_range(book, a) for a in note["parts"]) if p]


def quote(note):
    """The highlighted text, or the text at a bookmark."""
    if "place" in note:
        return note["place"].get("exact") or ""
    return "\n".join(a.get("exact") or "" for a in note["parts"])


def caption(note):
    """What the user wrote."""
    return note.get("comment") or note.get("name") or ""


def of_record(rec):
    return list(rec.get("bookmarks") or []) + list(rec.get("highlights") or [])


# ---------------------------------------------------------------- data from outside
def _anchor(a):
    if not isinstance(a, dict):
        return None
    out = {}
    for k in ("chapter", "block", "start", "end", "parser"):
        if k in a:
            if not isinstance(a[k], int):
                return None
            out[k] = a[k]
    for k in ("exact", "prefix", "suffix"):
        if k in a:
            if not isinstance(a[k], str):
                return None
            out[k] = a[k]
    return out if "chapter" in out and "block" in out and "start" in out else None


def is_note(n, kind):
    """Can the note of a card be shown and edited? What it lacks is filled in."""
    if not isinstance(n, dict) or not isinstance(n.get("id"), str):
        return False
    if kind == "bookmarks":
        texts, good = ("name",), _anchor(n.get("place"))
    else:
        texts, good = ("color", "comment"), isinstance(n.get("parts"), list) and n["parts"] and all(map(_anchor, n["parts"]))
    if not good:
        return False
    for k in texts + ("created", "changed", "chapter"):
        if not isinstance(n.get(k), str):
            n[k] = ""
    if n.get("color") and n["color"] not in COLORS:
        n["color"] = COLORS[0]
    if not isinstance(n.get("percent"), (int, float)) or n["percent"] != n["percent"]:
        n["percent"] = 0
    return True


def checked(found, kind):
    """Only the well-formed notes of a list that came from another computer."""
    out = []
    for n in found[:MAX_NOTES] if isinstance(found, list) else []:
        if not isinstance(n, dict) or not isinstance(n.get("id"), str) or not n["id"]:
            continue
        note = {k: n[k] if isinstance(n.get(k), str) else "" for k in ("id", "created", "changed", "chapter")}
        note["percent"] = n["percent"] if isinstance(n.get("percent"), (int, float)) else 0
        if kind == "bookmarks":
            place = _anchor(n.get("place"))
            if not place:
                continue
            note.update(name=n["name"] if isinstance(n.get("name"), str) else "", place=place)
        else:
            parts = [_anchor(a) for a in n["parts"]] if isinstance(n.get("parts"), list) else []
            if not parts or None in parts:
                continue
            note.update(color=n["color"] if n.get("color") in COLORS else "",
                        comment=n["comment"] if isinstance(n.get("comment"), str) else "", parts=parts)
        out.append(note)
    return out


def merge(mine, others):
    """Join two lists of notes; of two versions of one note the later one stays."""
    out = {n["id"]: n for n in mine}
    for n in others:
        old = out.get(n["id"])
        if old is None or n.get("changed", "") > old.get("changed", ""):
            out[n["id"]] = n
    return list(out.values())


# ---------------------------------------------------------------- Markdown
def _md(text):
    text = re.sub(r"([\\`*_\[\]<>])", r"\\\1", text)
    return re.sub(r"^(\s*)([#+-]|\d+[.)])(?=\s|$)", r"\1\\\2", text, flags=re.M)


def order(note):
    a = note["place"] if "place" in note else note["parts"][0]
    return a["chapter"], a["block"], a["start"]


def markdown(title, authors, about, note, found, labels):
    """The notes of one book as Markdown.

    found: notes in the order to print them; labels: translated words
    {"note", "bookmark", "comment", color: ...}."""
    out = ["# " + _md(title), ""]
    if authors:
        out += [_md(authors), ""]
    if about:
        out += [_md(about), ""]
    if note.strip():
        out += ["## " + labels["note"], "", _md(note.strip()), ""]
    chapter = None
    for n in found:
        if n.get("chapter", "") != chapter:
            chapter = n.get("chapter", "")
            out += ["## " + (_md(chapter) or "* * *"), ""]
        text = quote(n)
        if "place" in n:
            text = _md(text.strip()) + "\u2026" if text.strip() else ""
            out += ["**%s**%s" % (labels["bookmark"], ": " + _md(n["name"]) if n.get("name") else ""), ""]
            out += ["> " + text, ""] if text else []
            kind = ""
        else:
            for part in text.split("\n"):
                out += ["> " + _md(part.strip()), ">"]
            out[-1] = ""
            if n.get("comment"):
                out += [_md(n["comment"].strip()), ""]
            kind = labels.get(n.get("color")) or labels["comment"]
        out += ["*%s*" % ", ".join(x for x in (kind, n.get("created", "")[:10], "%d%%" % n.get("percent", 0)) if x), ""]
    return "\n".join(out).rstrip() + "\n"
