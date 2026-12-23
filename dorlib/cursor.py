"""The cursor in a book: moving by words, selecting, and what can be done with the selection.

CursorMode is a part of the Reader (reader.py). The cursor and the selection are kept as positions in the
source text, (chapter, block, start, end) of a word, so they do not depend on the width of the page.
"""

import bisect
import curses

from . import anchors, clipboard, config, notes
from .books import note_text
from .i18n import _, N_
from .library import now
from .registry import registry
from .textutil import display_width
from .translate import Translator
from .ui import clip, getmouse, _BUTTON5, _wrap

COLOR_NAMES = {"yellow": N_("yellow"), "green": N_("green"), "blue": N_("blue"), "pink": N_("pink"),
               "orange": N_("orange"), "purple": N_("purple"), "": N_("comment")}
BUTTON1 = curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED | curses.BUTTON1_RELEASED


class BookNotes:
    """The notes of the open book with their places in its text."""

    def __init__(self, lib, book_id, book):
        self.lib, self.book_id, self.book = lib, book_id, book
        self._places = {}
        self.load()

    def load(self):
        rec = self.lib.get(self.book_id) or {}
        self.about = rec.get("note") or ""
        self.all = notes.of_record(rec)
        self.at, self.marks = {}, {}        # (chapter, block) -> [(start, end, note)] and [(position, note)]
        for n in self.all:
            for ci, bi, a, b in self.places(n):
                if "place" in n:
                    self.marks.setdefault((ci, bi), []).append((a, n))
                else:
                    self.at.setdefault((ci, bi), []).append((a, b, n))

    def places(self, note):
        if note["id"] not in self._places:
            self._places[note["id"]] = notes.places(self.book, note)
        return self._places[note["id"]]

    def save(self, note):
        self.lib.save_note(self.book_id, note)
        self.load()

    def drop(self, note):
        self.lib.drop_note(self.book_id, note["id"])
        self.load()

    def under(self, ci, bi, pos):
        """The highlight at a character; the shortest one if there are several."""
        found = [(b - a, i, n) for i, (a, b, n) in enumerate(self.at.get((ci, bi), [])) if a <= pos < b]
        return min(found)[2] if found else None


class CursorMode:
    cur = None              # the word under the cursor, or None while pages are turned
    sel = None              # the word where the selection began
    _goal = None            # column the cursor keeps while it goes up and down
    _press = None           # where the mouse button went down
    _order = None

    # ---------------------------------------------------------- where the cursor is
    def _words(self, ci, bi):
        return notes.words(anchors.block_text(self.book, ci, bi) or "")

    def _next_block(self, ci, bi, step):
        if self._order is None:
            self._order = [(c, b) for c, b, text in anchors.blocks(self.book) if text.strip()]
        i = bisect.bisect_left(self._order, (ci, bi)) + step
        return self._order[i] if 0 <= i < len(self._order) else None

    def _line(self, word):
        """Index of the line where a word begins."""
        return max(0, bisect.bisect_right(self._keys, word[:3]) - 1)

    @staticmethod
    def _column(e, pos):
        for x, p, w in e.words():
            if p <= pos < p + len(w):
                return x + display_width(w[:pos - p])
        return e.x

    def _line_words(self, e):
        """Words that begin on the line (or fill it, if a long one was cut)."""
        if e.ci < 0 or e.style in ("blank", "sep"):
            return []
        return [(e.ci, e.bi, a, b) for a, b in self._words(e.ci, e.bi) if e.start <= a < e.end]

    def _first_word(self):
        """The first word of the page, of the text rather than of a heading."""
        a, b = self.pages[self.page][0], self.pages[min(self.page + self.two, len(self.pages) - 1)][1]
        lines = [e for e in self.entries[a:b] if e.style != "head"] + self.entries[a:b]
        return next((found[0] for found in map(self._line_words, lines) if found), None)

    def _show(self, word):
        """Put the cursor on a word and turn to its page."""
        if word is None:
            return
        self.cur = word
        page = self.page_for(word[:3])
        if not self.page <= page <= self.page + self.two:
            self._turn(page)

    def _word_at(self, pos):
        found = self._words(*pos[:2])
        return pos[:2] + next((w for w in found if w[1] > pos[2]), found[-1]) if found else None

    def _follow_page(self):
        """The page was turned under the cursor: bring the cursor to it."""
        if self.cur and not self.page <= self.page_for(self.cur[:3]) <= self.page + self.two:
            self.cur = self._first_word() or self.cur

    def _step(self, n):
        ci, bi, a, _b = self.cur
        found = self._words(ci, bi)
        i = next((i for i, w in enumerate(found) if w[0] == a), 0) + n
        if not 0 <= i < len(found):
            near = self._next_block(ci, bi, n)
            if near is None:
                return
            (ci, bi), found = near, self._words(*near)
            i = 0 if n > 0 else -1
        self._show((ci, bi) + found[i])

    def _vertical(self, step):
        i = self._line(self.cur)
        if self._goal is None:
            self._goal = self._column(self.entries[i], self.cur[2])
        goal = self._goal
        while 0 <= i + step < len(self.entries):
            i += step
            found = self._line_words(self.entries[i])
            if found:
                self._show(min(found, key=lambda w: abs(self._column(self.entries[i], w[2]) - goal)))
                break
        self._goal = goal

    def _move(self, k):
        """Arrow keys and the like. Return False if the key is not one of them."""
        goal, self._goal = self._goal, None
        step = 2 if self.two else 1
        if k in ("Left", "Right"):
            self._step(1 if k == "Right" else -1)
        elif k in ("Up", "Down"):
            self._goal = goal
            self._vertical(1 if k == "Down" else -1)
        elif k in ("Home", "End"):
            found = self._line_words(self.entries[self._line(self.cur)])
            if found:
                self.cur = found[0 if k == "Home" else -1]
        elif k in ("PgUp", "PgDn"):
            page = self.page + (step if k == "PgDn" else -step)
            if 0 <= page < len(self.pages):
                self._turn(page)
                self.cur = self._first_word() or self.cur
        elif k in ("C-Home", "C-End"):
            self._turn(0 if k == "C-Home" else len(self.pages) - 1)
            self.cur = self._first_word() or self.cur
        else:
            return False
        return True

    # ---------------------------------------------------------- selection
    def selection(self):
        """((chapter, block, start), (chapter, block, end)) of the selected text or of the word at the cursor."""
        first, last = sorted((self.sel or self.cur, self.cur))
        text = anchors.block_text(self.book, *last[:2])
        if first == last:
            a, b = notes.core(text, *last[2:])
            return last[:2] + (a,), last[:2] + (b,)
        end = last[3]
        while end > last[2] + 1 and text[end - 1] == "\u2014":
            end -= 1
        return first[:3], last[:2] + (notes.without_ref(text, last[2], end),)

    def selected_text(self):
        (c1, b1, a), (c2, b2, b) = self.selection()
        out = []
        for ci, bi, text in anchors.blocks(self.book):
            if (c1, b1) <= (ci, bi) <= (c2, b2) and text:
                out.append(text[a if (ci, bi) == (c1, b1) else 0:b if (ci, bi) == (c2, b2) else None])
        return "\n".join(out)

    def _here(self):
        """The note under the cursor, unless some text is selected."""
        if self.notes is None or self.cur is None:
            return None
        if self.sel is None:
            return self.notes.under(*self.cur[:3]) or self.notes.under(self.cur[0], self.cur[1],
                                                                        self.selection()[0][2])
        start, end = self.selection()
        if start[:2] == end[:2]:            # exactly the same text once more
            return next((n for a, b, n in self.notes.at.get(start[:2], []) if (a, b) == (start[2], end[2])), None)
        return None

    # ---------------------------------------------------------- keys
    def start_cursor(self):
        self.cur, self.sel, self._goal = self._first_word(), None, None

    def leave_cursor(self):
        self.cur = self.sel = None

    def cursor_key(self, k):
        """A key while the cursor is on. Return True if it is used here."""
        if k == "Esc":
            if self.sel:
                self.sel = None
            else:
                self.leave_cursor()
        elif k.startswith("S-") and k[2:] in ("Left", "Right", "Up", "Down", "Home", "End", "PgUp", "PgDn"):
            self.sel = self.sel or self.cur
            self._move(k[2:])
        elif self._move(k):
            pass
        elif k == " ":
            self.sel = None if self.sel else self.cur
        elif k == "Enter":
            link = self.sel is None and self._link_at(self.cur)
            if link:
                self.follow(*link)
            else:
                self.menu()
        elif k in ("v", "V"):
            self.leave_cursor()
        elif k in ("h", "H"):
            self.highlight(self.cfg.get("highlight") or notes.COLORS[0])
        elif len(k) == 1 and k in "123456":
            self.highlight(notes.COLORS[int(k) - 1])
        elif k in ("c", "C"):
            self.comment()
        elif k == "Del":
            self.delete_note()
        elif k in ("y", "Y"):
            self.copy(True)
        elif k in ("C-c", "C-Ins"):
            self.copy(False)
        elif k in ("t", "T"):
            self.translate()
        else:
            return False
        return True

    def menu(self):
        """What can be done here."""
        note = self._here()
        last = self.cfg.get("highlight") or notes.COLORS[0]
        items = []
        if note:
            items += [(_("Edit the comment") if note["comment"] else _("Add a comment"), self.comment),
                      (_("Another color..."), self.choose_color), (_("Delete the note"), self.delete_note)]
        else:
            items += [(_("Highlight: %s") % _(COLOR_NAMES[last]), lambda: self.highlight(last)),
                      (_("Highlight in another color..."), self.choose_color)]
            if self.sel:
                items.append((_("Comment on the selected text..."), self.comment))
        if not self.sel and not (note and not note["color"]):
            items.append((_("Comment on the paragraph..."), self.comment_paragraph))
        items += [(_("Translate"), self.translate), (_("Bookmark..."), self.bookmark),
                  (_("Copy with the author and the title"), lambda: self.copy(True)),
                  (_("Copy the text only"), lambda: self.copy(False)),
                  (_("All notes of the book..."), self.list_notes)]
        items += [(c.name, lambda c=c: self.run_plugin(c)) for c in registry.commands if c.where == "book"]
        i = self.ui.choose(clip(self.selected_text().replace("\n", " "), 40)[0], [t for t, _f in items],
                           hint=_("Enter - choose, Esc - back"))
        if i is not None:
            items[i][1]()

    # ---------------------------------------------------------- translation, plugins
    def translate(self):
        """Translate the selected text or the word at the cursor; without a cursor ask for a word."""
        t, lang = Translator(self.ui.app), getattr(self.book, "lang", "")
        if not self.cur:
            if t.ready():
                t.show(t.ask(), lang)
            return
        pos = max(self.cur, self.sel or self.cur)[:3]
        row = next((y for y, _x, e in self._lines if (e.ci, e.bi) == pos[:2] and e.start <= pos[2] < e.end), None)
        t.show(self.selected_text(), lang, row)

    def plugin_key(self, k):
        command = next((c for c in registry.commands if c.key == k and c.where == "book"), None)
        if command:
            self.run_plugin(command)

    def run_plugin(self, command):
        if self.notes is None:
            return
        from .bridge import Page
        pos = self.cur or self._first_word() or (0, 0, 0, 0)
        chapter = next((self.book.chapters[c].title for c in range(pos[0], -1, -1) if self.book.chapters[c].title), "")
        app = self.ui.app
        page = Page(app.lib.get(self.notes.book_id), self.selected_text() if self.cur else "",
                    anchors.block_text(self.book, *pos[:2]) or "", chapter)
        app.plugins.call(command, command.run, page)
        self.notes.load()

    # ---------------------------------------------------------- notes
    def _can_note(self):
        if self.notes is None:
            self.ui.app.message(_("Notes are kept only for books of the library"))
        return self.notes is not None

    def highlight(self, color, comment=""):
        if not self._can_note():
            return
        note = self._here()
        if note:
            note.update(color=color, changed=now())
        else:
            start, end = self.selection()
            note = notes.new_highlight(self.book, start, end, color, comment, now())
        self.notes.save(note)
        self.sel = None
        if self.cfg.get("highlight") != color:
            self.cfg["highlight"] = color
            config.save_config(self.cfg)
        self.ui.app.message(_("Highlighted: %s.  C - comment, Del - remove") % _(COLOR_NAMES[color]))

    def choose_color(self):
        note = self._here()
        current = (note or {}).get("color") or self.cfg.get("highlight")
        i = self.ui.choose(_("Color"), ["%d  %s" % (n + 1, _(COLOR_NAMES[c])) for n, c in enumerate(notes.COLORS)],
                           notes.COLORS.index(current) if current in notes.COLORS else 0)
        if i is not None:
            self.highlight(notes.COLORS[i])

    def comment(self):
        """Edit the comment under the cursor; comment on the selection; or on the paragraph."""
        if not self._can_note():
            return
        note = self._here()
        if note:
            text = self.ui.edit_text(_("Comment"), note["comment"])
            if text is None:
                return
            if not text.strip() and not note["color"]:
                self.notes.drop(note)
            else:
                note.update(comment=text.strip(), changed=now())
                self.notes.save(note)
        elif self.sel:
            text = self.ui.edit_text(_("Comment on the selected text"))
            if text and text.strip():
                self.highlight(self.cfg.get("highlight") or notes.COLORS[0], text.strip())
        else:
            self.comment_paragraph()

    def comment_paragraph(self):
        if not self._can_note():
            return
        ci, bi = self.cur[:2]
        text = self.ui.edit_text(_("Comment on the paragraph"))
        if text and text.strip():
            end = len(anchors.block_text(self.book, ci, bi))
            self.notes.save(notes.new_highlight(self.book, (ci, bi, 0), (ci, bi, end), "", text.strip(), now()))
            self.ui.app.message(_("The comment is saved: * in the margin"))

    def delete_note(self):
        note = self._here()
        if note and (not note["comment"] or self.ui.confirm(
                _("Delete the note"), _("Delete the highlight and its comment?") + "\n\n" +
                clip(note["comment"], 200)[0], default=1, cancel=False)):
            self.notes.drop(note)
            self.ui.app.message(_("The note is deleted"))

    def bookmark(self):
        """Put a bookmark at the cursor or at the top of the page, or take away the one that is there."""
        if not self._can_note():
            return
        if self.cur:
            pos, old = self.cur[:3], [n for p, n in self.notes.marks.get(self.cur[:2], []) if p == self.cur[2]]
        else:
            pos = self._first_visible()
            a, b = self.pages[self.page][0], self.pages[min(self.page + self.two, len(self.pages) - 1)][1]
            old = [n for e in self.entries[a:b] for p, n in self.notes.marks.get((e.ci, e.bi), [])
                   if e.style != "blank" and (e.start <= p < e.end or p == e.start)]
        if old:
            if self.ui.confirm(_("Bookmark"), _("Remove the bookmark?") + ("\n" + old[0]["name"] if old[0]["name"]
                                                                          else ""), cancel=False):
                self.notes.drop(old[0])
                self.ui.app.message(_("The bookmark is removed"))
            return
        if pos[0] < 0:                      # the title page
            pos = (0, -1 if self.book.chapters[0].title else 0, 0)
        name = self.ui.prompt(_("Bookmark"), _("Name (may be left empty):"), "", width=60)
        if name is not None:
            self.notes.save(notes.new_bookmark(self.book, pos, " ".join(name.split()), now()))
            self.ui.app.message(_("The bookmark is saved.  L - all notes"))

    def copy(self, source):
        text = self.selected_text()
        if source:
            about = ", ".join(x for x in (self.book.author, self.book.title) if x)
            text = "\u201c%s\u201d\n\u2014 %s" % (text, about) if about else text
        if clipboard.copy(text):
            self.ui.app.message(_("Copied: %s") % clip(text.replace("\n", " "), 40)[0])
        else:
            self.ui.app.message(_("The clipboard is not available"), error=True)

    # ---------------------------------------------------------- links
    def _link_at(self, word):
        ci, bi, a, b = word
        return next(((text, where, (ci, bi, s)) for s, e, where in self.book.links.get((ci, bi), []) if s < b and e > a
                     for text in [anchors.block_text(self.book, ci, bi)[s:e]]), None)

    def footnotes(self):
        """Footnotes and links of the page."""
        a, b = self.pages[self.page][0], self.pages[min(self.page + self.two, len(self.pages) - 1)][1]
        found = []
        for e in self.entries[a:b]:
            if e.style not in ("blank", "sep"):
                found += [(e.src[s:t], where, (e.ci, e.bi, s)) for s, t, where in self.book.links.get((e.ci, e.bi), [])
                          if e.start <= s < e.end]
        # links from a note back to the text are not what is looked for, if there are others
        found = [f for f in found if isinstance(f[1], str) or f[1] > f[2]] or found
        if not found:
            self.ui.app.message(_("There are no footnotes or links on this page"))
        elif len(found) == 1:
            self.follow(*found[0])
        else:
            rows = []
            for text, where, _source in found:
                about = where if isinstance(where, str) else " ".join(note_text(self.book, where))
                rows.append(clip("%s  %s" % (text, about), min(70, self.ui.size()[1] - 12))[0])
            i = self.ui.choose(_("Footnotes and links"), rows, hint=_("Enter - open, Esc - back"))
            if i is not None:
                self.follow(*found[i])

    def follow(self, text, where, source):
        """A footnote opens in a window; a link to a chapter, or from a note back to the text, turns the pages."""
        w = max(16, min(70, self.ui.size()[1] - 12))
        if isinstance(where, str):
            self.ui.view_text(_("Address of a site"), "\n".join(where[i:i + w] for i in range(0, len(where), w)))
        elif len(text.strip("[]")) <= 6 and where > source:
            lines = []
            for para in note_text(self.book, where):
                lines += (_wrap(para, w) or [""]) + [""]
            k = self.ui.view_text(_("Footnote %s") % text, "\n".join(lines[:-1]), keys=("g", "G"),
                                  hint=_("G - go to it, Esc - close"))
            if k in ("g", "G"):
                self._jump(where)
        else:
            self._jump(where)

    # ---------------------------------------------------------- mouse
    def _hit(self, mx, my):
        """(word, is the pointer on it) for a point of the screen, or None outside of the text."""
        for y, x0, e in self._lines:
            if y == my and x0 <= mx < x0 + self.pw:
                found = self._line_words(e)
                if not found:
                    return None
                best = min(found, key=lambda w: (lambda c: 0 if c <= mx - x0 < c + display_width(
                    e.src[w[2]:min(w[3], e.end)]) else min(abs(mx - x0 - c), 999))(self._column(e, w[2])))
                c = self._column(e, best[2])
                return best, c <= mx - x0 < c + display_width(e.src[best[2]:min(best[3], e.end)])
        return None

    def _mouse(self):
        try:
            _id, mx, my, _z, bs = getmouse()
        except curses.error:
            return
        step = 2 if self.two else 1
        _H, W = self.ui.size()
        if bs & curses.BUTTON4_PRESSED:
            return self._turn(self.page - step)
        if bs & _BUTTON5:
            if self.page + step < len(self.pages):
                self._turn(self.page + step)
            return
        if bs & curses.BUTTON1_PRESSED:
            self._press = (mx, my, self._hit(mx, my))
            return
        if not bs & curses.BUTTON1_CLICKED and self._press is None:
            return
        x, y, start = self._press or (mx, my, self._hit(mx, my))
        if bs & (curses.BUTTON1_RELEASED | curses.BUTTON1_CLICKED):
            self._press = None
        hit = self._hit(mx, my)
        if (mx, my) != (x, y):              # dragging selects
            if start and hit:
                self.sel, self.cur = start[0], hit[0]
            return
        if not bs & BUTTON1:
            return
        if hit and (hit[1] or self.cur):
            link = self._link_at(hit[0])
            if link:
                return self.follow(*link)
            note = self.notes and self.notes.under(*hit[0][:3])
            if self.cur or note:
                self.cur, self.sel = hit[0], None
                return
        if self.cur:
            return
        if mx < W // 3:
            self._turn(self.page - step)
        elif mx > W * 2 // 3:
            if self.page + step < len(self.pages):
                self._turn(self.page + step)
        elif hit:
            self.cur, self.sel = hit[0], None
