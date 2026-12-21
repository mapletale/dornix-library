# Sources of facts and plugins

`Ctrl+D` in the list (`F7` in the card) looks for facts about a book on the internet. Built in are:

| Source | What it is good for | Needs |
| --- | --- | --- |
| [Open Library](https://openlibrary.org) | books in all languages, mostly English | nothing |
| [FantLab](https://fantlab.ru) | science fiction and fantasy in Russian | nothing |
| [Google Books](https://books.google.com) | everything, with annotations | a free API key |

For Google Books create a key in the [Google Cloud Console](https://console.cloud.google.com/)
(enable "Books API", then Credentials, Create credentials, API key) and enter it in
Library, Sources of facts.

Only the title, the author and the ISBN are sent, and only when you search.

## Writing a plugin

A plugin is one Python file in the `plugins` folder next to the settings:
`~/.config/dorlib/plugins/` on Linux and macOS, `%APPDATA%\dorlib\plugins\` on Windows.
It is loaded at the next search and can be switched off in Library, Sources of facts. A plugin that
fails is listed there with the reason and does not disturb the others.

A plugin is an ordinary program with all your rights: install only those you trust.

```python
NAME = "My catalogue"


def search(query, fetch):
    """query: {"title": ..., "author": ..., "isbn": ..., "year": ...}; empty if unknown."""
    answer = fetch.json("https://example.org/api/books", {"q": query["title"]})
    return [{
        "title": b["name"],
        "authors": [b["writer"]],
        "year": b["year"],
        "id": b["id"],              # any other keys are kept for details()
    } for b in answer["books"]]


def details(facts, fetch):
    """Optional. Called for the one result the user chose."""
    facts["annotation"] = fetch.json("https://example.org/api/books/%s" % facts["id"])["about"]
    return facts
```

- Known keys: `title`, `authors` (list), `series`, `number`, `year`, `lang`, `publisher`, `isbn`,
  `tags` (list), `annotation`. Only `title` is required. HTML is removed.
- `fetch(url, params)` returns bytes, `fetch.json(url, params)` a parsed answer. Both have a time limit.
- A plugin does not have to use the internet: it can read a local database just as well, for example
  with the `sqlite3` module.
