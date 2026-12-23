"""The card: all facts about a book, or the common ones of several books, with editing."""

import os

from . import ai, aidialogs, library
from .i18n import _, N_
from .textutil import display_width, to_latin
from .ui import _BUTTON5, _human, clip_left, wrap_ranges

STATUS_NAMES = {"new": N_("Not started"), "reading": N_("Reading"),
                "finished": N_("Finished"), "paused": N_("On hold")}

FIELDS = [
    ("title", N_("Title")), ("authors", N_("Authors")), ("series", N_("Series")),
    ("number", N_("No. in series")), ("year", N_("Year")), ("lang", N_("Language")),
    ("publisher", N_("Publisher")), ("isbn", N_("ISBN")), ("genres", N_("Genres")),
    ("status", N_("Status")), ("rating", N_("Rating")), ("ai", N_("AI opinion")), ("tags", N_("Tags")),
    ("note", N_("Comment on the book")), ("annotation", N_("Annotation")),
]
LISTS = ("authors", "genres", "tags")
LONG = ("note", "annotation")


def stars(n):
    return "*" * n + "." * (5 - n) if n else ""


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
    """Keys work on the selected field; every change is saved at once in all the books."""

    def __init__(self, app, ids):
        self.app = app
        self.ui = app.ui
        self.ids = ids
        self.recs = []
        self.sel = 0
        self.top = 0

    def load(self):
        self.recs = [r for r in (self.app.lib.get(i) for i in self.ids) if r]
        return bool(self.recs)

    def run(self):
        """Return "read" if the user wants to read the book, otherwise None."""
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
                last = len(FIELDS) - 1
                if k in ("Esc", "F4", "F10", "q"):
                    return None
                if k == "Up":
                    self.sel = max(0, self.sel - 1)
                elif k in ("Down", "Tab"):
                    self.sel = min(last, self.sel + 1)
                elif k in ("Home", "PgUp"):
                    self.sel = 0
                elif k in ("End", "PgDn"):
                    self.sel = last
                elif k == "Del":
                    self.revert()
                elif k in ("F3", "r") and len(self.recs) == 1:
                    return "read"
                elif k in ("F5", "c") and len(self.recs) == 1:
                    self.app.show_cover(self.recs[0])
                elif k in ("F7", "C-d"):
                    self.app.find_online(self.ids)
                    self.load()
                elif k == "C-p" or k == "Enter" and self._no_opinion():
                    self._ai(aidialogs.Asker(self.app, self.ids).ask())
                elif k == "Enter" and FIELDS[self.sel][0] == "ai":
                    aidialogs.show(self.app, self.recs[0])
                elif k == "C-v":
                    self._ai(aidialogs.Asker(self.app, self.ids).answer())
                elif isinstance(k, tuple) and k[0] == "Paste" and ai.looks_like_answer(k[1]):
                    self._ai(aidialogs.Asker(self.app, self.ids).answer(k[1]))
                elif k == "Enter":
                    self.edit()
                elif k == "F1":
                    self.app.cmd_help()
                elif k == "Mouse":
                    self._mouse()
        finally:
            self.ui.overlay = old

    # ---------------------------------------------------------- editing
    def _common(self, field):
        """(value as text, is it the same in all the books)."""
        vals = {shown(r, field) for r in self.recs}
        return (vals.pop(), True) if len(vals) == 1 else ("", False)

    def _ai(self, changed):
        self.load()
        self.app.reload()
        if [i for i in changed if i not in self.ids]:   # the answer was about another book
            self.ui.message(_("AI opinion"), _("The answer was about another book. It is saved in its card."))

    def _no_opinion(self):
        return FIELDS[self.sel][0] == "ai" and not (len(self.recs) == 1 and ai.of_record(self.recs[0]))

    def edit(self):
        field, label = FIELDS[self.sel]
        text, _same = self._common(field)
        label = _(label)
        if field == "status":
            new = self.app.ask_status(library.value(self.recs[0], "status"))
        elif field == "rating":
            new = self.app.ask_rating(library.value(self.recs[0], "rating") or 0)
        elif field in LONG:
            new = self.ui.edit_text(label, text)
            new = new.strip() if new is not None else None
        else:
            hint = _("%s (separate with a semicolon):") % label if field in LISTS else label + ":"
            new = self.ui.prompt(label, hint, text, width=66)
            if new is not None:
                new = split_list(new) if field in LISTS else " ".join(new.split())
        if new is None or (len(self.recs) > 1 and new in ("", [])
                           and not self.ui.confirm(label, _("Clear this field in %d books?") % len(self.recs))):
            return
        if field == "title" and not new:
            return self.revert()
        self._change(lambda rec: library.set_value(rec, field, new))

    def revert(self):
        """Back to what the book file says."""
        field = FIELDS[self.sel][0]
        if field == "ai":
            if any(map(ai.of_record, self.recs)) and self.ui.confirm(
                    _("AI opinion"), _("Remove the opinion of the AI from the card?"), default=1, cancel=False):
                self._change(lambda rec: rec.pop("assessment", None))
            return
        if any(field in r["edits"] for r in self.recs):
            self._change(lambda rec: rec["edits"].pop(field, None))

    def _change(self, fn):
        for rec in self.recs:
            self.app.lib.update(rec["id"], fn)
        self.load()
        self.app.reload()

    # ---------------------------------------------------------- drawing
    def _file_lines(self):
        rec = self.recs[0]
        out = []
        for f in rec["files"]:
            info = "%s, %s" % (f.get("type", "").upper(), _human(f.get("size") or 0))
            if f.get("drm"):
                info += ", " + _("protected (DRM)")
            out.append((_("File"), info))
            for loc in f["locations"]:
                gone = "" if os.path.exists(loc["path"]) else _("[missing] ")
                out.append(("", gone + loc["path"] + (": " + loc["member"] if loc["member"] else "")))
        done = library.percent(rec)
        if rec.get("opened"):
            out.append((_("Read"), "%d%%, %s" % (done, rec["opened"][:10])))
        return out

    def draw(self):
        ui, p = self.ui, self.app.pal
        H, W = ui.size()
        for y in range(H):
            ui.fill(y, 0, W, p["text"])
        ui.fill(0, 0, W, p["status"])
        title = _("Book card") if len(self.recs) == 1 else _("Card: %d books") % len(self.recs)
        ui.put(0, 1, title, p["status_hi"], W - 2)
        lw = min(max(display_width(_(l)) for _f, l in FIELDS) + 2, W // 3)
        extra = self._file_lines() if len(self.recs) == 1 else []
        rows = H - 3
        self.top = max(self.sel - rows + 1, min(self.top, self.sel))
        y = 1
        for i, (field, label) in enumerate(FIELDS[self.top:], self.top):
            if y > rows:
                break
            text, same = self._common(field)
            act = i == self.sel
            attr = p["sel"] if act else p["text"]
            edited = any(field in r["edits"] for r in self.recs)
            ui.fill(y, 0, W, attr)
            ui.put(y, 1, "*" if edited else " ", attr)
            ui.put(y, 3, _(label), attr if act else p["syn_key"], lw)
            if not same:
                ui.put(y, 4 + lw, _("<different>"), attr if act else p["syn_com"], W - lw - 5)
            elif field == "ai" and not text:
                ui.put(y, 4 + lw, _("Enter - copy a request for an AI chat"), attr if act else p["syn_com"], W - lw - 5)
            else:
                ui.put(y, 4 + lw, " ".join(text.split("\n")), attr, W - lw - 5)
            y += 1
        self.shown_rows = y - 1
        y += 1
        # the rest of the screen: the selected long text, then the file
        field = FIELDS[self.sel][0]
        text, _same = self._common(field)
        if display_width(text.replace("\n", " ")) > W - lw - 5:
            room = max(0, H - 2 - y - len(extra) - 1)
            for a, b in wrap_ranges(text, W - 8)[:room]:
                ui.put(y, 4, text[a:b], p["text"], W - 8)
                y += 1
            y += 1
        for name, info in extra:
            if y >= H - 1:
                break
            ui.put(y, 3, name, p["syn_com"], lw)
            ui.put(y, 4 + lw, clip_left(info, W - lw - 5), p["syn_com"], W - lw - 5)
            y += 1
        ui.fill(H - 1, 0, W, p["status"])
        hint = _(" Esc back  Enter edit  ^P ask AI  ^V answer  F7 online  F3 read  F5 cover  Del as in the file   * edited by you")
        if len(self.recs) > 1:
            hint = _(" Esc back  Enter edit in all the books  ^P ask AI  ^V answer  F7 online  Del as in the file   * edited by you")
        ui.put(H - 1, 0, hint, p["status"], W)

    def _mouse(self):
        import curses
        try:
            _id, _mx, my, _z, bs = curses.getmouse()
        except curses.error:
            return
        if bs & curses.BUTTON4_PRESSED:
            self.sel = max(0, self.sel - 1)
        elif bs & _BUTTON5:
            self.sel = min(len(FIELDS) - 1, self.sel + 1)
        elif bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED) and 1 <= my <= self.shown_rows:
            i = self.top + my - 1
            if i == self.sel:
                self.app.keys.pending.append("Enter")
            self.sel = i
