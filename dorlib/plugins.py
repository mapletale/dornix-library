"""Plugins: finding, loading, switching on and off, and the API they get. See docs/plugins.md.

A plugin is a file <name>.py, or a folder <name> with __init__.py, in the "plugins" folder next to the
settings. What it says about itself (NAME, VERSION, ...) is read without running it. Then its function
setup(api) is called, and it adds sources, dictionaries, commands and so on through the Api object.

Whatever happens in a plugin stays there: errors are caught, written to plugins.log and shown under the
name of the plugin. A plugin during whose loading the program died is not loaded the next time.
"""

import ast
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import traceback
import zipfile

from . import books, config, net
from .i18n import N_
from .registry import registry

API = 1                     # grows when something is added; what is there keeps working
FAILURES = 3                # an event handler that fails so many times in a row is not called any more
MAX_LOG = 256 * 1024
FACTS = ("NAME", "VERSION", "AUTHOR", "DESCRIPTION", "API")
EVENTS = ("start", "added", "opened", "closed", "note", "exit")
_ID = re.compile(r"[A-Za-z]\w*\Z")
_PACKAGE = "dorlib_plugin_"


class PluginError(Exception):
    """The text is shown to the user."""


def folder():
    return os.path.join(config.config_dir(), "plugins")


def log_path():
    return os.path.join(config.config_dir(), "plugins.log")


def log(who, text):
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > MAX_LOG:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8", errors="replace") as f:
            f.write("%s %s: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), who, text.rstrip()))
    except OSError:
        pass


def explain(e):
    """An exception in one line."""
    if isinstance(e, (PluginError, net.NetError, books.BookError)):
        return str(e)
    if isinstance(e, ModuleNotFoundError) and e.name and not e.name.startswith(("dorlib", _PACKAGE)):
        top = e.name.split(".")[0]
        return "needs the Python package %s: pipx inject dornix-library %s" % (top, top)
    if isinstance(e, SyntaxError):
        return "line %s: %s" % (e.lineno, e.msg)
    return "%s: %s" % (type(e).__name__, e)


# ---------------------------------------------------------------- one plugin
class Plugin:
    def __init__(self, path):
        self.path = path            # the file, or the folder of a larger plugin
        self.id = os.path.basename(path)[:-3] if path.endswith(".py") else os.path.basename(path)
        self.source = path if path.endswith(".py") else os.path.join(path, "__init__.py")
        self.name, self.version, self.author, self.description, self.api = self.id, "", "", "", 1
        self.state = "off"          # off, on, failed
        self.error = ""
        self.options = []
        self.settings = None        # Settings, made with the first Api
        self.added = []             # [(kind, name)], to show what the plugin gives
        self.notes = []             # what was not taken as it was asked, for the author

    def read_facts(self):
        """The constants at the top of the file; the code is not run."""
        try:
            with open(self.source, "rb") as f:
                tree = ast.parse(f.read(), self.source)
        except (SyntaxError, ValueError) as e:
            raise PluginError(explain(e))
        except OSError as e:
            raise PluginError(e.strerror or str(e))
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id in FACTS:
                try:
                    found[node.targets[0].id] = ast.literal_eval(node.value)
                except ValueError:
                    pass            # computed when the plugin runs
        about = found.get("DESCRIPTION") or ast.get_docstring(tree) or ""
        self.name = " ".join(str(found.get("NAME") or self.id).split())
        self.version, self.author = str(found.get("VERSION") or ""), str(found.get("AUTHOR") or "")
        self.description = " ".join(str(about).split("\n\n")[0].split())
        self.api = found.get("API", 1)
        if not isinstance(self.api, int) or self.api > API:
            raise PluginError(N_("it needs a newer version of Dornix Library"))

    def failed(self, e, doing=""):
        """Write an error of the plugin down. Return it in one line."""
        why = explain(e)
        details = "" if isinstance(e, (PluginError, net.NetError)) else "\n" + "".join(
            traceback.format_exception(type(e), e, e.__traceback__))
        log(self.id, "%s%s%s" % (doing and doing + ": ", why, details))
        return why


# ---------------------------------------------------------------- what a plugin gets
class Settings:
    """Settings of one plugin, kept between runs: settings["key"] = value (anything JSON can hold)."""

    def __init__(self, plugin):
        self._plugin = plugin
        self._path = os.path.join(config.config_dir(), "plugin-settings", plugin.id + ".json")
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        self._data = data if isinstance(data, dict) else {}

    def _default(self, key):
        return next((o["default"] for o in self._plugin.options if o["key"] == key), None)

    def get(self, key, default=None):
        if key in self._data:
            return self._data[key]
        own = self._default(key)
        return default if own is None else own

    __getitem__ = get

    def __setitem__(self, key, value):
        json.dumps(value)               # an error here, not a spoiled file
        self._data[key] = value
        config.write_atomic(self._path, config.dump_json(self._data), durable=False)

    def __contains__(self, key):
        return key in self._data


def _text(value, what):
    if not isinstance(value, str) or not value.strip():
        raise PluginError("%s must be a text" % what)
    return " ".join(value.split())


def _function(value, what):
    if not callable(value):
        raise PluginError("%s must be a function" % what)
    return value


class Api:
    """The only thing a plugin needs to know about the program. Everything here is described in docs/plugins.md."""

    version = API
    Error = PluginError         # raise it to show a clear text instead of a traceback
    NetError, NotFound = net.NetError, net.NotFound     # what fetch raises

    def __init__(self, plugin, manager):
        self._plugin, self._manager = plugin, manager
        self.name = plugin.name
        self.settings = plugin.settings = Settings(plugin)
        self.fetch = net.Fetch()

    # ---------------------------------------------------------- adding things
    def _add(self, kind, name, **fields):
        self._plugin.added.append((kind, name))
        registry.add(kind, self._plugin, name=name, **fields)

    def add_option(self, key, label, default="", secret=False):
        """A setting that the user can change: Plugins, Manage plugins. True or False makes a switch."""
        self._plugin.options.append({"key": _text(key, "key"), "label": _text(label, "label"),
                                     "default": default, "secret": bool(secret)})

    def add_source(self, search, details=None, name=None, needs=None):
        """A source of facts for Ctrl+D. needs: the option that must be filled in first."""
        name = _text(name or self.name, "name")
        if name in [s.name for s in registry.sources]:
            raise PluginError("the name %s is already used" % name)
        self._add("sources", name, search=_function(search, "search"), needs=needs,
                  details=_function(details, "details") if details else None, settings=self.settings)

    def add_dictionary(self, look_up, name=None):
        """look_up(word, lang) -> [(headword, text)]. It is called in the background and may be slow."""
        self._add("dictionaries", _text(name or self.name, "name"), look_up=_function(look_up, "look_up"))

    def add_command(self, title, run, key=None, where="list"):
        """A command in the menu. where: "list" - run(books), "book" - run(page), in the menu of the open book."""
        if where not in ("list", "book"):
            raise PluginError('where must be "list" or "book"')
        if key and not self._manager.free_key(key, where):
            self._plugin.notes.append("the key %s is already used" % key)
            key = None
        self._add("commands", _text(title, "title"), run=_function(run, "run"), key=key, where=where)

    def add_format(self, extensions, read, facts=None, cover=None):
        """A format of books. read(name, data) -> api.book(...); facts(name, data) -> facts for the card."""
        if isinstance(extensions, str):
            extensions = [extensions]
        found = tuple("." + e.lower().lstrip(".") for e in extensions if isinstance(e, str))
        if not found or not all(re.match(r"\.\w+\Z", e) for e in found):
            raise PluginError("extensions must be a list such as ['.lit']")
        taken = [e for e in found if e in books.BOOK_EXTS + books.TEXT_EXTS + (".zip", ".dlbook")
                 or e in registry.extensions()]
        if taken:
            raise PluginError("%s is already read by the program" % ", ".join(taken))
        self._add("formats", ", ".join(found), extensions=found, read=_function(read, "read"),
                  facts=_function(facts, "facts") if facts else None,
                  cover=_function(cover, "cover") if cover else None)

    def add_export(self, name, extension, write):
        """A format for saving notes. write(books) -> text or bytes; every book has "notes"."""
        self._add("exports", _text(name, "name"), extension="." + _text(extension, "extension").lstrip("."),
                  write=_function(write, "write"))

    def on(self, event, function):
        """Call the function when something happens; the names are in EVENTS."""
        if event not in EVENTS:
            raise PluginError("no event %r; there are %s" % (event, ", ".join(EVENTS)))
        self._add("events", event, call=_function(function, "function"), failures=0)

    # ---------------------------------------------------------- helpers
    @staticmethod
    def book(chapters, title="", author=""):
        """A book for add_format(). chapters: [(title or None, [paragraph, ...])]"""
        out = books.Book(str(title or ""), str(author or ""))
        for name, paragraphs in chapters:
            ch = books.Chapter(books.clean(str(name)) if name else None)
            for p in [paragraphs] if isinstance(paragraphs, str) else paragraphs:
                books._add(ch.blocks, "p", str(p))
            out.chapters.append(ch)
        return out

    @property
    def data_folder(self):
        """A folder for the files of the plugin; it is made when it is asked for."""
        path = os.path.join(config.data_dir(), "plugins", self._plugin.id)
        os.makedirs(path, exist_ok=True)
        return path

    def log(self, text):
        log(self._plugin.id, str(text))

    @property
    def library(self):
        return self._bridge().library

    @property
    def ui(self):
        return self._bridge().ui

    def _bridge(self):
        if self._manager.bridge is None:
            raise PluginError("the library and the windows can be used in commands and events, not in setup()")
        return self._manager.bridge


# ---------------------------------------------------------------- the mark of a plugin being loaded
class _Mark:
    """A file that names the plugin being loaded. It is locked by the running program: a name in a file
    that nobody holds was left by a program that died."""

    def __init__(self):
        self.path = os.path.join(config.config_dir(), "plugins.loading")
        self.file = None

    def __enter__(self):
        self.dead = ""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.file = open(self.path, "a+b")
            self._lock()
            self.file.seek(1)
            self.dead = self.file.read().decode("utf-8", "replace").strip()
        except OSError:             # another copy of the program is starting right now
            self._close()
        return self

    def _lock(self):
        # only the first byte is locked, so the name after it can be read by others on Windows
        self.file.seek(0)
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def write(self, name):
        if self.file:
            self.file.truncate(0)
            self.file.write(b" " + name.encode("utf-8", "replace"))
            self.file.flush()

    def _close(self):
        if self.file:
            self.file.close()
        self.file = None

    def __exit__(self, *_exc):
        if self.file:
            try:
                self.file.truncate(0)
            except OSError:
                pass
        self._close()


# ---------------------------------------------------------------- all of them
class Manager:
    def __init__(self, cfg, where=None, taken=None):
        """taken: {"list": keys of the program, "book": ...}"""
        self.cfg = cfg
        self.where = where or folder()
        self.taken = taken or {}
        self.plugins = []
        self.bridge = None          # the library and the windows, while the program is on the screen
        self.on_error = None        # function(plugin, text): show an error to the user
        self.safe = False           # started with --no-plugins

    def find(self):
        """The plugins of the folder, sorted; their code is not run."""
        try:
            names = sorted(os.listdir(self.where), key=str.lower)
        except OSError:
            names = []
        out = []
        for n in names:
            path = os.path.join(self.where, n)
            if n.startswith(("_", ".")) or not (n.endswith(".py") and os.path.isfile(path)
                                                or os.path.isfile(os.path.join(path, "__init__.py"))):
                continue
            p = Plugin(path)
            try:
                p.read_facts()
                if p.id in [o.id for o in out]:
                    raise PluginError("there are two plugins with this name: a file and a folder")
            except PluginError as e:
                p.state, p.error = "failed", str(e)
            out.append(p)
        return out

    def start(self, progress=None):
        """Load everything that is switched on."""
        self.plugins = self.find()
        if self.safe:
            return
        with _Mark() as mark:
            for p in self.plugins:
                if p.id == mark.dead:
                    p.state = "failed"
                    p.error = N_("the program ended while it was being loaded; it is switched off")
                    self._remember(p, False)
                elif p.state == "off" and p.id not in self.cfg["plugins_off"]:
                    if progress:
                        progress(p)
                    mark.write(p.id)
                    self._load(p)
                    mark.write("")

    def _load(self, p):
        name = _PACKAGE + re.sub(r"\W", "_", p.id)
        p.options, p.added, p.notes, p.error = [], [], [], ""
        try:
            for m in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
                del sys.modules[m]
            inside = None if p.path.endswith(".py") else [p.path]
            spec = importlib.util.spec_from_file_location(name, p.source, submodule_search_locations=inside)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            # not from a cache: an author saves the file twice in a second and reloads it
            exec(compile(_source(p.source), p.source, "exec"), module.__dict__)
            api = Api(p, self)
            if callable(getattr(module, "setup", None)):
                module.setup(api)
            elif callable(getattr(module, "search", None)):         # a plugin for version 0.2 or 0.3
                api.add_source(module.search, getattr(module, "details", None))
            else:
                raise PluginError("no function setup(api)")
            p.state = "on"
        except KeyboardInterrupt:
            self._undo(p, name, N_("the loading was interrupted; it is switched off"))
            self._remember(p, False)
        except (Exception, SystemExit) as e:        # somebody else's code: anything can happen
            self._undo(p, name, p.failed(e, "loading"))

    @staticmethod
    def _undo(p, name, why):
        registry.drop(p)
        sys.modules.pop(name, None)
        p.state, p.error, p.added = "failed", why, []

    def _remember(self, p, on):
        off = [i for i in self.cfg["plugins_off"] if i != p.id]
        self.cfg["plugins_off"] = off if on else off + [p.id]
        config.save_config(self.cfg)

    def switch(self, p, on):
        """Load the plugin (again), or take out everything it has added."""
        registry.drop(p)
        p.state, p.error, p.added = "off", "", []
        self._remember(p, on)
        if on:
            try:
                p.read_facts()
            except PluginError as e:
                p.state, p.error = "failed", str(e)
                return
            with _Mark() as mark:
                mark.write(p.id)
                self._load(p)

    def free_key(self, key, where):
        return key not in self.taken.get(where, ()) and key not in [
            c.key for c in registry.commands if c.where == where]

    # ---------------------------------------------------------- calling
    def call(self, item, function, *args, **kw):
        """Run a function of a plugin. Return (result, error or None); the user has been told of the error."""
        try:
            return function(*args, **kw), None
        except net.Cancelled:
            return None, "cancelled"
        except (Exception, SystemExit) as e:
            why = item.owner.failed(e, item.name) if item.owner else explain(e)
            if self.on_error:
                self.on_error(item.owner, why)
            return None, why

    def emit(self, event, *args):
        for item in [i for i in registry.events if i.name == event]:
            _result, error = self.call(item, item.call, *args)
            item.failures = item.failures + 1 if error else 0
            if item.failures >= FAILURES and item in registry.events:
                registry.events.remove(item)
                if item.owner:
                    item.owner.notes.append("%s: not called any more after %d errors" % (event, FAILURES))

    # ---------------------------------------------------------- installing
    def install(self, path):
        """Copy a plugin (a .py file, a folder or a .zip) into the plugins folder. Return the Plugin, not loaded."""
        os.makedirs(self.where, exist_ok=True)
        tmp = os.path.join(self.where, ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        try:
            if path.lower().endswith(".zip"):
                _unzip(path, tmp)
            elif os.path.isdir(path):
                shutil.copytree(path, os.path.join(tmp, os.path.basename(os.path.normpath(path))))
            else:
                shutil.copy2(path, tmp)
            found = Manager(self.cfg, tmp).find()
            if len(found) != 1:
                raise PluginError(N_("this is not a plugin"))
            p = found[0]
            if p.error:
                raise PluginError(p.error)
            if not _ID.match(p.id):
                raise PluginError("the file name may have only latin letters, digits and _: %s" % p.id)
            for old in [o for o in self.plugins if o.id == p.id]:
                self.remove(old)
            target = os.path.join(self.where, os.path.basename(p.path))
            shutil.move(p.path, target)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        p = Plugin(target)
        p.read_facts()
        self.plugins = sorted(self.plugins + [p], key=lambda o: o.id.lower())
        return p

    def remove(self, p):
        """Delete the files of a plugin. Its settings stay, for the day it comes back."""
        registry.drop(p)
        if os.path.isdir(p.path) and not os.path.islink(p.path):
            shutil.rmtree(p.path)
        else:
            os.remove(p.path)
        self.plugins = [o for o in self.plugins if o is not p]


def _source(path):
    with open(path, "rb") as f:
        return f.read()


def _unzip(path, target):
    try:
        with zipfile.ZipFile(path) as z:
            root = os.path.realpath(target) + os.sep
            for i in z.infolist():
                if not os.path.realpath(os.path.join(target, i.filename)).startswith(root) and i.filename.strip("/."):
                    raise PluginError(N_("this is not a plugin"))
            z.extractall(target)
    except books.DAMAGED as e:
        raise PluginError("damaged file: %s" % e)


def check(path, out=print):
    """dorli --check-plugin: load one plugin and say what it adds. For authors. Return True if it is fine."""
    path = os.path.abspath(path)
    if os.path.basename(path) == "__init__.py":
        path = os.path.dirname(path)
    p = Plugin(path)
    try:
        p.read_facts()
    except PluginError as e:
        out("%s: %s" % (path, e))
        return False
    m = Manager({"plugins_off": []}, os.path.dirname(path))
    m._load(p)
    out("%s %s" % (p.name, p.version))
    if p.description:
        out(p.description)
    if p.error:
        out("error: %s" % p.error)
        out("details: %s" % log_path())
    for kind, name in p.added:
        out("  %-13s %s" % (kind, name))
    for o in p.options:
        out("  %-13s %s: %s" % ("option", o["key"], o["label"]))
    for note in p.notes:
        out("  note: %s" % note)
    if not _ID.match(p.id):
        out("  note: name the file with latin letters, digits and _ only")
    registry.drop(p)
    return not p.error
