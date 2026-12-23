"""DLBOOK: a book in one file together with its card, notes and cover.

It is an ordinary ZIP archive:

    dlbook.json   {"dlbook": 1, "program": ..., "book": name of the member with the book, "sha256": ...}
    card.json     the card, with bookmarks, highlights and comments; without the folders of its owner
    book/<name>   the file of the book, not changed
    cover.<ext>   if the book has one

Everything read from such a file is checked: it may come from anywhere.
"""

import json
import os
import re
import zipfile

from . import __version__, ai, bookinfo, config, library, notes
from .books import DAMAGED, BookError
from .i18n import N_

EXT = ".dlbook"
VERSION = 1
MAX_JSON = 64 * 1024 * 1024


def is_dlbook(path):
    return path.lower().endswith(EXT)


def write(path, rec, name, data, cover=None, personal=True):
    """personal: also the place in the book, the status and the rating."""
    card = {k: v for k, v in rec.items() if k not in ("files", "added", "opened")}
    if not personal:
        for k in ("position", "status", "rating"):
            card.pop(k, None)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", os.path.basename(name)).encode("utf-8", "replace").decode("utf-8")
    head = {"dlbook": VERSION, "program": "dorli " + __version__, "book": "book/" + name,
            "sha256": library.sha256(data)}
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("dlbook.json", config.dump_json(head))
            z.writestr("card.json", config.dump_json(card))
            z.writestr(head["book"], data)
            if cover:
                z.writestr("cover." + cover[0], cover[1])
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _json(z, name):
    if z.getinfo(name).file_size > MAX_JSON:
        raise BookError(N_("the file is too large"))
    data = json.loads(z.read(name).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(name)
    return data


def member(z):
    """Name of the member with the book. Raises BookError."""
    try:
        head = _json(z, "dlbook.json")
        if not isinstance(head.get("dlbook"), int) or head["dlbook"] > VERSION:
            raise BookError(N_("the file was made by a newer version of Dornix Library"))
        z.getinfo(head["book"])
        return head["book"]
    except DAMAGED + (TypeError,) as e:
        raise BookError("damaged file: %s" % e)


def _strings(v):
    return [x for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def _facts(found):
    out = {}
    for f in bookinfo.FIELDS:
        v = (found or {}).get(f) if isinstance(found, dict) else None
        if f in bookinfo.LISTS:
            if isinstance(v, list):
                out[f] = _strings(v)
        elif isinstance(v, str):
            out[f] = v
    return out


def card(path):
    """The checked card of a DLBOOK file."""
    try:
        with zipfile.ZipFile(path) as z:
            raw = _json(z, "card.json")
    except DAMAGED as e:
        raise BookError("damaged file: %s" % e)
    place = raw.get("position")
    out = {"meta": _facts(raw.get("meta")), "edits": _facts(raw.get("edits")), "tags": _strings(raw.get("tags")),
           "note": raw["note"] if isinstance(raw.get("note"), str) else "",
           "rating": raw["rating"] if raw.get("rating") in (1, 2, 3, 4, 5) else 0,
           "status": raw["status"] if raw.get("status") in library.STATUSES else "new", "position": None}
    if isinstance(place, dict) and notes._anchor(place) and isinstance(place.get("percent"), (int, float)):
        out["position"] = dict(notes._anchor(place), percent=place["percent"])
    for kind in ("bookmarks", "highlights"):
        out[kind] = notes.checked(raw.get(kind), kind)
    out["assessment"] = ai.checked(raw.get("assessment"))
    return out


def join(rec, card, fresh):
    """Add a card from a DLBOOK file to a record. fresh: the book was not in the library before.

    What the user already has stays; notes of both sides are kept."""
    if fresh:
        rec["meta"].update(card["meta"])
        rec["edits"].update(card["edits"])
        rec["status"] = card["status"]
    else:
        for f, v in card["edits"].items():
            if v and not library.value(rec, f):
                rec["edits"][f] = v
    rec["tags"] = list(dict.fromkeys(rec["tags"] + card["tags"]))
    rec["rating"] = rec["rating"] or card["rating"]
    rec["position"] = rec["position"] or card["position"]
    if card["assessment"] and not rec.get("assessment"):
        rec["assessment"] = card["assessment"]
    mine, theirs = (rec.get("note") or "").strip(), card["note"].strip()
    if theirs and theirs not in mine:
        rec["note"] = mine + "\n\n" + theirs if mine else theirs
    for kind in ("bookmarks", "highlights"):
        rec[kind] = notes.merge(rec.get(kind) or [], card[kind])
