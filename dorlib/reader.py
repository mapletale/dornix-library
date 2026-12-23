"""Reading mode: a book laid out in pages, one page or a two-page spread.

layout() and paginate() do not depend on curses and are tested on their own.
Every line knows which characters of the source paragraph it shows (Entry.start, Entry.end)
and every word on the screen has its position in the source text (Entry.words()), whatever
the page width and the justification are.
The Reader class is the screen: it shows pages, turns them, and offers the table of contents, search
and "go to page". The cursor, the selection and the notes are in cursor.py. The book file is never changed.
"""

import bisect
import re
import time

from . import anchors, notes as notes_
from .cursor import CursorMode
from .helptext import help_part
from .i18n import _
from .library import fold_same_length
from .noteslist import NotesList
from .textutil import display_width, char_width, to_latin, _simple
from .ui import clip

INDENT = 2              # first line of a paragraph
QUOTE = 4               # indent of quotes and epigraphs
MIN_PAGE = 36           # narrowest page of a two-page spread
MAX_PAGE = 66           # widest page, for comfortable reading
TITLE_PAGE = -1         # chapter index of the title page
_WORD = re.compile(r"\S+")
# keys that a plugin cannot take
READER_KEYS = set("qQnpvVbBmMlLfFuUcCtTgGNjJhHyYwW/+=-_?1234560 ") | {
    "Esc", "Enter", "Tab", "Backspace", "Up", "Down", "Left", "Right", "PgUp", "PgDn", "Home", "End", "Del", "Mouse", "Resize",
    "F1", "F3", "F4", "F5", "F7", "F9", "F10", "S-F7", "C-q", "M-x", "C-g", "C-f", "C-l", "C-c", "C-Ins", "M-Left",
    "C-Left", "C-Right", "C-Home", "C-End", "S-Left", "S-Right", "S-Up", "S-Down", "S-Home", "S-End", "S-PgUp", "S-PgDn"}


class Entry:
    """One line of the laid-out book: the characters start..end of a paragraph."""
    __slots__ = ("src", "start", "end", "style", "ci", "bi", "brk", "x", "fill")

    def __init__(self, src, start, end, style, ci, bi, x=0, fill=0):
        self.src = src          # source text of the whole paragraph
        self.start = start
        self.end = end
        self.style = style      # text, head, quote, attr, blank, sep, title
        self.ci = ci            # chapter index (-1: title page)
        self.bi = bi            # block index in the chapter (-1: chapter title)
        self.brk = False        # starts a new page
        self.x = x              # column inside the page
        self.fill = fill        # justify: stretch the line to this width

    def words(self):
        """[(column inside the page, position in the source text, word)]"""
        found = [(m.start(), m.group()) for m in _WORD.finditer(self.src, self.start, self.end)]
        gaps = len(found) - 1
        spaces = self.fill - sum(display_width(w) for _p, w in found)
        if not self.fill or not 0 < gaps <= spaces <= gaps * 4:    # too loose: better leave it ragged
            return [(self.x + display_width(self.src[self.start:pos]), pos, w) for pos, w in found]
        base, extra = divmod(spaces, gaps)
        out, x = [], self.x
        for i, (pos, w) in enumerate(found):
            out.append((x, pos, w))
            x += display_width(w) + base + (1 if i < extra else 0)
        return out

    @property
    def text(self):
        """The line as it is drawn, without the indent."""
        out, x = [], self.x
        for wx, _pos, w in self.words():
            out.append(" " * (wx - x) + w)
            x = wx + display_width(w)
        return "".join(out)

    def __repr__(self):
        return "Entry(%r, %s, %d, %d, %d..%d%s)" % (self.text, self.style, self.ci, self.bi,
                                                   self.start, self.end, ", brk" if self.brk else "")


# ---------------------------------------------------------------- wrapping
def wrap(text, first, rest=None):
    """Wrap text by words into [(start, end)] ranges of its characters.

    first and rest are the widths available to the first and to the other lines.
    A word wider than the line is cut into pieces."""
    rest = first if rest is None else rest
    n = len(text)
    simple = _simple(text)
    lines = []
    width = max(1, first)
    pos = 0
    while True:
        while pos < n and text[pos].isspace():
            pos += 1
        if pos >= n:
            return lines
        if simple:
            stop = pos + width              # one character is one cell
        else:
            stop, w = pos, 0
            while stop < n:
                cw = char_width(text[stop])
                if w + cw > width and stop > pos:
                    break
                w += cw
                stop += 1
        if stop >= n:
            end = n
        else:
            end = stop
            while end > pos and not text[end].isspace():
                end -= 1
            if end == pos:                  # no space: cut the word
                end = stop
        nxt = end
        while end > pos and text[end - 1].isspace():
            end -= 1
        lines.append((pos, end))
        pos = nxt
        width = max(1, rest)


# ---------------------------------------------------------------- layout
def layout(book, width, justify=False):
    """The whole book as a list of Entry lines for pages of the given width."""
    width = max(10, width)
    out = []

    def blank(ci, bi, after=0):
        out.append(Entry("", after, after, "blank", ci, bi))

    def centered(text, style, ci, bi, w=width):
        for a, b in wrap(text, w):
            out.append(Entry(text, a, b, style, ci, bi, x=max(0, (width - display_width(text[a:b])) // 2)))

    # title page
    if book.author:
        centered(book.author, "quote", TITLE_PAGE, 0)
        blank(TITLE_PAGE, 0, len(book.author))
    centered(book.title or "", "title", TITLE_PAGE, 1)
    if out:
        out[0].brk = True

    for ci, ch in enumerate(book.chapters):
        start = len(out)
        if ch.title:
            centered(ch.title, "head", ci, -1)
            blank(ci, -1, len(ch.title))
        elif ci > 0 and out and out[-1].style != "blank":
            blank(ci, -1)
        prev = None
        for bi, (kind, text) in enumerate(ch.blocks):
            if kind == "p":
                lines = wrap(text, width - INDENT, width)
                for j, (a, b) in enumerate(lines):
                    x = 0 if j else INDENT
                    fill = width - x if justify and j < len(lines) - 1 else 0
                    out.append(Entry(text, a, b, "text", ci, bi, x, fill))
            elif kind == "q":
                if prev not in ("q", "a"):
                    blank(ci, bi)
                for a, b in wrap(text, width - QUOTE - 2):
                    out.append(Entry(text, a, b, "quote", ci, bi, x=min(QUOTE, width // 3)))
            elif kind == "a":
                for a, b in wrap(text, width - QUOTE):
                    out.append(Entry(text, a, b, "attr", ci, bi, x=max(0, width - display_width(text[a:b]))))
                blank(ci, bi, len(text))
            elif kind == "v":
                lead = min(len(text) - len(text.lstrip(" ")), width // 3)
                for j, (a, b) in enumerate(wrap(text, width - lead, width - lead - 2)):
                    out.append(Entry(text, a, b, "text", ci, bi, x=lead + (2 if j else 0)))
            elif kind == "h":
                if out and out[-1].style != "blank":
                    blank(ci, bi)
                centered(text, "head", ci, bi, width - 4)
                blank(ci, bi, len(text))
            elif kind == "gap":
                if out and out[-1].style != "blank":
                    blank(ci, bi)
            elif kind == "sep":
                if out and out[-1].style != "blank":
                    blank(ci, bi)
                centered("*\u00a0\u00a0*\u00a0\u00a0*", "sep", ci, bi)
                blank(ci, bi, 1)
            prev = kind
        # a chapter with a title starts a new page; untitled parts just continue
        if start < len(out) and (ch.title or ci == 0):
            out[start].brk = True
    while out and out[-1].style == "blank":
        out.pop()
    return out


def paginate(entries, height):
    """Split lines into pages: [(first, end)] index ranges.

    Chapters start on a new page, blank lines never start a page, and a heading
    is not left alone at the bottom of a page."""
    height = max(3, height)
    pages = []
    start = None
    used = 0
    i = 0
    n = len(entries)
    while i < n:
        e = entries[i]
        if e.brk and start is not None and used:
            pages.append((start, i))
            start, used = None, 0
        if start is None:
            if e.style == "blank":
                i += 1
                continue
            start = i
        if e.style == "head" and used:
            j = i
            while j < n and entries[j].style == "head":
                j += 1
            need = (j - i) + 3          # the heading, the blank line after it, two lines of text
            if used + need > height:
                pages.append((start, i))
                start, used = i, 0
        if used >= height:
            pages.append((start, i))
            start, used = None, 0
            continue
        used += 1
        i += 1
    if start is not None and used:
        pages.append((start, n))
    if not pages:
        pages.append((0, 0))
    # drop blank lines at the end of each page
    out = []
    for a, b in pages:
        while b > a and entries[b - 1].style == "blank":
            b -= 1
        out.append((a, b))
    return out


# ---------------------------------------------------------------- the screen
class Reader(CursorMode):
    """run() shows the book; place() describes where the reader is, for the card."""

    SAVE_EVERY = 15         # seconds between calls of on_place while pages are turned

    def __init__(self, ui, book, place=None, cfg=None, on_place=None, notes=None, note=None):
        """notes: BookNotes, or None if the book is not in the library; note: the one to open the book at."""
        self.ui = ui
        self.book = book
        self.cfg = cfg if cfg is not None else {}
        self.on_place = on_place
        self.justify = bool(self.cfg.get("reader_justify", False))
        self.pagew = int(self.cfg.get("reader_width", MAX_PAGE) or MAX_PAGE)
        self.mode = self.cfg.get("reader_pages", "auto")      # auto, 1, 2
        found = anchors.resolve(book, place) or (anchors.resolve_range(book, place) or ())[:3] if place else None
        found = found or None
        self.lost = bool(place) and found is None
        self.pos = found or (TITLE_PAGE, 0, 0)
        self.page = 0
        self.needle = None
        self.hit = None         # (chapter, block, start) of the current search result
        self._key = None
        self.entries = []
        self.pages = [(0, 0)]
        self.two = False
        self._saved = time.monotonic()
        self.notes = notes
        self.trail = []         # places left by a jump, for "back"
        self._lines = []        # what is on the screen: [(row, left column of the page, Entry)]
        self._note = note
        self._peek = None       # the reading place, while only a note was looked at

    # ---------------------------------------------------------- geometry
    def _geometry(self, H, W):
        two = self.mode == "2" or (self.mode == "auto" and W >= 2 * MIN_PAGE + 14)
        if two and W < 2 * 20 + 6:
            two = False
        if two:
            pw = min(self.pagew, (W - 14) // 2)
        else:
            pw = min(self.pagew + 6, W - 6)
        ph = max(3, H - 4)
        return two, max(10, pw), ph

    def _relayout(self, H, W):
        two, pw, ph = self._geometry(H, W)
        key = (pw, ph, self.justify)
        if key != self._key:
            self.entries = layout(self.book, pw, self.justify)
            self.pages = paginate(self.entries, ph)
            self._page_of = []
            for pi, (_a, b) in enumerate(self.pages):
                self._page_of.extend([pi] * (b - len(self._page_of)))
            self._page_of.extend([len(self.pages) - 1] * (len(self.entries) - len(self._page_of)))
            self._keys = [(e.ci, e.bi, e.start) for e in self.entries]
            self._key = key
            # self.pos is kept as it is, so changing the window back returns to the same page
            self.page = self.page_for(self.cur[:3] if self.cur else self.pos)
        self.two = two
        self.pw, self.ph = pw, ph
        self._align()

    def _align(self):
        if self.two:
            self.page -= self.page % 2
        self.page = max(0, min(self.page, len(self.pages) - 1))

    def page_for(self, pos):
        """Index of the page that shows the character pos = (chapter, block, start)."""
        if not self.entries:
            return 0
        i = max(0, bisect.bisect_right(self._keys, tuple(pos)) - 1)
        return self._page_of[i]

    def _first_visible(self):
        """(chapter, block, start) of the first line on the current page."""
        a, b = self.pages[self.page]
        for e in self.entries[a:b]:
            if e.style != "blank":
                return e.ci, e.bi, e.start
        return self.pos

    def percent(self):
        n = len(self.pages)
        shown = self.page + (2 if self.two else 1)
        return 100.0 if shown >= n else self.page * 100.0 / (n - 1)

    def place(self):
        if self._peek:
            return self._peek
        a = anchors.make(self.book, *self.pos)
        a["percent"] = round(self.percent(), 1)
        return a

    def _turn(self, page):
        """Go to another page and remember the place."""
        old = self.page
        self.page = page
        self._align()
        if self.page == old:
            return
        self.pos = self._first_visible()
        self._peek = None
        if self.on_place and time.monotonic() - self._saved > self.SAVE_EVERY:
            self._saved = time.monotonic()
            self.on_place(self.place())

    def _jump(self, pos, remember=True):
        """Go to the page with an exact place."""
        old, was = self.page, self.pos
        self._turn(self.page_for(pos))
        if remember and self.page != old:
            self.trail = self.trail[-99:] + [was]
        if self.cur:
            self.cur, self.sel = self._word_at(tuple(pos)) or self.cur, None
            self._follow_page()

    def back(self):
        """Return to the place that was left by a link, the contents, a search or a note."""
        if not self.trail:
            self.ui.app.message(_("There is nowhere to go back to"))
            return
        self.leave_cursor()
        self._jump(self.trail.pop(), remember=False)

    def go_to_note(self, note):
        found = self.notes.places(note)
        if not found:
            self.ui.message(_("Notes"), _("The place of this note was not found in the text. "
                                          "The note itself is kept."))
            return
        self._jump(found[0][:3])
        if "place" not in note:
            self.cur, self.sel = self._word_at(found[0][:3]), None

    # ---------------------------------------------------------- loop
    def run(self):
        ui = self.ui
        old = getattr(ui, "overlay", None)
        ui.overlay = self.draw
        try:
            if self._note:
                self._relayout(*ui.size())
                peek = self.place()
                self.go_to_note(self._note)
                self._peek = peek
            while True:
                if self.notes and self.notes.lib.news:
                    ui.app.tell_plugins()
                self.draw()
                ui.refresh()
                k = ui.read_key()
                H, W = ui.size()
                self._relayout(H, W)
                step = 2 if self.two else 1
                last = len(self.pages) - 1
                ui.app.msg = None           # it has been on the screen; the next one may come at once
                if isinstance(k, tuple):
                    continue
                if len(k) == 1:
                    k = to_latin(k)         # the letters work in the Russian layout too
                if self.cur and self.cursor_key(k):
                    continue
                if k in ("Esc", "q", "Q", "F10", "F3", "C-q", "M-x"):
                    return self.place()
                if k in ("Right", "PgDn", " ", "n", "C-Right", "Down"):
                    if self.page + step <= last:
                        self._turn(self.page + step)
                elif k in ("Left", "PgUp", "Backspace", "p", "C-Left", "Up"):
                    self._turn(self.page - step)
                elif k in ("Home", "C-Home"):
                    self._turn(0)
                elif k in ("End", "C-End"):
                    self._turn(last)
                elif k in ("Enter", "v", "V"):
                    self.start_cursor()
                elif k[:2] == "S-" and k[2:] in ("Left", "Right", "Up", "Down", "Home", "End"):
                    self.start_cursor()
                    if self.cur:
                        self.cursor_key(k)
                elif k in ("b", "B", "m", "M"):
                    self.bookmark()
                elif k in ("l", "L", "F4"):
                    self.list_notes()
                elif k in ("f", "F"):
                    self.footnotes()
                elif k in ("u", "U", "M-Left"):
                    self.back()
                elif k in ("t", "T"):
                    self.translate()
                elif k in ("Tab", "c", "C", "F9"):
                    self.contents()
                elif k in ("g", "G", "C-g", "F5"):
                    self.goto()
                elif k in ("/", "F7", "C-f"):
                    self.find(ask=True)
                elif k in ("S-F7", "N", "C-l") and self.needle:
                    self.find(ask=False)
                elif k in ("j", "J"):
                    self.justify = not self.justify
                    self.cfg["reader_justify"] = self.justify
                elif k in ("+", "="):
                    self.pagew = min(120, self.pagew + 4)
                    self.cfg["reader_width"] = self.pagew
                elif k in ("-", "_"):
                    self.pagew = max(24, self.pagew - 4)
                    self.cfg["reader_width"] = self.pagew
                elif k in ("1", "2", "0"):
                    self.mode = {"1": "1", "2": "2", "0": "auto"}[k]
                    self.cfg["reader_pages"] = self.mode
                elif k in ("F1", "h", "H", "?"):
                    self.ui.view_text(_("Reading mode"), help_part("reading"))
                elif k == "Mouse":
                    self._mouse()
                else:
                    self.plugin_key(k)
                self._follow_page()
        finally:
            ui.overlay = old

    # ---------------------------------------------------------- commands
    def contents(self):
        items, targets = [], []
        cur = 0
        found = [((ci, -1, 0), ch.title) for ci, ch in enumerate(self.book.chapters) if ch.title]
        if len(found) <= 3:     # the whole book may be one section: its headings are the chapters
            found += [((ci, bi, 0), "  " + b[1]) for ci, ch in enumerate(self.book.chapters)
                      for bi, b in enumerate(ch.blocks) if b[0] == "h" and b[1].strip()]
        for target, title in sorted(found):
            pg = self.page_for(target)
            if pg <= self.page:
                cur = len(items)
            items.append((title, pg + 1))
            targets.append(target)
        if not items:
            self.ui.message(_("Contents"), _("This book has no chapters."))
            return
        _H, W = self.ui.size()
        tw = min(70, W - 16)
        rows = []
        for title, num in items:
            t = title if display_width(title) <= tw else title[:tw - 1] + "\u2026"
            rows.append(t + " " * max(1, tw - display_width(t) + 2) + str(num))
        i = self.ui.choose(_("Contents"), rows, cur,
                           hint=_("Enter - go to chapter, Esc - back"), filterable=True)
        if i is not None:
            self._jump(targets[i])

    def goto(self):
        n = len(self.pages)
        v = self.ui.prompt(_("Go to page"), _("Page (1-%d) or percent (50%%):") % n, "", width=50)
        if not v:
            return
        v = v.strip()
        try:
            if v.endswith("%"):
                p = int(float(v[:-1].replace(",", ".")) * (n - 1) / 100)
            else:
                p = int(v) - 1
        except (ValueError, OverflowError):
            return
        p = max(0, min(n - 1, p))
        self._jump(self._keys[self.pages[p][0]])

    def _hits(self):
        """All places of the search text, in the order of the book."""
        n = len(self.needle)
        for ci, bi, text in anchors.blocks(self.book):
            low = fold_same_length(text)
            i = low.find(self.needle)
            while i >= 0:
                yield ci, bi, i
                i = low.find(self.needle, i + n)

    def find(self, ask=True):
        if ask:
            v = self.ui.prompt(_("Find"), _("Text:"), self.needle or "", width=56)
            if not v or not v.strip():
                return
            self.needle = fold_same_length(v)
            self.hit = None
        a, b = self.pages[self.page][0], self.pages[min(self.page + self.two, len(self.pages) - 1)][1]
        visible = self._keys[a] <= self.hit < self._keys[b] if self.hit and b < len(self._keys) \
            else bool(self.hit) and self.hit >= self._keys[a]
        start = self.hit if visible else self._first_visible()
        first = None
        for h in self._hits():
            if first is None:
                first = h
            if h > start or (not visible and h == start):
                self.hit = h
                self._jump(h, ask)
                return
        if first is None:
            self.ui.message(_("Find"), _("Not found: %s") % self.needle)
            return
        self.hit = first
        self._jump(first, ask)
        self.ui.app.message(_("Search wrapped to the start of the book"))

    def list_notes(self):
        if not self._can_note():
            return
        note = NotesList(self.ui.app, self.notes.book_id, self.notes).run()
        self.notes.load()
        if note:
            self.go_to_note(note)

    # ---------------------------------------------------------- drawing
    def draw(self):
        ui = self.ui
        p = ui.pal
        H, W = ui.size()
        self._relayout(H, W)
        base = p["text"]
        self._lines = []
        for y in range(H):
            ui.fill(y, 0, W, base)
        # header: book and chapter
        ui.fill(0, 0, W, p["status"])
        a, b = self.pages[self.page]
        ci = next((e.ci for e in self.entries[a:b] if e.ci >= 0), -1)
        chap = next((self.book.chapters[c].title for c in range(ci, -1, -1) if self.book.chapters[c].title), "")
        head = self.book.title
        if self.book.author:
            head = "%s - %s" % (self.book.author, head)
        if chap and chap != self.book.title:
            head += "  |  " + chap
        ui.put(0, 1, head, p["status_hi"], W - 2)
        # pages
        n = len(self.pages)
        if self.two:
            gap = 6
            left_x = max(1, (W - 2 * self.pw - gap) // 2)
            xs = [left_x, left_x + self.pw + gap]
            mid = left_x + self.pw + gap // 2
            for y in range(2, 2 + self.ph):
                ui.put(y, mid, "\u2502", p["margin"])
        else:
            xs = [max(1, (W - self.pw) // 2)]
        for k, x0 in enumerate(xs):
            pi = self.page + k
            if pi >= n:
                break
            self._draw_page(pi, x0)
            num = str(pi + 1)
            ui.put(H - 2, x0 + (self.pw - len(num)) // 2, num, p["linenum"])
        # status line
        shown = "%d-%d" % (self.page + 1, min(n, self.page + 2)) if self.two and self.page + 1 < n \
            else "%d" % (self.page + 1)
        left = _(" Page %s of %d  %d%% ") % (shown, n, int(self.percent()))
        hint = _("<- -> turn  Enter select  Tab contents  L notes  / find  F1 keys ")
        if self.cur:
            note = self._here()
            if self.sel:
                left = _(" Words selected: %d ") % len(notes_.WORD.findall(self.selected_text()))
            elif note and note["comment"]:
                left = " * " + clip(" ".join(note["comment"].split()), max(10, W // 2))[0] + " "
            hint = _("Shift+arrows select  1-6 color  C comment  Enter menu ")
        ui.fill(H - 1, 0, W, p["status"])
        ui.put(H - 1, 0, left, p["status_hi"], W)
        hx = display_width(left) + 2
        if W - hx > 10:
            while display_width(hint) > W - hx and "  " in hint:       # what is less useful goes first
                hint = hint.rpartition("  ")[0] + " " if self.cur else hint.partition("  ")[2]
            ui.put(H - 1, max(hx, W - display_width(hint)), hint, p["status"], W - hx)
        if getattr(ui.app, "msg", None) and time.monotonic() - getattr(ui.app, "msg_time", 0) < 3:
            ui.fill(H - 1, 0, W, p["status"])
            ui.put(H - 1, 0, " " + ui.app.msg[0] + " ", p["status_acc"], W)

    def _draw_page(self, pi, x0):
        ui = self.ui
        p = ui.pal
        a, b = self.pages[pi]
        lines = self.entries[a:b]
        y0 = 2
        if lines and lines[0].ci == TITLE_PAGE:
            y0 += max(0, (self.ph - len(lines)) // 3)
        styles = {"text": p["text"], "blank": p["text"], "head": p["syn_tag"],
                  "title": p["syn_tag"], "quote": p["text"], "attr": p["syn_com"],
                  "sep": p["syn_com"]}
        for i, e in enumerate(lines[:self.ph]):
            if e.style == "blank":
                continue
            y = y0 + i
            words = e.words()
            ui.put(y, x0 + e.x, e.text, styles[e.style], self.pw - e.x)
            self._lines.append((y, x0, e))
            if e.style == "sep":
                continue
            where = (e.ci, e.bi)
            self._mark(y, x0, words, [(a, b) for a, b, _w in self.book.links.get(where, [])], p["syn_key"])
            if self.notes:
                self._draw_notes(y, x0, e, words)
            if self.needle and e.style != "sep" and e.ci != TITLE_PAGE:
                self._mark(y, x0, words, self._found(e), p["match"])
            if self.cur:
                self._draw_cursor(y, x0, e, words)

    def _draw_notes(self, y, x0, e, words):
        """Highlights, and signs in the margin: > bookmark, * comment, the number of the color
        if the terminal has few colors."""
        ui, p, where = self.ui, self.ui.pal, (e.ci, e.bi)
        signs = ""
        if any(e.start <= pos < e.end or pos == e.start for pos, _n in self.notes.marks.get(where, [])):
            signs = ">"
        for a, b, note in self.notes.at.get(where, []):
            if note["color"]:
                self._mark(y, x0, words, [(a, b)], p["hl_" + note["color"]])
            if e.start <= a < e.end or y == 2 and a <= e.start < b:
                if note["color"] and p.few and not signs:
                    signs = str(notes_.COLORS.index(note["color"]) + 1)
                if note["comment"] and "*" not in signs:
                    signs += "*"
        if signs:
            ui.put(y, x0 - 2, signs[:2], p["syn_num"])

    def _draw_cursor(self, y, x0, e, words):
        if self.sel:
            start, end = self.selection()
            here = (e.ci, e.bi)
            if start[:2] <= here <= end[:2]:
                self._mark(y, x0, words, [(start[2] if here == start[:2] else 0,
                                           end[2] if here == end[:2] else len(e.src))], self.ui.pal["sel"])
        if self.cur[:2] == (e.ci, e.bi):
            self._mark(y, x0, words, [notes_.core(e.src, *self.cur[2:])], self.ui.pal["draw_cursor"])

    def _found(self, e):
        """Search results that touch the line, also those that began on the line above."""
        n = len(self.needle)
        frm = max(0, e.start - n + 1)
        low = fold_same_length(e.src[frm:e.end + n - 1])
        i = low.find(self.needle)
        while i >= 0:
            yield frm + i, frm + i + n
            i = low.find(self.needle, i + n)

    def _mark(self, y, x0, words, spans, attr):
        """Paint ranges of source characters over a drawn line."""
        for s, t in spans:
            end = None          # column where the previous painted word ended
            for wx, pos, w in words:
                a, b = max(s, pos), min(t, pos + len(w))
                if a >= b:
                    continue
                x = wx + display_width(w[:a - pos])
                if end is not None:
                    self.ui.fill(y, x0 + end, x - end, attr)
                self.ui.put(y, x0 + x, w[a - pos:b - pos], attr)
                end = x + display_width(w[a - pos:b - pos])
