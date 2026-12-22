"""Reads Org files (.org): every heading of the first level is a chapter."""

import re

NAME = "Org files"
VERSION = "1.0"


def setup(api):
    def parse(data):
        facts, chapters, lines = {}, [(None, [])], []

        def paragraph():
            if lines:
                chapters[-1][1].append(" ".join(lines))
                lines.clear()
        for line in data.decode("utf-8", "replace").splitlines():
            key = re.match(r"#\+(\w+):\s*(.*)", line)
            if key:
                facts[key.group(1).lower()] = key.group(2)
            elif line.startswith("* "):
                paragraph()
                chapters.append((line[2:].strip(), []))
            elif line.strip():
                lines.append(line.lstrip("* ").strip())
            else:
                paragraph()
        paragraph()
        return facts, [c for c in chapters if c[0] or c[1]]

    def read(name, data):
        facts, chapters = parse(data)
        return api.book(chapters, facts.get("title", ""), facts.get("author", ""))

    def card(name, data):
        facts, _chapters = parse(data)
        return {"title": facts.get("title"), "authors": facts.get("author"), "year": facts.get("date"),
                "lang": facts.get("language")}

    api.add_format([".org"], read, card)
