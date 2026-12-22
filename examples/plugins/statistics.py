"""How much of the library is read, and which authors and languages it consists of."""

NAME = "Statistics"
VERSION = "1.0"


def setup(api):
    def show(chosen):
        books = api.library.books()
        lines = ["Books: %d" % len(books)]
        for status in ("finished", "reading", "paused", "new"):
            lines.append("  %-9s %d" % (status, sum(b["status"] == status for b in books)))
        for title, values in (("Authors", [a for b in books for a in b["authors"]]),
                              ("Languages", [b["lang"] or "unknown" for b in books])):
            lines += ["", "## " + title]
            count = {v: values.count(v) for v in set(values)}
            for v in sorted(count, key=lambda v: (-count[v], v))[:15]:
                lines.append("%5d  %s" % (count[v], v))
        api.ui.show("Statistics", "\n".join(lines))

    api.add_command("Statistics of the library", show, key="F11")
