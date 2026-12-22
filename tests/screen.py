"""A pyte terminal that also understands "scroll up" and "scroll down" (CSI S, CSI T).

ncurses uses them when lines move; pyte skips them and leaves stale text on its screen.
"""

import pyte


class Screen(pyte.Screen):
    def _scroll(self, n, step):
        top, bottom = self.margins or (0, self.lines - 1)
        x, y = self.cursor.x, self.cursor.y
        for _i in range(n or 1):
            self.cursor.y = bottom if step > 0 else top
            self.index() if step > 0 else self.reverse_index()
        self.cursor.x, self.cursor.y = x, y

    def scroll_up(self, n=1):
        self._scroll(n, 1)

    def scroll_down(self, n=1):
        self._scroll(n, -1)


_CSI = dict(pyte.Stream.csi, S="scroll_up", T="scroll_down")
_EVENTS = pyte.Stream.events | {"scroll_up", "scroll_down"}


class Stream(pyte.Stream):
    csi, events = _CSI, _EVENTS


class ByteStream(pyte.ByteStream):
    csi, events = _CSI, _EVENTS
