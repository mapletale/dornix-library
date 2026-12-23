"""The card: all facts about a book, or the common ones of several books, with editing."""

import curses
import os

from . import ai, aidialogs, layout, library
from .i18n import _, N_
from .layout import LABEL, STATUS_NAMES, links, stars
from .textutil import display_width, to_latin
from .ui import clip, getmouse, _BUTTON5, _human

FIELDS = [
    ("title", N_("Title")), ("authors", N_("Authors")), ("series", N_("Series")),
    ("number", N_("No. in series")), ("year", N_("Year")), ("lang", N_("Language")),
    ("publisher", N_("Publisher")), ("isbn", N_("ISBN")), ("genres", N_("Genres")),
    ("status", N_("Status")), ("rating", N_("Rating")), ("ai", N_("AI opinion")), ("tags", N_("Tags")),
    ("note", N_("Comment on the book")), ("annotation", N_("Annotation")),
]
LISTS = ("authors", "genres", "tags")
LONG = ("note", "annotation")
THE_BOOK = ("title", "authors", "series", "number", "year", "lang", "publisher", "isbn", "genres")
MINE = ("status", "rating", "tags", "note")
SHOWN_TITLES = 100
TWO_COLUMNS, THREE_COLUMNS = 90, 170        # screen widths


def shown(rec, field):
    if field == "ai":
        return ai.short(ai.of_record(rec))
    v = library.value(rec, field)
    if field in LISTS:
        return "; ".join(v)
    if field == "status":
        return _(STATUS_NAMES.get(v, v))
    if field == "rating":
        return stars(v or 0)
    return str(v)


def split_list(text):
    out = []
    for part in text.split(";"):
        part = " ".join(part.split())
        if part and part not in out:
            out.append(part)
    return out


class Card:
    """Keys work on the selected field; every change is saved at once in all the books.

    The card is drawn as boxes in one, two or three columns that scroll together. A row of a box is
    (line, field it belongs to, is it a part of a long text); see layout.py for the lines."""

    def __init__(self, app, ids):
        self.app = app
        self.ui = app.ui
        self.ids = ids
        self.field = "title"
        self.top = 0
        self.follow = True          # scroll to the selected field at the next drawing

    def load(self):
        return self.take(map(self.app.lib.get, self.ids))

    def take(self, recs):
        """Of many books only what the window shows is kept: there may be tens of thousands."""
        self.rec, self.count, self.titles, self.edited, self.values = None, 0, [], set(), {}
        for n, rec in enumerate(recs):
            if n and n % 1000 == 0:
                self.app.show_busy(_("Reading: %d of %d") % (n, len(self.ids)))
            if rec is None:
                continue
            self.count += 1
            self.rec = self.rec or rec
            self.edited.update(rec["edits"])
            if n < SHOWN_TITLES:
                self.titles.append(library.value(rec, "title"))
            for f, _name in FIELDS:             # the common value, or None if they differ
                if self.values.get(f, "") is not None:
                    text = shown(rec, f)
                    self.values[f] = text if self.values.get(f, text) == text else None
        return self.count > 0

    def run(self):
        """Return "read" if the user wants to read the book, ("filter", query) after a click on a value
        that works as a filter, otherwise None."""
        old = self.ui.overlay
        self.ui.overlay = self.draw
        try:
            if not self.load():
                self.ui.message(_("Book card"), _("The card cannot be read."), error=True)
                return None
            while True:
                self.draw()
                self.ui.refresh()
                k = self.ui.read_key()
                if isinstance(k, str) and len(k) == 1:
                    k = to_latin(k)         # the letters work in the Russian layout too
                if k in ("Esc", "F4", "F10", "q"):
                    return None
                if self._move(k):
                    continue
                if k == "Del":
                    self.revert()
                elif k in ("F3", "r") and self.count == 1:
                    return "read"
                elif k in ("F5", "c") and self.count == 1:
                    self.app.show_cover(self.rec)
                elif k in ("F7", "C-d"):
                    self.app.find_online(self.ids)
                    self.load()
                elif k == "f":
                    query = self._ask_filter()
                    if query:
                        return "filter", query
                elif k == "C-p" or k == "Enter" and self._no_opinion():
                    self._ai(aidialogs.Asker(self.app, self.ids).ask())
                elif k == "Enter" and self.field == "ai":
                    aidialogs.show(self.app, self.rec)
                elif k == "C-v":
                    self._ai(aidialogs.Asker(self.app, self.ids).answer())
                elif isinstance(k, tuple) and k[0] == "Paste" and ai.looks_like_answer(k[1]):
                    self._ai(aidialogs.Asker(self.app, self.ids).answer(k[1]))
                elif k == "Enter":
                    self.edit()
                elif k == "F1":
                    self.app.cmd_help()
                elif k == "Mouse":
                    query = self._mouse()
                    if query:
                        return "filter", query
        finally:
            self.ui.overlay = old

    # ---------------------------------------------------------- moving
    def _spans(self):
        """{field: (column, first row, last row)}"""
        out = {}
        for c, (_x, _w, rows) in enumerate(self.columns):
            for y, (_line, field, _long) in enumerate(rows):
                if field:
                    out[field] = (c, out[field][1] if field in out else y, y)
        return out

    def _move(self, k):
        """Return True if the key only moves about the card."""
        spans = self._spans()
        order = list(spans)
        i = order.index(self.field)
        col, first, last = spans[self.field]
        new = None
        if k == "Down" and first <= self.top + self.rows - 1 < last:
            self._scroll(3)                 # a long text: its end first
        elif k == "Up" and first < self.top <= last:
            self._scroll(-3)
        elif k in ("Up", "S-Tab"):
            new = max(0, i - 1)
        elif k in ("Down", "Tab"):
            new = min(len(order) - 1, i + 1)
        elif k in ("Home", "End"):
            new = 0 if k == "Home" else len(order) - 1
        elif k in ("PgUp", "PgDn", " "):
            self._scroll((self.rows - 1) * (-1 if k == "PgUp" else 1))
        elif k in ("Left", "Right"):
            near = [(abs(y - first), order.index(f)) for f, (c, y, _l) in spans.items()
                    if c == col + (1 if k == "Right" else -1)]
            new = min(near)[1] if near else i
        else:
            return False
        if new is not None:
            self.field, self.follow = order[new], True
        return True

    def _scroll(self, n):
        self.top += n               # draw() keeps it inside the card

    def _ask_filter(self):
        """The filter of the selected field; if it has several values, the user chooses one."""
        if not self._common(self.field)[1]:
            return None
        found = [(t, q) for t, q in links(self.rec, self.field) if q]
        if len(found) < 2:
            return found[0][1] if found else None
        i = self.ui.choose(_("Show the books with"), [t for t, _q in found])
        return None if i is None else found[i][1]

    # ---------------------------------------------------------- editing
    def _common(self, field):
        """(value as text, is it the same in all the books)."""
        text = self.values[field]
        return ("", False) if text is None else (text, True)

    def _ai(self, changed):
        self.load()
        self.app.reload()
        if [i for i in changed if i not in self.ids]:   # the answer was about another book
            self.ui.message(_("AI opinion"), _("The answer was about another book. It is saved in its card."))

    def _no_opinion(self):
        return self.field == "ai" and not (self.count == 1 and ai.of_record(self.rec))

    def edit(self):
        field, label = self.field, dict(FIELDS)[self.field]
        text, _same = self._common(field)
        label = _(label)
        if field == "status":
            new = self.app.ask_status(library.value(self.rec, "status"))
        elif field == "rating":
            new = self.app.ask_rating(library.value(self.rec, "rating") or 0)
        elif field in LONG:
            new = self.ui.edit_text(label, text)
            new = new.strip() if new is not None else None
        else:
            hint = _("%s (separate with a semicolon):") % label if field in LISTS else label + ":"
            new = self.ui.prompt(label, hint, text, width=66)
            if new is not None:
                new = split_list(new) if field in LISTS else " ".join(new.split())
        if new is None or (self.count > 1 and new in ("", [])
                           and not self.ui.confirm(label, _("Clear this field in %d books?") % self.count)):
            return
        if field == "title" and not new:
            return self.revert()
        self._change(lambda rec: library.set_value(rec, field, new))

    def revert(self):
        """Back to what the book file says."""
        field = self.field
        if field == "ai":
            if self.values["ai"] != "" and self.ui.confirm(
                    _("AI opinion"), _("Remove the opinion of the AI from the card?"), default=1, cancel=False):
                self._change(lambda rec: rec.pop("assessment", None))
            return
        if field in self.edited:
            self._change(lambda rec: rec["edits"].pop(field, None))

    def _change(self, fn):
        self.app.change_many(self.ids, fn)
        self.load()

    # ---------------------------------------------------------- the boxes
    def _box(self, title, rows, w, field=None):
        """A frame around the rows. field: the frame belongs to this long text."""
        b = self.app.pal.border
        name = clip(" " + title + " ", w - 4)[0]
        used = display_width(name)
        long = field is not None
        side = [(0, b[5], "special", None), (w - 1, b[5], "special", None)]
        return ([([(0, b[0] + b[4], "special", None), (2, name, layout.HEAD, None),
                   (2 + used, b[4] * (w - 3 - used) + b[1], "special", None)], field, long)]
                + [(side + layout.shift(line and [line], 2)[0] if line else side, f or field, long)
                   for line, f in rows]
                + [([(0, b[2] + b[4] * (w - 2) + b[3], "special", None)], field, long)])

    def _value(self, field, width):
        """The lines of a value."""
        text, same = self._common(field)
        if not same:
            return layout.paragraphs(_("<different>"), width, LABEL)
        if field in LONG or field == "title":
            return layout.paragraphs(text or "-", width, LABEL if not text else layout.HEAD if field == "title" else "text")
        found = links(self.rec, field)
        return layout.flow(found, width) if found else [[(0, "-", LABEL, None)]]

    def _fields(self, fields, w):
        labels = dict(FIELDS)
        names = {f: _("Comment") if f == "note" else _(labels[f]) for f in fields}
        room = min(max(map(display_width, names.values())) + 2, max(4, w // 2))
        rows = []
        for f in fields:
            name = clip(names[f], room - 1)[0]
            lines = layout.labelled(name, self._value(f, w - 2 - room), room)
            lines = layout.shift(lines, 2)
            if f in self.edited:
                lines[0].insert(0, (0, "*", layout.HEAD, None))
            rows += [(l, f) for l in lines]
            if f == "status" and self.count == 1 and self.rec.get("opened"):
                rec = self.rec
                done = library.percent(rec)
                text = "%s %d%%, %s" % (layout.bar(int(done), 100, 10), done, rec["opened"][:10])
                rows += [(l, None) for l in layout.shift(layout.labelled(
                    clip(_("Read"), room - 1)[0], layout.paragraphs(text, w - 2 - room), room), 2)]
        return rows

    def _files(self, w):
        rec = self.rec
        out = []
        for f in rec["files"]:
            info = [(f.get("type", "").upper(), next((q for _t, q in links(rec, "format")), None)
                     if f is rec["files"][0] else None), (_human(f.get("size") or 0), None)]
            if f.get("drm"):
                info.append((_("protected (DRM)"), None))
            out += layout.flow(info, w)
            for loc in f["locations"]:
                gone = "" if os.path.exists(loc["path"]) else _("[missing] ")
                out += layout.path_lines(gone + loc["path"] + (": " + loc["member"] if loc["member"] else ""), w)
        return out

    def _boxes(self, W):
        """[(x, width, rows)]: the columns."""
        n = 3 if W >= THREE_COLUMNS else 2 if W >= TWO_COLUMNS else 1
        room = W - 2 - (n - 1)                  # one column for the scroll bar, one on the left
        if n == 1:
            widths = [room]
        elif n == 2:
            widths = [room * 2 // 5, room - room * 2 // 5]
        else:
            widths = [room * 3 // 10, room * 3 // 10, room - 2 * (room * 3 // 10)]
        first, last, one = widths[0] - 4, widths[-1] - 4, self.count == 1
        middle = widths[-2 if n == 3 else -1] - 4

        text, same = self._common("annotation")
        if text or not same:
            lines = self._value("annotation", middle)
        else:
            lines = layout.paragraphs(_("Enter - write it, F7 - look for it online"), middle, LABEL)
        about = self._box(self._mark("annotation") + _("Annotation"), [(l, None) for l in lines], middle + 4, "annotation")
        opinion = ai.of_record(self.rec) if one else {}
        if opinion:
            lines = layout.assessment(opinion, last)
        else:
            text, same = self._common("ai")
            lines = layout.paragraphs(_("Enter - copy a request for an AI chat") if same and not text
                                      else text if same else _("<different>"), last, LABEL)
        opinion = self._box(_("AI opinion"), [(l, None) for l in lines], last + 4, "ai")
        book = self._box(_("The book"), self._fields(THE_BOOK, first), first + 4)
        mine = self._box(_("My notes"), self._fields(MINE, first), first + 4)
        more = self.count - len(self.titles)
        if one:
            files = self._box(_("File"), [(l, None) for l in self._files(first)], first + 4)
        else:
            files = self._box(_("Books"), [(l, None) for l in layout.items(
                self.titles, first) + (layout.paragraphs(_("and %d more") % more, first, LABEL) if more else [])], first + 4)
        columns = {1: [book + mine + about + opinion + files], 2: [book + mine + files, about + opinion],
                   3: [book + mine + files, about, opinion]}[n]
        out, x = [], 1
        for w, rows in zip(widths, columns):
            out.append((x, w, rows))
            x += w + 1
        return out

    def _mark(self, field):
        return "* " if field in self.edited else ""

    # ---------------------------------------------------------- drawing
    def draw(self):
        ui, p = self.ui, self.app.pal
        H, W = ui.size()
        for y in range(H):
            ui.fill(y, 0, W, p["text"])
        self.columns = self._boxes(max(W, 24))
        self.rows = max(1, H - 2)
        total = max(len(rows) for _x, _w, rows in self.columns)
        if self.follow:
            _c, first, last = self._spans()[self.field]
            if first <= 1:
                first = 0
            if first < self.top or last - first >= self.rows:
                self.top = first
            elif last >= self.top + self.rows:
                self.top = last - self.rows + 1
            self.follow = False
        self.top = max(0, min(self.top, total - self.rows))
        for x, w, rows in self.columns:
            for i, (line, field, long) in enumerate(rows[self.top:self.top + self.rows]):
                act = field == self.field
                if act and not long:
                    ui.fill(1 + i, x + 1, w - 2, p["sel"])
                    layout.draw(ui, p, 1 + i, x, line[:2], w)               # the frame keeps its color
                    layout.draw(ui, p, 1 + i, x, line[2:], w - 1, True)
                elif act:                                                   # a long text: only its frame
                    edge = len(line) - 1 if line[0][1][0] != p.border[5] else 1
                    layout.draw(ui, p, 1 + i, x, [(dx, t, "syn_num", q) if j <= edge else (dx, t, s, q)
                                                  for j, (dx, t, s, q) in enumerate(line)], w)
                    if edge > 1:
                        layout.draw(ui, p, 1 + i, x, line[1:2], w, True)
                else:
                    layout.draw(ui, p, 1 + i, x, line, w)
        if total > self.rows:
            ui._scrollbar(1, W - 1, self.rows, self.top, total)
        ui.fill(0, 0, W, p["status"])
        title = _("Book card") if self.count == 1 else _("Card: %d books") % self.count
        used = ui.put(0, 1, title, p["status_hi"], W - 2)
        note = _("* edited by you")
        if self.edited and used + display_width(note) + 4 <= W:
            ui.put(0, W - display_width(note) - 1, note, p["status"])
        self._draw_keys(H - 1, W)

    def _draw_keys(self, y, W):
        """The line with keys; they can be clicked too."""
        one = self.count == 1
        keys = [("Esc", _("Back"), "Esc"), ("Enter", _("Edit"), "Enter"), ("F", _("Filter"), "f")]
        keys += [("F3", _("Read it"), "F3")] if one else []
        keys += [("^P", _("Ask AI"), "C-p"), ("^V", _("Answer"), "C-v"), ("F7", _("Online"), "F7")]
        keys += [("F5", _("Cover"), "F5")] if one else []
        keys += [("Del", _("As in the file"), "Del")]
        ui, p = self.ui, self.app.pal
        ui.fill(y, 0, W, p["status"])
        x, self.key_x = 1, []
        for key, label, code in keys:
            w = len(key) + 1 + display_width(label)
            if x + w > W:
                break
            ui.put(y, x, key, p["status_hi"])
            ui.put(y, x + len(key) + 1, label, p["status"])
            self.key_x.append((x, x + w, code))
            x += w + 2

    def _mouse(self):
        """Return the filter that was clicked."""
        try:
            _id, mx, my, _z, bs = getmouse()
        except curses.error:
            return None
        if bs & curses.BUTTON4_PRESSED:
            self._scroll(-3)
        elif bs & _BUTTON5:
            self._scroll(3)
        elif not bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
            return None
        elif my == self.ui.size()[0] - 1:
            self.app.keys.pending += [code for a, b, code in self.key_x if a <= mx < b]
        elif 1 <= my <= self.rows:
            for x, w, rows in self.columns:
                i = self.top + my - 1
                if not (x <= mx < x + w and i < len(rows)):
                    continue
                line, field, _long = rows[i]
                query = layout.link_at(line, mx - x)
                if query:
                    return query
                if field and field == self.field:
                    self.app.keys.pending.append("Enter")
                elif field:
                    self.field = field
        return None
