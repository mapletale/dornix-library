"""Places in a book that survive changes of the layout, and mostly of the text too.

A place is stored as chapter, paragraph and character positions in the source text,
together with the quote and a little text around it. If the text moved (a new version
of the file or of the parser), the place is found again by the quote.

Paragraph (block) -1 is the title of the chapter; chapter -1 is the title page.
"""

from .books import PARSER_VERSION

QUOTE = 60          # characters of the quote kept for a reading place
CONTEXT = 32        # characters kept before and after the quote


def block_text(book, ci, bi):
    """Source text of a paragraph, or None if there is no such place."""
    if not 0 <= ci < len(book.chapters):
        return None
    ch = book.chapters[ci]
    if bi == -1:
        return ch.title or ""
    return ch.blocks[bi][1] if 0 <= bi < len(ch.blocks) else None


def make(book, ci, bi, start, end=None):
    """Describe the text from start to end (or a short quote) of one paragraph."""
    text = block_text(book, ci, bi)
    a = {"chapter": ci, "block": bi, "start": start, "parser": PARSER_VERSION}
    if text is None:
        return a
    if end is None:
        end = min(len(text), start + QUOTE)
    a.update(end=end, exact=text[start:end], prefix=text[max(0, start - CONTEXT):start],
             suffix=text[end:end + CONTEXT])
    return a


def blocks(book):
    """(chapter, block, text) of the whole book in order, chapter titles included."""
    for ci, ch in enumerate(book.chapters):
        if ch.title:
            yield ci, -1, ch.title
        for bi, (_kind, text) in enumerate(ch.blocks):
            yield ci, bi, text


def resolve(book, a):
    """(chapter, block, start) of a stored place in the book as it is now, or None."""
    try:
        ci, bi, start = int(a["chapter"]), int(a["block"]), int(a["start"])
    except (KeyError, TypeError, ValueError):
        return None
    if ci == -1:
        return ci, bi, start
    quote = a.get("exact") or ""
    text = block_text(book, ci, bi)
    if text is not None and 0 <= start <= len(text) and text.startswith(quote, start) and (
            quote or a.get("parser") == PARSER_VERSION):
        return ci, bi, start
    if not quote:
        return None
    prefix, suffix = a.get("prefix") or "", a.get("suffix") or ""
    best, best_rank = None, None
    for c, b, t in blocks(book):
        i = t.find(quote)
        while i >= 0:
            same = _common(prefix[::-1], t[max(0, i - len(prefix)):i][::-1]) + \
                _common(suffix, t[i + len(quote):i + len(quote) + len(suffix)])
            rank = (same, -abs(c - ci), -abs(b - bi), -abs(i - start))
            if best_rank is None or rank > best_rank:
                best, best_rank = (c, b, i), rank
            i = t.find(quote, i + 1)
    return best


def _common(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n
