"""Pieces of the book card and of the book panel: wrapped texts, values that work as filters, bars, boxes.

A line is a list of runs (x, text, style, query). A run with a query is a link: choosing it shows the books
that match the query."""

import os
import re
import sys

from . import ai, library
from .i18n import _, N_
from .query import quote
from .textutil import display_width
from .ui import clip, wrap_ranges

LINK, LABEL, HEAD = "syn_key", "syn_com", "syn_num"
SEPARATOR = " \u00b7 "
STATUS_NAMES = {"new": N_("Not started"), "reading": N_("Reading"),
                "finished": N_("Finished"), "paused": N_("On hold")}
# the old Windows console and the Linux console have no stars in their fonts
STARS = "*." if (sys.platform == "win32" and not os.environ.get("WT_SESSION")
                 or os.environ.get("TERM") == "linux") else "\u2605\u2606"
_QUERY_FIELDS = {"authors": "author", "genres": "genre", "tags": "tag"}


def stars(n):
    return STARS[0] * n + STARS[1] * (5 - n) if n else ""


def bar(n, total, width):
    full = max(0, min(width, (n * width + total // 2) // total))
    return "\u2588" * full + "\u2591" * (width - full)


def links(rec, field):
    """[(text, query)]: the values of a field and the filter each of them stands for."""
    if field == "ai":
        a = ai.of_record(rec)
        out = [("%d/10" % a["score"], "ai:>=%d" % a["score"])] if a.get("score") else []
        out += [(_(ai.FAME[a["fame"]]), "fame:>=%d" % a["fame"])] if a.get("fame") else []
        return out + ([("%d+" % a["age"], "age:<=%d" % a["age"])] if "age" in a else [])
    if field == "format":
        kind = rec["files"][0].get("type", "")          # the one the list knows
        return [(kind.upper(), quote("format", kind))] if kind else []
    v = library.value(rec, field)
    if not v:
        return []
    if field in _QUERY_FIELDS:
        return [(x, quote(_QUERY_FIELDS[field], x)) for x in v]
    if field in ("series", "lang", "publisher"):
        return [(v, quote(field, v))]
    if field == "status":
        return [(_(STATUS_NAMES.get(v, v)), "status:" + v)]
    if field == "rating":
        return [(stars(v), "rating:%d" % v)]
    if field == "year":
        m = re.search(r"\d+", str(v))
        return [(str(v), "year:" + m.group() if m else None)]
    return [(str(v), None)]


def paragraphs(text, width, style="text"):
    return [[(0, text[a:b].rstrip(), style, None)] for a, b in wrap_ranges(text, max(2, width))]


def flow(values, width, style="text"):
    """Values one after another; a value goes to the next line as a whole if it can."""
    lines, x = [[]], 0
    for text, query in values:
        look = LINK if query else style
        w = display_width(text)
        if x and x + len(SEPARATOR) + w > width:
            lines.append([])
            x = 0
        if x:
            lines[-1].append((x, SEPARATOR, LABEL, None))
            x += len(SEPARATOR)
        if w <= width - x:
            lines[-1].append((x, text, look, query))
            x += w
            continue
        for a, b in wrap_ranges(text, max(2, width)):
            if lines[-1]:
                lines.append([])
            lines[-1].append((0, text[a:b].rstrip(), look, query))
            x = display_width(text[a:b].rstrip())
    return lines


def path_lines(path, width, style=LABEL):
    """A path goes to the next line after a separator, so that the name of the file stays whole if it can."""
    rows = [""]
    for part in re.findall(r"[^/\\]*[/\\]|[^/\\]+", path):
        if rows[-1] and display_width(rows[-1] + part) > width:
            rows.append("")
        rows[-1] += part
    return [line for r in rows for line in paragraphs(r, width, style)]


def shift(lines, dx):
    return [[(x + dx, t, s, q) for x, t, s, q in line] for line in lines]


def labelled(label, lines, room, style=LABEL):
    """The label on the left, the lines next to it."""
    lines = shift(lines, room)
    lines[0].insert(0, (0, label, style, None))
    return lines


def beside(left, right, dx):
    """Two texts as columns."""
    right = shift(right, dx)
    n = max(len(left), len(right))
    return [(left[i] if i < len(left) else []) + (right[i] if i < len(right) else []) for i in range(n)]


def items(texts, width, sign="-", style=LABEL):
    """A list with a sign before each item."""
    out = []
    for t in texts:
        out += labelled(sign, paragraphs(t, width - 2), 2, style)
    return out


def assessment(a, width):
    """The whole opinion of an AI."""
    meters = []
    if a.get("score"):
        meters.append((_("Score"), bar(a["score"], 10, 10), "%d/10" % a["score"], "ai:>=%d" % a["score"]))
    if a.get("fame"):
        meters.append((_("Fame"), bar(a["fame"], 5, 10), _(ai.FAME[a["fame"]]), "fame:>=%d" % a["fame"]))
    if "age" in a:
        meters.append((_("Age"), "", "%d+" % a["age"], "age:<=%d" % a["age"]))
    if a.get("difficulty"):
        meters.append((_("Difficulty"), "", _(ai.DIFFICULTY[a["difficulty"]]), None))
    out, room = [], min(max([display_width(m[0]) for m in meters] + [0]) + 2, max(3, width // 2))
    for label, drawn, text, query in meters:
        label = clip(label, room - 1)[0]
        if width - room < 20:
            drawn = ""                  # no room for a bar
        dx = len(drawn) + 2 if drawn else 0
        lines = shift(flow([(text, query)], max(4, width - room - dx)), dx)
        if drawn:
            lines[0].insert(0, (0, drawn, "syn_str", None))
        out += labelled(label, lines, room)
    if a.get("knowledge") in ("some", "none"):
        out += paragraphs("! " + _("The AI %s.") % _(ai.KNOWLEDGE[a["knowledge"]]), width, LABEL)

    def part(title, lines, w=width):
        return paragraphs(title, w, "syn_type") + lines if lines else []

    def add(lines):
        if lines:
            out.extend(([[]] if out else []) + lines)

    add(paragraphs(a["verdict"], width) if a.get("verdict") else [])
    half = (width - 3) // 2 if width >= 60 and a.get("strengths") and a.get("weaknesses") else width
    good = part(_("Strong points"), items(a.get("strengths", []), half, "+", "syn_str"), half)
    bad = part(_("Weak points"), items(a.get("weaknesses", []), half, "-", "syn_kw"), half)
    for lines in [beside(good, bad, half + 3)] if half < width else [good, bad]:
        add(lines)
    for title, content in ai.sections(a):
        lines = []
        for c in content:
            lines += items(c, width) if isinstance(c, list) else paragraphs(c, width) if c else []
        add(part(title, lines))
    by = ", ".join(x for x in (a.get("model"), a.get("date")) if x)
    add(paragraphs(_("This is the opinion of an AI, it can be wrong.") + (" " + by if by else ""), width, LABEL))
    return out


def draw(ui, pal, y, x, line, w, selected=False, query="", chosen=None):
    """Draw a line. chosen: the link under the keyboard. The links of the filter in use are marked."""
    for dx, text, style, q in line:
        if dx >= w:
            continue
        if q and q == chosen:
            attr = pal["sel"]
        elif selected:
            attr = pal["sel_link"] if q else pal["sel"]
        elif q and q in query:
            attr = pal["match"]
        else:
            attr = pal["link" if style == LINK else style]
        ui.put(y, x + dx, text, attr, w - dx)


def link_at(line, x):
    return next((q for dx, text, _s, q in line if q and dx <= x < dx + display_width(text)), None)
