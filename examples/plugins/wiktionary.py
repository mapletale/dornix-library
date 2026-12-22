"""Definitions of words from Wiktionary, for books in English. It needs the internet."""

import re
from urllib.parse import quote

NAME = "Wiktionary"
VERSION = "1.0"


def setup(api):
    def look_up(word, lang):
        if not re.match(r"[A-Za-z' -]+$", word):
            return []
        try:
            answer = api.fetch.json("https://en.wiktionary.org/api/rest_v1/page/definition/" + quote(word.lower()))
        except api.NotFound:
            return []
        lines = []
        for part in answer.get("en") or []:
            lines.append(part["partOfSpeech"])
            for d in part["definitions"]:
                text = re.sub(r"<[^>]+>", "", d["definition"]).strip()
                if text:
                    lines.append("  - " + text)
        return [(word, "\n".join(lines))]

    api.add_dictionary(look_up)
