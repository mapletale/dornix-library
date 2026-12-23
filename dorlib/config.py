"""Settings and the folders the program keeps its data in."""

import copy
import json
import os
import sys
import time

DEFAULTS = {
    "theme": "modern",
    "bold": False,
    "fkey_bar": True,
    "mouse": True,
    "language": "en",
    "reader_justify": False,
    "reader_width": 66,
    "reader_pages": "auto",
    "highlight": "yellow",      # the last used color
    "sort": "author",
    "sort_reverse": False,
    "browser": True,            # the panel with tags, on the left of a wide screen
    "details": True,            # the panel with the facts about the selected book, on the right
    "virtual": "",              # the open virtual library
    "online": False,            # the user agreed to send titles to the sources of facts
    "sources_off": [],
    "google_key": "",
    "plugins_off": [],
    "dictionaries_off": [],
}

APP = "dorlib"


def _home(*parts):
    return os.path.join(os.path.expanduser("~"), *parts)


def config_dir():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or _home()
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or _home(".config")
    return os.path.join(base, APP)


def data_dir():
    """The library itself: cards, places in books. DORLIB_DATA overrides the default."""
    if os.environ.get("DORLIB_DATA"):
        return os.path.abspath(os.path.expanduser(os.environ["DORLIB_DATA"]))
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or _home(), APP, "library")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or _home(".local", "share"), APP)


def default_book_folder():
    """Where the library keeps its own copies of books, unless the user chooses another place."""
    if os.environ.get("DORLIB_DATA"):
        return os.path.join(data_dir(), "files")
    return _home("Dornix Library")


def cache_dir():
    """Files that can be deleted at any time (covers taken out of books)."""
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA") or _home(), APP, "cache")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or _home(".cache"), APP)


def write_atomic(path, data, durable=True):
    """Write bytes through a temporary file, so a crash never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            if durable:
                f.flush()
                os.fsync(f.fileno())
        replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def flush_disk():
    """After many files written with durable=False: from here on a power failure does not harm them."""
    if hasattr(os, "sync"):
        os.sync()


def replace(tmp, path):
    """os.replace(); on Windows an antivirus or a synchronizing program can hold a file for a moment."""
    for pause in (0.05, 0.1, 0.2, 0.4) if sys.platform == "win32" else ():
        try:
            return os.replace(tmp, path)
        except PermissionError:
            time.sleep(pause)
    os.replace(tmp, path)


def dump_json(obj):
    # lone surrogates (undecodable bytes in file names) are valid in JSON only when escaped
    text = json.dumps(obj, ensure_ascii=False, indent=1)
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(obj, ensure_ascii=True, indent=1).encode("ascii")


def load_config():
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(os.path.join(config_dir(), "config.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return cfg
    if isinstance(data, dict):
        for k, v in data.items():
            if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                cfg[k] = v
    return cfg


def save_config(cfg):
    try:
        write_atomic(os.path.join(config_dir(), "config.json"), dump_json(cfg), durable=False)
    except OSError:
        pass
