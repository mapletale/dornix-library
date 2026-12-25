"""UI elements: frames, input fields, dialogs, lists, file chooser."""

import curses
import os
import stat
import sys
import time

from . import net
from .i18n import _, N_
from .query import fold
from .textutil import (display_width, char_width, to_latin, to_cyrillic, word_left, word_right,
                       wrap_points, x_to_col)


STATES = {"on": N_("on"), "off": N_("off"), "failed": N_("error")}


def state_text(state):
    """on, off or error in words, as a column of a list."""
    names = {k: _(v) for k, v in STATES.items()}
    room = max(map(len, names.values()))
    return names[state].ljust(room) + "  "


def clip(s, w):
    """Cut a string to the screen width w."""
    out = []
    cur = 0
    for ch in s:
        cw = char_width(ch) if ch >= " " and ch != "\x7f" else 1
        if cur + cw > w:
            break
        out.append(ch if " " <= ch < "\x7f" or "\x9f" < ch < "\ud800" or ch > "\udfff" else "?")
        cur += cw
    return "".join(out), cur


def clip_left(s, w):
    """Cut the start of a string, keeping the last w columns (with an ellipsis)."""
    if display_width(s) <= w:
        return s
    out = []
    cur = 3
    for ch in reversed(s):
        cw = char_width(ch)
        if cur + cw > w:
            break
        out.append(ch)
        cur += cw
    return "..." + "".join(reversed(out))


def hot_match(key, hot):
    """Does the pressed key match the hotkey letter (in any keyboard layout)?"""
    if not isinstance(key, str) or len(key) != 1 or not hot:
        return False
    k = key.lower()
    h = hot.lower()
    return k == h or to_latin(k) == to_latin(h) or to_cyrillic(k) == h


def parse_hot(label):
    """'&File' -> ('File', 0)."""
    i = label.find("&")
    if i < 0:
        return label, -1
    return label[:i] + label[i + 1:], i


class UI:
    def __init__(self, app):
        self.app = app

    @property
    def scr(self):
        return self.app.scr

    @property
    def pal(self):
        return self.app.pal

    def size(self):
        return self.scr.getmaxyx()

    # ---------------------------------------------------------- drawing
    def put(self, y, x, s, attr=0, w=None):
        h, W = self.size()
        if y < 0 or y >= h or x >= W:
            return 0
        if w is None:
            w = W - x
        w = min(w, W - x)
        s, used = clip(s, w)
        try:
            self.scr.addstr(y, x, s, attr)
        except curses.error:
            pass
        return used

    def fill(self, y, x, w, attr=0, ch=" "):
        h, W = self.size()
        if y < 0 or y >= h or w <= 0:
            return
        w = min(w, W - x)
        try:
            self.scr.addstr(y, x, ch * w, attr)
        except curses.error:
            pass

    def put_hot(self, y, x, label, attr, hot_attr, w=None):
        text, i = parse_hot(label)
        n = self.put(y, x, text, attr, w)
        if 0 <= i < len(text):
            self.put(y, x + display_width(text[:i]), text[i], hot_attr)
        return n

    def shadow(self, y, x, h, w):
        H, W = self.size()
        attr = self.pal["shadow"]
        for yy in range(y + 1, y + h + 1):
            if 0 <= yy < H:
                for xx in (x + w, x + w + 1):
                    if 0 <= xx < W:
                        try:
                            self.scr.chgat(yy, xx, 1, attr)
                        except curses.error:
                            pass
        yy = y + h
        if 0 <= yy < H:
            xs = max(0, x + 2)
            n = min(w, W - xs)
            if n > 0:
                try:
                    self.scr.chgat(yy, xs, n, attr)
                except curses.error:
                    pass

    def frame(self, y, x, h, w, title="", attr=None, border_attr=None, title_attr=None,
              shadow=True):
        p = self.pal
        attr = p["dialog"] if attr is None else attr
        border_attr = p["dialog_border"] if border_attr is None else border_attr
        title_attr = p["dialog_title"] if title_attr is None else title_attr
        b = p.border
        if shadow:
            self.shadow(y, x, h, w)
        self.put(y, x, b[0] + b[4] * (w - 2) + b[1], border_attr)
        for i in range(1, h - 1):
            self.put(y + i, x, b[5], border_attr)
            self.fill(y + i, x + 1, w - 2, attr)
            self.put(y + i, x + w - 1, b[5], border_attr)
        self.put(y + h - 1, x, b[2] + b[4] * (w - 2) + b[3], border_attr)
        if title:
            t, tw = clip(" " + title + " ", w - 4)
            self.put(y, x + (w - tw) // 2, t, title_attr)

    def hline(self, y, x, w, attr=None):
        b = self.pal.border
        attr = self.pal["dialog_border"] if attr is None else attr
        self.put(y, x, b[6] + "─" * (w - 2) + b[7], attr)

    def centered_box(self, h, w):
        H, W = self.size()
        w = min(w, W - 2)
        h = min(h, H - 2)
        return max(0, (H - h) // 2), max(0, (W - w) // 2), h, w

    overlay = None      # a full-screen view (reader) draws the background of its dialogs

    def background(self):
        if self.overlay:
            self.overlay()
        else:
            self.app.draw(show_cursor=False)

    def read_key(self):
        k = None
        while k is None:        # wake up now and then: a signal that came just before the wait
            k = self.app.keys.read(1000)    # (the terminal was closed) must not wait for a key
        if k == "Resize":
            try:
                curses.update_lines_cols()
            except AttributeError:
                pass
        return k

    cursor_vis = 1

    def refresh(self, cursor=None):
        if cursor:
            try:
                curses.curs_set(self.cursor_vis)
                self.scr.move(*cursor)
            except curses.error:
                pass
        else:
            try:
                curses.curs_set(0)
            except curses.error:
                pass
        self.scr.refresh()

    # ---------------------------------------------------------- dialogs
    def message(self, title, text, error=False):
        lines = []
        for para in text.split("\n"):
            lines.extend(_wrap(para, 60) or [""])
        w = max(max((display_width(l) for l in lines), default=10), display_width(title) + 4, 20) + 6
        h = len(lines) + 4
        while True:
            self.background()
            y, x, h, w = self.centered_box(h, w)
            attr = self.pal["error"] if error else self.pal["dialog"]
            self.frame(y, x, h, w, title, attr=attr if error else None,
                       border_attr=attr if error else None,
                       title_attr=attr if error else None)
            for i, l in enumerate(lines[: h - 4]):
                self.put(y + 1 + i, x + 3, l, attr, w - 6)
            btn = "[ OK ]"
            self.put(y + h - 2, x + (w - len(btn)) // 2, btn, self.pal["button_sel"])
            self.refresh()
            k = self.read_key()
            if k in ("Enter", "Esc", " ") or k == "Mouse" and self._mouse_click():
                return

    def _mouse_click(self):
        try:
            _id, mx, my, _z, bstate = getmouse()
        except curses.error:
            return False
        return bool(bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED |
                              curses.BUTTON1_RELEASED))

    def confirm(self, title, text, buttons=None, default=0, cancel=None):
        """Question with buttons. Return the value of the chosen button or cancel."""
        if buttons is None:
            buttons = ((_("&Yes"), True), (_("&No"), False))
        sel = default
        while True:
            H, W = self.size()
            # on a narrow screen the text wraps narrower and the buttons get more compact
            lines = []
            for para in text.split("\n"):
                lines.extend(_wrap(para, max(10, min(60, W - 8))) or [""])
            names = [parse_hot(b[0]) for b in buttons]
            for style in ("wide", "tight", "letter"):
                if style == "wide":
                    labels, gap, off = ["[ " + t + " ]" for t, _h in names], 2, 2
                elif style == "tight":
                    labels, gap, off = ["[" + t + "]" for t, _h in names], 1, 1
                else:   # underlined letters only
                    labels = ["[" + (t[hi] if hi >= 0 else t[:1]) + "]" for t, hi in names]
                    gap, off = 1, 1
                bw = sum(len(l) for l in labels) + gap * (len(labels) - 1)
                if bw <= W - 4:
                    break
            letters = style == "letter"
            w = max(max((display_width(l) for l in lines), default=10), bw, display_width(title) + 4) + 6
            h = len(lines) + 4
            self.background()
            y, x, h, w = self.centered_box(h, w)
            rows = h - 4 if h >= len(lines) + 4 else max(0, h - 3)   # no empty line when space is tight
            self.frame(y, x, h, w, title)
            for i, l in enumerate(lines[:rows]):
                self.put(y + 1 + i, x + 3, l, self.pal["dialog"], w - 6)
            bx = x + (w - bw) // 2
            pos = []
            for i, (b, l) in enumerate(zip(buttons, labels)):
                a = self.pal["button_sel"] if i == sel else self.pal["button"]
                text_, hi = parse_hot(b[0])
                if letters:
                    text_, hi = (text_[hi] if hi >= 0 else text_[:1]), 0
                self.put(y + h - 2, bx, l, a)
                if hi >= 0:
                    self.put(y + h - 2, bx + off + hi, text_[hi],
                             a | curses.A_UNDERLINE if i == sel else self.pal["dialog_hot"] | curses.A_UNDERLINE)
                pos.append((bx, bx + len(l)))
                bx += len(l) + gap
            self.refresh()
            k = self.read_key()
            if k in ("Left", "S-Tab"):
                sel = (sel - 1) % len(buttons)
            elif k in ("Right", "Tab"):
                sel = (sel + 1) % len(buttons)
            elif k == "Enter" or k == " ":
                return buttons[sel][1]
            elif k == "Esc":
                return cancel
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if my == y + h - 2 and bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                    for i, (a, b) in enumerate(pos):
                        if a <= mx < b:
                            return buttons[i][1]
            elif isinstance(k, str) and len(k) == 1:
                kl = k.lower()
                # first the button letter as is (Д, Н, О...), then the Latin mnemonic alias
                for b in buttons:
                    t, hi = parse_hot(b[0])
                    if hi >= 0 and kl == t[hi].lower():
                        return b[1]
                for b in buttons:
                    word = parse_hot(b[0])[0].split(",")[0].split()[0].lower()
                    if kl == _ALIASES.get(word):
                        return b[1]

    def choose(self, title, items, selected=0, width=None, hint=None, filterable=False):
        """Choose from a list. items: strings or (string, role). Return the index or None."""
        query = ""
        top = 0
        sel = max(0, min(selected, len(items) - 1))
        # there may be tens of thousands of lines: what can be counted once is counted before the loop
        texts = [(it[0] if isinstance(it, tuple) else it) for it in items]
        widest = width or max([display_width(t) for t in texts] + [
            display_width(title) + 4, 24, display_width(hint or "") - 2]) + 6
        folded = [fold(t) for t in texts] if filterable else []
        vis, shown = range(len(items)), ""
        while True:
            if filterable and query != shown:
                word, shown = fold(query), query
                vis = [i for i, t in enumerate(folded) if word in t]
            if sel not in vis:
                sel = vis[0] if vis else -1
            H, W = self.size()
            w = min(widest, W - 4)
            extra = 1 if (filterable or hint) else 0
            h = min(len(vis), H - 6 - extra) + 2 + extra
            h = max(h, 3 + extra)
            self.background()
            y, x, h, w = self.centered_box(h, w)
            self.frame(y, x, h, w, title)
            rows = max(1, h - 2 - extra)
            idx = vis.index(sel) if sel in vis else 0
            if idx < top:
                top = idx
            if idx >= top + rows:
                top = idx - rows + 1
            for i in range(rows):
                j = top + i
                if j >= len(vis):
                    break
                it = items[vis[j]]
                text, role = (it if isinstance(it, tuple) else (it, None))
                if vis[j] == sel:
                    a = self.pal["list_sel_dir"] if role == "dir" else self.pal["list_sel"]
                else:
                    a = self.pal["list_dir"] if role == "dir" else self.pal["dialog"]
                self.fill(y + 1 + i, x + 1, w - 2, a)
                self.put(y + 1 + i, x + 2, text, a, w - 4)
            if len(vis) > rows:
                self._scrollbar(y + 1, x + w - 1, rows, top, len(vis))
            if extra:
                if filterable:
                    line = _("Filter: ") + query if query else (hint or _("Start typing to filter"))
                else:
                    line = hint
                self.put(y + h - 2, x + 2, line, self.pal["dialog_hot"], w - 4)
            self.refresh()
            k = self.read_key()
            if k == "Esc":
                if query:
                    query = ""
                    continue
                return None
            if k == "Enter":
                return sel if sel >= 0 else None
            if not vis:
                if k == "Backspace":
                    query = query[:-1]
                elif filterable and isinstance(k, str) and len(k) == 1:
                    query += k
                continue
            idx = vis.index(sel) if sel in vis else 0
            if k == "Up":
                idx = (idx - 1) % len(vis)
            elif k == "Down":
                idx = (idx + 1) % len(vis)
            elif k == "PgUp":
                idx = max(0, idx - rows)
            elif k == "PgDn":
                idx = min(len(vis) - 1, idx + rows)
            elif k in ("Home", "C-Home"):
                idx = 0
            elif k in ("End", "C-End"):
                idx = len(vis) - 1
            elif k == "Backspace" and filterable:
                query = query[:-1]
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if bs & curses.BUTTON4_PRESSED:
                    idx = max(0, idx - 3)
                elif bs & _BUTTON5:
                    idx = min(len(vis) - 1, idx + 3)
                elif y + 1 <= my < y + 1 + rows and x <= mx < x + w:
                    j = top + my - y - 1
                    if j < len(vis):
                        if vis[j] == sel and bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                            now = time.monotonic()
                            if now - getattr(self, "_last_click", 0) < 0.5:
                                return sel
                            self._last_click = now
                        idx = j
                        if bs & curses.BUTTON1_DOUBLE_CLICKED:
                            return vis[j]
                        self._last_click = time.monotonic()
            elif isinstance(k, str) and len(k) == 1:
                if filterable:
                    query += k
                    continue
                # jump by first letter
                for step in range(1, len(vis) + 1):
                    j = (idx + step) % len(vis)
                    t = texts[vis[j]].strip()
                    if t and hot_match(k, t[0]):
                        idx = j
                        break
            sel = vis[idx]

    def check_list(self, title, rows, toggle, new=None, hint=None, start=0):
        """A list with marks; typing filters it. rows() -> [(mark, text)], toggle(index) is called at
        once for every change (True closes the list), new(text) adds a line."""
        query, sel, top = "", start, 0
        while True:
            items = rows()
            vis = [i for i, (_m, t) in enumerate(items) if fold(query) in fold(t)]
            word = " ".join(query.split())
            if new and word and word.lower() not in [t.lower() for _m, t in items]:
                vis.append(-1)
            sel = max(0, min(sel, len(vis) - 1))
            H, W = self.size()
            w = min(W - 4, max([display_width(t) for _m, t in items] + [display_width(title), 44]) + 10)
            h = max(5, min(max(len(vis), 6), H - 7) + 3)
            self.background()
            y, x, h, w = self.centered_box(h, w)
            self.frame(y, x, h, w, title)
            n = max(1, h - 3)
            top = max(sel - n + 1, min(top, sel))
            for row, i in enumerate(vis[top:top + n]):
                mark, text = items[i] if i >= 0 else ("+", _("New: %s") % word)
                a = self.pal["list_sel"] if top + row == sel else self.pal["dialog"]
                self.fill(y + 1 + row, x + 1, w - 2, a)
                self.put(y + 1 + row, x + 2, "%s  %s" % (mark, text), a, w - 4)
            if len(vis) > n:
                self._scrollbar(y + 1, x + w - 1, n, top, len(vis))
            line = _("Filter: ") + query if query else hint or _("Enter - on/off, letters - filter, Esc - done")
            self.put(y + h - 2, x + 2, line, self.pal["dialog_hot"], w - 4)
            self.refresh()
            k = self.read_key()
            if k == "Esc":
                if not query:
                    return
                query = ""
            elif k == "Enter" and vis:
                if vis[sel] >= 0:
                    if toggle(vis[sel]):
                        return
                else:
                    new(word)
                    query = ""
            elif k in ("Up", "Down"):
                sel += 1 if k == "Down" else -1
            elif k in ("PgUp", "PgDn"):
                sel += n if k == "PgDn" else -n
            elif k in ("Home", "End"):
                sel = 0 if k == "Home" else len(vis) - 1
            elif k == "Backspace":
                query = query[:-1]
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if bs & curses.BUTTON4_PRESSED or bs & _BUTTON5:
                    sel += 3 if bs & _BUTTON5 else -3
                elif (y + 1 <= my < y + 1 + n and x < mx < x + w - 1 and top + my - y - 1 < len(vis)
                        and bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED)):
                    sel = top + my - y - 1
                    if vis[sel] >= 0 and toggle(vis[sel]):
                        return
            elif isinstance(k, str) and len(k) == 1 and k.isprintable():
                query += k
                sel = 0

    def _scrollbar(self, y, x, h, top, total):
        if total <= h or h < 2:
            return
        a = self.pal["dialog_border"]
        thumb = max(1, h * h // total)
        pos = (h - thumb) * top // max(1, total - h)
        for i in range(h):
            self.put(y + i, x, "█" if pos <= i < pos + thumb else "░", a)

    def form(self, title, fields, width=60):
        """Form with input fields and check boxes.

        fields: list of dicts:
          {"type": "edit", "name", "label", "value", "history": [..]}
          {"type": "check", "name", "label" (with &), "value": bool}
        Return a dict of values or None.
        """
        edits = []
        for f in fields:
            if f["type"] == "edit":
                f["_w"] = LineEdit(str(f.get("value", "")), f.get("history"))
                edits.append(f)
        focus = 0
        n = len(fields)
        while True:
            H, W = self.size()
            h = 2 + sum(2 if f["type"] == "edit" else 1 for f in fields) + 2
            self.background()
            y, x, h, w = self.centered_box(h, width)
            self.frame(y, x, h, w, title)
            yy = y + 1
            cur = None
            for i, f in enumerate(fields):
                if f["type"] == "edit":
                    self.put(yy, x + 3, f["label"], self.pal["dialog"], w - 6)
                    yy += 1
                    a = self.pal["input_focus"] if i == focus else self.pal["input"]
                    c = f["_w"].draw(self, yy, x + 3, w - 6, a, i == focus)
                    if i == focus:
                        cur = c
                    yy += 1
                else:
                    mark = "[x]" if f["value"] else "[ ]"
                    a = self.pal["list_sel"] if i == focus else self.pal["dialog"]
                    self.put(yy, x + 3, mark + " ", a)
                    self.put_hot(yy, x + 7, f["label"], a,
                                 a if i == focus else self.pal["dialog_hot"], w - 10)
                    if i == focus:
                        cur = (yy, x + 4)
                    yy += 1
            hint = _("Enter - OK   Esc - cancel   Tab - next field")
            self.put(y + h - 2, x + 3, hint, self.pal["dialog_hot"], w - 6)
            self.refresh(cur)
            k = self.read_key()
            f = fields[focus]
            if k == "Esc":
                return None
            if k == "Enter":
                res = {}
                for ff in fields:
                    res[ff["name"]] = ff["_w"].text if ff["type"] == "edit" else ff["value"]
                return res
            if k in ("Tab", "Down"):
                focus = (focus + 1) % n
                continue
            if k in ("S-Tab", "Up"):
                focus = (focus - 1) % n
                continue
            if isinstance(k, str) and k.startswith("M-") and len(k) == 3:
                hit = False
                for i, ff in enumerate(fields):
                    if ff["type"] == "check":
                        t, hi = parse_hot(ff["label"])
                        if hi >= 0 and hot_match(k[2], t[hi]):
                            ff["value"] = not ff["value"]
                            hit = True
                if hit:
                    continue
            if f["type"] == "edit":
                if k in ("Up", "Down"):
                    continue
                f["_w"].handle(k)
            else:
                if k == " ":
                    f["value"] = not f["value"]

    def prompt(self, title, label, value="", history=None, width=60):
        r = self.form(title, [{"type": "edit", "name": "v", "label": label, "value": value,
                                "history": history}], width)
        return None if r is None else r["v"]

    def edit_text(self, title, text=""):
        """Edit a text of several lines. Return the new text or None."""
        box = TextBox(text)
        while True:
            H, W = self.size()
            self.background()
            y, x, h, w = self.centered_box(max(8, H * 2 // 3), max(50, W * 2 // 3))
            self.frame(y, x, h, w, title)
            cur = box.draw(self, y + 1, x + 2, h - 3, w - 4, self.pal["input"])
            self.put(y + h - 2, x + 2, _("F2 - save   Esc - cancel   Enter - new line"),
                     self.pal["dialog_hot"], w - 4)
            self.refresh(cur)
            k = self.read_key()
            if k in ("F2", "C-s"):
                return box.text
            if k == "Esc":
                if box.text == text or self.confirm(title, _("Discard the changes?"), default=1, cancel=False):
                    return None
                continue
            box.handle(k, h - 4)

    def wait(self, title, text, fn):
        """Run fn(task) in the background while a window is shown. Return its result; its errors are raised
        here, Esc raises net.Cancelled."""
        task = net.Task(fn)
        task.wait(0.15)             # quick work does not make a window flash
        while not task.done():
            self.background()
            note = task.note or text
            y, x, h, w = self.centered_box(5, max(44, display_width(note) + 6))
            self.frame(y, x, h, w, title)
            self.put(y + 1, x + 3, note, self.pal["dialog"], w - 6)
            self.put(y + 3, x + 3, _("Esc - stop"), self.pal["dialog_hot"], w - 6)
            self.refresh()
            if self.app.keys.read(100) == "Esc":
                task.stopped = True
                raise net.Cancelled()
        if task.error:
            raise task.error
        return task.result

    def progress(self, title, line, done, total):
        """Draw a window with a bar."""
        self.background()
        y, x, h, w = self.centered_box(6, 60)
        self.frame(y, x, h, w, title)
        self.put(y + 1, x + 3, line, self.pal["dialog"], w - 6)
        bar = (w - 6) * min(done, total) // max(1, total)
        self.put(y + 2, x + 3, "\u2588" * bar + "\u2591" * (w - 6 - bar), self.pal["dialog_border"], w - 6)
        self.put(y + 4, x + 3, _("Esc - stop"), self.pal["dialog_hot"], w - 6)
        self.refresh()

    def view_text(self, title, text, keys=(), hint="", beside=None):
        """Show a long text. Return the key that closed the window; keys: more keys that close it.
        beside: a row of the screen the window should not cover."""
        lines = text.split("\n")
        top = 0
        while True:
            H, W = self.size()
            w = min(max([display_width(l) for l in lines] + [display_width(hint)]) + 6, W - 4)
            h = min(len(lines) + 2, H - 2)
            below = beside is not None and H - beside - 3 >= beside - 1
            if beside is not None and H >= 14:
                h = min(h, max(5, H - beside - 3 if below else beside - 1))
            self.background()
            y, x, h, w = self.centered_box(h, w)
            if beside is not None and H >= 14:
                y = beside + 1 if below else max(0, beside - h)
            self.frame(y, x, h, w, title)
            rows = max(1, h - 2)
            top = max(0, min(top, len(lines) - rows))
            for i in range(rows):
                if top + i < len(lines):
                    l = lines[top + i]
                    a = self.pal["dialog"]
                    if l.startswith("## "):
                        l = l[3:]
                        a = self.pal["dialog_title"]
                    self.put(y + 1 + i, x + 2, l, a, w - 4)
            self._scrollbar(y + 1, x + w - 1, rows, top, len(lines))
            if hint:
                self.put(y + h - 1, x + 2, " " + hint + " ", self.pal["dialog_hot"], w - 4)
            self.refresh()
            k = self.read_key()
            if k in ("Esc", "Enter", "F1", "F10", "q") or isinstance(k, str) and to_latin(k) in keys:
                return to_latin(k)
            if k == "Up":
                top -= 1
            elif k == "Down":
                top += 1
            elif k in ("PgUp",):
                top -= rows - 1
            elif k in ("PgDn", " "):
                top += rows - 1
            elif k in ("Home", "C-Home"):
                top = 0
            elif k in ("End", "C-End"):
                top = len(lines)
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if bs & curses.BUTTON4_PRESSED:
                    top -= 3
                elif bs & _BUTTON5:
                    top += 3

    def file_dialog(self, title, start_dir=None, name="", accept=None, folders=False):
        """File chooser dialog. Return a path or None.

        accept(name) tells which files are listed; folders=True chooses a folder
        with the "." line at the top."""
        cwd = os.path.abspath(start_dir or os.getcwd())
        edit = LineEdit(name)
        edit.fresh = False
        sel = 0
        top = 0
        entries = None
        filter_text = None

        def listing(path):
            found = _list_dir(path)
            if folders:
                return [(".", True, 0, 0)] + [e for e in found if e[1]]
            return [e for e in found if e[1] or accept is None or accept(e[0])]

        while True:
            if entries is None:
                entries = listing(cwd)
                sel, top = 0, 0
            q = edit.text if "/" not in edit.text and os.sep not in edit.text else ""
            vis = [e for e in entries if not q or e[0] in (".", "..") or fold(q) in fold(e[0])]
            if q and len(vis) > 1:
                # first match by the start of the name
                for i, e in enumerate(vis):
                    if fold(e[0]).startswith(fold(q)):
                        if filter_text != q:
                            sel = i
                        break
            filter_text = q
            sel = max(0, min(sel, len(vis) - 1))
            H, W = self.size()
            w = min(max(70, W * 2 // 3), W - 4)
            h = H - 4
            self.background()
            y, x, h, w = self.centered_box(h, w)
            self.frame(y, x, h, w, title)
            self.put(y + 1, x + 2, clip_left(cwd, w - 4), self.pal["dialog_title"], w - 4)
            nw = self.put(y + 2, x + 2, _("Name:"), self.pal["dialog"]) + 1
            cur = edit.draw(self, y + 2, x + 2 + nw, w - 4 - nw, self.pal["input_focus"], True)
            self.hline(y + 3, x, w)
            rows = max(1, h - 6)
            if sel < top:
                top = sel
            if sel >= top + rows:
                top = sel - rows + 1
            for i in range(rows):
                j = top + i
                if j >= len(vis):
                    break
                ename, isdir, size, mtime = vis[j]
                is_sel = j == sel
                if isdir:
                    a = self.pal["list_sel_dir"] if is_sel else self.pal["list_dir"]
                    label = ename + "/" if ename != "." else _(". (choose this folder)")
                    info = {"..": _("<UP>"), ".": ""}.get(ename, _("<DIR>"))
                else:
                    a = self.pal["list_sel"] if is_sel else self.pal["dialog"]
                    label = ename
                    info = _human(size)
                info += "  " + time.strftime("%d.%m.%Y %H:%M", time.localtime(mtime)) if mtime else ""
                self.fill(y + 4 + i, x + 1, w - 2, a)
                iw = display_width(info)
                self.put(y + 4 + i, x + 2, label, a, w - 6 - iw)
                self.put(y + 4 + i, x + w - 2 - iw, info, a)
            self._scrollbar(y + 4, x + w - 1, rows, top, len(vis))
            self.put(y + h - 2, x + 2, _("Enter - open  Backspace - up  Esc - cancel  ~ - home"),
                     self.pal["dialog_hot"], w - 4)
            self.refresh(cur)
            k = self.read_key()
            if k == "Esc":
                return None
            if k == "Enter":
                typed = os.path.expanduser(edit.text.strip())
                if typed and (not vis or not q or vis[sel][0].lower() != typed.lower()):
                    path = typed if os.path.isabs(typed) else os.path.join(cwd, typed)
                    if os.path.isdir(path):
                        cwd = os.path.abspath(path)
                        edit.set("")
                        entries = None
                        continue
                    if folders or not os.path.exists(path):
                        self.message(title, _("Not found: %s") % path)
                        continue
                    return os.path.abspath(path)
                if not vis:
                    continue
                ename, isdir = vis[sel][0], vis[sel][1]
                if ename == ".":
                    return cwd
                path = os.path.normpath(os.path.join(cwd, ename))
                if isdir:
                    old = os.path.basename(cwd)
                    cwd = path
                    edit.set("")
                    entries = None
                    if ename == "..":
                        entries = listing(cwd)
                        for i, e in enumerate(entries):
                            if e[0] == old:
                                sel = i
                        filter_text = ""
                        continue
                    continue
                return path
            if k == "Up":
                sel = max(0, sel - 1)
            elif k == "Down":
                sel = min(len(vis) - 1, sel + 1)
            elif k == "PgUp":
                sel = max(0, sel - rows)
            elif k == "PgDn":
                sel = min(len(vis) - 1, sel + rows)
            elif k == "C-Home":
                sel = 0
            elif k == "C-End":
                sel = len(vis) - 1
            elif k == "Backspace" and not edit.text:
                old = os.path.basename(cwd)
                cwd = os.path.dirname(cwd) or cwd
                entries = listing(cwd)
                for i, e in enumerate(entries):
                    if e[0] == old:
                        sel = i
                filter_text = ""
            elif k == "~" and not edit.text:
                cwd = os.path.expanduser("~")
                entries = None
            elif k == "Tab":
                if vis:
                    edit.set(vis[sel][0] + ("/" if vis[sel][1] and vis[sel][0] != ".." else ""))
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if bs & curses.BUTTON4_PRESSED:
                    sel = max(0, sel - 3)
                elif bs & _BUTTON5:
                    sel = min(len(vis) - 1, sel + 3)
                elif y + 4 <= my < y + 4 + rows:
                    j = top + my - y - 4
                    if j < len(vis) and bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                        now = time.monotonic()
                        if j == sel and now - getattr(self, "_last_click", 0) < 0.5:
                            self.scr.timeout(0)
                            self.app.keys.pending.append("Enter")
                        sel = j
                        self._last_click = now
            else:
                edit.handle(k)


def wrap_ranges(text, width):
    """Rows of a text field: [(start, end)] character ranges, wrapped by words."""
    rows, base = [], 0
    for para in text.split("\n"):
        starts = wrap_points(para, width, 4)
        ends = starts[1:] + (len(para),)
        rows.extend((base + a, base + b) for a, b in zip(starts, ends))
        base += len(para) + 1
    return rows


class TextBox:
    """Multi-line text field for notes and annotations."""

    def __init__(self, text=""):
        self.text = text.replace("\t", "    ")
        self.pos = len(self.text)
        self.top = 0
        self.width = 40

    def _row(self, rows):
        return max(i for i, (a, _b) in enumerate(rows) if a <= self.pos)

    def _go(self, row, x):
        rows = wrap_ranges(self.text, self.width)
        a, b = rows[max(0, min(row, len(rows) - 1))]
        last = b if b == len(self.text) or self.text[b] == "\n" else b - 1
        self.pos = min(a + x_to_col(self.text[a:b], x, 4), last)

    def draw(self, ui, y, x, h, w, attr):
        self.width = max(4, w - 1)
        rows = wrap_ranges(self.text, self.width)
        r = self._row(rows)
        self.top = max(r - h + 1, min(self.top, r))
        for i in range(h):
            ui.fill(y + i, x, w, attr)
            if self.top + i < len(rows):
                a, b = rows[self.top + i]
                ui.put(y + i, x, self.text[a:b], attr, w)
        return y + r - self.top, x + display_width(self.text[rows[r][0]:self.pos])

    def handle(self, k, page=5):
        t, p = self.text, self.pos
        rows = wrap_ranges(t, self.width)
        r = self._row(rows)
        x = display_width(t[rows[r][0]:p])
        if isinstance(k, tuple) and k[0] == "Paste":
            self._insert(k[1])
        elif k == "Enter":
            self._insert("\n")
        elif k == "Left":
            self.pos = max(0, p - 1)
        elif k == "Right":
            self.pos = min(len(t), p + 1)
        elif k == "C-Left":
            self.pos = word_left(t, p)
        elif k == "C-Right":
            self.pos = word_right(t, p)
        elif k in ("Up", "Down", "PgUp", "PgDn"):
            step = {"Up": -1, "Down": 1, "PgUp": -page, "PgDn": page}[k]
            self._go(max(0, r + step), x)
        elif k == "Home":
            self._go(r, 0)
        elif k == "End":
            self._go(r, self.width)
        elif k == "C-Home":
            self.pos = 0
        elif k == "C-End":
            self.pos = len(t)
        elif k == "Backspace" and p:
            self.text, self.pos = t[:p - 1] + t[p:], p - 1
        elif k == "Del":
            self.text = t[:p] + t[p + 1:]
        elif k == "C-y":
            a, b = rows[r]
            self.text, self.pos = t[:a] + t[b + (t[b:b + 1] == "\n"):], a
        elif k == "C-v":
            from . import clipboard
            self._insert(clipboard.paste() or "")
        elif isinstance(k, str) and len(k) == 1:
            self._insert(k)

    def _insert(self, s):
        s = s.replace("\t", "    ")
        self.text = self.text[:self.pos] + s + self.text[self.pos:]
        self.pos += len(s)


class LineEdit:
    """Single-line input field with history."""

    def __init__(self, text="", history=None):
        self.text = text
        self.pos = len(text)
        self.scroll = 0
        self.history = list(history or [])
        self.hidx = -1
        self.fresh = bool(text)   # the first keystroke replaces the text

    def set(self, text):
        self.text = text
        self.pos = len(text)
        self.fresh = False

    def handle(self, k):
        t, p = self.text, self.pos
        if isinstance(k, tuple) and k[0] == "Paste":
            ins = " ".join(line.strip() for line in k[1].split("\n") if line.strip()) if "\n" in k[1] else k[1]
            if self.fresh:
                t, p = "", 0
            self.text = t[:p] + ins + t[p:]
            self.pos = p + len(ins)
        elif k == "Left":
            self.pos = max(0, p - 1)
        elif k == "Right":
            self.pos = min(len(t), p + 1)
        elif k in ("Home", "C-a"):
            self.pos = 0
        elif k in ("End", "C-e"):
            self.pos = len(t)
        elif k == "C-Left":
            self.pos = word_left(t, p)
        elif k == "C-Right":
            self.pos = word_right(t, p)
        elif k == "Backspace":
            if self.fresh:
                self.text, self.pos = "", 0
            elif p > 0:
                self.text = t[:p - 1] + t[p:]
                self.pos = p - 1
        elif k == "Del":
            if self.fresh:
                self.text, self.pos = "", 0
            else:
                self.text = t[:p] + t[p + 1:]
        elif k in ("C-u", "C-y"):
            self.text, self.pos = "", 0
        elif k == "C-k":
            self.text = t[:p]
        elif k == "C-p" or k == "M-Up" or k == "S-Up" or k == "C-Up":
            if self.history and self.hidx + 1 < len(self.history):
                self.hidx += 1
                self.set(self.history[self.hidx])
        elif k == "C-n" or k == "M-Down" or k == "S-Down" or k == "C-Down":
            if self.hidx > 0:
                self.hidx -= 1
                self.set(self.history[self.hidx])
            elif self.hidx == 0:
                self.hidx = -1
                self.set("")
        elif k == "C-v":
            from . import clipboard
            txt = clipboard.paste()
            if txt:
                return self.handle(("Paste", txt))
        elif isinstance(k, str) and len(k) == 1:
            if self.fresh:
                t, p = "", 0
            self.text = t[:p] + k + t[p:]
            self.pos = p + 1
        else:
            return False
        self.fresh = False
        return True

    def draw(self, ui, y, x, w, attr, focused):
        """Draw the field; return the cursor position."""
        ui.fill(y, x, w, attr)
        cx = display_width(self.text[: self.pos])
        if cx - self.scroll >= w - 1:
            self.scroll = cx - w + 2
        if cx < self.scroll:
            self.scroll = max(0, cx - 4)
        # cut out the visible part
        out = []
        cur = 0
        for ch in self.text:
            cw = char_width(ch)
            if cur >= self.scroll and cur + cw - self.scroll <= w:
                out.append(ch)
            cur += cw
        a = attr
        if self.fresh and focused and self.text:
            a = attr | curses.A_REVERSE
        ui.put(y, x, "".join(out), a, w)
        return (y, x + cx - self.scroll)


# Latin mnemonic keys for buttons (y = yes, n = no ...) in any interface language
_ALIASES = {"да": "y", "нет": "n", "отмена": "c", "все": "a", "стоп": "q",
            "заменить": "r", "дописать": "a", "подтверждать": "p", "по": "l",
            "oui": "y", "non": "n", "annuler": "c", "tout": "a", "arrêt": "q", "remplacer": "r",
            "ajouter": "a", "confirmer": "p"}

_BUTTON5 = getattr(curses, "BUTTON5_PRESSED", 0x200000)


class OldMouse:
    """The ncurses of macOS has no fifth button: turning the wheel down comes as a bare move. It also says "released"
    for a move with the button held, and the release after such moves comes as a bare move too."""

    WHEEL_DOWN = 1 << 40        # not a bit of curses

    def __init__(self):
        self.press = None       # where the button went down
        self.moved = False

    def fix(self, mx, my, bs):
        if bs & curses.BUTTON1_PRESSED:
            self.press, self.moved = (mx, my), False
        elif bs & curses.BUTTON1_RELEASED and self.press and (self.moved or self.press != (mx, my)):
            self.moved = True
            return curses.REPORT_MOUSE_POSITION
        elif bs & curses.BUTTON1_RELEASED:
            self.press = None
        elif bs == curses.REPORT_MOUSE_POSITION:
            held, self.press = self.press, None
            return curses.BUTTON1_RELEASED if held else self.WHEEL_DOWN
        return bs


_old_mouse = None
if sys.platform != "win32" and curses.REPORT_MOUSE_POSITION == 0x8000000:       # this is how to know it
    _old_mouse, _BUTTON5 = OldMouse(), OldMouse.WHEEL_DOWN


def getmouse():
    """curses.getmouse() with the same meaning everywhere."""
    number, mx, my, z, bs = curses.getmouse()
    return number, mx, my, z, _old_mouse.fix(mx, my, bs) if _old_mouse else bs


def _wrap(text, width):
    words = text.split(" ")
    lines, cur = [], ""
    for wd in words:
        if cur and display_width(cur) + 1 + display_width(wd) > width:
            lines.append(cur)
            cur = wd
        else:
            cur = (cur + " " + wd) if cur else wd
    if cur:
        lines.append(cur)
    return lines


def _human(n):
    for unit in ("B", "K", "M", "G"):
        if n < 1024:
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "%.1f T" % n


def _list_dir(path):
    out = []
    try:
        names = os.listdir(path)
    except OSError:
        names = []
    for n in names:
        p = os.path.join(path, n)
        try:
            st = os.stat(p)
            isdir = stat.S_ISDIR(st.st_mode)
            out.append((n, isdir, st.st_size, st.st_mtime))
        except OSError:
            out.append((n, False, 0, 0))
    out.sort(key=lambda e: (not e[1], e[0].startswith("."), e[0].casefold()))
    if os.path.dirname(path) != path:
        out.insert(0, ("..", True, 0, 0))
    return out
