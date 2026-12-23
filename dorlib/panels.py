"""The panels of the main screen: virtual libraries and tags on the left, the book on the right."""

from . import ai, library
from .card import FIELDS, STATUS_NAMES, shown, stars
from .i18n import _, N_
from .textutil import display_width
from .ui import clip, wrap_ranges

TITLES = {"virtual": N_("Virtual libraries"), "tags": N_("Tags"), "genres": N_("Genres"),
          "author": N_("Authors"), "series": N_("Series"), "lang": N_("Languages"),
          "format": N_("Formats"), "status": N_("Status"), "rating": N_("Rating")}


def short(text, w):
    return text if display_width(text) <= w else clip(text, max(0, w - 1))[0] + "~"


class Browser:
    """A tree of two levels. Choosing a line changes the filter of the list."""

    def __init__(self, app):
        self.app = app
        self.open = {"virtual", "tags", "genres"}
        self.data = {}
        self.virtual = {}           # name -> number of books
        self.rows = []              # (group, value or None for the heading, text, count, query)
        self.sel = 0
        self.top = 0

    def load(self, books):
        """Count the values again for the books of the open library."""
        self.data = library.categories(books)
        self.virtual = {v["name"]: len(library.filter_rows(self.app.all, v["query"])) for v in self.app.lib.virtual}
        self._build()

    def _build(self):
        app = self.app
        self.rows = []
        virtual = [("", _("All books"), len(app.all), "")]
        virtual += [(v["name"], v["name"], self.virtual.get(v["name"], 0), v["query"]) for v in app.lib.virtual]
        for group, title in TITLES.items():
            if group == "virtual":
                values = virtual
            else:
                values = [(v, self._text(group, v), n, q) for v, n, q in self.data.get(group, [])]
            if not values:
                continue
            self.rows.append((group, None, _(title), None if group == "virtual" else len(values), ""))
            if group in self.open:
                self.rows += [(group, v, text, n, q) for v, text, n, q in values]
        self.sel = max(0, min(self.sel, len(self.rows) - 1))

    @staticmethod
    def _text(group, value):
        if group == "status":
            return _(STATUS_NAMES.get(value, value))
        if group == "rating":
            return stars(value)
        return value.upper() if group == "format" else value

    def draw(self, y, h, w, focused):
        ui, p = self.app.ui, self.app.pal
        self.y, self.h, self.w = y, h, w
        self.top = max(self.sel - h + 1, min(self.top, self.sel, max(0, len(self.rows) - h)))
        for i in range(h):
            j = self.top + i
            ui.fill(y + i, 0, w, p["text"])
            ui.put(y + i, w - 1, "\u2502", p["syn_com"])
            if j >= len(self.rows):
                continue
            group, value, text, n, query = self.rows[j]
            act = focused and j == self.sel
            attr = p["sel"] if act else p["text"]
            ui.fill(y + i, 0, w - 1, attr)
            count = "" if n is None else str(n)
            room = w - 3 - len(count)
            if value is None:
                sign = "- " if group in self.open else "+ "
                ui.put(y + i, 1, short(sign + text, room), attr if act else p["syn_key"], room)
            else:
                on = value == self.app.cfg["virtual"] if group == "virtual" else query in self.app.query
                if on:
                    ui.put(y + i, 1, ">", attr if act else p["linenum_cur"])
                ui.put(y + i, 3, short(text, room - 2), attr, room - 2)
            ui.put(y + i, w - 2 - len(count), count, attr if act else p["syn_com"])

    def choose(self, add=False):
        """Enter: show only these books. Space: add the condition, or take it back."""
        group, value, _t, _n, query = self.rows[self.sel]
        app = self.app
        if value is None:
            self.open ^= {group}
            self._build()
        elif group == "virtual":
            app.open_virtual(value)
        elif add and query in app.query:
            app.set_query(" ".join(app.query.replace(query, " ").split()))
        elif add:
            app.set_query((app.query.rstrip() + " " + query).strip())
        else:
            app.set_query("" if app.query == query else query)

    def handle(self, k):
        """Return True if the key is used here."""
        last = len(self.rows) - 1
        moves = {"Up": self.sel - 1, "Down": self.sel + 1, "PgUp": self.sel - self.h,
                 "PgDn": self.sel + self.h, "Home": 0, "End": last}
        if k in moves:
            self.sel = max(0, min(last, moves[k]))
        elif k in ("Enter", " ", "Ins"):
            self.choose(k != "Enter")
        elif k in ("Left", "Right"):
            group, value = self.rows[self.sel][:2]
            if k == "Right" and group not in self.open or k == "Left" and group in self.open:
                self.open ^= {group}
                self._build()
                self.sel = next(i for i, r in enumerate(self.rows) if r[0] == group and r[1] is None)
        else:
            return False
        return True

    def click(self, my):
        j = self.top + my - self.y
        if j < len(self.rows):
            self.sel = j
            self.choose()


def draw_details(app, x, y, w, h):
    """The facts about the selected book that fit; empty fields are not shown."""
    ui, p = app.ui, app.pal
    for i in range(h):
        ui.fill(y + i, x, w, p["text"])
        ui.put(y + i, x, "\u2502", p["syn_com"])
    rec = app.selected_record()
    if rec is None:
        return
    x, w, end = x + 2, w - 3, y + h
    lines = []
    for field, label in FIELDS:
        text = shown(rec, field)
        if field == "number" or not text:
            continue
        if field == "title":
            lines += [(text[a:b], "syn_key") for a, b in wrap_ranges(text, w)]
        elif field == "authors":
            lines += [(text[a:b], "text") for a, b in wrap_ranges(text, w)] + [("", "text")]
        elif field in ("note", "annotation"):
            lines += [("", "text"), (_(label), "syn_com")]
            lines += [(text[a:b], "text") for a, b in wrap_ranges(text, w)]
        else:
            if field == "ai":
                text += ". " + ai.of_record(rec)["verdict"] if ai.of_record(rec).get("verdict") else ""
            if field == "series" and library.value(rec, "number"):
                text += " #" + library.value(rec, "number")
            text = _(label) + ": " + text
            lines += [(text[a:b], "text") for a, b in wrap_ranges(text, w)]
    if app.row.notes:
        lines += [("", "text"), (_("Notes: %d") % app.row.notes, "syn_key")]
    files = ["%s" % f.get("type", "").upper() for f in rec["files"]]
    lines.insert(next((i for i, l in enumerate(lines) if not l[0]), 0) + 1, (_("Format") + ": " + ", ".join(files), "text"))
    for text, style in lines[:end - y]:
        ui.put(y, x, text, p[style], w)
        y += 1
    if len(lines) > h:
        ui.put(end - 1, x + w - 1, "\u2193", p["linenum_cur"])
