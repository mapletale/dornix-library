"""Translating words of a book: the window with the articles, and the dictionaries of the user."""

import locale
import os
import tempfile
import time

from . import config, dictionaries, net, notes
from .dictionaries import DictError, language_name
from .i18n import _, get_language
from .plugins import explain
from .registry import registry
from .textutil import display_width
from .ui import _human, _wrap, clip, state_text

PATIENCE = 3                # seconds to wait for the plugins when the own dictionaries have the word
PHRASE = 8                  # words of a selection that are looked up one by one if there is no such phrase


def enabled(cfg):
    return [d for d in dictionaries.installed()[0] if d.id not in cfg["dictionaries_off"]]


def _tidy(found):
    """Articles of a plugin: only pairs of texts."""
    out = []
    for a in found or []:
        if isinstance(a, (tuple, list)) and len(a) == 2 and all(isinstance(x, str) for x in a) and a[1].strip():
            out.append((" ".join(a[0].split()), a[1].strip("\n")))
    return out


class Translator:
    def __init__(self, app):
        self.app, self.ui = app, app.ui

    # ---------------------------------------------------------- searching
    def articles(self, text, lang):
        """[(name of the dictionary, headword, text)], for a word, a phrase, or the words of a phrase."""
        text = " ".join(text.split())
        words = [text]
        if " " in text:
            words += list(dict.fromkeys(text[a:b] for a, b in (notes.core(text, *w) for w in notes.words(text))))
        out = self._ask(words[:1], lang)
        return out or (self._ask(words[1:PHRASE + 1], lang) if len(words) > 1 else [])

    def _ask(self, words, lang):
        own = enabled(self.app.cfg)
        others = [d for d in registry.dictionaries if d.owner is None or d.owner.state == "on"]
        out = []
        for word in words:
            for d in own:
                try:
                    out += [(d.name, head, text) for head, text in d.look_up(word, lang)]
                except DictError as e:
                    out.append((d.name, word, str(e)))
        return out + self._ask_plugins(others, words, lang, PATIENCE if out else 60) if others else out

    def _ask_plugins(self, others, words, lang, patience):
        """Ask the plugins at the same time. A slow or a broken one does not hide what the others have found."""
        def ask(d):
            return [(d.name, head, text) for word in words for head, text in _tidy(d.look_up(word, lang))]
        asked = [(d, net.Task(lambda _t, d=d: ask(d))) for d in others]

        def wait(_task):
            end = time.monotonic() + patience
            for _d, t in asked:
                t.wait(max(0, end - time.monotonic()))
        try:
            self.ui.wait(_("Translation"), _("Asking: %s") % ", ".join(d.name for d in others), wait)
        except net.Cancelled:
            pass                            # what has already come is shown
        out, problems = [], []
        for d, t in asked:
            if not t.done():
                problems.append("%s: %s" % (d.name, _("no answer")))
            elif t.error:
                why = d.owner.failed(t.error, d.name) if d.owner else explain(t.error)
                problems.append("%s: %s" % (d.name, _(why)))
            else:
                out += t.result
        if problems:
            self.app.message("; ".join(problems), error=True)
        return out

    # ---------------------------------------------------------- the window
    def show(self, text, lang="", row=None):
        """Translate, and go on with other words while the user asks for them."""
        while text:
            text = " ".join(text.split())
            if not self.ready():
                return
            found = self.articles(text, lang)
            if not found:
                text = self._not_found(text, lang)
                continue
            if self._window(text, found, row) not in ("t", "T"):
                return
            text = self.ask(text)

    def ask(self, text=""):
        return self.ui.prompt(_("Translation"), _("Word or phrase:"), text, width=56)

    def ready(self):
        """Is there a dictionary? If not, offer to get one."""
        if enabled(self.app.cfg) or registry.dictionaries:
            return True
        have = dictionaries.installed()[0]
        if have:
            if not self.ui.confirm(_("Translation"), _("All your dictionaries are switched off. Switch them on?") + "\n\n" +
                                   "\n".join(d.name for d in have)):
                return False
            ids = [d.id for d in have]
            self.app.cfg["dictionaries_off"] = [i for i in self.app.cfg["dictionaries_off"] if i not in ids]
            config.save_config(self.app.cfg)
            return True
        if self.ui.confirm(_("Translation"), _("There are no dictionaries yet. Choose one now? They are free and "
                                               "work without the internet.")):
            Dictionaries(self.app).run()
        return bool(enabled(self.app.cfg))

    def _window(self, text, found, row):
        w = max(16, min(74, self.ui.size()[1] - 10))
        lines, last, before = [], None, None
        several = len({name for name, _h, _t in found}) > 1
        for name, head, article in found:
            if name != last and several:
                lines += [""] * bool(lines) + ["## " + clip(name, w - 2)[0]]
            elif lines:
                lines.append("")
            last = name
            first, _nl, rest = article.partition("\n")
            if (name, head, first) == before and rest:
                article = rest              # the next part of speech: the word and its sound are above
            elif not dictionaries.key(first).startswith(dictionaries.key(head)):
                lines.append("## " + head if not several else head)
            before = name, head, first
            for para in article.split("\n"):
                lead = len(para) - len(para.lstrip(" "))
                for part in _wrap(para.strip(), max(8, w - lead)) or [""]:
                    while part:                     # an address or a word wider than the window
                        piece = clip(part, max(8, w - lead))[0]
                        lines.append(" " * lead + piece)
                        part = part[len(piece):]
        title = clip(text, 40)[0]
        return self.ui.view_text(title, "\n".join(lines), keys=("t", "T"), hint=_("T - another word, Esc - close"),
                                 beside=row)

    def _not_found(self, text, lang):
        """Offer the words that look alike. Return the next word to look up, or None."""
        near = []
        if " " not in text:
            for d in enabled(self.app.cfg):
                try:
                    near += [w for w in d.similar(text) if w not in near]
                except DictError:
                    continue
        if not near:
            again = self.ui.confirm(_("Translation"), _("Not found: %s") % clip(text, 200)[0],
                                    ((_("&Another word"), True), (_("&Close"), False)), default=1, cancel=False)
            return self.ask(text) if again else None
        i = self.ui.choose(_("Not found: %s") % clip(text, 30)[0], near[:60] + [(_("Another word..."), "dir")],
                           hint=_("Similar words. Enter - open, Esc - close"))
        if i is None:
            return None
        return near[i] if i < len(near[:60]) else self.ask(text)


# ---------------------------------------------------------------- the list of dictionaries
def _pair(source, target):
    return "%s - %s" % (language_name(source), language_name(target)) if source and target else ""


class Dictionaries:
    def __init__(self, app):
        self.app, self.ui = app, app.ui
        self.title = _("Dictionaries")

    def run(self):
        sel = 0
        while True:
            found, bad = dictionaries.installed()
            off = self.app.cfg["dictionaries_off"]
            items = [state_text("off" if d.id in off else "on") + d.name + self._about(d) for d in found]
            items += ["!  %s: %s" % (n, _(why)) for n, why in bad]
            n = len(items)
            items += [(_("Download from FreeDict..."), "dir"), (_("Add from a file..."), "dir")]
            i = self.ui.choose(self.title, items, sel, hint=_("Enter - open, Esc - back"))
            if i is None:
                return
            sel = i
            if i >= n:
                self.download() if i == n else self.from_file()
                # the list has grown: the cursor must not end up on a dictionary
                sel = i - n + sum(map(len, dictionaries.installed()))
            elif i < len(found):
                self._one(found[i])
            elif self.ui.confirm(bad[i - len(found)][0], _("Delete this dictionary?"), default=1, cancel=False):
                os.remove(os.path.join(dictionaries.folder(), bad[i - len(found)][0]))

    @staticmethod
    def _about(d):
        parts = [_pair(d.source, d.target), _("%d words") % d.words]
        return "  (%s)" % ", ".join(p for p in parts if p)

    def _one(self, d):
        """What can be done with a dictionary. The first line, which a second Enter chooses, does no harm."""
        off = self.app.cfg["dictionaries_off"]
        about = (_("About the dictionary..."), "about")
        items = [(_("Switch on"), "on"), about] if d.id in off else [
            (_("Look up a word..."), "word"), about, (_("Switch off"), "off")]
        items.append((_("Delete..."), "drop"))
        i = self.ui.choose(d.name, [t for t, _w in items], hint=_("Enter - choose, Esc - back"))
        what = None if i is None else items[i][1]
        if what == "word":
            t = Translator(self.app)
            t.show(t.ask())
        elif what == "about":
            text = self._about(d).strip(" ()") + "\n\n" + d.about
            self.ui.view_text(d.name, "\n".join(l for p in text.split("\n") for l in _wrap(p, 66) or [""]))
        elif what in ("on", "off"):
            self.app.cfg["dictionaries_off"] = [x for x in off if x != d.id] + [d.id] * (what == "off")
            config.save_config(self.app.cfg)
            self.app.message((_("Switched on: %s") if what == "on" else _("Switched off: %s")) % d.name)
        elif what == "drop" and self.ui.confirm(d.name, _("Delete this dictionary?"), default=1, cancel=False):
            os.remove(d.path)

    # ---------------------------------------------------------- adding
    def from_file(self):
        path = self.ui.file_dialog(_("Dictionary: StarDict, DSL, dictd or an archive"),
                                   getattr(self.app, "last_dir", None), accept=dictionaries.accepts)
        if path:
            self.app.last_dir = os.path.dirname(path)
            self._import(path)

    def _import(self, path, **about):
        shown = 0

        def progress(done, total):
            nonlocal shown
            if time.monotonic() - shown < 0.1:
                return False
            shown = time.monotonic()
            self.ui.progress(self.title, _("Adding: %d of %d words") % (done, total), done, total)
            return self.app.keys.read(0) == "Esc"
        self.ui.progress(self.title, _("Reading the dictionary..."), 0, 1)
        try:
            d = dictionaries.add(path, progress, **about)
        except net.Cancelled:
            return False
        except (DictError, OSError) as e:
            self.ui.message(self.title, "%s\n%s" % (os.path.basename(path), _(str(e))), error=True)
            return False
        self.app.cfg["dictionaries_off"] = [i for i in self.app.cfg["dictionaries_off"] if i != d.id]
        config.save_config(self.app.cfg)
        self.ui.message(self.title, _("The dictionary is added: %s") % d.name + "\n" + self._about(d).strip(" ()") +
                        "\n\n" + _("In a book: Enter shows the cursor, T translates the word."))
        return True

    def download(self):
        fetch = net.Fetch(self.app.cfg, timeout=20)
        try:
            found = self.ui.wait(self.title, _("Asking: %s") % "freedict.org", lambda _t: dictionaries.catalogue(fetch))
        except net.Cancelled:
            return
        except net.NetError as e:
            self.ui.message(self.title, "freedict.org: %s" % _(str(e)), error=True)
            return
        # the language of the interface may not be the language of the reader
        own = {get_language(), dictionaries.language((locale.getlocale()[0] or "")[:2])}
        mine = own | {r.lang for r in self.app.all if r.lang}

        def rank(d):
            a, b = dictionaries.language(d["source"]), dictionaries.language(d["target"])
            return -(b in own) * 2 - (a in mine) - (b in mine), -d["words"]
        found.sort(key=rank)
        pairs = [_pair(d["source"], d["target"]) for d in found]
        room = max(map(display_width, pairs))
        items = ["%s%s  %s, %s" % (p, " " * (room - display_width(p)), _("%d words") % d["words"],
                                     _human(d["size"])) for d, p in zip(found, pairs)]
        i = self.ui.choose(_("Free dictionaries of the FreeDict project"), items, filterable=True)
        if i is not None:
            self._get(fetch, found[i])

    def _get(self, fetch, d):
        name = _pair(d["source"], d["target"])
        tmp = tempfile.mkdtemp(prefix="dorlib-")
        path = os.path.join(tmp, "freedict-%s.%s" % (d["id"], "tar." + d["url"].rsplit(".", 1)[-1]))

        def work(task):
            def progress(done, total):
                task.note = "%s: %s / %s" % (name, _human(done), _human(total or d["size"]))
                return task.stopped
            fetch.download(d["url"], path, d["sha512"], progress)
        try:
            self.ui.wait(self.title, name, work)
            self._import(path, name="FreeDict: " + name, source=dictionaries.language(d["source"]),
                         target=dictionaries.language(d["target"]))
        except net.Cancelled:
            pass
        except (net.NetError, OSError) as e:
            self.ui.message(self.title, "%s: %s" % (name, _(str(e))), error=True)
        finally:
            for n in os.listdir(tmp):
                try:
                    os.remove(os.path.join(tmp, n))
                except OSError:             # Windows: the stopped thread still holds the file
                    pass
            try:
                os.rmdir(tmp)
            except OSError:
                pass
