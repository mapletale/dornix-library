"""The list of bookmarks, highlights and comments: of one book, or of the whole library."""

import curses

from . import library, notes
from .cursor import COLOR_NAMES
from .i18n import _, N_
from .textutil import display_width
from .ui import clip, getmouse, wrap_ranges, _BUTTON5

KINDS = [("", N_("All")), ("bookmark", N_("Bookmarks")), ("comment", N_("Comments"))]


class NotesList:
    """run() returns the note to go to, with "book" added to it, or None."""

    def __init__(self, app, book_id=None, opened=None):
        """book_id: one book, or None for all of them; opened: BookNotes of the book on the screen."""
        self.app, self.ui, self.book_id, self.opened = app, app.ui, book_id, opened
        self.kind, self.query = "", ""
        self.sel = self.top = 0
        self.load()

    # ---------------------------------------------------------- contents
    def load(self):
        ids = [self.book_id] if self.book_id else [r.id for r in library.sort_rows(self.app.lib.rows(), "author")
                                                   if r.notes]
        self.recs = {i: rec for i, rec in ((i, self.app.lib.get(i)) for i in ids) if rec}
        self.items = []
        for i, rec in self.recs.items():
            self.items += [(i, n) for n in sorted(notes.of_record(rec), key=self._order)]
        self._filter()

    def _order(self, note):
        """Notes go as in the book; the lost ones are at the end."""
        found = self.opened.places(note) if self.opened else [notes.order(note)]
        return (0,) + tuple(found[0][:3]) if found else (1,) + notes.order(note)

    def _filter(self):
        word = library.fold(self.query)
        self.view = [(i, n) for i, n in self.items if self._is(n, self.kind) and (
            not word or word in library.fold("\n".join((notes.quote(n), notes.caption(n), n.get("chapter", ""),
                                                        library.value(self.recs[i], "title")))))]
        self.sel = max(0, min(self.sel, len(self.view) - 1))

    @staticmethod
    def _is(note, kind):
        if kind == "bookmark":
            return "place" in note
        if kind == "comment":
            return bool(note.get("comment"))
        return not kind or note.get("color") == kind

    def _kinds(self):
        used = {n.get("color") for _i, n in self.items}
        return KINDS + [(c, COLOR_NAMES[c]) for c in notes.COLORS if c in used]

    def _lost(self, note):
        return self.opened is not None and not self.opened.places(note)

    # ---------------------------------------------------------- keys
    def run(self):
        old = self.ui.overlay
        self.ui.overlay = self.draw
        try:
            while True:
                self.draw()
                self.ui.refresh()
                k = self.ui.read_key()
                last = len(self.view) - 1
                moves = {"Up": self.sel - 1, "Down": self.sel + 1, "PgUp": self.sel - self.rows,
                         "PgDn": self.sel + self.rows, "Home": 0, "End": last}
                if isinstance(k, tuple):
                    self.query += " ".join(k[1].split())
                    self._filter()
                elif k == "Esc":
                    if not self.query:
                        return None
                    self.query = ""
                    self._filter()
                elif k in ("F10", "C-q", "M-x"):
                    return None
                elif k in moves:
                    self.sel = max(0, min(last, moves[k]))
                elif k in ("Tab", "S-Tab"):
                    kinds = [c for c, _n in self._kinds()]
                    self.kind = kinds[(kinds.index(self.kind) + (1 if k == "Tab" else -1)) % len(kinds)]
                    self._filter()
                elif k == "Enter" and self.view:
                    i, note = self.view[self.sel]
                    return dict(note, book=i)
                elif k == "F4" and self.view:
                    self.edit()
                elif k == "F6" and self.view:
                    self.color()
                elif k in ("Del", "F8") and self.view:
                    self.delete()
                elif k == "F3":
                    self.about()
                elif k == "F2":
                    self.app.export_notes(list(self.recs), self.view)
                elif k == "F1":
                    self.app.cmd_help()
                elif k == "Backspace":
                    self.query = self.query[:-1]
                    self._filter()
                elif k == "Mouse":
                    if self._mouse():
                        i, note = self.view[self.sel]
                        return dict(note, book=i)
                elif len(k) == 1 and k.isprintable():
                    self.query += k
                    self._filter()
        finally:
            self.ui.overlay = old

    def _mouse(self):
        """Return True if the selected note was clicked once more."""
        try:
            _id, _mx, my, _z, bs = getmouse()
        except curses.error:
            return False
        if bs & curses.BUTTON4_PRESSED:
            self.sel = max(0, self.sel - 3)
        elif bs & _BUTTON5:
            self.sel = max(0, min(len(self.view) - 1, self.sel + 3))
        elif bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED) and 2 <= my < 2 + self.rows:
            j = self.top + my - 2
            if j < len(self.view):
                if j == self.sel:
                    return True
                self.sel = j
        return False

    # ---------------------------------------------------------- changing
    def _save(self, book_id, note, **fields):
        self.app.lib.save_note(book_id, dict(note, changed=library.now(), **fields))
        self.load()

    def edit(self):
        i, note = self.view[self.sel]
        if "place" in note:
            name = self.ui.prompt(_("Bookmark"), _("Name (may be left empty):"), note["name"], width=60)
            if name is not None:
                self._save(i, note, name=" ".join(name.split()))
            return
        text = self.ui.edit_text(_("Comment"), note["comment"])
        if text is not None and (text.strip() or note["color"]):
            self._save(i, note, comment=text.strip())

    def color(self):
        i, note = self.view[self.sel]
        if "place" not in note:
            c = self.ui.choose(_("Color"), ["%d  %s" % (n + 1, _(COLOR_NAMES[c])) for n, c in enumerate(notes.COLORS)],
                               notes.COLORS.index(note["color"]) if note["color"] else 0)
            if c is not None:
                self._save(i, note, color=notes.COLORS[c])

    def delete(self):
        i, note = self.view[self.sel]
        what = clip(notes.caption(note) or notes.quote(note), 150)[0]
        if self.ui.confirm(_("Delete the note"), _("Delete this note?") + "\n\n" + what, default=1, cancel=False):
            self.app.lib.drop_note(i, note["id"])
            self.load()

    def about(self):
        """The comment on the whole book: the personal note of its card."""
        i = self.book_id or (self.view and self.view[self.sel][0])
        if i:
            text = self.ui.edit_text(_("Comment on the whole book"), self.recs[i].get("note") or "")
            if text is not None:
                self.app.lib.update(i, lambda rec: rec.update(note=text.strip()))
                self.load()

    # ---------------------------------------------------------- drawing
    def draw(self):
        ui, p = self.ui, self.app.pal
        H, W = ui.size()
        for y in range(H):
            ui.fill(y, 0, W, p["text"])
        ui.fill(0, 0, W, p["status"])
        rec = self.recs.get(self.book_id)
        title = _("Notes: %s") % library.value(rec, "title") if rec else _("Notes of all the books")
        count = " %d / %d " % (len(self.view), len(self.items))
        ui.put(0, 1, title, p["status_hi"], W - len(count) - 2)
        ui.put(0, W - len(count), count, p["status"])
        ui.fill(1, 0, W, p["tabs"])
        x = 1
        for kind, name in self._kinds():
            x += ui.put(1, x, " %s " % _(name), p["tab_active"] if kind == self.kind else p["tabs"], W - x) + 1
        extra = min(12, (H - 3) // 2)
        self.rows = max(1, H - 3 - extra)
        self.top = max(self.sel - self.rows + 1, min(self.top, self.sel, max(0, len(self.view) - self.rows)))
        for n in range(self.rows):
            if self.top + n < len(self.view):
                self._row(2 + n, W, self.top + n)
        if len(self.view) > self.rows:
            ui._scrollbar(2, W - 1, self.rows, self.top, len(self.view))
        if not self.view:
            text = _("Nothing matches the filter. Esc clears it.") if self.items else _("There are no notes yet.")
            ui.put(3, 3, text, p["text"], W - 4)
            if not self.items:
                ui.put(4, 3, _("In a book: Enter shows the cursor, 1-6 highlight, C comments, B adds a bookmark."),
                       p["syn_com"], W - 4)
        self._preview(2 + self.rows, H - 1, W)
        ui.fill(H - 1, 0, W, p["status"])
        if self.query:
            ui.put(H - 1, 1, _("Filter: ") + self.query + "_", p["status_acc"], W - 2)
        else:
            ui.put(H - 1, 0, _(" Enter go  Tab kind  F2 export  F3 on the book  F4 edit  F6 color  Del delete"),
                   p["status"], W)

    def _row(self, y, W, j):
        ui, p = self.ui, self.app.pal
        i, note = self.view[j]
        attr = p["sel"] if j == self.sel else p["text"]
        dim = attr if j == self.sel else p["syn_com"]
        ui.fill(y, 0, W, attr)
        if "place" in note:
            ui.put(y, 1, " > ", attr)
        elif note["color"]:
            ui.put(y, 1, " %d " % (notes.COLORS.index(note["color"]) + 1), p["hl_" + note["color"]])
        if note.get("comment"):
            ui.put(y, 4, "*", attr)
        ui.put(y, 6, _("lost") if self._lost(note) else "%3d%%" % note.get("percent", 0), dim, 5)
        x = 12
        if not self.book_id:
            w = min(28, W // 4)
            name = library.value(self.recs[i], "title")
            ui.put(y, x, clip(name, w - 1)[0] + "~" if display_width(name) > w else name, dim, w)
            x += w + 1
        mine = " ".join(notes.caption(note).split())
        text = " ".join(notes.quote(note).split())
        room = W - x - 1
        if mine:
            used = ui.put(y, x, clip(mine, max(8, room * 3 // 5))[0], attr, room) + 2
            ui.put(y, x + used, text, dim, room - used) if used < room else None
        else:
            ui.put(y, x, text, attr, room)

    def _preview(self, y, end, W):
        """The whole text of the selected note, and the comment on the book."""
        ui, p = self.ui, self.app.pal
        ui.put(y, 0, "\u2500" * W, p["syn_com"])
        lines = []
        rec = self.recs.get(self.book_id)
        if self.view:
            i, note = self.view[self.sel]
            rec = self.recs[i]
            mine, text = notes.caption(note), notes.quote(note)
            head = "  ".join(x for x in (note.get("chapter"), note.get("created", "")[:10]) if x)
            lines.append((head, p["syn_com"]))
            lines += [(mine[a:b], p["syn_key"]) for a, b in wrap_ranges(mine, W - 5)[:5]] if mine else []
            lines += [(text[a:b], p["text"]) for a, b in wrap_ranges(text, W - 5)]
        about = (rec or {}).get("note")
        if about:
            room = end - y - 1
            tail = [(_("On the whole book:") + " " + " ".join(about.split()), p["syn_com"])]
            lines = lines[:max(0, room - 1)] + tail
        for n, (text, attr) in enumerate(lines[:end - y - 1]):
            ui.put(y + 1 + n, 2, text, attr, W - 4)
