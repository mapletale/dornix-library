# Plugins

A plugin is a Python file that adds something to Dornix Library: a source of facts, a dictionary, a command,
a book format, a format for saving notes. The program has no closed list of these things: its own sources are
registered in the same way as those of plugins.

- [Using plugins](#using-plugins)
- [Writing a plugin](#writing-a-plugin)
- [What a plugin can add](#what-a-plugin-can-add)
- [The library, the windows and other tools](#the-library-the-windows-and-other-tools)
- [When something goes wrong](#when-something-goes-wrong)
- [Built-in sources of facts](#built-in-sources-of-facts)

## Using plugins

Open the menu **Plugins, Manage plugins**. There you can install a plugin from a `.py` or `.zip` file, switch it on
and off, change its settings, see what it adds and what went wrong, load it again, and delete it. Everything takes
effect at once, without a restart.

By hand it is just as simple: put the file into the `plugins` folder next to the settings.
It is `~/.config/dorlib/plugins/` on Linux and macOS, `%APPDATA%\dorlib\plugins\` on Windows.

**A plugin is an ordinary program with all your rights. Install only those you trust.**

Ready plugins, which are also examples, are in [examples/plugins](../examples/plugins):

| File | What it adds |
| --- | --- |
| [statistics.py](../examples/plugins/statistics.py) | a command: what the library consists of and how much is read |
| [my_catalogue.py](../examples/plugins/my_catalogue.py) | a source of facts: your own CSV table |
| [wiktionary.py](../examples/plugins/wiktionary.py) | a dictionary: definitions of English words |
| [org_books.py](../examples/plugins/org_books.py) | a book format: Org files |
| [flash_cards.py](../examples/plugins/flash_cards.py) | a format for notes: a table for Anki |
| [reading_log.py](../examples/plugins/reading_log.py) | events: when and how long you read |

## Writing a plugin

```python
"""Shows the longest title."""

NAME = "Longest title"
VERSION = "1.0"


def setup(api):
    def run(chosen):
        books = api.library.books()
        if not books:
            raise api.Error("The library is empty.")
        api.ui.message("The longest title", max((b["title"] for b in books), key=len))

    api.add_command("The longest title", run, key="F12")
```

Save it as `longest.py`, check it, and install it:

```sh
dorli --check-plugin longest.py
```

The check loads the plugin, prints what it adds, and names the line with the error if there is one.
Its exit code is 0 only if the plugin is fine, so it can be used in tests.

- `setup(api)` is the only thing a plugin must have. It is called once, when the plugin is loaded, and should be
  quick: it only tells what the plugin adds.
- `NAME`, `VERSION`, `AUTHOR`, `DESCRIPTION` and `API` are optional constants. They are read without running the file,
  so they must be plain values. Without a `DESCRIPTION` the first paragraph of the docstring is used.
- The file name is the identity of the plugin: latin letters, digits and `_`. Files that begin with `_` or `.` are
  not plugins.
- A larger plugin is a folder with `__init__.py`; its modules are imported with `from . import other`. For
  installing, pack the folder into a `.zip`.
- Use `api`, not the inner modules of `dorlib`: those change without warning.
- `API = 1` says which version of the API the plugin was written for. The number grows when something is added, and
  what is there keeps working. An older program refuses a plugin that needs a newer API, with a clear message.

After changing the file choose **Load again** in the menu of the plugin.

## What a plugin can add

Every `add_...` may be called several times.

### A command

`api.add_command(title, run, key=None, where="list")`

The command appears in the Plugins menu and, if you ask for a key, works by that key. A key that is already used is
not given; the check and the details of the plugin say so. Keys are written as `"F11"`, `"S-F11"` (Shift),
`"C-k"` (Ctrl), `"M-k"` (Alt); in an open book also single letters.

- `where="list"`: `run(books)` gets the marked books, or the selected one; the list can be empty.
- `where="book"`: the command is in the Enter menu of an open book. `run(page)` gets `page.text` (the selected text or
  the word at the cursor), `page.paragraph`, `page.chapter` (its title) and `page.book`.

### A source of facts

`api.add_source(search, details=None, name=None, needs=None)`

```python
def search(query, fetch):
    """query: {"title": ..., "author": ..., "isbn": ..., "year": ...}; empty if unknown."""
    answer = fetch.json("https://example.org/api/books", {"q": query["title"]})
    return [{"title": b["name"], "authors": [b["writer"]], "year": b["year"], "id": b["id"]} for b in answer["books"]]


def details(facts, fetch):
    """Optional. Called for the one result the user chose."""
    facts["annotation"] = fetch.json("https://example.org/api/books/%s" % facts["id"])["about"]
    return facts
```

Known keys: `title`, `authors` (list), `series`, `number`, `year`, `lang`, `publisher`, `isbn`, `tags` (list),
`annotation`. Only `title` is required; HTML is removed; any other keys are kept for `details()`. The sources are asked
at the same time, each in a thread of its own, so a slow one does not hold up the others.
`needs` names an [option](#settings) without which the source is not asked, for example an API key.

### A dictionary

`api.add_dictionary(look_up, name=None)`

`look_up(word, lang)` returns `[(headword, text), ...]`, or an empty list. `lang` is the language of the book (`"en"`) or
an empty string. It is called in the background and may be slow. All the dictionaries are asked at the same time;
when those on the disk have the word, the plugins get three seconds.

### A book format

`api.add_format(extensions, read, facts=None, cover=None)`

- `read(name, data)` returns the text: `api.book(chapters, title, author)`, where chapters is
  `[(title or None, [paragraph, ...]), ...]`.
- `facts(name, data)` returns a dictionary with the same keys as a source of facts, for the card. Without it the title
  and the author are taken from the file name.
- `cover(name, data)` returns the bytes of a picture, or None.

`data` is the contents of the file as bytes. Such books are found by scanning, also inside ZIP archives, and
everything works in them: reading, highlights, comments, search. After the plugin is installed or updated, the next scan
looks again at the files it did not understand before.

### A format for saving notes

`api.add_export(name, extension, write)`

`write(books)` returns text or bytes. Every book has a list `notes`; see below.

### Events

`api.on(event, function)`

| Event | Arguments | When |
| --- | --- | --- |
| `start` | | the program is on the screen |
| `added` | books | new books were added; one call for a whole scan |
| `opened`, `closed` | book | a book is opened, is closed |
| `note` | book, note | a highlight, a comment or a bookmark was made or changed |
| `exit` | | the program is about to end |

An event handler that fails three times in a row is not called any more until the next start.
Changes made by a plugin do not cause events, so two plugins cannot start an endless exchange.

### Settings

`api.add_option(key, label, default="", secret=False)`

The user changes it in Manage plugins, Settings. The type follows the default value: `True` or `False` makes a switch,
a number accepts only numbers. `secret=True` hides the value on the screen (it is stored as plain text).

`api.settings["key"]` is the current value. You can also store your own data there, anything JSON can hold; it is
saved at once.

## The library, the windows and other tools

They can be used in commands and events, but not in `setup()` and not in functions that run in the background
(`search`, `details`, `look_up`, and what is given to `api.ui.wait`).

A **book** is a dictionary: `id`, `title`, `authors`, `series`, `number`, `year`, `lang`, `publisher`, `isbn`, `genres`,
`annotation`, `tags`, `rating` (0-5), `status` (`new`, `reading`, `finished`, `paused`), `note`, `percent`, `added`,
`opened`, `formats`, `files`, `assessment` (the opinion of an AI kept in the card, a dictionary that is empty if there
is none: `score` 1-10, `fame` 1-5, `age`, `verdict`, `summary`, `similar` and more; any key can be missing; API 2). A **note** has `id`, `kind` (`highlight`, `comment`, `bookmark`), `text`, `comment`,
`color`, `chapter`, `percent`, `created`. They are copies: changing them changes nothing in the library.

| `api.library` | |
| --- | --- |
| `books(query="")` | all the books, or those that match a search such as `"tag:sf rating:>=4"` |
| `get(id)` | one book |
| `notes(id)` | its notes in the order of the text |
| `text(id)` | `[(title of the chapter, [paragraph, ...]), ...]` |
| `change(id, tags=[...], rating=5, ...)` | change the card; a wrong name or type is an error, and nothing is changed |

| `api.ui` | |
| --- | --- |
| `message(title, text, error=False)` | a window with a text |
| `status(text)` | one line at the bottom, which does not stop the user |
| `show(title, text)` | a long text; lines that begin with `## ` are headings |
| `confirm(title, text)` | Yes or No: `True` or `False` |
| `ask(title, label, value="")` | a line of text, or None after Esc |
| `edit(title, text="")` | a text of many lines, or None |
| `choose(title, items)` | the index of the chosen line, or None |
| `open_file(title, extensions=())`, `save_as(title, name)` | a path, or None |
| `wait(title, text, function, *args)` | run something long in the background and return its result; Esc stops the command |

| other | |
| --- | --- |
| `api.fetch(url, params=None)` | bytes from the internet, with a time limit |
| `api.fetch.json(url, params=None)` | the parsed answer |
| `api.data_folder` | a folder for the files of the plugin |
| `api.log(text)` | write a line to `plugins.log`; `print()` goes there too |
| `api.Error` | raise it to show the user a clear text instead of the name of a Python error |
| `api.NetError`, `api.NotFound` | what `fetch` raises; `NotFound` is "no such page" |
| `api.version` | the version of the API |

Long work belongs into `api.ui.wait`:

```python
def run(chosen):
    text = api.ui.wait("My plugin", "Counting words...", count, api.library.text(chosen[0]["id"]))
```

The program needs no other packages, but a plugin may. If one is missing, the user is told how to add it:
`pipx inject dornix-library <package>`.

## When something goes wrong

A plugin cannot spoil the work of the program by mistake:

- An error in a plugin is caught, written to `plugins.log` next to the settings with all the details, and shown to the
  user under the name of the plugin. The program and the other plugins go on.
- A plugin that fails while it is being loaded leaves nothing behind: whatever it had already added is taken out.
- If the program was closed or killed while a plugin was being loaded, the plugin is switched off at the next start.
  Ctrl+C during the start skips a plugin that takes too long.
- `dorli --no-plugins` starts without plugins.
- What a plugin returns is checked. Changes of the library go through the same code as changes made by hand, and the
  files of the books are never touched.

This protects from mistakes, not from bad intentions.

Plugins written for versions 0.2 and 0.3, with `NAME`, `search()` and `details()` but without `setup()`, work
as before.

## Built-in sources of facts

`Ctrl+D` in the list (`F7` in the card) looks for facts about a book on the internet:

| Source | What it is good for | Needs |
| --- | --- | --- |
| [Open Library](https://openlibrary.org) | books in all languages, mostly English | nothing |
| [FantLab](https://fantlab.ru) | science fiction and fantasy in Russian | nothing |
| [Google Books](https://books.google.com) | everything, with annotations | a free API key |

For Google Books create a key in the [Google Cloud Console](https://console.cloud.google.com/)
(enable "Books API", then Credentials, Create credentials, API key) and enter it in
Library, Sources of facts.

Only the title, the author and the ISBN are sent, and only when you search.
