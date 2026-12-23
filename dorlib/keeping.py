"""Windows of the book folder, of the backup and of restoring. The work itself is in bookfolder.py and backup.py."""

import calendar
import os
import shutil
import time

from . import backup, bookfolder, config
from .i18n import _
from .textutil import display_width
from .ui import clip, clip_left

WIDTH = 54                  # of a line in the window with a bar



def size_text(n):
    if n >= 1 << 30:
        return "%.1f " % (n / (1 << 30)) + _("GB")
    return "%.1f " % max(0.1, n / (1 << 20)) + _("MB")


def run_steps(app, title, steps, stop):
    """Go through a generator of (name, done, total) with a bar. Return False if the user stopped it."""
    shown = 0
    for name, done, total in steps:
        if time.monotonic() - shown < 0.1:
            continue
        shown = time.monotonic()
        app.draw(show_cursor=False)
        line = clip_left(name, WIDTH) if os.path.isabs(name) else clip(name, WIDTH)[0]
        app.ui.progress(title, line, done, total)
        key = app.keys.read(0)
        if key == "Esc":
            app.lib.commit()                    # while the user thinks, another copy of the program may write
        if key == "Esc" and app.ui.confirm(title, stop, default=1, cancel=False):
            steps.close()
            return False
    return True


def change_many(app, ids, change):
    """Change the cards of many books; a window with a bar appears if it takes long. False if it was stopped."""
    steps = app.lib.update_many(ids, change)
    if len(ids) < 50:
        for _step in steps:
            pass
        return True
    return run_steps(app, _("Changing the cards"), steps, _("Stop? What is already changed stays changed."))


def _enough_space(app, title, folder, need):
    """Tell the user if a disk has no room. The folder may not exist yet."""
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    free = shutil.disk_usage(folder).free
    if need < free:
        return True
    app.ui.message(title, _("There is not enough free space: %s is needed, %s is free.\n%s") % (
        size_text(need), size_text(free), folder), error=True)
    return False


def _list(paths, room):
    return "\n".join(clip_left(p, room) if display_width(p) > room else p for p in paths)


def _problems(app, failed):
    lines, room = [], app.ui.size()[1] - 10
    for path, why in failed:
        lines += ["## " + clip_left(path, room), "   " + _(why)]
    app.ui.view_text(_("Not done: %d") % len(failed), "\n".join(lines))


# ---------------------------------------------------------------- copying new books
def keep(app, ids):
    """New books: copy them into the book folder and offer to delete the originals."""
    lib = app.lib
    if lib.copy_books is False:
        return
    ids = bookfolder.without_copy(lib, ids)
    if not ids:
        return
    if (lib.copy_books is None or not lib.book_folder) and not _first_time(app, ids):
        return
    copied = copy_now(app, ids)
    if copied:
        offer_to_delete(app, copied)


def _first_time(app, ids):
    title, path = _("Book folder"), app.lib.book_folder or config.default_book_folder()
    while True:
        what = app.ui.confirm(title, _(
            "The library can keep its own copies of books in one folder. Then they do not depend on where the "
            "files came from.\n\nFolder: %s\nNew books: %d, %s\n\nCopy them there, and the books you add later?") % (
                path, len(ids), size_text(app.lib.total_size(ids))), (
            (_("&Copy"), "copy"), (_("Another &folder..."), "folder"), (_("Do &not copy"), "never")))
        if what == "folder":
            path = _ask_folder(app, path) or path
        elif what == "copy":
            app.lib.set_option(book_folder=path, copy_books=True)
            return True
        else:
            if what == "never":
                app.lib.set_option(copy_books=False)
                app.message(_("Books stay where they are. Library, Book folder changes this"))
            return False


def _ask_folder(app, path):
    """A folder for the books; it is made if it is not there. Return the path or None."""
    title = _("Book folder")
    while True:
        new = app.ui.prompt(title, _("Folder (a new one will be made):"), path, width=76)
        if not new or not new.strip():
            return None
        path = os.path.abspath(os.path.expanduser(new.strip()))
        try:
            os.makedirs(path, exist_ok=True)
            if os.access(path, os.W_OK):
                if not bookfolder.in_calibre(os.path.join(path, "x"), {}):
                    return path
                why = _("This is a calibre library. Choose a folder of its own for the books.")
            else:
                why = _("The folder cannot be written to.")
        except OSError as e:
            why = str(e)
        app.ui.message(title, why, error=True)


def copy_now(app, ids):
    """Copy the books. Return the ids of those that were copied."""
    title, lib = _("Copying books"), app.lib
    if lib.disconnected():
        if not app.ui.confirm(title, _(
                "The library has books in this folder, but now it is empty or not there:\n%s\n\nIs its disk connected? "
                "Library, Book folder can copy the new books later.") % lib.book_folder, (
                (_("Do &not copy"), False), (_("&Copy anyway"), True)), cancel=False):
            return []
    c = bookfolder.Copier(lib, ids)
    if not _enough_space(app, title, lib.book_folder, c.total):
        return []
    os.makedirs(lib.book_folder, exist_ok=True)
    try:
        run_steps(app, title, c.run(), _("Stop copying? The books already copied stay in the book folder."))
    finally:
        app.reload()
    if c.failed:
        _problems(app, c.failed)
    app.message(_("Copied into the book folder: %d") % len(c.copied))
    return c.copied


def offer_to_delete(app, ids):
    """The copies are made and checked: are the originals still needed?"""
    lib = app.lib
    if lib.keep_originals:
        return
    title = _("Original files")
    found = bookfolder.Originals(lib, ids)
    if not found.paths:
        why = [w for w in found.kept if w != bookfolder.PACKED]
        if why:
            app.message(_("Copied: %d. The originals stay: %s") % (len(ids), _(why[0])))
        return
    text = _("The books are copied and the copies are checked: %d.\nNow the library does not need the original files: "
             "%d, %s.") % (len(ids), len(found.paths), size_text(found.size))
    if len(found.paths) <= 3:
        text += "\n\n" + _list(found.paths, min(60, app.ui.size()[1] - 10))
    for why, paths in found.kept.items():
        text += "\n\n" + _("Other files stay, %d: %s.") % (len(paths), _(why))
    text += "\n\n" + _("Delete the originals for good?")
    while True:
        what = app.ui.confirm(title, text, (
            (_("&Keep"), None), (_("&Delete"), "delete"), (_("&List"), "list"), (_("&Never ask"), "never")))
        if what != "list":
            break
        app.ui.view_text(title, _list(found.paths, app.ui.size()[1] - 10))
    if what == "never":
        lib.set_option(keep_originals=True)
        app.message(_("The originals stay. Library, Book folder changes this"))
    elif what == "delete":
        _delete(app, title, found)
        app.message(_("Originals deleted: %d") % found.deleted)


def _delete(app, title, found):
    try:
        run_steps(app, title, found.delete(), _("Stop deleting?"))
    finally:
        app.reload()
    if found.failed:
        _problems(app, found.failed)


# ---------------------------------------------------------------- Library, Book folder
def book_folder(app):
    lib, title, sel = app.lib, _("Book folder"), 0
    while True:
        on = lib.copy_books is True and bool(lib.book_folder)
        outside = bookfolder.without_copy(lib)
        state = _("on") if on else _("off")
        items = [_("Copy the books that are not there yet (%d)") % len(outside),
                 _("Copy new books: %s") % state,
                 _("Ask about deleting the originals: %s") % (_("off") if lib.keep_originals else _("on")),
                 (_("Another folder..."), "dir")]
        i = app.ui.choose(title + ": " + clip_left(lib.book_folder or config.default_book_folder(), 50), items, sel,
                          hint=_("Enter - change, Esc - back"))
        if i is None:
            return
        sel = i
        if i == 0:
            if not outside:
                app.message(_("All the books that have files are in the book folder"))
                continue
            path = lib.book_folder or config.default_book_folder()
            if app.ui.confirm(title, _("Copy into the folder %s?\nBooks: %d, %s") % (
                    path, len(outside), size_text(lib.total_size(outside)))):
                lib.set_option(book_folder=path)
                copied = copy_now(app, outside)
                if copied:
                    offer_to_delete(app, copied)
        elif i == 1:
            lib.set_option(book_folder=lib.book_folder or config.default_book_folder(), copy_books=not on)
        elif i == 2:
            lib.set_option(keep_originals=not lib.keep_originals)
        else:
            _move(app)


def _move(app):
    """Choose another folder and take the books along."""
    lib, title, old = app.lib, _("Book folder"), app.lib.book_folder
    new = _ask_folder(app, old or config.default_book_folder())
    if not new or new == old:
        return
    own = [r.id for r in lib.rows()] if old else []
    outside = set(bookfolder.without_copy(lib, own))
    own = [i for i in own if i not in outside]
    lib.set_option(book_folder=new)
    ids = bookfolder.without_copy(lib, own)
    if not ids:
        return
    what = app.ui.confirm(title, _("Move the books from the old folder?\n%s\nBooks: %d, %s") % (
        old, len(ids), size_text(lib.total_size(ids))), (
        (_("&Move"), "move"), (_("&Leave them there"), "leave"), (_("&Cancel"), None)))
    if what is None:
        lib.set_option(book_folder=old)
    elif what == "move":
        copied = copy_now(app, ids)
        if copied:
            _delete(app, title, bookfolder.Originals(lib, copied, under=old))


# ---------------------------------------------------------------- backup
def back_up(app):
    title, lib = _("Back up the library"), app.lib
    rows = lib.rows()
    if not rows and not os.listdir(lib.removed_dir):
        app.ui.message(title, _("The library is empty."))
        return
    with_files = app.ui.confirm(title, _(
        "One ZIP file with everything: the books, the cards, tags, highlights, comments, places in books, virtual "
        "libraries, dictionaries, plugins and settings. Keys and passwords are not saved.\n\n"
        "Books: %d, %s") % (len(rows), size_text(lib.total_size())), (
        (_("&With the books"), True), (_("Without the &books"), False), (_("&Cancel"), None)))
    if with_files is None:
        return
    path = app.ask_path(title, "dorlib-backup-%s.zip" % time.strftime("%Y-%m-%d"))
    if not path:
        return
    if lib.db.execute("SELECT 1 FROM locations WHERE path = ?", (backup.library.enc(path),)).fetchone():
        app.ui.message(title, _("This is the file of the book itself."), error=True)
        return
    b = backup.Backup(lib, app.cfg, path, with_files, loaded=app.plugins.plugins)
    if not _enough_space(app, title, os.path.dirname(path), b.expected()):
        return
    try:
        if not run_steps(app, title, b.run(), _("Stop? The unfinished file will be deleted.")):
            app.message(_("The backup was not made"), error=True)
            return
    except backup.BackupError as e:
        app.ui.message(title, _(str(e)), error=True)
        return
    lines = [_("The backup is ready and checked."), "", path, "", _("Books: %d") % b.books,
             _("Size: %s") % size_text(b.size)]
    if b.missing:
        lines.append(_("Books without a file: %d (only their cards are saved; the list is next)") % len(b.missing))
    app.ui.message(title, "\n".join(lines))
    if b.missing:
        app.ui.view_text(_("Books without a file: %d") % len(b.missing), "\n".join(b.missing))


# ---------------------------------------------------------------- restoring
def _reason(e):
    text, damaged = str(e), "damaged file: "
    return _("damaged file: %s") % text[len(damaged):] if text.startswith(damaged) else _(text)


def _local_time(text):
    try:
        t = time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return "?"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(calendar.timegm(t)))


def restore(app):
    title = _("Restore from a backup")
    path = app.ui.file_dialog(title, getattr(app, "save_dir", None) or os.path.expanduser("~"),
                              accept=lambda n: n.lower().endswith(".zip"))
    if not path:
        return
    try:
        archive = backup.Archive(path)
    except (backup.BackupError, OSError) as e:
        app.ui.message(title, "%s\n%s" % (path, _reason(e)), error=True)
        return
    try:
        _restore(app, title, archive)
    except backup.BackupError as e:
        app.ui.message(title, "%s\n%s" % (path, _reason(e)), error=True)
    finally:
        archive.close()


def _restore(app, title, archive):
    text = _("Made: %s\nBooks: %d, with files: %d\n\nThe cards of the library as it is now (%d) will be replaced with "
             "those of the backup. The present cards are saved first, so that you can come back. No book file is "
             "deleted.") % (_local_time(archive.created), archive.books, len(archive.files), len(app.all))
    buttons = [(_("&Cancel"), None), (_("&Library only"), "library"), (_("With the &settings"), "all")]
    if archive.extras:
        text += "\n\n" + _("With the settings come plugins: %s. They are programs; take them only from a backup of "
                           "your own.") % ", ".join(archive.extras)
    what = app.ui.confirm(title, text, buttons)
    if what is None:
        return
    r = backup.Restore(app.lib, archive, app.cfg, what == "all")
    if not _enough_space(app, title, r.root, r.needed()):
        return
    if not run_steps(app, title, r.run(), _("Stop? The library stays as it was.")):
        app.message(_("Nothing was changed"))
        return
    try:
        r.finish()
    finally:
        app.marks.clear()
        app.set_query("")
        if r.settings:
            app.apply_settings(r.settings)
        app.reload()
    lines = [_("The library is restored."), "", _("Books: %d") % r.books,
             _("Files taken out of the backup: %d") % len(r.written)]
    if r.written:
        lines.append(_("Book folder: %s") % r.root)
    if r.missing:
        lines.append(_("Books without a file: %d") % len(r.missing))
    lines += ["", _("What was before is saved in the file:\n%s") % r.saved]
    if what == "all" and archive.extras:
        lines += ["", _("Plugins start working after you start the program again.")]
    app.ui.message(title, "\n".join(lines))
