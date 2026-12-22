"""Save highlights and comments as a table for Anki and other programs with flash cards."""

NAME = "Flash cards"
VERSION = "1.0"


def setup(api):
    def write(books):
        lines = []
        for book in books:
            for note in book["notes"]:
                if note["kind"] != "bookmark":
                    source = "%s, %s" % (", ".join(book["authors"]), book["title"])
                    lines.append("\t".join(" ".join(x.split()) for x in (note["text"], note["comment"], source)))
        return "\n".join(lines) + "\n"

    api.add_export("Flash cards", ".tsv", write)
