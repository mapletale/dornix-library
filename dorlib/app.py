"""Main module: the list of books, menus, key handling."""

import argparse
import curses
import locale
import os
import signal
import sqlite3
import sys
import time
import traceback

from . import (__version__, ai, aidialogs, bookfolder, bookinfo, books, bridge, config, dlbook, keeping, library, notes,
               online, plugins, scan)
from .card import Card
from .cursor import BookNotes, COLOR_NAMES
from .external import open_with_system
from .helptext import help_text
from .i18n import _, N_, LANGUAGES, set_language, get_language
from .keys import KeyReader
from .layout import STATUS_NAMES, stars
from .noteslist import NotesList
from .panels import Browser, Details
from .reader import READER_KEYS, Reader
from .registry import registry
from .textutil import display_width
from .themes import Palette, THEMES, THEME_ORDER
from .translate import Dictionaries
from .ui import UI, clip, clip_left, getmouse, hot_match, parse_hot, _BUTTON5

WINDOWS = sys.platform == "win32"

SORT_NAMES = {"author": N_("Author"), "title": N_("Title"), "series": N_("Series"),
              "format": N_("Format"), "percent": N_("Percent read"), "status": N_("Status"),
              "rating": N_("Rating"), "ai": N_("Score of the AI"), "year": N_("Year"), "added": N_("Date added"),
              "opened": N_("Last opened")}
CLICK = curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED
BROWSER_MIN, DETAILS_MIN = 100, 130     # screen widths from which the panels are shown
RECENT = 20                 # books on the "Continue reading" screen


def _win_utf8_console():
    """Put the Windows console into the UTF-8 code page. Return the previous code pages."""
    if not WINDOWS:
        return None
    try:
        import ctypes
        k = ctypes.windll.kernel32
        old = (k.GetConsoleOutputCP(), k.GetConsoleCP())
        k.SetConsoleOutputCP(65001)
        k.SetConsoleCP(65001)
        return old
    except Exception:
        return None


def _win_restore_console(old):
    if old:
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(old[0])
            ctypes.windll.kernel32.SetConsoleCP(old[1])
        except Exception:
            pass


def _ensure_utf8_locale():
    """Enable a UTF-8 locale so that Cyrillic input and output are not garbled."""
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    enc = (locale.getlocale(locale.LC_CTYPE)[1] or locale.getpreferredencoding(False) or "").lower()
    if "utf" in enc.replace("-", ""):
        return
    for name in ("C.UTF-8", "C.utf8", "en_US.UTF-8", "ru_RU.UTF-8", "UTF-8"):
        try:
            locale.setlocale(locale.LC_CTYPE, name)
            os.environ["LC_CTYPE"] = name
            return
        except locale.Error:
            continue


def _reason(e):
    """Why a file cannot be read, in the interface language."""
    text, damaged = str(e), "damaged file: "
    if text.startswith(damaged):
        return _("damaged file: %s") % text[len(damaged):]
    return _(text)


class _Quiet:
    """Takes what a plugin or a library prints: it would spoil the screen."""

    encoding, errors = "utf-8", "replace"

    def __init__(self):
        self.line = ""

    def write(self, text):
        self.line += str(text)
        *lines, self.line = self.line[-10000:].split("\n")
        for l in lines:
            if l.strip():
                plugins.log("print", l)
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return False


class App:
    def __init__(self, args, lib, cfg=None, manager=None):
        self.args = args
        self.lib = lib
        self.cfg = cfg if cfg is not None else config.load_config()
        self.plugins = manager or plugins.Manager(self.cfg)
        self.pal = Palette()
        self.ui = UI(self)
        self.msg = None
        self.msg_time = 0
        self.running = True
        self.menu_x = []
        self.fkey_x = []
        self.col_x = []
        self.query = ""
        self.marks = set()
        self.all = []           # every book of the library
        self.base = []          # the books of the open virtual library
        self.view = []          # the books on the list: filtered and sorted
        self.sel = 0
        self.top = 0
        self.page = 1
        self.status_y = self.left_w = 0     # filled in by draw(), which does nothing in a tiny window
        self.right_x, self.fkey_y = 1 << 30, None
        self._click = (0, None)
        self._record = (None, None)
        self.browser = Browser(self)
        self.details = Details(self)
        self.focus = "list"     # or "browser", "details"
        self.menus = self._build_menus()
        self.plugins.bridge = bridge.Bridge(self)
        self.plugins.on_error = self._plugin_error

    # ================================================================ startup
    def run(self):
        _ensure_utf8_locale()
        os.environ.setdefault("ESCDELAY", "25")
        for name in ("SIGHUP", "SIGTERM"):      # the terminal was closed: leave through finally
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_a: sys.exit(1))
        for name in ("COLUMNS", "LINES"):       # the real window size, not what a script has exported
            os.environ.pop(name, None)
        cp = _win_utf8_console()
        out, err = sys.stdout, sys.stderr
        if not os.environ.get("DORLIB_DEBUG"):
            sys.stdout = sys.stderr = _Quiet()
        try:
            curses.wrapper(self._main)
        finally:
            sys.stdout, sys.stderr = out, err
            _win_restore_console(cp)
            self.lib.close()

    def _main(self, scr):
        self.scr = scr
        curses.raw()
        curses.noecho()
        scr.keypad(True)
        # Never shift text with the terminal's insert/delete character commands: many
        # terminals fill the gap with the default background instead of the theme color.
        scr.idcok(False)
        scr.idlok(False)
        try:
            curses.set_escdelay(25)
        except AttributeError:
            pass
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
            except curses.error:
                pass
        self.pal.apply(self.cfg["theme"], self.cfg["bold"])
        self.keys = KeyReader(scr)
        self._setup_mouse()
        self._tty_write("\x1b[?2004h")
        self.reload()
        try:
            self._guard(self._failed_plugins)
            if self.lib.broken:
                self.message(_("Cards that cannot be read: %d. Help, About lists them") % len(self.lib.broken), error=True)
            self.plugins.emit("start")
            self._guard(self._open_args)
            self.loop()
            self.plugins.emit("exit")
        finally:
            self._tty_write("\x1b[?2004l")
            if self.cfg["mouse"]:
                self._tty_write("\x1b[?1002l")
            try:
                if not WINDOWS and not curses.tigetstr("rmcup"):
                    # terminal without an alternate screen (Linux console)
                    scr.erase()
                    scr.refresh()
            except curses.error:
                pass

    def _tty_write(self, s):
        if WINDOWS:
            return      # Windows console via PDCurses: no escape sequences needed
        try:
            sys.__stdout__.flush()
            os.write(sys.__stdout__.fileno(), s.encode("ascii"))
        except OSError:
            pass

    def _setup_mouse(self):
        if self.cfg["mouse"]:
            curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
            curses.mouseinterval(0)
            self._tty_write("\x1b[?1002h")
        else:
            curses.mousemask(0)
            self._tty_write("\x1b[?1002l")

    def _open_args(self):
        folders = [os.path.abspath(p) for p in self.args.files if os.path.isdir(p)]
        files = [p for p in self.args.files if not os.path.isdir(p)]
        for f in folders:
            self.lib.set_folder(f)
        if folders:
            self.scan([f for f in self.lib.folders if f["path"] in folders])
        found = []
        added = [self.add_path(f, found) for f in files]
        keeping.keep(self, found)
        if len(added) == 1 and added[0]:
            self.read(added[0])

    # ================================================================ the list
    def reload(self, select=None):
        """Read the list again; the selected book stays selected."""
        if select is None and self.view:
            select = self.view[self.sel].id
        self.all = self.lib.rows()
        if self.marks:
            self.marks &= {r.id for r in self.all}
        self._record = (None, None)
        current = next((v for v in self.lib.virtual if v["name"] == self.cfg["virtual"]), None)
        if not current:
            self.cfg["virtual"] = ""
        self.base = self._sorted(library.filter_rows(self.all, current["query"] if current else ""))
        self.browser.load(self.base)
        self._filter(select)

    def _sorted(self, rows):
        return library.sort_rows(rows, self.cfg["sort"], self.cfg["sort_reverse"])

    def _filter(self, select=None):
        old = self.sel
        self.view = library.filter_rows(self.base, self.query)      # they are sorted already
        self.sel = next((i for i, r in enumerate(self.view) if r.id == select), old)
        self.sel = max(0, min(self.sel, len(self.view) - 1))

    def set_query(self, query):
        select = self.view[self.sel].id if self.view else None
        self.query = query
        self._filter(select)

    def apply_filter(self, query, add=False):
        """Show only the books that match; the same filter once more shows all of them again.
        add: one more condition, or take it back."""
        if add and query in self.query:
            query = " ".join(self.query.replace(query, " ").split())
        elif add:
            query = (self.query.rstrip() + " " + query).strip()
        elif query == self.query:
            query = ""
        self.set_query(query)

    @property
    def row(self):
        return self.view[self.sel] if self.view else None

    def selected_record(self):
        """The card of the selected book, read once."""
        book_id = self.row.id if self.row else None
        if self._record[0] != book_id:
            self._record = (book_id, self.lib.get(book_id) if book_id else None)
        return self._record[1]

    def targets(self):
        """Ids of the marked books, or of the selected one."""
        if self.marks:
            return [r.id for r in self.all if r.id in self.marks]
        return [self.row.id] if self.row else []

    # ================================================================ drawing
    def message(self, text, error=False):
        self.msg = (text, error)
        self.msg_time = time.monotonic()

    def draw(self, show_cursor=True):
        H, W = self.scr.getmaxyx()
        if H < 5 or W < 20:
            self.scr.erase()
            self.ui.put(0, 0, _("Window too small"), 0)
            self.scr.refresh()
            return
        self.draw_menubar(W)
        self.fkey_y = H - 1 if self.cfg["fkey_bar"] else None
        self.status_y = H - 1 - (1 if self.cfg["fkey_bar"] else 0)
        left, right = self._panels(W)
        if not right and self.focus == "details":
            self.focus = "list"
        self.draw_list(left, W - left - right)
        if left:
            self.browser.draw(1, self.status_y - 1, left, self.focus == "browser")
        if right:
            self.details.draw(W - right, 1, right, self.status_y - 1, self.focus == "details")
        self.left_w, self.right_x = left, W - right
        self.draw_status(W)
        if self.fkey_y is not None:
            self.draw_fkeys(W)
        if show_cursor:
            self.ui.refresh()

    def _panels(self, W):
        """Widths of the left and the right panel, 0 if hidden."""
        left = right = 0
        if self.focus == "browser" or self.cfg["browser"] and W >= BROWSER_MIN:
            left = min(max(26, W // 6), 36, W - 8)
        if self.cfg["details"] and W >= DETAILS_MIN:
            right = min(60, W * 3 // 10)
        return left, right

    def draw_menubar(self, W):
        p = self.pal
        self.ui.fill(0, 0, W, p["menu"])
        titles = [parse_hot(t)[0] for t, _x in self.menus]
        total = sum(display_width(t) for t in titles)
        name = self.cfg["virtual"] or "Dornix Library"
        pad = 2 if total + 2 * len(titles) + 1 <= W else 1
        x = 0 if pad == 1 else 1
        self.menu_x = []
        for title, _x in self.menus:
            w = display_width(parse_hot(title)[0]) + pad
            if x + w > W:
                break
            self.ui.put_hot(0, x + pad // 2 + (pad == 1), title, p["menu"], p["menu_hot"])
            self.menu_x.append((x, x + w))
            x += w
        if x + len(name) + 3 <= W:
            self.ui.put(0, W - len(name) - 1, name, p["menu_dis"])

    def _columns(self, W, x0=0):
        """[(key, title, x, width)] for the width of the list."""
        cols = [("percent", _("Read"), max(5, display_width(_("Read"))))]
        if W >= 46:
            cols.insert(0, ("format", _("Format"), max(5, display_width(_("Format")))))
        if W >= 64:
            cols.append(("status", _("Status"), max(display_width(_(s)) for s in STATUS_NAMES.values())))
        if W >= 110:
            cols.append(("rating", _("Rating"), max(5, display_width(_("Rating")))))
        rest = W - 3 - sum(w + 1 for _k, _t, w in cols)
        author = min(32, rest * 3 // 10)
        series = min(34, rest // 4) if W >= 76 else 0
        left = [("author", _("Author"), author), ("title", _("Title"), rest - author - 1 - (series and series + 1))]
        if series:
            left.append(("series", _("Series"), series))
        out, x = [], x0 + 2
        for key, title, w in left + cols:
            out.append((key, title, x, w))
            x += w + 1
        return out

    def _cell(self, r, key):
        if key == "author":
            return r.sort
        if key == "title":
            return r.title
        if key == "series":
            return (r.series + (" #" + r.number if r.number else "")) if r.series else ""
        if key == "format":
            return r.format.upper() + ("!" if r.drm else "")
        if key == "percent":
            return "%3d%%" % r.percent if r.percent else ""
        if key == "status":
            return _("Missing") if r.missing else _(STATUS_NAMES.get(r.status, r.status))
        return stars(r.rating)

    def draw_list(self, x0, W):
        ui, p = self.ui, self.pal
        self.col_x = self._columns(W, x0)
        ui.fill(1, x0, W, p["tabs"])
        for key, title, x, w in self.col_x:
            act = key == self.cfg["sort"]
            if act and display_width(title) + 2 <= w:
                title += " " + ("^" if self.cfg["sort_reverse"] else "v")
            ui.put(1, x, title, p["tab_mod"] if act else p["tabs"], w)
        self.list_y = 2
        self.page = max(1, self.status_y - 2)
        self.top = max(self.sel - self.page + 1, min(self.top, self.sel, max(0, len(self.view) - self.page)))
        for i in range(self.page):
            y = 2 + i
            j = self.top + i
            if j >= len(self.view):
                ui.fill(y, x0, W, p["text"])
                continue
            r = self.view[j]
            attr = p["sel"] if j == self.sel else p["text"]
            dim = attr if j == self.sel else p["syn_com"]
            ui.fill(y, x0, W, attr)
            if r.id in self.marks:
                ui.put(y, x0, "*", attr if j == self.sel else p["linenum_cur"])
            for key, _t, x, w in self.col_x:
                text = self._cell(r, key)
                if display_width(text) > w:
                    text = clip(text, w - 1)[0] + "~"
                ui.put(y, x, text, attr if key in ("author", "title") and not r.missing else dim, w)
        if len(self.view) > self.page:
            ui._scrollbar(2, x0 + W - 1, self.page, self.top, len(self.view))
        if not self.view:
            lines = [_("Nothing matches the filter. Esc clears it.") if self.base
                     else _("This virtual library is empty.")] if self.all else [
                _("The library is empty."), "", _("F2 - choose a folder with books and scan it"),
                _("F3 - add one book"), _("F10 - menu, F1 - help")]
            y = 2 + max(0, (self.page - len(lines)) // 3)
            w = max(display_width(l) for l in lines)
            for i, l in enumerate(lines[:self.page]):
                ui.put(y + i, x0 + max(1, (W - w) // 2), l, p["text"], W - 1)

    def draw_status(self, W):
        ui, p, y = self.ui, self.pal, self.status_y
        ui.fill(y, 0, W, p["status"])
        n = len(self.view)
        right = _(" %d of %d ") % (self.sel + 1 if n else 0, n)
        if self.query and n != len(self.base):
            right += _("(all: %d) ") % len(self.base)
        if self.marks:
            right = _(" Marked: %d ") % len(self.marks) + right
        rw = display_width(right)
        ui.put(y, W - rw, right, p["status_hi"])
        room = W - rw - 2
        if self.msg:
            ui.put(y, 1, self.msg[0], p["status_mod"] if self.msg[1] else p["status_hi"], room)
        elif self.query:
            ui.put(y, 1, _("Filter: ") + self.query + "_", p["status_acc"], room)
        elif self.row:
            r = self.row
            ui.put(y, 1, (r.authors + " - " if r.authors else "") + r.title, p["status"], room)

    FKEYS = [("1", N_("Help"), "help"), ("2", N_("Scan"), "scan"), ("3", N_("Add"), "add"),
             ("4", N_("Card"), "card"), ("5", N_("Sort"), "sort"), ("6", N_("Status"), "status"),
             ("7", N_("Rating"), "rating"), ("8", N_("Remove"), "remove"),
             ("9", N_("Recent"), "recent"), ("10", N_("Menu"), "menu")]

    def draw_fkeys(self, W):
        p, y, n = self.pal, self.fkey_y, len(self.FKEYS)
        slot = W // n
        self.fkey_x = []
        self.ui.fill(y, 0, W, p["fkey_num"])
        for i, (num, label, cmd) in enumerate(self.FKEYS):
            x = i * slot
            w = slot if i < n - 1 else W - x
            self.ui.put(y, x, num, p["fkey_num"])
            self.ui.fill(y, x + len(num), w - len(num) - (1 if i < n - 1 else 0), p["fkey_label"])
            self.ui.put(y, x + len(num), _(label), p["fkey_label"], w - len(num) - 1)
            self.fkey_x.append((x, x + w, cmd))

    # ================================================================ main loop
    def loop(self):
        while self.running:
            self.draw()
            k = self.keys.read(1000)
            for _i in range(200):       # handle queued keys without redrawing
                if k is None:
                    break
                self._dispatch(k)
                if not self.running:
                    return
                k = self.keys.read(0)

    def _dispatch(self, k):
        if self.msg and time.monotonic() - self.msg_time > 0.3:
            self.msg = None
        self._guard(self.handle, k)

    def _guard(self, fn, *args):
        """Nothing that goes wrong in one command closes the program."""
        try:
            fn(*args)
        except (OSError, sqlite3.Error, library.LibraryError) as e:
            # a full disk or a folder without write permission must not close the program
            self._show_error(str(e))
            if os.environ.get("DORLIB_DEBUG"):
                raise
        except Exception as e:              # a mistake in the program: write it down and go on
            if os.environ.get("DORLIB_DEBUG"):
                raise
            plugins.log("dorlib", "".join(traceback.format_exception(type(e), e, e.__traceback__)))
            self._show_error(_("Something went wrong in the program: %s\nYour data is safe. The details are in the "
                               "file:\n%s") % ("%s: %s" % (type(e).__name__, e), plugins.log_path()))
        self.tell_plugins()

    def _show_error(self, text):
        self.ui.overlay = None
        try:
            self.lib.db.commit()            # what was already done stays
        except (sqlite3.Error, AttributeError):
            pass
        if text.startswith("database is locked"):
            text = _(library.BUSY)
        self.ui.message(_("Error"), text, error=True)

    def tell_plugins(self):
        """Tell the plugins what has happened, after it is all done."""
        found, self.lib.news = self.lib.news, []
        for event in ("added", "note"):
            args = [a for e, a in found if e == event]
            if not args or not any(i.name == event for i in registry.events):
                continue
            if event == "added":
                recs = [r for r in map(self.lib.get, dict.fromkeys(args)) if r]
                calls = [([bridge.card(r) for r in recs],)] if recs else []
            else:
                calls = [(bridge.card(r), bridge.note(n)) for r, n in ((self.lib.get(i), n) for i, n in args) if r]
            for a in calls:
                self.plugins.emit(event, *a)
            self.reload()
        self.lib.news = []                  # changes made by the plugins themselves are not news

    def handle(self, k):
        if isinstance(k, tuple):
            if k[0] == "Paste" and ai.looks_like_answer(k[1]):
                self._asked(aidialogs.Asker(self, self.targets()).answer(k[1]))
            elif k[0] == "Paste":
                self.set_query(self.query + " ".join(k[1].split()))
            return
        if k == "Resize":
            try:
                curses.update_lines_cols()
            except AttributeError:
                pass
            return
        if k == "Mouse":
            return self.on_mouse()
        if k in ("Tab", "S-Tab"):
            order = ["list", "browser"] + (["details"] if self._panels(self.ui.size()[1])[1] else [])
            self.focus = order[(order.index(self.focus) + (1 if k == "Tab" else -1)) % len(order)]
            return
        if self.focus != "list":
            if (self.browser if self.focus == "browser" else self.details).handle(k):
                return
            if k == "Esc" or len(k) == 1:       # typing belongs to the list
                self.focus = "list"
                if k == "Esc":
                    return
        last = len(self.view) - 1
        moves = {"Up": self.sel - 1, "Down": self.sel + 1, "PgUp": self.sel - self.page,
                 "PgDn": self.sel + self.page, "Home": 0, "End": last, "C-Home": 0, "C-End": last}
        if k in moves:
            self.sel = max(0, min(last, moves[k]))
            return
        if k in ("Ins", "S-Down") or k == " " and not self.query:
            return self.cmd_mark()
        if k in BIND:
            return self.execute(BIND[k])
        own = next((c for c in registry.commands if c.key == k and c.where == "list"), None)
        if own:
            return self._run_plugin(own)
        if k == "Esc":
            if self.query:
                self.set_query("")
            else:
                self.marks.clear()
        elif k == "Backspace":
            self.set_query(self.query[:-1])
        elif len(k) == 1 and k.isprintable():
            self.set_query(self.query + k)
        elif k.startswith("M-") and len(k) == 3 and self._menu_for_alt(k[2]) is not None:
            self.run_menu(self._menu_for_alt(k[2]))
        else:
            self.message(_("Key %s is not assigned") % _key_label(k))

    def on_mouse(self):
        try:
            _id, mx, my, _z, bs = getmouse()
        except curses.error:
            return
        last = len(self.view) - 1
        if my and my < self.status_y and mx < self.left_w:
            if bs & (curses.BUTTON4_PRESSED | _BUTTON5):
                self.browser.handle("Up" if bs & curses.BUTTON4_PRESSED else "Down")
            elif bs & CLICK:
                self.browser.click(my)
            return
        if my and my < self.status_y and mx >= self.right_x:
            if bs & (curses.BUTTON4_PRESSED | _BUTTON5):
                self.details.scroll(-3 if bs & curses.BUTTON4_PRESSED else 3)
            elif bs & CLICK:
                self.details.click(mx, my)
            return
        if bs & curses.BUTTON4_PRESSED:
            self.sel = max(0, self.sel - 3)
        elif bs & _BUTTON5:
            self.sel = max(0, min(last, self.sel + 3))
        elif not bs & (CLICK | curses.BUTTON1_DOUBLE_CLICKED):
            return
        elif my == 0:
            for i, (a, b) in enumerate(self.menu_x):
                if a <= mx < b:
                    return self.run_menu(i)
        elif my == 1:
            for key, _t, x, w in self.col_x:
                if x <= mx <= x + w:
                    return self.set_sort(key, key == self.cfg["sort"] and not self.cfg["sort_reverse"])
        elif my == self.fkey_y:
            for a, b, cmd in self.fkey_x:
                if a <= mx < b:
                    return self.execute(cmd)
        elif 2 <= my < 2 + self.page:
            j = self.top + my - 2
            if j > last:
                return
            self.sel = j
            t, was = self._click
            self._click = (time.monotonic(), self.view[j].id)
            if bs & curses.BUTTON1_DOUBLE_CLICKED or was == self.view[j].id and time.monotonic() - t < 0.5:
                self._click = (0, None)
                self.cmd_read()

    # ================================================================ menus
    def _build_menus(self):
        return [
            (_("&Library"), [
                (_("&Scan folders"), "scan"), (_("&Folders..."), "folders"),
                (_("&Add a book..."), "add"), (_("&Book folder..."), "book_folder"), None,
                (_("&Virtual libraries..."), "virtual"), (_("&Tags of the library..."), "all_tags"),
                (_("S&ources of facts..."), "sources"), (_("&Dictionaries..."), "dictionaries"), None,
                (_("&Removed books..."), "removed"), None,
                (_("Bac&k up..."), "backup"), (_("R&estore from a backup..."), "restore"), None,
                (_("E&xit"), "quit"),
            ]),
            (_("&Book"), [
                (_("&Read"), "read"), (_("&Card..."), "card"), (_("Show co&ver"), "cover"), None,
                (_("&Status..."), "status"), (_("Ra&ting..."), "rating"), (_("Ta&gs..."), "tags"), None,
                (_("&Notes and highlights..."), "notes"), (_("Comment on the &book..."), "about_book"),
                (_("E&xport the notes..."), "export"), (_("&Pack with the notes (.dlbook)..."), "pack"), None,
                (_("Find facts &online..."), "online"), (_("Facts &from the file again"), "reread"), None,
                (_("Ask an A&I: copy the request"), "ask_ai"), (_("Take the &answer of the AI..."), "ai_answer"), None,
                (_("&Where is the file..."), "locate"),
                (_("Re&move from the library"), "remove"), (_("&Delete the file from disk..."), "delete_file"),
            ]),
            (_("L&ist"), [
                (_("&Continue reading..."), "recent"), (_("&Notes of all the books..."), "all_notes"), None,
                (_("&Sort..."), "sort"), (_("&Reverse the order"), "reverse"), None,
                (_("&Mark"), "mark"), (_("Mark &all on the list"), "mark_all"), (_("&Unmark all"), "unmark_all"),
            ]),
            (_("&View"), [
                (_("&Color theme..."), "theme"), (_("&Function key bar"), "toggle_fkeys"),
                (_("&Mouse"), "toggle_mouse"), None,
                (_("&Tags panel"), "toggle_browser"), (_("&Book panel"), "toggle_details"), None, (_("&Language..."), "language"),
            ]),
            (_("&Plugins"), [(clip(c.name.replace("&", ""), 50)[0], c) for c in registry.commands if c.where == "list"] + [
                (_("&Manage plugins..."), "plugins")]),
            (_("&Help"), [(_("&Keys and commands"), "help"), (_("&About"), "about")]),
        ]

    def _menu_for_alt(self, ch):
        """Menu index for Alt+letter: the letter of the current language first, then English."""
        for i, (title, _items) in enumerate(self.menus):
            t, hi = parse_hot(title)
            if hi >= 0 and hot_match(ch, t[hi]):
                return i
        return MENU_ALT.index(ch) if ch in MENU_ALT else None

    def _checked(self, cmd):
        return {"toggle_fkeys": self.cfg["fkey_bar"], "toggle_mouse": self.cfg["mouse"],
                "reverse": self.cfg["sort_reverse"],
                "toggle_browser": self.cfg["browser"], "toggle_details": self.cfg["details"]}.get(cmd)

    def run_menu(self, mi):
        sel = mtop = 0
        while True:
            title, items = self.menus[mi]
            if len(items) + 3 > self.scr.getmaxyx()[0]:
                items = [it for it in items if it is not None]
            sel = min(sel, len(items) - 1)
            while items[sel] is None:       # the window was resized: the lines between the parts came back
                sel += 1
            self.draw(show_cursor=False)
            p = self.pal
            H, W = self.scr.getmaxyx()
            a, b = self.menu_x[mi] if mi < len(self.menu_x) else (max(0, W - 12), W)
            self.ui.fill(0, a, b - a, p["menu_sel"])
            self.ui.put_hot(0, a + 1, title, p["menu_sel"], p["menu_sel_hot"])
            rows = [it and (it[0], _key_label((next((k for k, v in BIND.items() if v == it[1]), "")
                                               if isinstance(it[1], str) else it[1].key) or ""), it[1]) for it in items]
            lw = max(display_width(parse_hot(r[0])[0]) for r in rows if r) + 4
            kw = max(display_width(r[1]) for r in rows if r)
            w = min(lw + kw + 4, W)
            vis = max(1, min(len(rows), H - 3))
            mtop = max(sel - vis + 1, min(mtop, sel, len(rows) - vis))
            x, y = min(a, max(0, W - w - 2)), 1
            self.ui.frame(y, x, vis + 2, w, attr=p["menu"], border_attr=p["menu"])
            if mtop > 0:
                self.ui.put(y, x + w - 3, "\u2191", p["menu_hot"])
            if mtop + vis < len(rows):
                self.ui.put(y + vis + 1, x + w - 3, "\u2193", p["menu_hot"])
            for i in range(mtop, mtop + vis):
                yy = y + 1 + i - mtop
                if rows[i] is None:
                    self.ui.put(yy, x, p.border[6] + "\u2500" * (w - 2) + p.border[7], p["menu"])
                    continue
                label, key, cmd = rows[i]
                attr = p["menu_sel"] if i == sel else p["menu"]
                hot = p["menu_sel_hot"] if i == sel else p["menu_hot"]
                self.ui.fill(yy, x + 1, w - 2, attr)
                if self._checked(cmd):
                    self.ui.put(yy, x + 1, "\u221a", hot)
                self.ui.put_hot(yy, x + 3, label, attr, hot)
                if key:
                    self.ui.put(yy, x + w - 2 - display_width(key), key, attr)
            self.ui.refresh()
            k = self.ui.read_key()
            if k in ("Esc", "F10"):
                return
            if k in ("Left", "Right"):
                mi = (mi + (1 if k == "Right" else -1)) % len(self.menus)
                sel = mtop = 0
            elif k in ("Up", "Down"):
                step = 1 if k == "Down" else -1
                sel = (sel + step) % len(items)
                while items[sel] is None:
                    sel = (sel + step) % len(items)
            elif k in ("Home", "PgUp"):
                sel = 0
            elif k in ("End", "PgDn"):
                sel = len(items) - 1
            elif k == "Enter":
                return self.execute(items[sel][1])
            elif k == "Mouse":
                try:
                    _id, mx, my, _z, bs = getmouse()
                except curses.error:
                    continue
                if my == 0 and bs & CLICK:
                    hit = next((i for i, (a1, b1) in enumerate(self.menu_x) if a1 <= mx < b1), mi)
                    if hit == mi:
                        return
                    mi, sel = hit, 0
                elif y + 1 <= my < y + 1 + vis and x <= mx < x + w:
                    i = my - y - 1 + mtop
                    if rows[i] is not None:
                        if bs & (curses.BUTTON1_RELEASED | curses.BUTTON1_CLICKED):
                            return self.execute(rows[i][2])
                        sel = i
                elif bs & CLICK:
                    return
            elif isinstance(k, tuple):
                continue
            elif k.startswith("M-") and len(k) == 3 and self._menu_for_alt(k[2]) is not None:
                mi, sel = self._menu_for_alt(k[2]), 0
            elif len(k) == 1:
                for it in items:
                    if it is not None:
                        t, hi = parse_hot(it[0])
                        if hi >= 0 and hot_match(k, t[hi]):
                            return self.execute(it[1])

    def execute(self, cmd):
        if not isinstance(cmd, str):
            return self._run_plugin(cmd)
        return getattr(self, "cmd_" + cmd)()

    # ================================================================ plugins
    def _run_plugin(self, command):
        chosen = [bridge.card(r) for r in map(self.lib.get, self.targets()) if r]
        self.plugins.call(command, command.run, chosen)
        self.reload()

    def _plugin_error(self, plugin, text):
        self.ui.message(_("Plugin: %s") % (plugin.name if plugin else ""), _(text), error=True)

    def _failed_plugins(self):
        bad = [p for p in self.plugins.plugins if p.state == "failed"]
        if bad:
            self.message(_("Plugins that do not work: %s. See Plugins, Manage plugins") % ", ".join(p.name for p in bad),
                         error=True)

    def plugins_changed(self):
        self.menus = self._build_menus()

    def cmd_plugins(self):
        bridge.PluginList(self).run()
        self.reload()

    def cmd_dictionaries(self):
        Dictionaries(self).run()

    # ================================================================ reading
    def show_busy(self, text):
        """The same over an open window, such as the card."""
        self.ui.background() if not self.ui.overlay else None
        H, W = self.ui.size()
        self.ui.fill(H - 1, 0, W, self.pal["status"])
        self.ui.put(H - 1, 1, text, self.pal["status_hi"], W - 2)
        self.ui.refresh()

    def _busy(self, text):
        self.message(text)
        self.draw(show_cursor=False)
        self.ui.refresh()
        self.msg = None

    def _open_book(self, rec):
        """The parsed book, or None after telling the user why not."""
        if any(f.get("drm") for f in rec["files"]):
            self.ui.message(_("Reading mode"), _("This book is protected (DRM). The library can keep its card, "
                                         "but cannot open it."), error=True)
            return None
        for f, loc in library.locations(rec):
            if not os.path.exists(loc["path"]):
                continue
            if bookinfo.is_external(f["type"]):
                self._open_outside(rec, f, loc)
                return None
            self._busy(_("Opening the book..."))
            try:
                if not bookinfo.is_known(f["type"]):
                    raise books.BookError(_("the plugin that reads this format is missing or switched off"))
                name, data = scan.read_member(loc["path"], loc["member"])
                if library.sha256(data) != f["sha256"]:
                    raise books.BookError(_("the file has changed; scan the folder or show where the file is"))
                book = books.load(name, data=data)
            except Exception as e:      # any damage of the file must end in a message
                self.ui.message(_("Reading mode"), _("Cannot open the book:\n%s\n%s") % (loc["path"], _reason(e)),
                                error=True)
                return None
            book.title = library.value(rec, "title")
            book.author = library.authors_text(rec)
            book.lang = library.value(rec, "lang")
            return book
        if self.ui.confirm(_("Reading mode"), _("The file of this book is missing. Show where it is now?")):
            self.locate(rec["id"])
        return None

    def _open_outside(self, rec, f, loc):
        """PDF and other books that cannot be read here yet."""
        fmt = f["type"].upper()
        path = loc["path"]
        if loc["member"]:               # a copy of the book out of the archive
            path = os.path.join(config.cache_dir(), "books", "%s.%s" % (f["sha256"], f["type"]))
            if not os.path.exists(path):
                config.write_atomic(path, scan.read_member(loc["path"], loc["member"])[1], durable=False)
        if not open_with_system(path):
            self.ui.message(fmt, _("Books of this type cannot be read here yet, and no other program was "
                                   "found to open them. The file:\n%s") % loc["path"])
            return

        def opened(r):
            r["opened"] = library.now()
            if r["status"] in ("new", "paused"):
                r["status"] = "reading"
        self.lib.update(rec["id"], opened)
        self.reload(rec["id"])
        self.message(_("%s is opened in another program") % fmt)

    def read(self, book_id, note=None):
        """Open a book where the reading stopped, or at one of its notes."""
        rec = self.lib.get(book_id)
        if rec is None:
            self.ui.message(_("Book card"), _("The card cannot be read."), error=True)
            return
        book = self._open_book(rec)
        if book is None:
            return

        def opened(r):
            r["opened"] = library.now()
            if r["status"] in ("new", "paused"):
                r["status"] = "reading"

        def moved(place):
            self.lib.update(book_id, lambda r: r.update(position=place, opened=library.now()))

        keys = ("reader_justify", "reader_width", "reader_pages")
        before = [self.cfg[k] for k in keys]
        rec = self.lib.update(book_id, opened)
        reader = Reader(self.ui, book, rec["position"], self.cfg, moved, BookNotes(self.lib, book_id, book), note)
        if reader.lost:
            self.message(_("The old place was not found in the text; starting from the beginning"))
        if book.damaged:
            self.ui.message(book.title, _("The file is damaged. Parts that cannot be read are left out: %d") % book.damaged,
                            error=True)
        self.plugins.emit("opened", bridge.card(rec))
        try:
            reader.run()
        finally:
            moved(reader.place())       # also when the terminal window is closed
        self.plugins.emit("closed", bridge.card(self.lib.get(book_id) or rec))
        if before != [self.cfg[k] for k in keys]:
            config.save_config(self.cfg)
        self.scr.clear()
        self.reload(book_id)
        if not note and reader.percent() == 100 and rec["status"] != "finished" and \
                self.ui.confirm(book.title, _("The last page. Mark the book as finished?")):
            self._set(["status"], "finished", [book_id])

    def cmd_read(self):
        if self.row:
            self.read(self.row.id)

    def cmd_recent(self):
        rows = [r for r in library.sort_rows(self.all, "opened") if r.opened][:RECENT]
        if not rows:
            self.ui.message(_("Continue reading"), _("You have not opened any books yet."))
            return
        _H, W = self.ui.size()
        w = min(90, W - 10)
        items = []
        for r in rows:
            name = (r.sort + " - " if r.sort else "") + r.title
            if display_width(name) > w - 6:
                name = clip(name, w - 7)[0] + "~"
            items.append(name + " " * (w - 5 - display_width(name)) + "%3d%%" % r.percent)
        i = self.ui.choose(_("Continue reading"), items, 0, hint=_("Enter - read, Esc - back"), filterable=True)
        if i is not None:
            self.read(rows[i].id)

    # ================================================================ adding
    def _accept(self, name):
        return scan.wanted(name)

    def cmd_add(self):
        path = self.ui.file_dialog(_("Add a book"), getattr(self, "last_dir", None), accept=self._accept)
        if path:
            self.last_dir = os.path.dirname(path)
            book_id = self.add_path(path)
            if book_id:
                self.set_query("")
                self.reload(book_id)

    def add_path(self, path, found=None):
        """Add a file; return the id of its (last) book or None. found: a list that takes the ids of the books
        to copy into the book folder; without it they are copied at once."""
        s = scan.Scanner(self.lib)
        self._busy(_("Adding..."))
        try:
            s.add_file(path)
        except (OSError, books.BookError) as e:
            self.ui.message(_("Add a book"), "%s\n%s" % (path, _reason(e)), error=True)
            return None
        self._ask_changed(s)
        self.reload()
        if s.problems:
            self._show_problems(s)
        if s.added or s.restored:
            self.message(_("Added: %d") % (s.added + s.restored))
        elif s.known:
            self.message(_("This book is already in the library"))
        ids = list(dict.fromkeys(s.books + ([s.last_id] if s.last_id else [])))
        if found is None:
            keeping.keep(self, ids)
        else:
            found += ids
        return s.last_id

    def cmd_scan(self):
        if not self.lib.folders:
            if self._ask_folder():
                self.scan()
            return
        self.scan()

    def _ask_folder(self):
        path = self.ui.file_dialog(_("Folder with books"), folders=True)
        if not path:
            return False
        texts = self.ui.confirm(_("Folder with books"), _("%s\nTake text files too (TXT, HTML, Markdown)? "
                                                          "Answer No if the folder has many files that "
                                                          "are not books.") % path, cancel=None)
        if texts is None:
            return False
        self.lib.set_folder(path, texts)
        return True

    def cmd_folders(self):
        sel = 0
        while True:
            folders = self.lib.folders
            items = [f["path"] + ("" if f.get("texts", True) else _("  (without text files)")) for f in folders]
            i = self.ui.choose(_("Folders to scan"), items + [(_("Add a folder..."), "dir")], sel,
                               hint=_("Enter - change, Esc - back"))
            if i is None:
                return
            sel = i
            if i == len(folders):
                if self._ask_folder() and self.ui.confirm(_("Folders to scan"), _("Scan the folders now?")):
                    return self.scan()
                continue
            f = folders[i]
            what = self.ui.confirm(f["path"], _("The books already found stay in the library in any case."), (
                (_("&Text files on/off"), "texts"), (_("&Stop scanning it"), "drop"), (_("&Cancel"), None)))
            if what == "texts":
                self.lib.set_folder(f["path"], not f.get("texts", True))
            elif what == "drop":
                self.lib.drop_folder(f["path"])
                sel = 0

    def scan(self, folders=None):
        s = scan.Scanner(self.lib)
        shown = 0
        for path in s.run(folders):
            if time.monotonic() - shown < 0.1:
                continue
            shown = time.monotonic()
            self._draw_progress(s, path)
            key = self.keys.read(0)
            if key == "Esc":
                self.lib.commit()               # while the user thinks, another copy of the program may write
            if key == "Esc" and self.ui.confirm(
                    _("Scanning"), _("Stop scanning? The books already found stay in the library.")):
                break
        self._ask_changed(s)
        self.reload()
        lines = [_("Scanning finished.") if s.complete else _("Scanning was stopped."), "",
                 _("Files checked: %d") % s.done, _("New books: %d") % s.added]
        if s.known:
            lines.append(_("Moved, copied or updated: %d") % s.known)
        if s.missing:
            lines.append(_("Books without a file: %d") % s.missing)
        if s.problems:
            lines.append(_("Could not be read: %d (the list is next)") % len(s.problems))
        self.ui.message(_("Scanning"), "\n".join(lines))
        if s.problems:
            self._show_problems(s)
        keeping.keep(self, s.books)

    def cmd_book_folder(self):
        keeping.book_folder(self)

    def cmd_backup(self):
        keeping.back_up(self)

    def cmd_restore(self):
        keeping.restore(self)

    def _draw_progress(self, s, path):
        ui, p = self.ui, self.pal
        self.draw(show_cursor=False)
        y, x, h, w = ui.centered_box(8, 66)
        ui.frame(y, x, h, w, _("Scanning"))
        if s.total:
            line = _("%d of %d, new books: %d") % (s.done, s.total, s.added)
            bar = (w - 6) * s.done // s.total
        else:
            line, bar = _("Looking for files..."), 0
        ui.put(y + 1, x + 3, line, p["dialog"], w - 6)
        ui.put(y + 2, x + 3, clip_left(path, w - 6), p["dialog"], w - 6)
        ui.put(y + 4, x + 3, "\u2588" * bar + "\u2591" * (w - 6 - bar), p["dialog_border"], w - 6)
        ui.put(y + h - 2, x + 3, _("Esc - stop"), p["dialog_hot"], w - 6)
        ui.refresh()

    def _ask_changed(self, s):
        """Files with new contents: does the card move over, or is it another book?"""
        answer = None
        for n, c in enumerate(s.changed):
            if answer is None:
                buttons = [(_("&Same book"), "keep"), (_("&Another book"), "new"), (_("&Later"), "later")]
                if n + 1 < len(s.changed):
                    buttons.insert(1, (_("Same for a&ll"), "all"))
                what = self.ui.confirm(_("The file has changed"), _(
                    "%s\n%s\n\nIs it a new version of the same book? Its card and the place in it "
                    "will be kept.") % (c.title, c.loc["path"]), buttons, cancel="later")
                if what == "all":
                    answer = what = "keep"
            else:
                what = answer
            if what != "later":
                s.resolve(c, what == "keep")

    def _show_problems(self, s):
        lines, room = [], self.ui.size()[1] - 10
        for path, why in s.problems:
            lines += ["## " + clip_left(path, room), "   " + _reason(why)]
        self.ui.view_text(_("Could not be read: %d") % len(s.problems), "\n".join(lines))

    # ================================================================ cards
    def cmd_card(self):
        ids = self.targets()
        what = Card(self, ids).run() if ids else None
        if what == "read":
            self.read(ids[0])
        elif what:
            self.focus = "list"
            self.set_query(what[1])

    def cmd_cover(self):
        rec = self.row and self.lib.get(self.row.id)
        if rec:
            self.show_cover(rec)

    def show_cover(self, rec):
        found = None
        for _f, loc in library.locations(rec):
            try:
                found = bookinfo.cover(*scan.read_member(loc["path"], loc["member"]))
                break
            except Exception:           # a missing or damaged file: try the next copy
                continue
        if not found:
            self.ui.message(_("Cover"), _("This book has no cover, or its file is missing."))
            return
        path = os.path.join(config.cache_dir(), "covers", "%s.%s" % (rec["id"], found[0]))
        config.write_atomic(path, found[1], durable=False)
        if open_with_system(path):
            self.message(_("The cover is opened in another program"))
        else:
            self.ui.message(_("Cover"), _("No program to show pictures was found. "
                                          "The cover is saved to the file:\n%s") % path)

    def _set(self, fields, new, ids):
        def change(rec):
            for f in fields:
                library.set_value(rec, f, new)
        self.change_many(ids, change)

    def change_many(self, ids, change):
        """Change the cards of one or of many books and show the list again."""
        try:
            keeping.change_many(self, ids, change)
        finally:
            self.reload()

    def ask_status(self, current):
        keys = list(library.STATUSES)
        i = self.ui.choose(_("Status"), [_(STATUS_NAMES[k]) for k in keys],
                           keys.index(current) if current in keys else 0)
        return None if i is None else keys[i]

    def ask_rating(self, current):
        i = self.ui.choose(_("Rating"), [_("No rating")] + [stars(n) for n in range(1, 6)], current)
        return i

    def cmd_status(self):
        ids = self.targets()
        new = self.ask_status(self.row.status) if ids and self.row else None
        if new:
            self._set(["status"], new, ids)

    def cmd_rating(self):
        ids = self.targets()
        new = self.ask_rating(self.row.rating) if ids and self.row else None
        if new is not None:
            self._set(["rating"], new, ids)

    def cmd_tags(self):
        """Tags of the marked books, or of the selected one."""
        ids = self.targets()
        if not ids:
            return
        names = sorted({t for r in self.all for t in r.tags.split("\n") if t}, key=library.fold)

        chosen, have = set(ids), {}

        def count():
            """How many of the books have each tag."""
            have.clear()
            have.update((t, n) for t, n, _q in library.categories([r for r in self.all if r.id in chosen])["tags"])

        def lines():
            return [("\u221a" if have.get(t) == len(ids) else "~" if t in have else " ", t) for t in names]

        def change(add, remove=()):
            self.change_many(ids, self.lib.tag_change(add, remove))
            count()

        def toggle(i):
            on = have.get(names[i]) == len(ids)
            change(() if on else (names[i],), (names[i],) if on else ())

        def new(tag):
            names.append(tag)
            names.sort(key=library.fold)
            change((tag,))
        count()
        title = _("Tags: %d books") % len(ids) if len(ids) > 1 else _("Tags")
        self.ui.check_list(title, lines, toggle, new,
                           _("Type a new tag or a part of a name. Enter - on/off, Esc - done"))

    def cmd_all_tags(self):
        """Rename or remove a tag in the whole library."""
        sel = 0
        while True:
            found = library.categories(self.all)["tags"]
            if not found:
                self.ui.message(_("Tags"), _("There are no tags yet. Ctrl+T adds them to a book."))
                return
            i = self.ui.choose(_("Tags of the library"), ["%s  (%d)" % (t, n) for t, n, _q in found], sel,
                               hint=_("Enter - rename or remove, Esc - back"), filterable=True)
            if i is None:
                return
            sel, tag = i, found[i][0]
            ids = [r.id for r in self.all if tag in r.tags.split("\n")]
            what = self.ui.confirm(tag, _("Books with this tag: %d") % len(ids), (
                (_("&Rename"), "rename"), (_("&Delete the tag"), "drop"), (_("&Cancel"), None)))
            if what == "rename":
                new = self.ui.prompt(tag, _("New name (a name that exists joins the two tags):"), tag)
                new = " ".join((new or "").replace(";", " ").split())
                if new and new != tag:
                    self.change_many(ids, self.lib.tag_change(rename=(tag, new)))
            elif what == "drop":
                self.change_many(ids, self.lib.tag_change(remove=(tag,)))

    def cmd_online(self):
        self.find_online(self.targets())

    def find_online(self, ids):
        if ids:
            changed = online.Finder(self).run(ids)
            self.reload()
            if changed:
                self.message(_("Changed cards: %d") % changed)

    def cmd_ask_ai(self):
        """Copy a request about the book, or about the marked books, for an AI chat."""
        if self.targets():
            self._asked(aidialogs.Asker(self, self.targets()).ask())

    def cmd_ai_answer(self):
        self._asked(aidialogs.Asker(self, self.targets()).answer())

    def _asked(self, changed):
        if changed:
            self.reload(changed[-1])
            self.message(_("Changed cards: %d") % len(changed))

    def cmd_sources(self):
        online.choose_sources(self)

    def cmd_reread(self):
        """Read the facts from the files (and calibre's metadata.opf) again; the user's edits stay."""
        ids, done = self.targets(), []

        def steps():
            for n, book_id in enumerate(ids):
                rec = self.lib.get(book_id)
                if rec is None:
                    continue
                yield library.value(rec, "title"), n, len(ids)
                # calibre may have written new facts next to the original, so the library's own copy is the last
                for _f, loc in sorted(library.locations(rec), key=lambda x: self.lib.is_own(x[1]["path"])):
                    try:
                        info = scan.facts(loc["path"], loc["member"])
                    except bookfolder.UNREADABLE:
                        continue
                    self.lib.refresh(book_id, info, durable=len(ids) == 1, commit=False)
                    done.append(book_id)
                    break
                self.lib.tick()
        try:
            with scan.KeepOpen():
                keeping.run_steps(self, _("Facts from the file again"), steps(), _("Stop? What is already changed stays changed."))
        finally:
            self.lib.commit()
            self.reload()
        self.message(_("Read again: %d of %d") % (len(done), len(ids)), error=len(done) < len(ids))

    # ================================================================ notes
    def cmd_notes(self):
        if self.row:
            self._notes(self.row.id)

    def cmd_all_notes(self):
        self._notes(None)

    def _notes(self, book_id):
        note = NotesList(self, book_id).run()
        self.reload()
        if note:
            self.read(note["book"], note)

    def cmd_about_book(self):
        rec = self.row and self.lib.get(self.row.id)
        if rec:
            text = self.ui.edit_text(_("Comment on the whole book"), rec.get("note") or "")
            if text is not None:
                self._set(["note"], text.strip(), [rec["id"]])

    def ask_path(self, title, name):
        """Where to save a file: (path) or None. An existing file is replaced only after a question."""
        folder = getattr(self, "save_dir", None) or os.path.expanduser("~")
        name = "".join("_" if c in '\\/:*?"<>|' or c < " " else c for c in name).strip(" .")[:120]
        path = os.path.join(folder, name)
        while True:
            path = self.ui.prompt(title, _("Save to the file:"), path, width=76)
            if not path or not path.strip():
                return None
            path = os.path.abspath(os.path.expanduser(path.strip()))
            if os.path.isdir(path):
                path = os.path.join(path, name)
            if not os.path.isdir(os.path.dirname(path)):
                self.ui.message(title, _("Not found: %s") % os.path.dirname(path), error=True)
            elif not os.path.exists(path) or self.ui.confirm(title, _("The file already exists. Replace it?\n%s") % path,
                                                             default=1, cancel=False):
                self.save_dir = os.path.dirname(path)
                return path

    def cmd_export(self):
        self.export_notes(self.targets())

    def export_notes(self, ids, chosen=None):
        """Save notes as Markdown. chosen: [(book id, note)] in this order; otherwise all of the books."""
        labels = {c: _(n) for c, n in COLOR_NAMES.items() if c}
        labels.update(note=_("Comment on the whole book"), bookmark=_("Bookmark"), comment=_("comment"))
        out, given, name = [], [], ""
        wanted, by_book = {r.id for r in self.all if r.notes or r.note}, {}
        for i, n in chosen or ():
            by_book.setdefault(i, []).append(n)
        for book_id in ids:
            rec = self.lib.get(book_id) if book_id in wanted or book_id in by_book else None
            if rec is None:
                continue
            found = by_book.get(book_id, []) if chosen is not None else sorted(
                notes.of_record(rec), key=notes.order)
            if not found and not rec.get("note"):
                continue
            title = library.value(rec, "title")
            about = ", ".join(x for x in (library.value(rec, "publisher"), library.value(rec, "year")) if x)
            out.append(notes.markdown(title, library.authors_text(rec), about, rec.get("note") or "", found, labels))
            given.append(dict(bridge.card(rec), notes=[bridge.note(n) for n in found]))
            name = title
        if not out:
            self.ui.message(_("Export the notes"), _("There are no notes yet."))
            return
        write, ending = None, ".md"
        if registry.exports:
            kinds = ["Markdown"] + ["%s (%s)" % (e.name, e.extension) for e in registry.exports]
            i = self.ui.choose(_("Export the notes"), kinds)
            if i is None:
                return
            if i:
                write, ending = registry.exports[i - 1], registry.exports[i - 1].extension
        path = self.ask_path(_("Export the notes"), (name if len(out) == 1 else _("Notes")) + ending)
        if path:
            data = "\n".join(out)
            if write:
                data, error = self.plugins.call(write, write.write, given)
                if error:
                    return
                if not isinstance(data, (str, bytes)):
                    self._plugin_error(write.owner, "write() must return text or bytes")
                    return
            if any(loc["path"] == path for i in ids for _f, loc in library.locations(self.lib.get(i))):
                self.ui.message(_("Export the notes"), _("This is the file of the book itself."), error=True)
                return
            config.write_atomic(path, data if isinstance(data, bytes) else data.encode("utf-8", "replace"))
            self.message(_("Saved: %s") % path)

    def cmd_pack(self):
        """One file with the book, its card and notes, for another computer or another person."""
        rec = self.row and self.lib.get(self.row.id)
        if not rec:
            return
        title = _("Pack with the notes")
        for f, loc in library.locations(rec):
            try:
                name, data = scan.read_member(loc["path"], loc["member"])
            except (OSError, KeyError):
                continue
            if library.sha256(data) == f["sha256"]:
                break
        else:
            self.ui.message(title, _("The file of this book is missing or has changed."), error=True)
            return
        personal = self.ui.confirm(title, _(
            "The file will hold the book, the card, the tags and all your notes and comments. "
            "Add your place in the book, the status and the rating too?"), cancel=None)
        if personal is None:
            return
        author = library.sort_name(rec)
        path = self.ask_path(title, (author + " - " if author else "") + library.value(rec, "title") + dlbook.EXT)
        if not path:
            return
        if any(x["path"] == path for _f, x in library.locations(rec)) and not loc["member"]:
            self.ui.message(title, _("This is the file of the book itself."), error=True)
            return
        try:
            cover = bookinfo.cover(name, data)
        except Exception:                   # a damaged picture is not a reason to stop
            cover = None
        dlbook.write(path, rec, name, data, cover, personal)
        self.message(_("Saved: %s") % path)

    # ================================================================ virtual libraries
    def open_virtual(self, name):
        self.cfg["virtual"] = name
        config.save_config(self.cfg)
        self.query = ""
        self.marks.clear()
        self.reload()

    def cmd_virtual(self):
        found = self.lib.virtual
        items = [_("All books") + "  (%d)" % len(self.all)]
        items += ["%s  (%d)" % (v["name"], len(library.filter_rows(self.all, v["query"]))) for v in found]
        names = [""] + [v["name"] for v in found]
        extra = [(_("New from tags..."), "dir"), (_("New from a search..."), "dir")]
        if found:
            extra.append((_("Change or delete..."), "dir"))
        cur = names.index(self.cfg["virtual"]) if self.cfg["virtual"] in names else 0
        i = self.ui.choose(_("Virtual libraries"), items + extra, cur, hint=_("Enter - open, Esc - back"))
        if i is None:
            return
        if i < len(names):
            self.open_virtual(names[i])
        elif i == len(names):
            self._virtual_from_tags()
        elif i == len(names) + 1:
            self._edit_virtual(None, "", self.query)
        else:
            j = self.ui.choose(_("Change or delete"), names[1:])
            if j is not None:
                v = found[j]
                what = self.ui.confirm(v["name"], v["query"], (
                    (_("&Change"), "edit"), (_("&Delete"), "drop"), (_("&Cancel"), None)))
                if what == "edit":
                    self._edit_virtual(v["name"], v["name"], v["query"])
                elif what == "drop":            # only the saved search: the books stay
                    self.lib.drop_virtual(v["name"])
                    self.reload()

    def _virtual_from_tags(self):
        cats = library.categories(self.all)
        found, seen = [], set()
        for tag, _n, _q in cats["tags"] + cats["genres"]:
            if library.fold(tag) not in seen:
                seen.add(library.fold(tag))
                found.append(tag)
        on = []
        if not found:
            self.ui.message(_("Virtual libraries"), _("There are no tags yet. Ctrl+T adds them to a book."))
            return

        def toggle(i):
            on.remove(found[i]) if found[i] in on else on.append(found[i])
        self.ui.check_list(_("Books with any of the tags"),
                           lambda: [("\u221a" if t in on else " ", t) for t in found], toggle)
        if on:
            self._edit_virtual(None, ", ".join(on)[:40], " OR ".join(library.quote("tag", t) for t in on))

    def _edit_virtual(self, old, name, query):
        got = self.ui.form(_("Virtual library"), [
            {"type": "edit", "name": "name", "label": _("Name:"), "value": name},
            {"type": "edit", "name": "query", "label": _("Books that match the search (F1 on the list explains):"),
             "value": query}], 70)
        if not got or not got["name"].strip():
            return
        name = " ".join(got["name"].split())
        if name != old and name in [v["name"] for v in self.lib.virtual] and not self.ui.confirm(
                name, _("There is already a virtual library with this name. Replace it?"), default=1, cancel=False):
            return
        self.lib.set_virtual(name, got["query"].strip(), old)
        self.open_virtual(name)

    # ================================================================ files
    def cmd_locate(self):
        if self.row:
            self.locate(self.row.id)

    def locate(self, book_id):
        """Show where the file of a book is now."""
        path = self.ui.file_dialog(_("Where is the file"), getattr(self, "last_dir", None), accept=self._accept)
        if not path:
            return
        self.last_dir = os.path.dirname(path)
        rec = self.lib.get(book_id)
        shas = {f["sha256"] for f in rec["files"]}
        st = os.stat(path)
        found, same = [], None
        self._busy(_("Opening the book..."))
        for m, n, d in scan.open_file(path):
            if isinstance(d, bytes) and library.sha256(d) in shas:
                same = m, n, d
                break
            if isinstance(d, bytes):
                found = (found + [(m, n, d)])[:2]       # an archive may be larger than the memory
        if same:
            member, name, data = same
            loc = library.location(path, member, st.st_size, st.st_mtime_ns)
            self.lib.add(None, library.sha256(data), len(data), loc)
            self.message(_("The file is found"))
            keeping.keep(self, [book_id])
        elif len(found) != 1 or self.lib.find_sha(library.sha256(found[0][2])):
            self.ui.message(_("Where is the file"), _("This is the file of another book."), error=True)
        elif self.ui.confirm(_("Where is the file"), _(
                "The contents of this file are different. Is it a new version of the same book?"), default=1):
            member, name, data = found[0]
            try:
                info = scan.facts(path, member, name, data)
            except books.BookError as e:
                self.ui.message(_("Where is the file"), _reason(e), error=True)
                return
            loc = library.location(path, member, st.st_size, st.st_mtime_ns)
            self.lib.replace_contents(book_id, rec["files"][0]["sha256"], info, library.sha256(data),
                                      len(data), loc)
        self.reload(book_id)

    def cmd_remove(self):
        ids = self.targets()
        if not ids:
            return
        name = self.lib.get(ids[0]) if len(ids) == 1 else None
        name = library.value(name, "title") if name else _("Marked: %d") % len(ids)
        if self.ui.confirm(_("Remove from the library"), _(
                "%s\n\nThe file stays on the disk. The card can be returned: "
                "Library, Removed books.") % name):
            try:
                for i in ids:
                    self.lib.remove(i, commit=False)
            finally:
                self.lib.commit()
                self.marks.clear()
                self.reload()

    def cmd_removed(self):
        recs = self.lib.removed()
        if not recs:
            self.ui.message(_("Removed books"), _("There are no removed books."))
            return
        items = [(library.sort_name(r) + " - " if library.sort_name(r) else "") + library.value(r, "title")
                 for r in recs]
        i = self.ui.choose(_("Removed books"), items, hint=_("Enter - return to the library"), filterable=True)
        if i is not None:
            if self.lib.restore(recs[i]["id"]):
                self.set_query("")
                self.reload(recs[i]["id"])
            else:
                self.message(_("This book is already in the library"))

    def cmd_delete_file(self):
        """Delete every file of one book, the library's own copy too."""
        rec = self.row and self.lib.get(self.row.id)
        if not rec:
            return
        title = _("Delete the file from disk")
        found = [(f, loc) for f, loc in library.locations(rec) if os.path.exists(loc["path"])]
        shared = {loc["path"] for _f, loc in found if loc["member"] and scan.count_books(loc["path"]) > 1}
        paths = sorted({loc["path"] for _f, loc in found} - shared)
        if not paths and shared:
            self.ui.message(title, _("The book is inside an archive with other books:\n%s") % min(shared), error=True)
            return
        if not paths:
            self.ui.message(title, _("The file is already missing."))
            return
        for f, loc in library.locations(rec):
            if loc["path"] in paths and not self._still_there(f, loc):
                self.ui.message(title, _("The file has changed and may hold another book now. Scan the folder first:\n%s")
                                % loc["path"], error=True)
                return
        if not self.ui.confirm(title, _("%s\n\n%s\n\nThe file will be deleted for good. Delete it?") % (
                library.value(rec, "title"), "\n".join(paths)), default=1, cancel=False):
            return
        for p in paths:
            bookfolder.discard(p) if self.lib.is_own(p) else os.remove(p)
        self.lib.remove(rec["id"])
        self.reload()
        self.message(_("The file is deleted"))

    @staticmethod
    def _still_there(f, loc):
        try:
            return library.sha256(scan.read_member(loc["path"], loc["member"])[1]) == f["sha256"]
        except (KeyError, books.BookError) + books.DAMAGED:
            return False

    # ================================================================ list commands
    def set_sort(self, key, reverse=False):
        self.cfg["sort"], self.cfg["sort_reverse"] = key, reverse
        config.save_config(self.cfg)
        self.base = self._sorted(self.base)
        self._filter(self.row.id if self.row else None)

    def cmd_sort(self):
        keys = list(library.SORTS)
        cur = keys.index(self.cfg["sort"]) if self.cfg["sort"] in keys else 0
        i = self.ui.choose(_("Sort by"), [_(SORT_NAMES[k]) for k in keys], cur)
        if i is not None:
            self.set_sort(keys[i])

    def cmd_reverse(self):
        self.set_sort(self.cfg["sort"], not self.cfg["sort_reverse"])

    def cmd_mark(self):
        if self.row:
            self.marks ^= {self.row.id}
            self.sel = min(self.sel + 1, len(self.view) - 1)

    def cmd_mark_all(self):
        self.marks |= {r.id for r in self.view}

    def cmd_unmark_all(self):
        self.marks.clear()

    # ================================================================ view, help
    def cmd_theme(self):
        cur = THEME_ORDER.index(self.pal.name) if self.pal.name in THEME_ORDER else 0
        i = self.ui.choose(_("Color theme"), [_(THEMES[n]["title"]) for n in THEME_ORDER], cur)
        if i is not None:
            self.cfg["theme"] = THEME_ORDER[i]
            self.pal.apply(THEME_ORDER[i], self.cfg["bold"])
            config.save_config(self.cfg)

    def cmd_toggle_fkeys(self):
        self.cfg["fkey_bar"] = not self.cfg["fkey_bar"]
        config.save_config(self.cfg)

    def cmd_toggle_browser(self):
        self._toggle_panel("browser", BROWSER_MIN)
        self.focus = "list"

    def cmd_toggle_details(self):
        self._toggle_panel("details", DETAILS_MIN)

    def _toggle_panel(self, key, width):
        self.cfg[key] = not self.cfg[key]
        config.save_config(self.cfg)
        if self.cfg[key] and self.ui.size()[1] < width:
            self.message(_("The panel is shown when the window has at least %d columns") % width)

    def cmd_toggle_mouse(self):
        self.cfg["mouse"] = not self.cfg["mouse"]
        self._setup_mouse()
        config.save_config(self.cfg)

    def cmd_language(self):
        codes = [c for c, _n in LANGUAGES]
        i = self.ui.choose("Language / Язык / Langue", [n for _c, n in LANGUAGES], codes.index(get_language()))
        if i is not None:
            self.cfg["language"] = codes[i]
            set_language(codes[i])
            self.menus = self._build_menus()
            self.browser.load(self.base)
            config.save_config(self.cfg)

    def apply_settings(self, new):
        """Settings from a backup."""
        self.cfg.update(new)
        config.save_config(self.cfg)
        set_language(self.cfg["language"])
        self.pal.apply(self.cfg["theme"], self.cfg["bold"])
        self._setup_mouse()
        self.menus = self._build_menus()

    def cmd_help(self):
        self.ui.view_text(_("Keys and commands"), help_text(get_language()))

    def cmd_about(self):
        lines = ["Dornix Library (dorli) %s" % __version__, "",
                 _("Books: %d") % len(self.all), "",
                 _("Library: %s") % self.lib.root, _("Settings: %s") % config.config_dir()]
        if self.lib.book_folder:
            lines.append(_("Book folder: %s") % self.lib.book_folder)
        if self.lib.broken:
            lines += ["", _("Card files that cannot be read (they are left as they are):")]
            lines += ["  " + n for n in self.lib.broken]
        self.ui.view_text(_("About"), "\n".join(lines))

    def cmd_menu(self):
        self.run_menu(0)

    def cmd_quit(self):
        self.running = False


MENU_ALT = ["l", "b", "i", "v", "p", "h"]

BIND = {
    "F1": "help", "F2": "scan", "F3": "add", "F4": "card", "F5": "sort", "S-F5": "reverse",
    "F6": "status", "F7": "rating", "F8": "remove", "F9": "recent", "F10": "menu",
    "Enter": "read", "M-x": "quit", "C-q": "quit", "S-F10": "quit", "C-a": "mark_all",
    "C-t": "tags", "C-n": "notes", "C-d": "online", "C-p": "ask_ai", "C-v": "ai_answer",
    "C-l": "virtual", "C-b": "toggle_browser", "C-e": "toggle_details",
}

# keys of the list that a plugin cannot take
LIST_KEYS = {"Up", "Down", "PgUp", "PgDn", "Home", "End", "C-Home", "C-End", "Ins", "S-Down", "Tab", "S-Tab", "Esc",
             "Backspace", "Mouse", "Resize"}

_KEY_NAMES = {"C-": "Ctrl+", "M-": "Alt+", "S-": "Shift+"}


def _key_label(k):
    out = ""
    while len(k) > 2 and k[1] == "-" and k[0] in "CMS":
        out += _KEY_NAMES[k[:2]]
        k = k[2:]
    return out + (k.upper() if len(k) == 1 else k)


def main(argv=None):
    set_language(config.load_config()["language"])
    ap = argparse.ArgumentParser(prog="dorli", description=_("Dornix Library - a console book library and reader."))
    ap.add_argument("files", nargs="*", help=_("books to add (one book is opened at once) or folders to scan"))
    ap.add_argument("-V", "--version", action="version", version="dorli " + __version__)
    ap.add_argument("--no-plugins", action="store_true", help=_("start without plugins"))
    ap.add_argument("--check-plugin", metavar=_("FILE"), help=_("load a plugin, say what it adds and exit"))
    args = ap.parse_args(argv)
    if args.check_plugin:
        sys.exit(0 if plugins.check(args.check_plugin) else 1)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.stderr.write(_("dorli: a terminal is required\n"))
        sys.exit(1)

    def progress(n, total):
        if total > 500:
            sys.stderr.write("\r" + _("Building the list of books: %d of %d") % (n, total))
            sys.stderr.flush()

    try:
        lock = library.only_copy()
        lib = library.Library(progress=progress)
    except (library.LibraryError, OSError, sqlite3.Error) as e:
        sys.stderr.write("dorli: %s\n" % _(str(e)))
        sys.exit(1)
    cfg = config.load_config()
    manager = plugins.Manager(cfg, taken={"list": set(BIND) | LIST_KEYS, "book": READER_KEYS})
    manager.safe = args.no_plugins
    manager.start(lambda p: (sys.stderr.write(_("Loading the plugin: %s") % p.name + "\r"), sys.stderr.flush()))
    App(args, lib, cfg, manager).run()
    if lock:
        lock.close()


if __name__ == "__main__":
    main()
