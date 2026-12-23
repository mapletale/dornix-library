"""End-to-end checks: a real dorlib process in a pseudo-terminal, the screen parsed by pyte.

Windows has no pseudo-terminal, so these tests are skipped there.
"""

import json
import os
import select
import struct
import sys
import time

import pytest

pytest.importorskip("pyte")
if sys.platform == "win32":
    pytest.skip("no pty on Windows", allow_module_level=True)

import fcntl  # noqa: E402
import pty  # noqa: E402
import termios  # noqa: E402

from screen import ByteStream, Screen  # noqa: E402
from samples import LONG, epub, fb2, zbytes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

F1, F2, F3, F4 = "\x1bOP", "\x1bOQ", "\x1bOR", "\x1bOS"
F5, F6, F7, F8, F9, F10 = ("\x1b[%d~" % n for n in (15, 17, 18, 19, 20, 21))
RIGHT, LEFT, INS, DEL = "\x1b[C", "\x1b[D", "\x1b[2~", "\x1b[3~"
ESC, ENTER, DOWN, UP, HOME, END = "\x1b", "\r", "\x1b[B", "\x1b[A", "\x1b[H", "\x1b[F"
ALT_X = "\x1bx"


class Term:
    def __init__(self, tmp_path, args, rows=24, cols=80, lang="en", term="xterm-256color", cfg=None,
                 script=None, debug="1", ask=False, env=None):
        """ask: a new library asks about the book folder, as it does for a user."""
        self.rows, self.cols = rows, cols
        library = tmp_path / "data" / "dorlib" / "library.json"
        if not ask and not library.exists():
            library.parent.mkdir(parents=True, exist_ok=True)
            library.write_text('{"format": 1, "folders": [], "copy_books": false}')
        cfgdir = tmp_path / "cfg" / "dorlib"
        cfgdir.mkdir(parents=True, exist_ok=True)
        conf = {"language": lang, "mouse": True}
        conf.update(cfg or {})
        (cfgdir / "config.json").write_text(json.dumps(conf), encoding="utf-8")
        more, env = env or {}, dict(os.environ, TERM=term, LANG="C.UTF-8", LC_ALL="C.UTF-8",
                   XDG_CONFIG_HOME=str(tmp_path / "cfg"), XDG_STATE_HOME=str(tmp_path / "state"),
                   XDG_DATA_HOME=str(tmp_path / "data"), XDG_CACHE_HOME=str(tmp_path / "cache"), HOME=str(tmp_path / "home"), PYTHONPATH=ROOT, DORLIB_DEBUG=debug,
                   ESCDELAY="25", COLUMNS="80", LINES="24")      # wrong on purpose
        env.pop("WAYLAND_DISPLAY", None)
        env.pop("DISPLAY", None)
        env.update(more)
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(str(tmp_path))
            os.execve(sys.executable, [sys.executable] + ([str(script)] if script else ["-m", "dorlib"]) + [str(a) for a in args], env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.screen = Screen(cols, rows)
        self.stream = ByteStream(self.screen)
        self.exited = None
        self.pump(1.0)

    def pump(self, t=0.25):
        got = False
        end = time.time() + t
        while time.time() < end:
            r, _w, _x = select.select([self.fd], [], [], 0.02)
            if r:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    break
                if not data:
                    break
                self.stream.feed(data)
                got = True
        if self.exited is None:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.exited = status
        return got

    def keys(self, *seq, wait=0.25):
        for s in seq:
            os.write(self.fd, s.encode("utf-8"))
            answered = self.pump(wait)
            # a slow machine: Esc and a key sent too early after it are read as one Alt+key
            end = time.time() + 2
            while not answered and self.exited is None and time.time() < end:
                answered = self.pump(0.05)
        return self

    def click(self, *events):
        """Mouse events come one by one: a press alone draws nothing."""
        for e in events:
            os.write(self.fd, e.encode("latin-1"))      # the old form of the events is bytes, not text
            self.pump(0.2)

    def text(self):
        return "\n".join(line.rstrip() for line in self.screen.display)

    def wait_for(self, needle, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if needle in self.text():
                return True
            self.pump(0.1)
        raise AssertionError("%r not on screen:\n%s" % (needle, self.text()))

    def wait_gone(self, needle, timeout=5.0):
        end = time.time() + timeout
        while needle in self.text():
            assert time.time() < end, "%r still on screen:\n%s" % (needle, self.text())
            self.pump(0.1)

    def alive(self):
        self.pump(0.05)
        return self.exited is None

    def quit(self):
        if self.exited is None:
            self.keys(ALT_X, wait=0.2)
        end = time.time() + 5
        while self.exited is None and time.time() < end:
            self.pump(0.1)
        if self.exited is None:
            os.kill(self.pid, 9)
            os.waitpid(self.pid, 0)
            raise AssertionError("dorlib did not exit:\n" + self.text())
        os.close(self.fd)
        assert os.WIFEXITED(self.exited) and os.WEXITSTATUS(self.exited) == 0, self.exited


@pytest.fixture
def term(tmp_path):
    made = []

    def start(*args, **kw):
        t = Term(tmp_path, list(args), **kw)
        made.append(t)
        return t
    yield start
    for t in made:
        if t.exited is None:
            try:
                os.kill(t.pid, 9)
                os.waitpid(t.pid, 0)
            except OSError:
                pass


@pytest.fixture
def books_dir(tmp_path):
    d = tmp_path / "books"
    d.mkdir()
    (d / "p.fb2").write_bytes(fb2(text="</p><p>".join([LONG] * 40)))
    (d / "t.epub").write_bytes(epub())
    (d / "drm.epub").write_bytes(epub("Locked", drm=True))
    (d / "bad.epub").write_bytes(b"PK\x03\x04")
    (d / "Лем С. - Солярис.txt").write_bytes(("Глава 1\n\n" + (LONG + "\n") * 9).encode("cp866"))
    return d


def start_scanned(term, books_dir, **kw):
    t = term(books_dir, **kw)
    t.wait_for("Scanning finished")
    t.wait_for("New books: 4")
    t.keys(ENTER)
    t.wait_for("bad.epub")
    t.keys(ESC)
    t.wait_for("1 of 4")
    return t


def cards(tmp_path):
    import json
    out = {}
    for f in (tmp_path / "data" / "dorlib" / "books").glob("*.json"):
        rec = json.loads(f.read_text(encoding="utf-8"))
        out[rec["meta"]["title"]] = rec
    return out


def test_first_scan_through_the_dialogs(term, tmp_path, books_dir):
    t = term()
    t.wait_for("The library is empty")
    t.keys(F2)
    t.wait_for("choose this folder")
    t.keys(str(books_dir), ENTER, ENTER)
    t.wait_for("Take text files too")
    t.keys("y")
    t.wait_for("New books: 4")
    t.keys(ENTER, ESC)
    t.wait_for("Пушкин Алек")
    t.wait_for("Солярис")
    t.quit()


def test_filter_card_status_and_restart(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    t.keys("пов")
    t.wait_for("1 of 1")
    t.keys(F4)
    t.wait_for("5-02-000000-1")
    t.keys(ENTER, "Мои повести", ENTER)
    t.wait_for("* Title")
    t.wait_for("Мои повести")
    t.keys(ESC, ESC)
    t.wait_for("of 4")
    t.keys(F6)
    t.wait_for("On hold")
    t.keys(DOWN, DOWN, DOWN, ENTER)
    t.wait_for("On hold")
    t.quit()
    assert cards(tmp_path)["Повести"]["edits"] == {"title": "Мои повести"}
    assert cards(tmp_path)["Повести"]["status"] == "paused"
    t = term()
    t.wait_for("Мои повести")
    t.quit()


def test_read_and_continue(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    t.keys("пов", ENTER)
    t.wait_for("Page 1 of")
    t.keys(RIGHT, RIGHT, RIGHT, RIGHT)
    t.wait_for("Page 5 of")
    page = [l for l in t.text().split("\n")[2:-2] if l.strip()][0]
    t.keys(ESC)
    t.wait_for("Reading")
    rec = cards(tmp_path)["Повести"]
    assert rec["status"] == "reading" and 0 < rec["position"]["percent"] < 100 and rec["position"]["exact"]
    t.quit()
    (books_dir / "p.fb2").rename(books_dir / "moved.fb2")
    t = term(books_dir)
    t.wait_for("Moved, copied or updated: 1")
    t.keys(ENTER, ESC, F9)
    t.wait_for("Continue reading")
    t.keys(ENTER)
    t.wait_for("Page 5 of")
    t.wait_for(page.strip())
    t.keys("/", "короткий", ENTER)
    t.wait_for("Not found")
    t.keys(ENTER, "/", "карты", ENTER, "n", "N", "\t")
    t.wait_for("Contents")
    t.keys(ESC, END, ESC)
    t.wait_for("Mark the book as finished")
    t.keys("y")
    t.wait_for("Finished")
    t.quit()
    assert cards(tmp_path)["Повести"]["status"] == "finished"


def test_place_is_saved_when_the_terminal_closes(term, tmp_path, books_dir):
    import signal
    t = start_scanned(term, books_dir)
    t.keys("пов", ENTER, RIGHT, RIGHT, RIGHT)
    os.kill(t.pid, signal.SIGHUP)
    end = time.time() + 5
    while t.exited is None and time.time() < end:   # the terminal closes a moment before the process ends
        t.pump(0.1)
    assert t.exited is not None
    assert cards(tmp_path)["Повести"]["position"]["percent"] > 0


def test_one_book_from_the_command_line(term, tmp_path, books_dir):
    t = term(books_dir / "t.epub")
    t.wait_for("Page 1 of")
    t.wait_for("The Tale")
    t.keys(ESC)
    t.wait_for("1 of 1")
    t.quit()


def test_marked_books_drm_remove_restore(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    t.keys("locked", ENTER)
    t.wait_for("protected (DRM)")
    t.keys(ENTER, ESC, "\x01", F4)
    t.wait_for("Card: 4 books")
    t.wait_for("<different>")
    t.keys(*[DOWN] * 11, ENTER, "a; b", ENTER)
    t.wait_for("a \u00b7 b")
    t.keys(ESC, ESC)
    assert all(r["tags"] == ["a", "b"] for r in cards(tmp_path).values())
    t.keys("solaris", ESC, "соляр", F8)
    t.wait_for("The file stays on the disk")
    t.keys("y", ESC)
    t.wait_for("of 3")
    assert len(list(books_dir.iterdir())) == 5
    t.keys("\x1bl", "r")
    t.wait_for("Removed books")
    t.keys(ENTER)
    t.wait_for("of 4")
    t.quit()


def test_delete_file_asks_first(term, tmp_path, books_dir):
    (books_dir / "two.zip").write_bytes(zbytes({"a.fb2": fb2("AAA"), "b.fb2": fb2("BBB")}))
    t = term(books_dir)
    t.wait_for("New books: 6")
    t.keys(ENTER, ESC, "aaa", "\x1bb", "d")
    t.wait_for("archive with other books")
    t.keys(ENTER, ESC, "tale", "\x1bb", "d")
    t.wait_for("deleted for good")
    t.keys(ENTER)                                   # the default answer is No
    assert (books_dir / "t.epub").exists()
    t.keys("\x1bb", "d", "y")
    t.wait_for("The file is deleted")
    assert not (books_dir / "t.epub").exists()
    t.quit()


def test_changed_file_question(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    (books_dir / "p.fb2").write_bytes(fb2("Повести", text="Новый текст."))
    t.keys(F2)
    t.wait_for("The file has changed")
    t.keys("s")
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC, "пов", ENTER, RIGHT)
    t.wait_for("Новый текст.")
    t.keys(ESC)
    t.wait_for("Mark the book as finished")
    t.keys("n")
    t.quit()


@pytest.mark.parametrize("lang,title", [("en", "Library"), ("ru", "Библиотека"), ("fr", "Bibliothèque")])
@pytest.mark.parametrize("size", [(24, 80), (12, 40), (6, 24), (50, 200)])
def test_screens_in_every_language_and_size(term, tmp_path, books_dir, lang, title, size):
    t = term(books_dir, lang=lang, rows=size[0], cols=size[1])
    t.keys(ENTER, ESC)
    t.wait_for(title)
    t.keys(F10, *[RIGHT] * 5, wait=0.05)
    t.keys(ESC, F1, ESC, F4, DOWN, ESC, F5, ESC, wait=0.1)
    t.keys("tale", ENTER, RIGHT, "\t", ESC, "g", ESC, ESC, wait=0.1)
    if title not in t.text().split("\n")[0] or "└" in t.text():
        t.keys(ESC)         # everything fits on one page: "Mark the book as finished?"
    assert t.alive()
    t.quit()


def holes(t):
    """Cells left in the default color of the terminal."""
    return [(y, x) for y in range(t.rows) for x in range(t.cols)
            if t.screen.buffer[y][x].bg == "default" and not t.screen.buffer[y][x].reverse]


@pytest.mark.parametrize("termname", ["xterm", "vt100", "linux", "screen-256color", "tmux-256color"])
@pytest.mark.parametrize("theme", ["modern", "lexicon", "light", "terminal"])
def test_terminal_types_and_themes(term, tmp_path, books_dir, termname, theme):
    t = term(books_dir, term=termname, cfg={"theme": theme})
    t.wait_for("New books: 4")
    t.keys(ENTER, ESC, ESC, "пов", ENTER, RIGHT, ESC, wait=0.15)
    t.wait_for("Пушкин Алек")
    if theme != "terminal" and termname != "vt100":
        # every cell is painted in the colors of the theme, once the whole screen has arrived
        end = time.time() + 5
        while holes(t) and time.time() < end:
            t.pump(0.1)
        assert not holes(t), (holes(t)[:5], t.text())
    t.quit()


def test_resize_keeps_the_page(term, tmp_path, books_dir):
    import signal
    t = start_scanned(term, books_dir)
    t.keys("пов", ENTER, RIGHT, RIGHT, RIGHT)
    t.wait_for("Page 4 of")
    line = t.text().split("\n")[2].strip()
    for rows, cols, page in ((30, 120, "Page 3-4 of"), (24, 80, "Page 4 of")):
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        t.screen.resize(rows, cols)
        os.kill(t.pid, signal.SIGWINCH)
        t.pump(0.8)
        t.wait_for(page)
        assert " ".join(line.split()[:3]) in t.text()
    t.keys(ESC)
    t.quit()


PLUGIN = '''
NAME = "Test source"
def search(query, fetch):
    if query["title"] != "The Tale":
        return []
    return [{"title": "The Tale", "authors": ["A. Writer"], "year": "1999", "publisher": "Other House",
             "tags": ["Magic", "Dragons"], "annotation": "Long ago."}]
def details(facts, fetch):
    return dict(facts, annotation="Long ago, far away.")
'''


def records(tmp_path):
    return {r["meta"]["title"]: r for r in (json.loads(f.read_text(encoding="utf-8")) for f in
                                          (tmp_path / "data" / "dorlib" / "books").glob("*.json"))}


def test_find_facts_online(term, tmp_path, books_dir):
    plugins = tmp_path / "cfg" / "dorlib" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "test.py").write_text(PLUGIN)
    hang = tmp_path / "hang"
    (plugins / "slow.py").write_text("import os, time\ndef search(query, fetch):\n"
                                     "    if os.path.exists(%r): time.sleep(60)\n" % str(hang))
    t = term(books_dir, cfg={"sources_off": ["Open Library", "FantLab"]})
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC, '"the tale', "\x04")
    t.wait_for("to: slow, Test source.")
    t.keys(ENTER)
    t.wait_for("(1999, Other House, Test source)")
    t.keys(ENTER)
    t.wait_for("Save the marked fields")
    assert "+ Magic; Dragons" in t.text() and "now: House" in t.text()
    t.keys(ENTER)
    t.wait_for("Changed cards: 1")
    rec = records(tmp_path)["The Tale"]
    assert rec["tags"] == ["Magic", "Dragons"]
    assert "publisher" not in rec["edits"]          # what was filled in is not replaced without asking
    # a site that hangs does not hold up the others
    hang.write_text("")
    t.keys("\x04")
    t.wait_for("slow: no answer", 10)
    t.keys(ESC)
    t.wait_gone("slow: no answer")
    hang.unlink()
    t.keys(ESC)
    t.wait_for("of 4")
    t.keys("locked", "\x04")
    t.wait_for("Nothing was found")
    t.keys(ESC, ESC)
    t.quit()


ANSWER = """Here is my assessment:
```json
{"id": "%s", "title": "The Tale", "author": "A. Author", "knowledge": "good", "score": 8,
 "verdict": "A "small" classic.\x1b[31m", "fame": 4, "age": 12, "first_published": 1950, "genres": ["fantasy"],
 "similar": [{"title": "Another Tale", "author": "B. Writer", "why": "the same mood"}],
 "tags": ["dragons", "Winter"],}
```
Shall I look at another book?"""


def paste(text):
    return "\x1b[200~" + text + "\x1b[201~"


def clipboard_env(tmp_path):
    """Programs that work with a file instead of the clipboard."""
    folder = tmp_path / "bin"
    folder.mkdir()
    clip = tmp_path / "clip"
    for names, what in ((("pbcopy", "wl-copy"), "cat > '%s'"), (("pbpaste", "wl-paste"), "cat '%s'")):
        for name in names:
            (folder / name).write_text("#!/bin/sh\n" + what % clip + "\n")
            (folder / name).chmod(0o755)
    return clip, {"PATH": "%s%s%s" % (folder, os.pathsep, os.environ["PATH"]), "WAYLAND_DISPLAY": "x"}


def test_ask_an_ai_through_the_clipboard(term, tmp_path, books_dir):
    from dorlib import ai
    clip, env = clipboard_env(tmp_path)
    t = start_scanned(term, books_dir, env=env)
    t.keys('"the tale')
    t.wait_for("1 of 1")
    t.keys("\x10")                                        # Ctrl+P
    t.wait_for("The request is copied")
    request = clip.read_text(encoding="utf-8")
    code = ai.ref(records(tmp_path)["The Tale"]["id"])
    assert '"id": "%s"' % code in request and "The Tale" in request and str(tmp_path) not in request
    t.keys("\x16")                                        # too early: the request is still there
    t.wait_for("This is the request itself")
    t.keys(ESC, ESC)
    t.wait_for("of 4")
    clip.write_text(ANSWER % code, encoding="utf-8")
    t.keys(HOME, "\x16")                                  # later and on another line: the code finds the book
    t.wait_for("Score: 8 of 10, famous, age 12+")
    t.wait_for('A "small" classic.')
    t.keys(ENTER)
    t.wait_for("Save the marked fields")
    text = t.text()
    assert "Assessment: 8/10, famous, 12+" in text and "Tag: dragons" in text and "Tag: winter" in text
    assert "Year" not in text.split("Save the marked fields")[1]        # the file knows the year
    t.keys(DOWN, DOWN, ENTER)                             # not this tag
    t.keys(HOME, ENTER)
    t.wait_for("Changed cards: 1")
    rec = records(tmp_path)["The Tale"]
    assert rec["assessment"]["score"] == 8 and rec["rating"] == 0 and rec["tags"] == ["winter"]
    assert "\x1b" not in rec["assessment"]["verdict"]
    t.keys("ai:>=8 age:<=12")
    t.wait_for("1 of 1")
    t.keys(F4)
    t.wait_for("The book")
    t.keys(END)
    t.wait_for("8/10")
    t.keys(ENTER)
    t.wait_for("Another Tale - B. Writer: the same mood")
    t.keys(ESC, DEL)
    t.wait_for("Remove the opinion")
    t.keys("y")
    t.wait_for("Enter - copy a request")
    assert "assessment" not in records(tmp_path)["The Tale"]
    t.keys(ESC, ESC)
    t.quit()


def test_the_answer_of_an_ai_is_pasted_by_the_terminal(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir, env={"PATH": ""})
    t.keys('"the tale', "\x10")
    t.wait_for("Ask an AI about the book")
    t.keys("\x16")
    t.wait_for("cannot be read here")
    t.keys(paste("no json"))
    t.wait_for("There is no assessment")
    t.keys(paste((ANSWER % "lost").replace("The Tale", "Quite Different")))      # another book?
    t.wait_for("Is it the same")
    t.keys(ENTER)                                         # No is the default
    t.wait_for("1 of 1")
    assert "assessment" not in records(tmp_path)["The Tale"]
    t.keys(paste(ANSWER % "lost"))                        # into the list, not into its filter
    t.wait_for("Score: 8 of 10")
    t.keys(ESC)
    t.wait_for('Filter: "the tale')
    t.keys(F4, paste(ANSWER % "lost"))
    t.wait_for("Score: 8 of 10")
    t.keys(ENTER, ENTER, END)
    t.wait_for("8/10")
    assert records(tmp_path)["The Tale"]["tags"] == ["dragons", "winter"]
    t.keys(ESC, ESC, paste("solaris"))                    # an ordinary paste is still a filter
    t.wait_for("Filter: solaris")
    t.keys(ESC)
    t.quit()


def test_tags_and_virtual_libraries(term, tmp_path, books_dir):
    t = term(books_dir, rows=36, cols=150)
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC, "tale", "\x14", "to read", ENTER)
    t.wait_for("\u221a  to read")
    t.keys(ESC, ESC, "\x01", "\x14")
    t.wait_for("~  to read")
    t.keys(ENTER, ESC, ESC)
    assert all(r["tags"] == ["to read"] for r in records(tmp_path).values())
    t.keys("solaris", ESC, "соляр", "\x14", "sf", ENTER, ESC, ESC)
    t.keys("tag:sf")
    t.wait_for("1 of 1")
    t.keys(ESC, "\x0c", DOWN, ENTER)                # Virtual libraries, New from tags
    t.wait_for("Books with any of the tags")
    t.keys("sf", ENTER, ESC, ESC)
    t.wait_for('tag:"=sf"')
    t.keys(ENTER)
    t.wait_for("1 of 1")
    assert json.loads((tmp_path / "data" / "dorlib" / "library.json").read_text(encoding="utf-8"))["virtual"] == [
        {"name": "sf", "query": 'tag:"=sf"'}]
    t.keys("\t", HOME, DOWN, ENTER)                 # the panel: All books
    t.wait_for("of 4")
    t.quit()
    t = term(cols=80, rows=24)                      # a narrow window: the panel comes by Tab
    assert "Virtual libraries" not in t.text()
    t.keys("\t")
    t.wait_for("- Virtual libraries")
    t.keys(DOWN, DOWN, ENTER, ESC)
    t.wait_for("1 of 1")
    assert "Virtual libraries" not in t.text()
    t.quit()


def place(t, text, last=False):
    """(x, y) of a text on the screen."""
    found = [(line.find(text), y) for y, line in enumerate(t.screen.display) if text in line]
    assert found, "%r not on screen:\n%s" % (text, t.text())
    return found[-1 if last else 0]


def click_on(t, text, last=False, dx=0):
    x, y = place(t, text, last)
    x += dx
    t.click(mouse(0, x, y), mouse(0, x, y, up=True))


def long_book(tmp_path):
    """A book with a long annotation, a note and an opinion of an AI."""
    from dorlib import ai
    path = next(p for p in (tmp_path / "data" / "dorlib" / "books").glob("*.json") if '"title": "The Tale"' in p.read_text("utf-8"))
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["edits"] = {"annotation": "\n".join("Line %d of the annotation." % i for i in range(1, 60)) + "\nThe very end."}
    rec["tags"] = ["dragons", "winter"]
    rec["assessment"] = ai.new({"score": 6, "fame": 2, "age": 14, "verdict": "Fine.", "strengths": ["Clear"],
                                "weaknesses": ["Short"], "summary": "About dragons.", "difficulty": "easy"})
    path.write_text(json.dumps(rec), encoding="utf-8")


def test_panel_of_the_book(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    t.quit()
    long_book(tmp_path)
    t = term(rows=36, cols=150)
    t.keys('"the tale')
    t.wait_for("1 of 1")
    text = t.text()
    assert "Tags: dragons \u00b7 winter" in text and "[ Open the card  F4 ]" in text and "The very end." not in text
    x, y = place(t, "Line 1 of")
    t.click(*[mouse(65, x, y)] * 25)                    # the wheel scrolls the text; the tags stay
    t.wait_for("The very end.")
    assert "Tags: dragons \u00b7 winter" in t.text() and "The Tale" in t.text().split("\n")[1]
    click_on(t, "dragons \u00b7 winter", dx=11)
    t.wait_for('Filter: tag:"=winter"')
    t.wait_for("1 of 1")
    click_on(t, "dragons \u00b7 winter", dx=11)                    # once more: all the books
    t.wait_for("of 4")
    click_on(t, "A. Writer")
    t.wait_for('Filter: author:"=A. Writer"')
    t.keys(ESC)
    x, y = place(t, "The very end.")
    t.click(mouse(0, x, y), mouse(0, x, y, up=True))    # plain text does nothing
    assert "Book card" not in t.text()
    click_on(t, "Open the card")
    t.wait_for("Book card")
    t.keys(ESC, "\t", "\t", ENTER)                      # the button is the first thing on the panel
    t.wait_for("Book card")
    t.keys(ESC, LEFT, ENTER)                            # the value before the button: the last tag
    t.wait_for('Filter: tag:"=winter"')
    t.keys(LEFT, " ")
    t.wait_for('Filter: tag:"=winter" tag:"=dragons"')
    t.keys(" ")
    t.wait_for('Filter: tag:"=winter"_')
    t.keys(HOME)
    t.wait_for("Line 1 of")
    t.keys(ESC, ESC)
    t.wait_for("of 4")
    t.quit()


@pytest.mark.parametrize("cols", [70, 120, 190])
def test_card_shows_everything_and_filters(term, tmp_path, books_dir, cols):
    t = start_scanned(term, books_dir)
    t.quit()
    long_book(tmp_path)
    t = term(rows=40, cols=cols)
    t.keys('"the tale', F4)
    t.wait_for("The book")
    seen = t.text()
    for _i in range(8):
        t.keys("\x1b[6~", wait=0.1)                     # PgDn
        seen += t.text()
    for text in ("Line 1 of the", "Line 30 of the", "The very end.", "6/10", "About dragons.", "+ Clear", "- Short",
                 "dragons \u00b7 winter", "t.epub", "* edited by you"):
        assert text in seen, text
    t.keys(*["\x1b[5~"] * 8, wait=0.1)
    if cols > 90:                                       # to the next column and back
        t.keys(RIGHT, "f", LEFT)
        assert "Book card" in t.text()
        t.click(*[mouse(65, cols // 2 + 10, 10)] * 3)
        t.click(*[mouse(64, cols // 2 + 10, 10)] * 3)
    click_on(t, "House")
    t.wait_for('publisher:"=House"')
    t.keys(F4, END, "f")
    t.wait_for("Show the books with")
    t.keys(DOWN, DOWN, ENTER)
    t.wait_for("Filter: age:<=14")
    t.wait_for("1 of 1")
    t.keys(F4)
    click_on(t, "Year")                                 # a label chooses the field, again - edits it
    click_on(t, "Year")
    t.wait_for("Year:")
    t.keys(ESC)
    click_on(t, "Read it")                              # the line with keys
    t.wait_for("Page 1")
    t.keys(ESC)
    t.quit()


def test_long_paths_keep_the_name_whole():
    from dorlib import layout
    for path in ("/home/user/books/Some Author/The name of a book.epub", "C:\\Users\\user\\books\\The name of a book.epub"):
        rows = [line[0][1] for line in layout.path_lines(path, 25)]
        assert "".join(rows) == path and rows[-1].endswith("The name of a book.epub") and max(map(len, rows)) <= 25


def test_card_at_every_width(tmp_path):
    """No line leaves its box, whatever the width and the texts are."""
    from types import SimpleNamespace
    from dorlib import ai, card, library
    from dorlib.textutil import display_width
    from dorlib.themes import BORDERS
    from samples import epub
    data = epub("A very long title of a book " * 5)
    path = tmp_path / "a.epub"
    path.write_bytes(data)
    lib = library.Library(str(tmp_path / "lib"))
    info = {"title": "A very long title " * 9, "authors": ["Longname" * 8, "\u65e5\u672c" * 30], "sort": [], "format": "epub", "drm": False, "genres": [],
            "series": "", "number": "", "year": "", "lang": "", "publisher": "", "isbn": "", "annotation": "word " * 300 + "x" * 200}
    rec = library.new_record(info, library.sha256(data), len(data), library.location(str(path), "", 1, 1))
    rec.update(tags=["tag" * 20, "b"], note="n " * 200, opened="2026-01-01", assessment=ai.new({
        "score": 3, "fame": 5, "age": 0, "difficulty": "hard", "knowledge": "none", "verdict": "v" * 300,
        "strengths": ["s " * 90], "weaknesses": ["w" * 90], "similar": [{"title": "t" * 99}]}))
    c = card.Card(SimpleNamespace(ui=None, pal=SimpleNamespace(border=BORDERS["single"]), lib=lib), [rec["id"]])
    for recs in ([rec], [rec, dict(rec, tags=[], note="")]):
        c.take(recs)
        for W in list(range(24, 200, 7)) + [89, 90, 169, 170]:
            columns = c._boxes(W)
            assert max(x + w for x, w, _rows in columns) <= W - 1
            for _x, w, rows in columns:
                for line, _field, _long in rows:
                    assert max(dx + display_width(text) for dx, text, _s, _q in line) <= w, (W, line)
                    content = line[2:]
                    assert all(dx + display_width(text) <= w - 1 for dx, text, _s, _q in content
                               if line[0][1] == "\u2502"), (W, line)


def test_book_that_cannot_be_read_here(term, tmp_path):
    d = tmp_path / "pdf"
    d.mkdir()
    (d / "Lem - Solaris.pdf").write_bytes(b"%PDF-1.4\n")
    t = term(d)
    t.keys(ENTER)
    t.wait_for("Solaris")
    t.keys(ENTER)
    # macOS always has a program for it; the tests have no desktop on Linux
    t.wait_for("PDF is opened in another program" if sys.platform == "darwin" else "cannot be read here yet")
    t.keys(ESC)
    t.quit()


S_RIGHT, S_DOWN, S_END = "\x1b[1;2C", "\x1b[1;2B", "\x1b[1;2F"
NOTE_BOOK = """# One

The quick brown fox[^1] jumps over the lazy dog.

Another paragraph, which says nothing.

# Two

%s

[^1]: A small animal.
""" % "\n\n".join("Paragraph %d of the second chapter." % i for i in range(1, 60))


def colors_of(t, word):
    """Backgrounds under a word on the screen."""
    for y, line in enumerate(t.screen.display):
        x = line.find(word)
        if x >= 0:
            return {t.screen.buffer[y][x + i].bg for i in range(len(word))}
    raise AssertionError("%r not on screen:\n%s" % (word, t.text()))


def one_record(tmp_path):
    return next(iter(records(tmp_path).values()))


def mouse(button, x, y, up=False):
    """What the terminal sends for a mouse event, in the form its terminfo entry promises."""
    import curses
    curses.setupterm("xterm-256color")
    if curses.tigetstr("kmous") == b"\x1b[<":
        return "\x1b[<%d;%d;%d%s" % (button, x + 1, y + 1, "m" if up else "M")
    return "\x1b[M%c%c%c" % (32 + (3 if up else button), 33 + x, 33 + y)


def test_highlights_and_comments(term, tmp_path):
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    before = f.read_bytes()
    t = term(f)
    t.wait_for("Page 1 of")
    t.keys(RIGHT, ENTER)
    t.wait_for("Shift+arrows select")
    t.keys(RIGHT, S_RIGHT, S_RIGHT)                     # quick brown fox
    t.wait_for("Words selected: 3")
    t.keys("2")
    t.wait_for("Highlighted: green")
    t.keys(ESC)
    plain = colors_of(t, "jumps")
    assert colors_of(t, "quick brown fox") != plain and len(colors_of(t, "quick brown fox")) == 1
    note = one_record(tmp_path)["highlights"][0]
    assert note["color"] == "green" and note["parts"][0]["exact"] == "quick brown fox"
    t.keys(ENTER, RIGHT, "c")                             # the cursor is on the highlight: its comment
    t.wait_for("F2 - save")
    t.keys("A pangram", F2)
    t.wait_for("* A pangram")
    t.keys("4")
    t.wait_for("Highlighted: pink")
    t.keys(DOWN, "c", "On the paragraph", F2)
    t.wait_for("* in the margin")
    t.keys(ESC, "b", "my place", ENTER)
    t.wait_for("The bookmark is saved")
    rec = one_record(tmp_path)
    assert [(n["color"], n["comment"]) for n in rec["highlights"]] == [
        ("pink", "A pangram"), ("", "On the paragraph")] and rec["bookmarks"][0]["name"] == "my place"
    # the list of notes, from the book and from the library
    t.keys("l")
    t.wait_for("Notes: One")
    for text in ("A pangram", "On the paragraph", "my place", "3 / 3"):
        t.wait_for(text)
    t.keys("\t", "\t")
    t.wait_for("2 / 3")
    t.keys("\x1b[Z", "\x1b[Z", F3, "A fine book", F2)
    t.wait_for("On the whole book: A fine book")
    t.keys(ESC, RIGHT, RIGHT, ESC)
    t.wait_for("1 of 1")
    place = one_record(tmp_path)["position"]
    t.keys("notes:3 comment:pangram", "\x0e")
    t.wait_for("Notes: One")
    t.keys("pang", ENTER)
    t.wait_for("* A pangram")
    t.keys(ESC, ESC, ESC)                                  # looking at a note does not move the reading place
    t.wait_for("1 of 1")
    assert one_record(tmp_path)["position"] == place
    # Markdown
    t.pump(0.5)         # the last Esc changes nothing on the screen, and must not join the next key
    t.keys("\x0e", F2)
    t.wait_for("Save to the file")
    t.keys(str(tmp_path / "notes.md"), ENTER)
    t.keys(ESC, ESC, ESC)
    t.quit()
    assert f.read_bytes() == before
    md = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert "A fine book" in md and "> quick brown fox" in md and "A pangram" in md and "**Bookmark**: my place" in md


def test_footnote_window_back_and_delete(term, tmp_path):
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    t = term(f)
    t.keys(RIGHT, "f")
    t.wait_for("Footnote [1]")
    t.wait_for("A small animal.")
    t.keys("g")
    t.wait_for("Notes")
    assert "quick brown" not in t.text()
    t.keys("u")
    t.wait_for("quick brown")
    t.keys("\t", "notes", ENTER, "u")                       # the contents remember the place too
    t.wait_for("quick brown")
    t.keys("/", "paragraph 40 ", ENTER)
    t.wait_for("Paragraph 40 of")
    t.keys("u")
    t.wait_for("quick brown")
    t.keys(ENTER, "h", "\x1b[3~")
    t.wait_for("The note is deleted")
    assert one_record(tmp_path)["highlights"] == []
    t.keys(ENTER)
    t.wait_for("Highlight: yellow")
    t.keys(ESC, " ", DOWN, DOWN, DOWN)
    t.wait_for("Words selected")
    t.keys("1", ESC, ESC)
    t.wait_for("1 of 1")
    assert len(one_record(tmp_path)["highlights"][0]["parts"]) > 1
    t.quit()


def test_mouse_of_the_old_ncurses():
    import curses
    from dorlib.ui import OldMouse
    down, up, bare = curses.BUTTON1_PRESSED, curses.BUTTON1_RELEASED, curses.REPORT_MOUSE_POSITION
    wheel = OldMouse.WHEEL_DOWN
    for events, meaning in (
            ([(5, down), (5, up), (5, bare)], [down, up, wheel]),
            ([(5, bare), (5, bare)], [wheel, wheel]),
            # dragging there and back, then the wheel
            ([(5, down), (6, up), (7, up), (5, up), (5, bare), (5, bare)], [down, bare, bare, bare, up, wheel]),
            ([(5, curses.BUTTON4_PRESSED)], [curses.BUTTON4_PRESSED])):
        m = OldMouse()
        assert [m.fix(x, 1, bs) for x, bs in events] == meaning


def test_mouse_selects_and_opens(term, tmp_path):
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    t = term(f)
    t.keys(RIGHT)
    t.wait_for("quick brown")
    y, line = next((i, l) for i, l in enumerate(t.screen.display) if "quick brown" in l)
    a, b = line.index("quick"), line.index("lazy")
    t.click(mouse(0, a + 1, y), mouse(32, b, y), mouse(0, b, y, up=True))
    t.wait_for("Words selected: 7")
    t.keys("5", ESC)
    assert one_record(tmp_path)["highlights"][0]["parts"][0]["exact"].endswith("the lazy")
    x = line.index("[1]") + 1
    t.click(mouse(0, x, y), mouse(0, x, y, up=True))
    t.wait_for("A small animal.")
    t.keys(ESC)
    t.click(mouse(0, 70, y), mouse(0, 70, y, up=True))      # a click aside turns the page
    t.wait_for("Page 3 of")
    t.keys(ESC)
    t.quit()


@pytest.mark.parametrize("termname", ["xterm", "vt100", "xterm-256color"])
def test_few_colors_have_signs_in_the_margin(term, tmp_path, termname):
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    t = term(f, term=termname)
    t.keys(RIGHT, ENTER, "3", "c", "Why", F2, ESC)
    line = next(l for l in t.text().split("\n") if "quick brown" in l)
    assert "*" in line and ("3" in line) == (termname != "xterm-256color")
    t.keys(ESC)
    t.quit()


def test_pack_with_notes(term, tmp_path):
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    t = term(f)
    t.keys(RIGHT, ENTER, "1", ESC, ESC)
    t.wait_for("1 of 1")
    t.keys("\x1bb", "p")
    t.wait_for("Add your place in the book")
    t.keys("y")
    t.wait_for("Save to the file")
    t.keys(str(tmp_path / "b.dlbook"), ENTER)
    t.wait_for("Saved:")
    t.quit()
    (tmp_path / "data").rename(tmp_path / "old")            # another computer
    t = term(tmp_path / "b.dlbook")
    t.wait_for("Page 2 of")
    rec = one_record(tmp_path)
    assert len(rec["highlights"]) == 1 and rec["files"][0]["locations"][0]["member"] == "book/a.md"
    t.keys(ESC)
    t.quit()


# ---------------------------------------------------------------- translation
def test_translation_of_words(term, tmp_path):
    from test_dictionaries import stardict
    d = tmp_path / "dict"
    d.mkdir()
    stardict(d, entries={"mouse": "мышь\n\n  мышка", "go": "идти", "book": "книга", "look up": "искать в словаре"})
    f = tmp_path / "a.txt"
    f.write_text("The mice went into the books. Nobody could look up a wrod there.\n\nThe end.\n")
    t = term(f)
    t.wait_for("Page 1 of")
    t.keys(RIGHT, "T")                                     # no dictionaries yet: the way to get one
    t.wait_for("There are no dictionaries yet")
    t.keys(ENTER, DOWN, ENTER)
    t.wait_for("Dictionary: StarDict")
    t.keys(str(d) + "/eng-rus.ifo", ENTER)
    t.wait_for("The dictionary is added: English - Russian")
    t.keys(ENTER, ESC)
    t.wait_for("Word or phrase")
    t.keys("Books", ENTER)
    t.wait_for("книга")
    t.keys("t", "zzzzz", ENTER)                     # another word, which is not there
    t.wait_for("Not found: zzzzz")
    t.keys(ESC, ENTER, RIGHT, "t")                  # the cursor: The, mice
    t.wait_for("мышка")
    assert "mice" in t.text()                       # the window does not hide the word
    t.keys(ESC, RIGHT, "е")                         # the Russian layout
    t.wait_for("идти")
    t.keys(ESC, DOWN, HOME, ESC, "T", "look  up", ENTER)
    t.wait_for("искать в словаре")
    t.keys(ESC, ENTER, S_RIGHT, "T")                # words of a phrase one by one
    t.wait_for("мышь")
    t.keys(ESC, ESC, ESC, ESC)
    t.wait_for("The last page")
    t.keys(ENTER)
    t.quit()


# ---------------------------------------------------------------- plugins
EVERYTHING = '''
NAME = "Everything"
VERSION = "2.0"
DESCRIPTION = "One of each."

def setup(api):
    api.add_option("word", "Word", "dog")
    api.add_option("loud", "Loud", False)

    def count(books):
        api.ui.message("Count", "Chosen: %d, all: %d" % (len(books), len(api.library.books())))
        print("this must not be seen")

    def crash(books):
        return {}["no such key"]

    def tag(books):
        for b in books:
            api.library.change(b["id"], tags=b["tags"] + [api.settings["word"]])

    def about(page):
        api.ui.show("About", "%s|%s|%s" % (page.text, page.chapter, page.book["title"]))

    def note(book, note):
        api.ui.status("Event: %s %s" % (note["kind"], note["text"]))

    api.add_command("Count", count, key="F11")
    api.add_command("Crash", crash)
    api.add_command("Tag them", tag)
    api.add_command("About the word", about, key="x", where="book")
    api.add_dictionary(lambda word, lang: [(word, "from the plugin")], "Echo")
    api.add_dictionary(lambda word, lang: 1 / 0, "Faulty")
    api.add_export("Lines", ".lines", lambda books: "\\n".join(n["text"] for b in books for n in b["notes"]))
    api.on("note", note)
'''


def put_plugin(tmp_path, name, code):
    d = tmp_path / "cfg" / "dorlib" / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    (d / (name + ".py")).write_text(code, encoding="utf-8")


def test_a_plugin_in_the_program(term, tmp_path, books_dir):
    put_plugin(tmp_path, "every", EVERYTHING)
    put_plugin(tmp_path, "bad", "1 / 0")
    t = term(books_dir)
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC)
    t.keys("\x1b[23~")                              # F11
    t.wait_for("Chosen: 1, all: 4")
    t.keys(ENTER)
    assert "must not be seen" not in t.text()
    t.keys("\x1bp")
    t.wait_for("Tag them")
    assert "F11" in t.text()
    t.keys(DOWN, ENTER)
    t.wait_for("KeyError: 'no such key'")           # an error of a plugin is shown and the program goes on
    t.keys(ENTER, "\x01", "\x1bp", DOWN, DOWN, ENTER)
    assert [r["tags"] for r in records(tmp_path).values()] == [["dog"]] * 4
    t.keys(ESC, ESC, "\x1bp", UP, ENTER)
    t.wait_for("error  bad  - ZeroDivisionError")
    t.wait_for("on     Everything 2.0  - One of each.")
    t.keys(DOWN, ENTER, ENTER)
    t.wait_for("Word: dog")
    t.keys(DOWN, ENTER)
    t.wait_for("\u221a  Loud")
    t.keys(ESC, DOWN, ENTER)
    t.wait_for("Command: Tag them")
    t.keys(ESC, DOWN, DOWN, ENTER)
    t.wait_for("off    Everything")
    t.keys(ESC, "\x1bp")
    assert "Tag them" not in t.text()
    t.keys(ESC)
    t.quit()


def test_a_plugin_in_the_book(term, tmp_path):
    put_plugin(tmp_path, "every", EVERYTHING)
    f = tmp_path / "a.md"
    f.write_text(NOTE_BOOK)
    t = term(f)
    t.wait_for("Page 1 of")
    t.keys(RIGHT, ENTER, RIGHT, "x")
    t.wait_for("quick|One|One")
    t.keys(ESC, "t")
    t.wait_for("from the plugin")
    t.keys(ESC, "1")
    t.wait_for("Event: highlight quick")
    t.keys(ENTER)
    t.wait_for("About the word")
    t.keys(ESC, ESC, "q")
    t.keys("\x0e", F2)                              # notes of the book, save
    t.wait_for("Lines (.lines)")
    t.keys(DOWN, ENTER)
    t.wait_for("One.lines")
    t.keys(str(tmp_path / "a.lines"), ENTER)
    t.keys(ESC, ESC)
    t.quit()
    assert [p.read_text() for p in tmp_path.rglob("a.lines")] == ["quick"]


def test_a_mistake_in_the_program_does_not_close_it(term, tmp_path, books_dir):
    (tmp_path / "run.py").write_text("from dorlib import app\ndef cmd(self): raise ValueError('oops')\n"
                                     "app.App.cmd_sort = cmd\napp.main()\n")
    t = term(books_dir, script=tmp_path / "run.py", debug="")
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC, F5)
    t.wait_for("ValueError: oops")
    t.keys(ENTER)
    t.quit()
    assert "oops" in (tmp_path / "cfg" / "dorlib" / "plugins.log").read_text()


def test_a_damaged_book_opens_without_the_bad_part(term, tmp_path):
    import zipfile
    data = epub()
    f = tmp_path / "a.epub"
    f.write_bytes(data)
    with zipfile.ZipFile(str(f)) as z:
        info = [i for i in z.infolist() if i.filename.endswith((".xhtml", ".html"))][-1]
    at = info.header_offset + 30 + len(info.filename) + 5
    f.write_bytes(data[:at] + b"\xff" * 20 + data[at + 20:])
    t = term(f)
    t.wait_for("The file is damaged. Parts that cannot be read are left")
    t.keys(ENTER)
    t.wait_for("Page 1 of")
    t.keys("q")
    t.quit()


def test_a_dictionary_is_not_switched_off_by_accident(term, tmp_path):
    from test_dictionaries import stardict
    d = tmp_path / "dict"
    d.mkdir()
    stardict(d)
    f = tmp_path / "a.txt"
    f.write_text("The mouse.\n")
    t = term(f)
    t.wait_for("Page 1 of")
    t.keys("q", ESC)
    t.keys("\x1bl", "d", DOWN, ENTER, str(d) + "/eng-rus.ifo", ENTER)
    t.wait_for("is added")
    t.keys(ENTER)
    t.wait_for("on     English - Russian")
    t.keys(ENTER)                                   # the cursor has stayed on "Add from a file"
    t.wait_for("Dictionary: StarDict")
    t.keys(ESC, HOME, ENTER, ENTER)                 # two times Enter: look up a word
    t.wait_for("Word or phrase")
    t.keys("mice", ENTER)
    t.wait_for("мышь")
    t.keys(ESC, ENTER, DOWN, DOWN, ENTER)
    t.wait_for("off    English - Russian")
    t.wait_for("Switched off: English - Russian")
    t.keys(ESC, ENTER)
    t.wait_for("Page")
    t.keys("t")                                     # the way back is offered where it is needed
    t.wait_for("All your dictionaries are switched off")
    t.keys(ENTER, "mouse", ENTER)
    t.wait_for("мышь")
    t.keys(ESC, "q")
    assert json.loads((tmp_path / "cfg" / "dorlib" / "config.json").read_text())["dictionaries_off"] == []
    t.keys(ESC)
    t.quit()


def test_all_sources_switched_off(term, tmp_path, books_dir):
    t = term(books_dir, cfg={"sources_off": ["Open Library", "FantLab"]})
    t.wait_for("Scanning finished")
    t.keys(ENTER, ESC, "\x04")
    t.wait_for("Choose the ones to use?")
    t.keys(ENTER)
    t.wait_for("off    Open Library")
    t.keys(DOWN, ENTER)
    t.wait_for("on     FantLab")
    t.keys(ESC)
    t.wait_for("to: FantLab.")
    t.keys(ESC)
    t.quit()


def test_books_are_copied_and_originals_deleted(term, tmp_path, books_dir):
    own = tmp_path / "home" / "Dornix Library"
    t = term(books_dir / "t.epub", ask=True)
    t.wait_for("Copy them there, and the books you add later?")
    t.wait_for("New books: 1")
    t.keys(ENTER)
    t.wait_for("Delete the originals for good?")
    t.wait_for("t.epub")
    t.keys(ENTER)                                   # two times Enter: nothing is deleted
    t.wait_for("Page 1 of")
    assert (books_dir / "t.epub").exists() and (own / "Writer A" / "t.epub").exists()
    t.keys("q", F2, str(books_dir), ENTER, ENTER, "y")
    t.wait_for("New books: 3")
    t.keys(ENTER)
    t.wait_for("bad.epub")
    t.keys(ESC)
    t.wait_for("the copies are checked: 3")
    t.keys("l")
    t.wait_for("p.fb2")
    t.keys(ESC, "d")
    t.wait_for("Originals deleted: 3")
    assert sorted(p.name for p in books_dir.iterdir()) == ["bad.epub", "t.epub"]
    t.keys("пов", ENTER)
    t.wait_for("Page 1 of")
    t.keys("q", ESC)
    t.keys("\x1bl", "b")
    t.wait_for("not there yet (0)")
    t.wait_for("Copy new books: on")
    t.keys(DOWN, ENTER)
    t.wait_for("Copy new books: off")
    t.keys(DOWN, DOWN, ENTER, "\x7f" * 60)
    t.keys(str(tmp_path / "other"), ENTER)
    t.wait_for("Move the books from the old folder?")
    t.keys(ENTER)
    t.wait_for("not there yet (0)")
    assert len(list((tmp_path / "other").glob("*/*"))) == 4 and not list(own.glob("*/*"))
    t.keys(ESC)
    t.quit()


def test_copying_can_be_refused(term, tmp_path, books_dir):
    t = term(books_dir / "t.epub", ask=True)
    t.wait_for("Do not copy")
    t.keys("n")
    t.wait_for("Page 1 of")
    t.keys("q")
    t.quit()
    t = term(books_dir / "p.fb2", ask=True)
    t.wait_for("Page 1 of")
    t.keys("q")
    t.quit()
    assert not (tmp_path / "home" / "Dornix Library").exists()


def test_backup_and_restore_windows(term, tmp_path, books_dir):
    t = start_scanned(term, books_dir)
    archive = tmp_path / "b.zip"
    t.keys("\x1bl", "k")
    t.wait_for("With the books")
    t.keys(ENTER)
    t.wait_for("Save to the file:")
    t.keys("\x7f" * 80)
    t.keys(str(archive), ENTER)
    t.wait_for("The backup is ready and checked.")
    t.wait_for("Books: 4")
    t.keys(ENTER)
    t.quit()
    import shutil
    shutil.rmtree(str(tmp_path / "data"))
    shutil.rmtree(str(books_dir))
    t = term()
    t.wait_for("The library is empty")
    t.keys("\x1bl", "e", str(archive), ENTER)
    t.wait_for("Books: 4, with files: 4")
    t.keys(ENTER)                                   # Cancel is the first
    t.wait_for("The library is empty")
    t.keys("\x1bl", "e", str(archive), ENTER)
    t.wait_for("Books: 4, with files: 4")
    t.keys("l")
    t.wait_for("The library is restored.")
    t.wait_for("Files taken out of the backup: 4")
    t.keys(ENTER)
    t.wait_for("1 of 4")
    t.keys("пов", ENTER)
    t.wait_for("Page 1 of")
    t.keys("q", ESC)
    t.quit()
    t = term(archive)                               # a backup is not a book
    t.wait_for("this is a backup of a library")
    t.keys(ENTER)
    t.quit()


# ---------------------------------------------------------------- reliability
def test_many_marked_books(term, tmp_path):
    """Hundreds of books at once: a window with a bar, tags for all of them, their common card."""
    d = tmp_path / "books"
    d.mkdir()
    for i in range(130):
        (d / ("%d.fb2" % i)).write_bytes(fb2("Book %03d" % i))
    t = term(d, rows=30, cols=120)
    t.wait_for("New books: 130")
    t.keys(ENTER, "\x01")
    t.wait_for("Marked: 130")
    t.keys("\x14")
    t.wait_for("Tags: 130 books")
    t.keys("fresh", ENTER)
    t.wait_for("\u221a  fresh")
    t.keys(ESC)
    t.wait_for("fresh  ")
    t.keys(F7)
    t.wait_for("No rating")
    t.keys(DOWN + DOWN + ENTER)
    t.keys(F4)
    t.wait_for("Card: 130 books")
    t.wait_for("fresh")
    t.keys(*["\x1b[6~"] * 5)
    t.wait_for("and 30 more")
    t.keys(ESC, F8)
    t.wait_for("Marked: 130")
    t.keys(ENTER)
    t.wait_for("The library is empty")
    t.quit()
    removed = list((tmp_path / "data" / "dorlib" / "removed").iterdir())
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in removed]
    assert len(recs) == 130 and all((r["tags"], r["rating"]) == (["fresh"], 2) for r in recs)


def test_tiny_window_and_resizing(term, tmp_path, books_dir):
    """Lists, menus and clicks when nothing or almost nothing fits."""
    t = start_scanned(term, books_dir, rows=30, cols=100)
    t.keys(ENTER, ESC)

    def resize(rows, cols):
        t.screen.resize(rows, cols)
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        t.pump(0.3)
    t.keys(F10, *[UP] * 3)
    for size in ((8, 40), (30, 100), (6, 30), (40, 120), (4, 18), (30, 100)):
        resize(*size)
        t.keys(END)
        resize(30, 100)
    t.wait_for("Exit")
    t.keys(ESC)
    for size in ((8, 40), (6, 24), (4, 18)):
        resize(*size)
        t.keys(F5, "\x1b[5~", "\x1b[6~", END, ESC)
        t.click("\x1b[M  !!", "\x1b[M #!!")
        t.pump(0.3)
        t.keys("\t", "\t", ESC, ESC)
    resize(30, 100)
    t.wait_for("Library")
    t.quit()
    log = tmp_path / "cfg" / "dorlib" / "plugins.log"
    assert not log.exists() or "Traceback" not in log.read_text(encoding="utf-8")


def test_two_tabs_at_once(term, tmp_path, books_dir):
    """Keys that came before the panel was drawn for the first time."""
    t = start_scanned(term, books_dir, rows=24, cols=80)
    t.keys(ENTER, ESC)
    t.keys("\t\x1b[6~\x1b[5~\t\t")
    t.quit()


def test_a_card_that_cannot_be_read_is_reported(term, tmp_path):
    cards = tmp_path / "data" / "dorlib" / "books"
    cards.mkdir(parents=True)
    (cards / "abc.json").write_text("{")
    t = term()
    t.wait_for("Cards that cannot be read: 1")
    t.quit()


def test_the_second_window_says_that_the_library_is_open(term, tmp_path, books_dir):
    first = start_scanned(term, books_dir)
    first.keys(ENTER, ESC)
    second = Term(tmp_path, [])
    second.wait_for("already open in another window")
    end = time.time() + 5
    while second.exited is None and time.time() < end:
        second.pump(0.1)
    assert os.WEXITSTATUS(second.exited) == 1
    os.close(second.fd)
    first.quit()
    term().quit()


def test_contents_of_a_book_in_one_section(term, tmp_path):
    """The whole book is one section with sections inside: they are its chapters."""
    parts = "".join("<section><title><p>Part %d</p></title><p>%s</p></section>" % (n, "word " * 900) for n in range(1, 6))
    data = fb2().decode("cp1251").replace("<p>Глава 1</p>", "<p>All</p>").replace(
        "<p>Короткий текст.</p>", parts)
    (tmp_path / "b.fb2").write_bytes(data.encode("cp1251"))
    t = term(tmp_path / "b.fb2")
    t.wait_for("Page 1")
    t.keys("\t")
    t.wait_for("Part 5")
    t.keys("Part 4", ENTER)
    t.wait_for("Part 4")
    assert "Contents" not in t.text() and "word" in t.text()
    t.keys(ESC)
    t.quit()
