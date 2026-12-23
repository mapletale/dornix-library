"""The library and the windows as plugins see them: a small stable surface over the inner modules.

Plugins get copies of the data; everything they write is checked and goes through the same code as what the
user does by hand. All of this may only be used in the main thread, not in the function given to ui.wait().
"""

import copy
import threading

from . import ai, bookinfo, books, library, notes, scan
from .i18n import _
from .plugins import PluginError, log_path
from .ui import _wrap, state_text

LISTS = bookinfo.LISTS + ("tags",)
WRITABLE = bookinfo.FIELDS + ("tags", "rating", "status", "note")


def _main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise PluginError("the library and the windows cannot be used in the function of ui.wait()")


def card(rec):
    """A book as a plain dictionary."""
    out = {f: copy.copy(library.value(rec, f)) for f in bookinfo.FIELDS}
    out.update(id=rec["id"], tags=list(rec.get("tags") or []), rating=rec.get("rating") or 0,
               status=rec.get("status", "new"), note=rec.get("note") or "", percent=library.percent(rec),
               added=rec.get("added", ""), opened=rec.get("opened") or "",
               assessment=copy.deepcopy(ai.of_record(rec)),
               formats=[f.get("type", "") for f in rec["files"]],
               files=[loc["path"] for _f, loc in library.locations(rec)])
    return out


def note(n):
    """A highlight, a comment or a bookmark as a plain dictionary."""
    kind = "bookmark" if "place" in n else "highlight" if n.get("color") else "comment"
    return {"id": n["id"], "kind": kind, "text": notes.quote(n), "comment": notes.caption(n), "color": n.get("color", ""),
            "chapter": n.get("chapter", ""), "percent": n.get("percent", 0), "created": n.get("created", "")}


class Page:
    """What a command in an open book gets."""

    def __init__(self, rec, text, paragraph, chapter):
        self.book = card(rec)
        self.text = text                # the selected text or the word at the cursor
        self.paragraph = paragraph      # the whole paragraph with the cursor
        self.chapter = chapter          # its title


class LibraryBridge:
    def __init__(self, app):
        self._app = app

    def _record(self, book_id):
        _main_thread()
        rec = self._app.lib.get(book_id)
        if rec is None:
            raise PluginError("no book with the id %r" % (book_id,))
        return rec

    def books(self, query=""):
        """All the books, or those that match a search as on the main screen: "tag:sf rating:>=4"."""
        _main_thread()
        rows = library.sort_rows(library.filter_rows(self._app.lib.rows(), query), "author")
        return [card(rec) for rec in (self._app.lib.get(r.id) for r in rows) if rec]

    def get(self, book_id):
        return card(self._record(book_id))

    def notes(self, book_id):
        return [note(n) for n in sorted(notes.of_record(self._record(book_id)), key=notes.order)]

    def text(self, book_id):
        """[(title of the chapter, [paragraph, ...])]"""
        rec = self._record(book_id)
        for f, loc in library.locations(rec):
            try:
                name, data = scan.read_member(loc["path"], loc["member"])
            except (OSError, KeyError):
                continue
            if library.sha256(data) == f["sha256"] and not f.get("drm"):
                book = books.load(name, data=data)
                return [(ch.title or "", [t for _k, t in ch.blocks if t]) for ch in book.chapters]
        raise PluginError("the file of the book is missing or cannot be read")

    def change(self, book_id, **fields):
        """Change the card: change(id, tags=[...], rating=5). Wrong names and types are errors."""
        rec = self._record(book_id)
        for f, v in fields.items():
            if f not in WRITABLE:
                raise PluginError("a card has no field %r; there are %s" % (f, ", ".join(WRITABLE)))
            if f in LISTS:
                ok = isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v)
                fields[f] = list(dict.fromkeys(" ".join(x.split()) for x in v if x.strip())) if ok else v
            elif f == "rating":
                ok = isinstance(v, int) and 0 <= v <= 5
            elif f == "status":
                ok = v in library.STATUSES
            else:
                ok = isinstance(v, str) and (f != "title" or bool(v.strip()))
            if not ok:
                raise PluginError("wrong value for %s: %r" % (f, v))
        self._app.lib.update(rec["id"], lambda r: [library.set_value(r, f, v) for f, v in fields.items()])


class WindowsBridge:
    """Windows a plugin can show. title is the first argument everywhere."""

    def __init__(self, app):
        self._app = app

    @property
    def _ui(self):
        _main_thread()
        return self._app.ui

    def message(self, title, text, error=False):
        self._ui.message(str(title), str(text), error=bool(error))

    def status(self, text):
        """One line at the bottom that does not stop the user."""
        _main_thread()
        self._app.message(str(text))

    def confirm(self, title, text):
        return bool(self._ui.confirm(str(title), str(text), cancel=False))

    def ask(self, title, label, value=""):
        """The text the user has typed, or None after Esc."""
        return self._ui.prompt(str(title), str(label), str(value), width=66)

    def edit(self, title, text=""):
        """The same for a text of many lines."""
        return self._ui.edit_text(str(title), str(text))

    def choose(self, title, items):
        """The index of the chosen line, or None after Esc."""
        items = [str(i) for i in items]
        return self._ui.choose(str(title), items, filterable=True) if items else None

    def show(self, title, text):
        """A long text; lines that begin with "## " are headings."""
        w = max(20, min(90, self._ui.size()[1] - 10))
        self._ui.view_text(str(title), "\n".join(l for p in str(text).split("\n") for l in _wrap(p, w) or [""]))

    def wait(self, title, text, function, *args):
        """Run function(*args) in the background and return its result; Esc stops the command."""
        return self._ui.wait(str(title), str(text), lambda _task: function(*args))

    def save_as(self, title, name):
        """Ask where to save a file. The path, or None."""
        _main_thread()
        return self._app.ask_path(str(title), str(name))

    def open_file(self, title, extensions=()):
        """Ask for a file. The path, or None."""
        ends = tuple(e.lower() for e in extensions)
        return self._ui.file_dialog(str(title), accept=lambda n: not ends or n.lower().endswith(ends))


class Bridge:
    def __init__(self, app):
        self.library, self.ui = LibraryBridge(app), WindowsBridge(app)


# ---------------------------------------------------------------- the window with the plugins
class PluginList:
    """Plugins, Manage plugins: switch on and off, settings, install, delete."""

    def __init__(self, app):
        self.app, self.ui, self.all = app, app.ui, app.plugins

    def run(self):
        sel = 0
        while True:
            items = []
            for p in self.all.plugins:
                about = _(p.error) if p.error else p.description
                items.append("%s%s%s%s" % (state_text(p.state), p.name, " " + p.version if p.version else "",
                                              "  - " + about if about else ""))
            n = len(items)
            hint = _("The program was started without plugins") if self.all.safe else _("Enter - open, Esc - back")
            i = self.ui.choose(_("Plugins"), items + [(_("Install from a file..."), "dir"),
                                                      (_("Where the plugins are"), "dir")], sel, hint=hint)
            if i is None:
                return
            sel = i
            if i < n:
                self.one(self.all.plugins[i])
            elif i == n:
                self.install()
            else:
                self.ui.message(_("Plugins"), _("Folder: %s") % self.all.where + "\n\n" + _(
                    "A plugin is a file with the ending .py or a folder. How to write one: "
                    "github.com/mapletale/dornix-library, docs/plugins.md"))

    def one(self, p):
        i = 0
        while p in self.all.plugins:
            # the first line, which a second Enter chooses, does no harm
            items = [(_("Switch on"), "on")] if p.state == "off" else []
            if p.state == "on" and p.options:
                items.append((_("Settings..."), "options"))
            items.append((_("Details..."), "details"))
            if p.state != "off":
                items += [(_("Load again"), "on"), (_("Switch off"), "off")]
            items.append((_("Delete..."), "drop"))
            i = self.ui.choose(p.name, [t for t, _w in items], i, hint=_("Enter - choose, Esc - back"))
            if i is None:
                return
            what = items[i][1]
            if what in ("on", "off"):
                self.switch(p, what == "on")
                return
            if what == "options":
                self.options(p)
            elif what == "details":
                self.details(p)
            elif self.ui.confirm(p.name, _("Delete the files of this plugin?") + "\n" + p.path, default=1, cancel=False):
                self.all.remove(p)
                self.app.plugins_changed()

    def switch(self, p, on):
        self.all.switch(p, on)
        self.app.plugins_changed()
        if p.error:
            self.ui.message(p.name, _(p.error), error=True)
        elif on:
            self.app.message(_("The plugin works: %s") % p.name)
        else:
            self.app.message(_("Switched off: %s") % p.name)

    def details(self, p):
        kinds = {"sources": _("Source of facts"), "dictionaries": _("Dictionary"), "commands": _("Command"),
                 "exports": _("Export of notes"), "formats": _("Book format"), "events": _("Event")}
        lines = [p.description, "", _("Author: %s") % p.author if p.author else "", _("File: %s") % p.path]
        if p.error:
            lines += ["", _("Error: %s") % _(p.error)]
        if p.added:
            lines += ["", "## " + _("What it adds")] + ["%s: %s" % (kinds[k], name) for k, name in p.added]
        lines += [""] * bool(p.notes) + p.notes
        try:
            with open(log_path(), encoding="utf-8", errors="replace") as f:
                tail = f.read()[-20000:].split("\n")
            mine, keep = [], False
            for l in tail:
                if l[:4].isdigit():
                    keep = l[20:].startswith(p.id + ":")
                if keep and l:
                    mine.append(l)
            if mine:
                lines += ["", "## " + _("Log")] + mine[-40:]
        except OSError:
            pass
        WindowsBridge(self.app).show(p.name, "\n".join(lines).strip())

    def options(self, p):
        store = p.settings

        def rows():
            out = []
            for o in p.options:
                v = store.get(o["key"])
                if isinstance(o["default"], bool):
                    out.append(("\u221a" if v else " ", o["label"]))
                else:
                    out.append((" ", "%s: %s" % (o["label"], "*" * 8 if o["secret"] and v else v)))
            return out

        def change(i):
            o = p.options[i]
            v = store.get(o["key"])
            if isinstance(o["default"], bool):
                store[o["key"]] = not v
                return
            new = self.ui.prompt(p.name, o["label"] + ":", str(v), width=66)
            if new is None:
                return
            if isinstance(o["default"], (int, float)):
                try:
                    new = type(o["default"])(new)
                except ValueError:
                    self.ui.message(p.name, _("A number is needed here."), error=True)
                    return
            store[o["key"]] = new
        self.ui.check_list(p.name, rows, change, hint=_("Enter - change, Esc - back"))

    def install(self):
        path = self.ui.file_dialog(_("Plugin: a .py or .zip file"), getattr(self.app, "last_dir", None),
                                   accept=lambda n: n.lower().endswith((".py", ".zip")))
        if not path or not self.ui.confirm(_("Install the plugin"), _(
                "%s\n\nA plugin is a program with all your rights: it can read and change your files. "
                "Install only what you trust. Continue?") % path, default=1, cancel=False):
            return
        try:
            p = self.all.install(path)
        except (PluginError, OSError) as e:
            self.ui.message(_("Install the plugin"), _(str(e)), error=True)
            return
        self.switch(p, True)
