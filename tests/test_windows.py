"""Checks in a real Windows console (ConPTY via pywinpty). Skipped on other systems."""

import json
import os
import sys
import threading
import time

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)
winpty = pytest.importorskip("winpty")
pytest.importorskip("pyte")

from screen import Screen, Stream  # noqa: E402
from samples import LONG, epub, fb2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class WinTerm:
    def __init__(self, tmp_path, args, rows=25, cols=90):
        library = tmp_path / "appdata" / "dorlib" / "library" / "library.json"
        if not library.exists():
            library.parent.mkdir(parents=True)
            library.write_text('{"format": 1, "folders": [], "copy_books": false}')
        env = dict(os.environ, APPDATA=str(tmp_path / "appdata"),
                   LOCALAPPDATA=str(tmp_path / "local"), PYTHONPATH=ROOT,
                   PYTHONIOENCODING="utf-8", DORLIB_DEBUG="1")
        cmd = [sys.executable, "-m", "dorlib"] + [str(a) for a in args]
        self.p = winpty.PtyProcess.spawn(cmd, dimensions=(rows, cols), env=env, cwd=str(tmp_path))
        self.screen = Screen(cols, rows)
        self.stream = Stream(self.screen)
        self.lock = threading.Lock()
        self.raw = []
        self.t = threading.Thread(target=self._reader, daemon=True)
        self.t.start()
        time.sleep(3)

    def _reader(self):
        while True:
            try:
                data = self.p.read(65536)
            except (EOFError, OSError):
                return
            if not data:
                time.sleep(0.01)
                continue
            with self.lock:
                self.raw.append(data)
                self.stream.feed(data)

    def keys(self, *seq, wait=0.5):
        for s in seq:
            self.p.write(s)
            time.sleep(wait)

    def text(self):
        with self.lock:
            return "\n".join(l.rstrip() for l in self.screen.display)

    def wait_for(self, needle, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if needle in self.text():
                return
            time.sleep(0.1)
        raise AssertionError("%r not on screen:\n%s\n--- raw tail:\n%r"
                             % (needle, self.text(), "".join(self.raw)[-2000:]))

    def close(self):
        if self.p.isalive():
            self.p.terminate(force=True)


@pytest.fixture
def wterm(tmp_path):
    made = []

    def start(*args, **kw):
        t = WinTerm(tmp_path, list(args), **kw)
        made.append(t)
        return t
    yield start
    for t in made:
        t.close()


def quit_and_wait(t):
    t.keys("\x1bx")                                # Alt+X
    end = time.time() + 10
    while t.p.isalive() and time.time() < end:
        time.sleep(0.2)
    assert not t.p.isalive(), t.text()


def test_windows_scan_read_restart(wterm, tmp_path):
    d = tmp_path / "books"
    d.mkdir()
    (d / "Книга.fb2").write_bytes(fb2(text="</p><p>".join([LONG] * 40)))
    (d / "t.epub").write_bytes(epub())
    t = wterm(d)
    t.wait_for("New books: 2")
    t.keys("\r")
    t.wait_for("1 of 2")
    t.wait_for("Пушкин")
    print("=== Windows: list\n" + t.text())
    t.keys("пов")
    t.wait_for("1 of 1")
    t.keys("\r")
    t.wait_for("Page 1")
    t.keys("\x1b[C", "\x1b[C")
    t.wait_for("Page 5-6")                         # slow machines draw the second turn later
    print("=== Windows: page\n" + t.text())
    t.keys("\r", "\x1b[1;2C", "1")                 # the cursor, Shift+Right, yellow
    t.wait_for("Highlighted: yellow")
    t.keys("c", "Заметка", "\x1bOQ")               # F2 saves the comment
    t.wait_for("* Заметка")
    print("=== Windows: highlight\n" + t.text())
    t.keys("\x1b")
    t.wait_for("Page 5-6")
    page = next(l for l in t.text().split("\n") if "Page" in l).split("%")[0].strip()
    t.keys("\x1b")
    t.wait_for("Reading")
    t.keys("\x1bOS")                              # F4
    t.wait_for("5-02-000000-1")
    print("=== Windows: card\n" + t.text())
    t.keys("\x1b", "\x1b")
    quit_and_wait(t)
    t = wterm()
    t.wait_for("Пушкин")
    t.keys("пов", "\r")
    t.wait_for(page)
    t.keys("\x1b")
    quit_and_wait(t)
    cards = list((tmp_path / "appdata" / "dorlib" / "library" / "books").glob("*.json"))
    assert len(cards) == 2
    notes = [n for c in cards for n in json.loads(c.read_text(encoding="utf-8"))["highlights"]]
    assert [(n["color"], n["comment"]) for n in notes] == [("yellow", "Заметка")]


def test_windows_russian_ui(wterm, tmp_path):
    (tmp_path / "appdata" / "dorlib").mkdir(parents=True, exist_ok=True)
    (tmp_path / "appdata" / "dorlib" / "config.json").write_text('{"language": "ru"}', encoding="utf-8")
    t = wterm()
    t.wait_for("Библиотека пуста")
    t.keys("\x1b[21~", "\x1b[C")
    t.wait_for("Читать")
    print("=== Windows: Russian menu\n" + t.text())
    t.keys("\x1b", "\x1b")
    quit_and_wait(t)


def test_windows_answer_of_an_ai(wterm, tmp_path):
    f = tmp_path / "t.epub"
    f.write_bytes(epub())
    t = wterm(f)
    t.keys("\x1b")
    t.wait_for("1 of 1")
    t.keys("\x10")                                 # Ctrl+P
    t.wait_for("Ask an AI about the book")
    t.keys("\x1b")
    t.wait_for("1 of 1")
    # the console types what is pasted; the line breaks must not work as Enter
    t.keys("{\r\n \"title\": \"The Tale\",\r\n \"score\": 8,\r\n \"fame\": 4,\r\n \"verdict\": \"Good \u2014 да\",\r\n"
           " \"tags\": [\"winter\"]\r\n}\r\n")
    t.wait_for("Score: 8 of 10")
    print("=== Windows: opinion of an AI\n" + t.text())
    t.keys("\r")
    t.wait_for("Save the marked fields")
    t.keys("\r")
    t.wait_for("Changed cards: 1")
    quit_and_wait(t)
    card = next((tmp_path / "appdata" / "dorlib" / "library" / "books").glob("*.json"))
    rec = json.loads(card.read_text(encoding="utf-8"))
    assert rec["assessment"]["verdict"] == "Good \u2014 да" and rec["tags"] == ["winter"]
