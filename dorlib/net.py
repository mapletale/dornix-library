"""Asking the internet, only when the user has asked for it, and long work in the background."""

import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__
from .i18n import N_

MAX_ANSWER = 8 * 1024 * 1024
_NETWORK = (urllib.error.URLError, http.client.HTTPException, OSError, ValueError)


class NetError(Exception):
    """The text is shown to the user."""


class NotFound(NetError):
    """The site has no such page."""


class Cancelled(Exception):
    pass


class Fetch:
    """fetch(url, params) -> bytes; fetch.json(url, params) -> parsed answer."""

    def __init__(self, cfg=None, timeout=10):
        self.cfg = cfg if cfg is not None else {}
        self.timeout = timeout

    def __call__(self, url, params=None):
        return self._try(url, params, lambda r: r.read(MAX_ANSWER))

    def json(self, url, params=None):
        try:
            return json.loads(self(url, params).decode("utf-8"))
        except ValueError:
            raise NetError(N_("the answer cannot be understood"))

    def download(self, url, path, sha512="", progress=None):
        """Save a large file. progress(bytes so far, all bytes or 0) returns True to stop."""
        def save(r):
            total, done, digest = int(r.headers.get("Content-Length") or 0), 0, hashlib.sha512()
            with open(path, "wb") as f:
                while True:
                    part = r.read(1 << 16)
                    if not part:
                        break
                    f.write(part)
                    digest.update(part)
                    done += len(part)
                    if progress and progress(done, total):
                        raise Cancelled()
            if total and done < total:
                raise NetError(N_("the connection was lost"))
            if sha512 and digest.hexdigest() != sha512.strip().lower():
                raise NetError(N_("the file arrived damaged, try again"))
        try:
            self._try(url, None, save)
        except BaseException:
            if os.path.exists(path):
                os.remove(path)
            raise

    def _try(self, url, params, read, again=True):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
            params = None
        if not url.lower().startswith(("https://", "http://")):
            raise NetError("not a web address: %s" % url)
        req = urllib.request.Request(url, headers={
            "User-Agent": "DornixLibrary/%s" % __version__, "Accept": "application/json, */*"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return read(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(N_("nothing was found"))
            raise NetError(N_("too many requests, try again later") if e.code == 429 else "HTTP %d" % e.code)
        except _NETWORK as e:
            # busy sites drop a connection now and then
            if again and isinstance(getattr(e, "reason", e), ConnectionError):
                time.sleep(1)
                return self._try(url, params, read, False)
            raise NetError(str(getattr(e, "reason", None) or e) or type(e).__name__)


class Task:
    """A function in a thread of its own. It gets the task and may look at task.stopped and set task.note."""

    def __init__(self, fn):
        self.stopped = False
        self.note = ""              # what is going on, for the window
        self.result = self.error = None
        self._thread = threading.Thread(target=self._run, args=(fn,), daemon=True)
        self._thread.start()

    def _run(self, fn):
        try:
            self.result = fn(self)
        except (Exception, SystemExit) as e:
            self.error = e

    def wait(self, seconds):
        self._thread.join(seconds)

    def done(self):
        return not self._thread.is_alive()
