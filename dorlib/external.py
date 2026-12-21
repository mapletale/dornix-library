"""Showing a file with the system's own program."""

import os
import shutil
import subprocess
import sys


def open_with_system(path):
    """Return True if a program was started."""
    if sys.platform == "win32":
        try:
            os.startfile(path)
            return True
        except OSError:
            return False
    if sys.platform == "darwin":
        cmd = "open"
    else:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False        # ssh or the Linux console: a text-mode program would spoil the screen
        cmd = "xdg-open"
    if not shutil.which(cmd):
        return False
    try:
        subprocess.Popen([cmd, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False
