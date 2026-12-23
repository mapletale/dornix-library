"""The windows for asking an AI about a book through the clipboard. See ai.py."""

from . import ai, clipboard, config, library
from .i18n import _, N_, get_language
from .textutil import display_width
from .ui import clip, _wrap

FACTS = {"series": N_("Series"), "number": N_("No. in series"), "year": N_("Year"), "genres": N_("Genres"),
         "tags": N_("Tag")}


def _cut(text, w):
    return text if display_width(text) <= w else clip(text, max(0, w - 1))[0] + "~"


class Asker:
    """ids: the books the user has chosen. Both ways return the ids of the changed cards."""

    def __init__(self, app, ids):
        self.app = app
        self.ui = app.ui
        self.ids = ids

    def ask(self):
        """Copy the request, then wait for the answer; the user can also bring it later."""
        title = _("Ask an AI about the book")
        if len(self.ids) > ai.MAX_BOOKS:
            self.ui.message(title, _("One request can hold up to %d books: with more, the answers get poor. "
                                     "Mark fewer books.") % ai.MAX_BOOKS)
            return []
        recs = [r for r in map(self.app.lib.get, self.ids) if r]
        if not recs:
            return []
        text = ai.request(recs, get_language())
        return self._window(title, recs, text, clipboard.copy(text))

    def answer(self, text=None):
        """Take the answer from the clipboard, or the text that was pasted from the terminal."""
        problem, changed = self._try(text)
        if not problem:
            return changed
        return self._window(_("The answer of the AI"), [], problem=problem)

    def _try(self, text=None):
        """(what is wrong, changed ids)"""
        if text is None:
            text = clipboard.paste()
            if not text or not text.strip():
                return _("The clipboard is empty or cannot be read here. Paste with the keys of your terminal, "
                         "usually Ctrl+Shift+V or Cmd+V."), []
        try:
            found, cut = ai.answers(text)
        except ValueError as e:
            return _(str(e)), []
        return "", self._take(found, cut)

    def _window(self, title, recs, request="", copied=False, problem=""):
        while True:
            p = self.app.pal
            W = self.ui.size()[1]
            room = min(66, W - 8)
            lines = []
            if recs:
                name = library.value(recs[0], "title") if len(recs) == 1 else _("Books: %d") % len(recs)
                lines = [(_cut(name, room), "dialog_title"), ("", "dialog")]
                status = (_("The request is copied.") if copied else
                          _("The clipboard is not available here. F2 saves the request to a file: copy it from there."))
                steps = [status, _("1. Paste it into any AI chat."), _("2. Copy the whole answer."),
                         _("3. Come back and press Ctrl+V, here or later in the list of books.")]
            else:
                steps = [_("Copy the whole answer of the AI and press Ctrl+V here.")]
            lines += [(l, "dialog") for s in steps for l in _wrap(s, room)]
            if problem:
                lines += [("", "dialog")] + [(l, "error") for l in _wrap(problem, room)]
            hint = _("Ctrl+V - take the answer   F2 - save the request   Esc - later") if request else _(
                "Ctrl+V - take the answer   Esc - back")
            w = max([display_width(l) for l, _s in lines] + [display_width(hint), display_width(title) + 4]) + 6
            self.ui.background()
            y, x, h, w = self.ui.centered_box(len(lines) + 5, w)
            self.ui.frame(y, x, h, w, title)
            for i, (line, style) in enumerate(lines[:h - 3]):
                self.ui.put(y + 1 + i, x + 3, line, p[style], w - 6)
            self.ui.put(y + h - 2, x + 3, hint, p["dialog_hot"], w - 6)
            self.ui.refresh()
            k = self.ui.read_key()
            if k == "Esc":
                return []
            if k == "F2" and request:
                path = self.app.ask_path(title, _("request to an AI") + ".txt")
                if path:
                    config.write_atomic(path, request.encode("utf-8"))
                    self.app.message(_("Saved: %s") % path)
            elif k in ("C-v", "S-Ins", "Enter") or isinstance(k, tuple) and k[0] == "Paste":
                problem, changed = self._try(k[1] if isinstance(k, tuple) else None)
                if not problem:
                    return changed

    # ---------------------------------------------------------- the answer
    def _take(self, found, cut):
        """Show every assessment and save what the user chooses."""
        by_ref = {ai.ref(r.id): r.id for r in self.app.all}
        changed = []
        for n, raw in enumerate(found):
            book_id = by_ref.get(str(raw.get("id") or "").strip().lower())
            rec = self.app.lib.get(book_id) if book_id else self._guess(raw)
            if rec is None:
                continue
            title = _cut(library.value(rec, "title"), 50)
            if len(found) > 1:
                title = "%d/%d: %s" % (n + 1, len(found), title)
            if self._review(rec, raw, title, cut and n == len(found) - 1):
                changed.append(rec["id"])
        return changed

    def _guess(self, raw):
        """The AI has lost the code of the book: compare the titles, ask when in doubt."""
        recs = [r for r in map(self.app.lib.get, self.ids) if r]
        rec = next((r for r in recs if ai.about(raw, r)), None)
        if rec:
            return rec
        name = ai.name(raw) or "?"
        title = _("The answer of the AI")
        if len(recs) != 1:
            self.ui.message(title, _("The answer is about the book:\n%s\n\nSelect its line in the list and paste "
                                     "the answer again.") % name)
            return None
        if self.ui.confirm(title, _("The answer is about the book:\n%s\n\nThe selected book is:\n%s\n\nIs it the same "
                                    "book?") % (name, library.value(recs[0], "title")), default=1, cancel=False):
            return recs[0]
        return None

    def _review(self, rec, raw, title, cut):
        a = ai.new(raw)
        if len(a) == 1:                     # only the date
            self.ui.message(title, _("The AI has not said anything about this book."))
            return False
        width = min(76, self.ui.size()[1] - 8)
        notes = []
        if cut:
            notes.append(_("The end of the answer is missing. Here is what has arrived."))
        if raw.get("title") and not ai.about(raw, rec):
            notes.append(_("The AI calls this book: %s") % ai.name(raw))
        text = "".join("! " + l + "\n" for note in notes for l in _wrap(note, width - 2)) + ai.page(a, width)
        if self.ui.view_text(title, text, hint=_("Enter - choose what to save, Esc - do not save")) != "Enter":
            return False
        old = ai.of_record(rec)
        rows = [("assessment", a)] + ai.offers(rec, a)
        sure = a.get("knowledge") != "none"     # facts that are a guess are not saved unless asked
        on = [f == "assessment" or sure for f, _v in rows]
        saved = []

        def lines():
            room = self.ui.size()[1] - 20
            out = [(">", _("Save the marked fields"))]
            for mark, (f, v) in zip(on, rows):
                if f == "assessment":
                    line = _("Assessment: %s") % ai.short(v)
                    if old:
                        line += "  (%s)" % (_("now: %s") % ai.short(old))
                else:
                    line = "%s: %s" % (_(FACTS[f]), "; ".join(v) if isinstance(v, list) else v)
                out.append(("\u221a" if mark else " ", _cut(line, room)))
            return out

        def toggle(i):
            if i:
                on[i - 1] = not on[i - 1]
            else:
                saved.append(True)
            return not i
        self.ui.check_list(title, lines, toggle, hint=_("Enter - on/off or save, Esc - back"))
        chosen = [row for mark, row in zip(on, rows) if mark]
        if not saved or not chosen:
            return False

        def change(r):
            for f, v in chosen:
                if f == "assessment":
                    r["assessment"] = v
                elif f == "tags":
                    r["tags"] = r["tags"] + [v]
                else:
                    library.set_value(r, f, v)
        self.app.lib.update(rec["id"], change)
        return True


def show(app, rec):
    """The assessment kept in the card."""
    app.ui.view_text(_cut(library.value(rec, "title"), 50), ai.page(ai.of_record(rec), min(76, app.ui.size()[1] - 8)),
                     hint=_("Esc - back"))
