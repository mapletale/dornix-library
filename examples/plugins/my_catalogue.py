"""Facts about books from your own table: a CSV file with the columns title, author, year, publisher, tags."""

import csv

NAME = "My catalogue"
VERSION = "1.0"


def setup(api):
    api.add_option("file", "CSV file")

    def search(query, fetch):
        words = query["title"].lower().split()
        found = []
        with open(api.settings["file"], encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if all(w in row["title"].lower() for w in words):
                    found.append({"title": row["title"], "authors": [row.get("author")], "year": row.get("year"),
                                  "publisher": row.get("publisher"), "tags": (row.get("tags") or "").split(";")})
        return found

    api.add_source(search, needs="file")        # not asked until the user has named the file
