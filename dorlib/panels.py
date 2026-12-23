"""The panels of the main screen: virtual libraries and tags on the left, the book on the right."""

from . import ai, layout, library
from .card import FIELDS
from .i18n import _, N_
from .layout import LABEL, STATUS_NAMES, links, stars
from .textutil import display_width
from .ui import clip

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
        self.books = None           # what is not counted yet
        self.data = {}
        self.virtual = {}           # name -> number of books
        self.rows = []              # (group, value or None for the heading, text, count, query)
        self.sel = 0
        self.top = 0
        self.y, self.h, self.w = 1, 1, 0        # its place on the screen, after the first drawing

    def load(self, books):
        """The books of the open library have changed. They are counted when the panel is on the screen."""
        self.books = books

    def _count(self):
        if self.books is None:
            return
        books, self.books = self.books, None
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
        self._count()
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
        if value is None:
            self.open ^= {group}
            self._build()
        elif group == "virtual":
            self.app.open_virtual(value)
        else:
            self.app.apply_filter(query, add)

    def handle(self, k):
        """Return True if the key is used here."""
        self._count()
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
        self._count()
        j = self.top + my - self.y
        if j < len(self.rows):
            self.sel = j
            self.choose()


class Details:
    """The selected book. The title and the tags are always seen, what is between them scrolls,
    and the last line is a button that opens the card."""

    def __init__(self, app):
        self.app = app
        self.book = None
        self.top = 0
        self.sel = None             # number of the link under the keyboard; None - the button
        self.links = []             # [(query, line of the scrolled part or None)]
        self.hits = []              # [(y, x, line)] on the screen
        self.button_y = None
        self.room = 1

    def _parts(self, rec, w, h):
        """(lines above, scrolled lines, lines below)"""
        labels = dict(FIELDS)
        head = layout.paragraphs(library.value(rec, "title"), w, layout.HEAD)[:3]
        head += layout.flow(links(rec, "authors"), w)[:2] if library.value(rec, "authors") else []

        def row(field, values):
            label = _(labels[field]) + ": "
            return layout.labelled(label, layout.flow(values, w - display_width(label)), display_width(label))
        body = []
        series = links(rec, "series")
        if series:
            number = library.value(rec, "number")
            body += row("series", series + ([("#" + number, None)] if number else []))
        # these speak for themselves: 1961, en, EPUB, Faber
        for fields in (("year", "lang", "format", "publisher"), ("status", "rating")):
            values = [v for f in fields for v in links(rec, f)]
            body += layout.flow(values, w) if values else []
        body += row("ai", links(rec, "ai")) if links(rec, "ai") else []
        if self.app.row.notes:
            body += layout.paragraphs(_("Notes: %d") % self.app.row.notes, w, LABEL)
        for title, text in ((_("Annotation"), library.value(rec, "annotation")),
                            (_("Comment on the book"), rec.get("note")), (_("AI opinion"), ai.of_record(rec).get("verdict"))):
            if text:
                body += [[]] + layout.paragraphs(title, w, "syn_type") + layout.paragraphs(text, w)
        foot = []
        for field in ("genres", "tags"):
            foot += row(field, links(rec, field)) if links(rec, field) else []
        if not rec.get("tags"):
            foot += layout.paragraphs(_("No tags yet: Ctrl+T"), w, LABEL)
        most = max(1, h // 2 - 2)
        if len(foot) > most:                    # a small window; the card shows them all
            foot = foot[:most - 1] + [[(0, _("More tags are in the card"), LABEL, None)]]
        return head, body, foot

    def draw(self, x, y, w, h, focused):
        ui, p = self.app.ui, self.app.pal
        for i in range(h):
            ui.fill(y + i, x, w, p["text"])
            ui.put(y + i, x, "\u2502", p["syn_com"])
        self.hits, self.links = [], []
        rec = self.app.selected_record()
        if rec is None:
            self.button_y = None
            return
        if rec["id"] != self.book:
            self.book, self.top, self.sel = rec["id"], 0, None
        x, w = x + 2, w - 4
        head, body, foot = self._parts(rec, w, h)
        rule = [[(0, "\u2500" * w, LABEL, None)]]
        self.room = room = max(1, h - len(head) - len(foot) - 3)
        for lines, scrolled in ((head, False), (body, True), (foot, False)):
            self.links += [(q, i if scrolled else None) for i, line in enumerate(lines) for _x, _t, _s, q in line if q]
        chosen = None
        if self.sel is not None:
            self.sel = min(self.sel, len(self.links) - 1)
            chosen, row = self.links[self.sel]
            if self.follow and row is not None:
                self.top = max(row - room + 1, min(self.top, row))
        self.follow = False
        self.top = max(0, min(self.top, len(body) - room))
        seen = body[self.top:self.top + room]
        lines = head + rule + seen + [[]] * (room - len(seen)) + rule + foot
        for i, line in enumerate(lines[:h - 1]):
            layout.draw(ui, p, y + i, x, line, w, query=self.app.query, chosen=chosen if focused else None)
            self.hits.append((y + i, x, line))
        if len(body) > room:
            ui._scrollbar(y + len(head) + 1, x + w + 1, room, self.top, len(body))
        self.button_y = y + h - 1
        attr = p["button_sel" if focused and self.sel is None else "button"]
        ui.fill(self.button_y, x - 1, w + 3, attr)
        text = clip("[ " + _("Open the card") + "  F4 ]", w)[0]
        ui.put(self.button_y, x + max(0, (w - display_width(text)) // 2), text, attr, w)

    follow = False

    def scroll(self, n):
        self.top = max(0, self.top + n)         # draw() stops it at the end

    def handle(self, k):
        """Return True if the key is used here."""
        steps = {"Up": -1, "Down": 1, "PgUp": 1 - self.room, "PgDn": self.room - 1, "Home": -10 ** 6, "End": 10 ** 6}
        if k in steps:
            self.scroll(steps[k])
        elif k in ("Left", "Right"):
            # the button is one more place in the circle of links
            n = len(self.links)
            now = n if self.sel is None else self.sel
            now = (now + (1 if k == "Right" else -1)) % (n + 1)
            self.sel, self.follow = None if now == n else now, True
        elif k == "Enter" and self.sel is None:
            self.app.cmd_card()
        elif k in ("Enter", " ") and self.sel is not None:
            self.app.apply_filter(self.links[self.sel][0], k == " ")
        else:
            return False
        return True

    def click(self, mx, my):
        if my == self.button_y:
            return self.app.cmd_card()
        for y, x, line in self.hits:
            query = layout.link_at(line, mx - x) if y == my else None
            if query:
                return self.app.apply_filter(query)
