"""The dialogs for finding facts about books on the internet."""

import time

from . import config, library, sources
from .card import FIELDS, shown
from .i18n import _, N_
from .registry import registry
from .textutil import display_width
from .ui import clip, state_text

PATIENCE = 5                # seconds to wait for the other sites when something is found
LABELS = dict(FIELDS)
FOUND = ("title", "authors", "series", "number", "year", "lang", "publisher", "isbn", "tags", "annotation")


def _cut(text, w):
    text = " ".join(text.split())
    return text if display_width(text) <= w else clip(text, max(0, w - 1))[0] + "~"


class Finder:
    def __init__(self, app):
        self.app = app
        self.ui = app.ui
        self.sources = [s for s in registry.sources if sources.usable(s, app.cfg)]

    def run(self, ids):
        """Search for every book in turn. Return the number of changed cards."""
        app, changed = self.app, 0
        title = _("Find facts online")
        if not self.sources:
            if not self.ui.confirm(title, _("All the sources are switched off. Choose the ones to use?"), cancel=False):
                return 0
            choose_sources(app)
            self.sources = [s for s in registry.sources if sources.usable(s, app.cfg)]
            if not self.sources:
                return 0
        if not app.cfg["online"]:
            if not self.ui.confirm(title, _(
                    "The title, the author and the ISBN of the book will be sent to: %s. Nothing else is "
                    "sent, and only when you search. Continue?") % ", ".join(s.name for s in self.sources),
                    cancel=False):
                return 0
            app.cfg["online"] = True
            config.save_config(app.cfg)
        for n, book_id in enumerate(ids):
            rec = app.lib.get(book_id)
            if rec is None:
                continue
            head = title if len(ids) == 1 else _("Book %d of %d") % (n + 1, len(ids))
            done = self._book(rec, head, len(ids) > 1)
            if done is None:
                break
            changed += done
        return changed

    def _wait(self, job, title):
        """Wait for the answers; Esc cancels. Return the job or None.
        A slow site does not hold up what the others have found."""
        start = time.monotonic()
        while not job.done() and not (job.results and time.monotonic() - start > PATIENCE):
            self.ui.background()
            text = _("Asking: %s") % ", ".join(job.left)
            y, x, h, w = self.ui.centered_box(5, max(40, display_width(text) + 6))
            self.ui.frame(y, x, h, w, title)
            self.ui.put(y + 1, x + 3, text, self.app.pal["dialog"], w - 6)
            self.ui.put(y + 3, x + 3, _("Esc - stop"), self.app.pal["dialog_hot"], w - 6)
            self.ui.refresh()
            if self.app.keys.read(150) == "Esc":
                return None
        job.late = list(job.left)
        return job

    def _book(self, rec, head, many):
        """1 if the card was changed, 0 if not, None to stop."""
        authors = library.value(rec, "authors")
        query = {"title": library.value(rec, "title"), "author": authors[0] if authors else "",
                 "isbn": library.value(rec, "isbn"), "year": library.value(rec, "year")}
        while True:
            job = self._wait(sources.search(self.sources, query, self.app.cfg), head)
            if job is None:
                return None if many else 0
            if not job.results and query["isbn"] and query["title"]:
                query["isbn"] = ""          # an old or a wrong number: search by the title
                continue
            while True:
                facts = self._choose(job, query, head, many)
                if facts in ("next", "stop"):
                    return None if facts == "stop" else 0
                if facts == "again":
                    break
                full = sources.details(self.sources, facts, self.app.cfg)
                full = self._wait(full, head) if full else None
                if full and full.results:
                    facts = full.results[0]
                elif full and full.errors:
                    self.app.message(_("The annotation did not arrive: %s") % _(full.errors[0][1]), error=True)
                if self._compare(rec, facts):
                    return 1

    def _choose(self, job, query, head, many):
        """The chosen facts, or "again" (another search), "next" (no change), "stop"."""
        W = self.ui.size()[1]
        items = []
        for f in job.results:
            about = ", ".join(x for x in (f["year"], f["publisher"], f["lang"], f["source"]) if x)
            line = " - ".join(x for x in (f["title"], ", ".join(f["authors"])) if x)
            items.append(_cut(line, max(20, W - 14 - display_width(about))) + "  (" + about + ")")
        n = len(items)
        extra = [(_("Change the search..."), "dir")] + ([(_("Leave this book as it is"), "dir")] if many else [])
        hint = _("Enter - look closer, Esc - back")
        problems = job.errors + [(name, N_("no answer")) for name in job.late]
        if problems:
            hint = _cut("; ".join("%s: %s" % (s, _(why)) for s, why in problems), W - 14)
        elif not n:
            hint = _("Nothing was found")
        i = self.ui.choose("%s: %s" % (head, _cut(query["title"], 40)), items + extra, 0, hint=hint)
        if i is None:
            return "stop"
        if i < n:
            return job.results[i]
        if i > n:
            return "next"
        got = self.ui.form(head, [
            {"type": "edit", "name": "title", "label": _("Title") + ":", "value": query["title"]},
            {"type": "edit", "name": "author", "label": _("Author") + ":", "value": query["author"]},
            {"type": "edit", "name": "isbn", "label": _("ISBN") + ":", "value": query["isbn"]}], 66)
        if got and (got["title"].strip() or got["isbn"].strip()):
            query.update({k: got[k].strip() for k in ("title", "author", "isbn")})
            return "again"
        return self._choose(job, query, head, many)

    def _compare(self, rec, facts):
        """Show the old and the new value of every field; save the marked ones."""
        rows, on = [], {}
        for f in FOUND:
            new = facts[f]
            old = library.value(rec, f)
            if f == "tags":
                have = {library.fold(t) for t in old + library.value(rec, "genres")}
                new = [t for t in new if library.fold(t) not in have]
            if not new or new == old:
                continue
            rows.append((f, old, new))
            on[f] = not old or f == "tags"          # what is already filled in changes only if asked
        title = "%s: %s" % (facts["source"], _cut(facts["title"], 40))
        if not rows:
            self.ui.message(title, _("The card already has all of this."))
            return False
        saved = []

        def lines():
            room = self.ui.size()[1] - 20
            out = [("\u221a" if saved else ">", _("Save the marked fields"))]
            for f, old, new in rows:
                text = "; ".join(new) if isinstance(new, list) else new
                before = shown(rec, f)
                if f == "tags":
                    text = "+ " + text
                elif before:
                    text = "%s  (%s)" % (text, _("now: %s") % _cut(before, 30))
                out.append(("\u221a" if on[f] else " ", _cut("%s: %s" % (_(LABELS[f]), text), room)))
            return out

        def toggle(i):
            if i:
                on[rows[i - 1][0]] = not on[rows[i - 1][0]]
                return False
            saved.append(True)
            return True
        self.ui.check_list(title, lines, toggle, hint=_("Enter - on/off or save, Esc - back"))
        if not saved:
            return False

        def change(r):
            for f, _old, new in rows:
                if on[f]:
                    library.set_value(r, f, r["tags"] + new if f == "tags" else new)
        self.app.lib.update(rec["id"], change)
        return True


def choose_sources(app):
    """Switch the sources on and off; the key for Google Books."""
    found = registry.sources

    def key_of(s):
        return sources.settings(s, app.cfg).get(s.needs) if s.needs else True

    def lines():
        return [(state_text("on" if sources.usable(s, app.cfg) else "off")[:-2],
                 s.name + ("" if key_of(s) else "  " + _("(needs a free key)"))) for s in found]

    def toggle(i):
        s, off = found[i], app.cfg["sources_off"]
        on = s.name in off
        if not key_of(s):
            ask = _("API key (made for free in Google Cloud Console):")
            if s.owner:
                ask = next((o["label"] for o in s.owner.options if o["key"] == s.needs), s.needs) + ":"
            key = app.ui.prompt(s.name, ask, "", width=66)
            if not key or not key.strip():
                return
            sources.settings(s, app.cfg)[s.needs] = key.strip()
            on = True
        off = [n for n in off if n != s.name]
        app.cfg["sources_off"] = off if on else off + [s.name]
        config.save_config(app.cfg)
    app.ui.check_list(_("Sources of facts"), lines, toggle, hint=_("Enter - on/off, Esc - done. More sources: menu Plugins"))
