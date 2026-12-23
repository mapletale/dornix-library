"""A backup of the whole library in one ZIP archive, and restoring from it.

    dorlib-backup.json          {"dorlib_backup": 1, "program", "created", "format", "books", "with_files",
                                 "files": {sha256: member}}
    library/library.json        folders to scan, virtual libraries
    library/books/<id>.json     the cards, library/removed/ - the cards of removed books
    library/dictionaries/       dictionaries, library/plugins/ - data of plugins
    settings/config.json        settings without the API keys
    settings/plugins/           plugins, settings/plugin-settings/ - their settings without the secret ones
    files/<author>/<name>       the books, and <name>.opf with the facts that were next to them

Everything read from an archive is checked. The module does not depend on curses.
"""

import json
import os
import re
import shutil
import time
import zipfile
import zlib

from . import __version__, bookfolder, config, library, plugins, scan
from .books import DAMAGED
from .i18n import N_

VERSION = 1
MAX_JSON = 64 * 1024 * 1024
SECRET = ("google_key",)                # never leave the computer in a backup
PACKED = (".epub", ".docx", ".odt", ".zip", ".cbz", ".cbr", ".djvu", ".djv", ".azw3", ".mobi")
_CARD = re.compile(r"library/(books|removed)/([0-9a-f]{32}(?:-\d+)?)\.json\Z")
_CHUNK = 1 << 20


class BackupError(Exception):
    """The text is shown to the user."""


# ---------------------------------------------------------------- making a backup
class Backup:
    """for name, done, total in backup.run(): show progress. Stop iterating to cancel: nothing is left behind.

    After that: books, missing [title] - books whose files were not found, size of the archive."""

    def __init__(self, lib, cfg, path, with_files=True, extras=True, loaded=()):
        """extras: dictionaries, plugins and their data; loaded: plugins.Plugin, to know the secret settings."""
        self.lib, self.cfg, self.path = lib, cfg, path
        self.with_files, self.extras, self.loaded = with_files, extras, loaded
        self.books, self.missing, self.size = 0, [], 0
        self.tmp = "%s.%d.part" % (path, os.getpid())

    def _cards(self):
        for folder in ("books", "removed"):
            for name in sorted(os.listdir(os.path.join(self.lib.root, folder))):
                if name.endswith(".json"):
                    yield folder, name[:-5]

    def _files(self):
        """[(path, member)] of dictionaries and plugins."""
        out = []
        if self.extras:
            for base, target in ((os.path.join(self.lib.root, "dictionaries"), "library/dictionaries"),
                                 (os.path.join(self.lib.root, "plugins"), "library/plugins"),
                                 (plugins.folder(), "settings/plugins")):
                for folder, dirs, names in os.walk(base):
                    dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
                    for n in sorted(names):
                        p = os.path.join(folder, n)
                        member = "/".join([target] + os.path.relpath(p, base).split(os.sep))
                        if not n.endswith(".tmp") and os.path.isfile(p) and _encodable(member):
                            out.append((p, member))
        return out

    def expected(self):
        """How many bytes the archive may take at most."""
        return sum(os.path.getsize(p) for p, _m in self._files()) + (
            self.lib.total_size() if self.with_files else 0)

    def run(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            with scan.KeepOpen(), zipfile.ZipFile(self.tmp, "w", zipfile.ZIP_DEFLATED) as z:
                yield from self._write(z)
            yield from self._verify()
            with open(self.tmp, "rb+") as f:
                os.fsync(f.fileno())
            config.replace(self.tmp, self.path)
            self.size = os.path.getsize(self.path)
        finally:
            if os.path.exists(self.tmp):
                os.remove(self.tmp)

    def _write(self, z):
        cards, extra = list(self._cards()), self._files()
        total = 2 * max(1, self.expected())     # everything is written and read back
        done, self.files, used = 0, {}, set()
        with open(self.lib.meta_path, "rb") as f:
            z.writestr("library/library.json", f.read())
        for n, (folder, book_id) in enumerate(cards):
            with open(os.path.join(self.lib.root, folder, book_id + ".json"), "rb") as f:
                z.writestr("library/%s/%s.json" % (folder, book_id), f.read())
            rec = self.lib.get(book_id, os.path.join(self.lib.root, folder))
            title = library.value(rec, "title") if rec else book_id
            if n % 50 == 0 or self.with_files:
                yield title, done, total
            self.books += folder == "books"
            for f in rec["files"] if rec and self.with_files else []:
                if folder == "books":
                    done += f.get("size") or 0
                elif not any(self.lib.is_own(x["path"]) for x in f["locations"]):
                    continue                # a removed book: only if the library holds the file itself
                if f["sha256"] not in self.files:
                    found = bookfolder.read_source(f)
                    if found:
                        self.files[f["sha256"]] = self._book(z, rec, found, used)
                    elif folder == "books":
                        self.missing.append(title)
        settings = {k: v for k, v in self.cfg.items() if k not in SECRET}
        z.writestr("settings/config.json", config.dump_json(settings))
        for p in self.loaded if self.extras else ():
            if p.settings is not None:
                secret = {o["key"] for o in p.options if o["secret"]}
                z.writestr("settings/plugin-settings/%s.json" % p.id, config.dump_json(
                    {k: v for k, v in p.settings._data.items() if k not in secret}))
        for path, member in extra:
            yield member, done, total
            z.write(path, member)
            done += os.path.getsize(path)
        z.writestr(scan.BACKUP, config.dump_json({
            "dorlib_backup": VERSION, "program": "dorli " + __version__, "created": library.now(),
            "format": library.FORMAT, "books": self.books, "with_files": self.with_files, "files": self.files}))

    @staticmethod
    def _book(z, rec, found, used):
        name, data, facts = found
        folder, stem, ext = bookfolder.place(rec, name)
        base, n = stem, 2
        while library.fold("%s/%s" % (folder, stem)) in used:
            stem, n = "%s (%d)" % (base, n), n + 1
        used.add(library.fold("%s/%s" % (folder, stem)))
        member = "files/%s/%s%s" % (folder, stem, ext and "." + ext)
        z.writestr(member, data, zipfile.ZIP_STORED if member.lower().endswith(PACKED) else None)
        if facts:
            z.writestr("files/%s/%s.opf" % (folder, stem), facts)
        return member

    def _verify(self):
        shas = {m: sha for sha, m in self.files.items()}
        with zipfile.ZipFile(self.tmp) as z:
            members = z.infolist()
            total, done = 2 * max(1, sum(i.file_size for i in members)), 0
            for i in members:
                if done == 0 or i.file_size > 1 << 16:
                    yield i.filename, total // 2 + done, total
                if i.filename in shas:
                    if library.sha256(z.read(i)) != shas[i.filename]:
                        raise BackupError(N_("the backup was written with errors; is the disk all right?"))
                else:
                    with z.open(i) as f:        # reading to the end compares the checksum
                        while f.read(_CHUNK):
                            pass
                done += i.file_size


def _encodable(name):
    try:
        name.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


# ---------------------------------------------------------------- reading a backup
class Archive:
    """A backup opened for reading. Raises BackupError if it is not a good one."""

    def __init__(self, path):
        self.path = path
        try:
            self.z = zipfile.ZipFile(path)
        except DAMAGED as e:
            raise BackupError("damaged file: %s" % e)
        try:
            self._read()
        except BaseException:
            self.z.close()
            raise

    def _read(self):
        names = set(self.z.namelist())
        if scan.BACKUP not in names:
            raise BackupError(N_("this is not a backup of a library"))
        head, self.meta = self.json(scan.BACKUP), self.json("library/library.json")
        version, form = head.get("dorlib_backup"), self.meta.get("format")
        if not isinstance(version, int) or not isinstance(form, int):
            raise BackupError("damaged file: %s" % scan.BACKUP)
        if version > VERSION or form > library.FORMAT:
            raise BackupError(N_("the file was made by a newer version of Dornix Library"))
        self.created, self.program = str(head.get("created") or ""), str(head.get("program") or "")
        self.cards = {}                         # member: (folder, id)
        for n in sorted(names):
            m = _CARD.match(n)
            if m:
                self.cards[n] = m.groups()
        self.books = sum(folder == "books" for folder, _i in self.cards.values())
        found = head.get("files")
        self.files = {sha: m for sha, m in found.items() if isinstance(m, str) and m in names} \
            if isinstance(found, dict) else {}
        self.extras = sorted({n.split("/")[2] for n in names if n.startswith("settings/plugins/")} - {""})

    def close(self):
        self.z.close()

    def json(self, name):
        try:
            if self.z.getinfo(name).file_size > MAX_JSON:
                raise BackupError(N_("the file is too large"))
            data = json.loads(self.z.read(name).decode("utf-8"))
        except DAMAGED + (KeyError, ValueError, RuntimeError) as e:
            raise BackupError("damaged file: %s" % e)
        if not isinstance(data, dict):
            raise BackupError("damaged file: %s" % name)
        return data


class Restore:
    """Replace the cards of the library with those of a backup.

    for name, done, total in restore.run(): show progress. Until the generator ends nothing of the library is
    changed, and stopping it takes back the books that were written. Then call finish(). After that: books,
    written - book files taken out of the archive, missing [title], saved - the backup of what was before,
    settings - for the program to apply, or None."""

    def __init__(self, lib, archive, cfg, settings=False):
        """settings: also the settings, the plugins and their data."""
        self.lib, self.archive, self.cfg, self.with_settings = lib, archive, cfg, settings
        self.books, self.written, self.missing = 0, [], []
        self.settings = None
        base = os.path.join(lib.root, "backups", time.strftime("%Y%m%d-%H%M%S") + "-before-restore")
        self.saved, n = base + ".zip", 2
        while os.path.exists(self.saved):       # it may be the very archive that is being restored
            self.saved, n = "%s-%d.zip" % (base, n), n + 1
        theirs = archive.meta.get("book_folder")
        self.root = lib.book_folder or (theirs if isinstance(theirs, str) and os.path.isabs(theirs) and
                                        os.path.isdir(theirs) else config.default_book_folder())

    def needed(self):
        """Free space that the books may need."""
        return sum(self.archive.z.getinfo(m).file_size for m in self.archive.files.values())

    def run(self):
        staged, ok = self.lib.restoring_dir, False
        shutil.rmtree(staged, ignore_errors=True)
        try:
            for folder in ("books", "removed"):
                os.makedirs(os.path.join(staged, folder))
            with scan.KeepOpen():
                for n, (member, (folder, book_id)) in enumerate(self.archive.cards.items()):
                    data, title = self._card(member, folder, book_id)
                    with open(os.path.join(staged, folder, book_id + ".json"), "wb") as f:
                        f.write(data)
                    yield title, n, len(self.archive.cards)
            self._library_json(staged)
            for name, done, total in Backup(self.lib, self.cfg, self.saved, False, False).run():
                yield name, done, total
            ok = True
        finally:
            if not ok:
                shutil.rmtree(staged, ignore_errors=True)
                for path in self.written:
                    bookfolder.discard(path)

    def _card(self, member, folder, book_id):
        """The card as it will be written, with the places of its files on this computer."""
        info = self.archive.z.getinfo(member)
        if info.file_size > MAX_JSON:
            raise BackupError(N_("the file is too large"))
        try:
            data = self.archive.z.read(info)
        except DAMAGED + (RuntimeError,) as e:
            raise BackupError("damaged file: %s" % e)
        try:
            rec = json.loads(data.decode("utf-8"))
        except ValueError:
            rec = None
        self.books += folder == "books"
        if not library.is_record(rec) or rec["id"] != book_id:
            return data, book_id                # it was unreadable in the library too; nothing is thrown away
        title = library.value(rec, "title")
        for f in rec["files"]:
            there = [x for x in f["locations"] if _same_file(x, f["sha256"])]
            if not there:
                path = self._book(rec, f["sha256"])
                there = [bookfolder.own_location(path)] if path else []
            if there:
                f["locations"] = there
            elif folder == "books":
                self.missing.append(title)
        return config.dump_json(rec), title

    def _book(self, rec, sha):
        """Take a book out of the archive into the book folder. Return its path or None."""
        member = self.archive.files.get(sha)
        if not member:
            return None
        z = self.archive.z
        try:
            if z.getinfo(member).file_size > scan.MAX_SIZE:
                raise BackupError(N_("the file is too large"))
            data = z.read(member)
            opf = os.path.splitext(member)[0] + ".opf"
            facts = z.read(opf) if opf in z.NameToInfo and z.getinfo(opf).file_size <= 1 << 22 else None
        except DAMAGED + (RuntimeError,) as e:
            raise BackupError("damaged file: %s" % e)
        if library.sha256(data) != sha:
            raise BackupError("damaged file: %s" % member)
        path, new = bookfolder.store(self.root, rec, member, data, sha, facts)
        if new:
            self.written.append(path)
        return path

    def _library_json(self, staged):
        meta = dict(self.archive.meta)
        for key in ("book_folder", "copy_books", "keep_originals"):
            if key in self.lib.meta:            # what was chosen on this computer
                meta[key] = self.lib.meta[key]
        if self.lib.book_folder or self.written or self.root == meta.get("book_folder"):
            meta["book_folder"] = self.root
        else:
            meta.pop("book_folder", None)
            if meta.get("copy_books"):          # the folder of the other computer is not here: ask again
                del meta["copy_books"]
        with open(os.path.join(staged, "library.json"), "wb") as f:
            f.write(config.dump_json(meta))

    def finish(self):
        """Everything is prepared and the present library is saved: put the restored one in its place."""
        config.flush_disk()
        with open(os.path.join(self.lib.restoring_dir, "ready"), "wb") as f:
            f.flush()
            os.fsync(f.fileno())
        self.lib.reopen()
        self._extract("library/dictionaries/", os.path.join(self.lib.root, "dictionaries"))
        if self.with_settings:
            self._extract("library/plugins/", os.path.join(self.lib.root, "plugins"))
            self._extract("settings/plugins/", plugins.folder())
            self._extract("settings/plugin-settings/", os.path.join(config.config_dir(), "plugin-settings"))
            if "settings/config.json" in self.archive.z.NameToInfo:
                found = self.archive.json("settings/config.json")
                self.settings = {k: v for k, v in found.items() if k not in SECRET and k in config.DEFAULTS
                                 and type(v) is type(config.DEFAULTS[k])}

    def _extract(self, prefix, target):
        """Add the files and folders that are not here yet; what is here stays as it is."""
        here = set(os.listdir(target)) if os.path.isdir(target) else set()
        root = os.path.realpath(target) + os.sep
        for i in self.archive.z.infolist():
            rest = i.filename[len(prefix):]
            if not i.filename.startswith(prefix) or i.is_dir() or not rest or rest.split("/")[0] in here:
                continue
            path = os.path.join(target, *rest.split("/"))
            if "\\" in rest or ":" in rest or not os.path.realpath(path).startswith(root):
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                with self.archive.z.open(i) as src, open(path + ".tmp", "wb") as out:
                    shutil.copyfileobj(src, out, _CHUNK)
                config.replace(path + ".tmp", path)
            except (zipfile.BadZipFile, zlib.error, RuntimeError) as e:
                raise BackupError("damaged file: %s" % e)
            finally:
                if os.path.exists(path + ".tmp"):
                    os.remove(path + ".tmp")


def _same_file(loc, sha):
    """Is the book still where the card says?"""
    try:
        st = os.stat(loc["path"])
        if (st.st_size, st.st_mtime_ns) == (loc["size"], loc["mtime"]):
            return True
        return library.sha256(scan.read_member(loc["path"], loc["member"])[1]) == sha
    except bookfolder.UNREADABLE:
        return False
