# Dornix Library (dorli)

[![tests](https://github.com/mapletale/dornix-library/actions/workflows/tests.yml/badge.svg)](https://github.com/mapletale/dornix-library/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A book library and reader for the terminal. It scans your folders, keeps an editable card
for every book and opens the book for reading, one page or a two-page spread.
Tags, virtual libraries and a search language work much like in calibre, and calibre's own library
folders are understood. It works offline, looks for facts online only when you ask, and never
changes your book files. The whole library with the books goes into one backup file.

![The list of books](docs/list.png)

## Installation

```sh
pipx install --force git+https://github.com/mapletale/dornix-library.git
```

The same command updates the program to the latest version. Start it with:

```sh
dorli                    # the library
dorli book.epub          # add a book and open it
dorli ~/Books            # add a folder and scan it
```

`dorlib` starts it too.

Python 3.8 or newer; Linux, macOS, Windows. The only dependency is `windows-curses`, and only
on Windows.

## What it can do

- **Formats:** FB2, FB2.ZIP, EPUB, DOCX, ODT, HTML, Markdown, TXT, and ZIP archives with several
  books. Old Russian texts in Windows-1251, KOI8-R and CP866 are recognized automatically.
- **PDF, MOBI, AZW3, RTF, DOC, DJVU, CBZ, CBR, CHM** get a card too. They cannot be read in the terminal
  yet: Enter opens them in the system's own program.
- **Facts from the books:** title, authors, series, year, publisher, ISBN, genres, annotation, cover. In a calibre
  library the facts, tags and ratings come from `metadata.opf`.
- **Facts from the internet** (Ctrl+D): Open Library, FantLab, Google Books and plugins. You see the old and the new value and choose what to save.
- **The opinion of an AI**, without an account or a key: Ctrl+P copies the facts about the book with a ready request,
  you paste it into any AI chat, copy the answer and press Ctrl+V. The score, how well known the book is, the suitable age,
  strong and weak points, what to read next and tags go into the card, after you have seen them and chosen what to save.
  The program itself sends nothing; your tags, notes and ratings are not in the request. The opinion is kept apart from
  your own rating. Then `ai:>=8 age:<=12` finds good books for a child.
- **Tags** (Ctrl+T) for one or many books at once; rename, join and delete them in the whole library.
- **Virtual libraries** (Ctrl+L): a saved search, for example `tag:sf OR tag:fantasy`, that works as a library of
  its own.
- **Panels:** tags, genres, authors, series and more on the left (from 100 columns, or press Tab), the selected book
  on the right (from 130 columns): its tags are always in sight, the description scrolls, and a button opens the card.
- **Every value is a filter:** click a tag, an author, a genre, a series, a year, a publisher, a rating or the score of the
  AI, in the panels or in the card, and only such books stay on the list. The keyboard does the same: Tab and the arrows
  in the panels, F in the card. Esc shows all the books again.
- **Scanning** of folders with subfolders. The next scan reads only new and changed files.
  Damaged files do not stop it: they are listed at the end. DRM-protected books are listed with a
  `!` mark; the protection is not circumvented.
- **Large libraries:** tens of thousands of books are fine. With 50,000 books the program starts in about a second and
  filters as you type. An archive may be larger than the memory: one book of it is read at a time. Long work shows a bar
  and stops with Esc; if the program was closed in the middle, the next scan goes on from there.
- **The list** with author, title, series, format, percent read, status and rating. Type to filter,
  press F5 or click a column title to sort.
- **Search language:** `tolstoy war`, `"war and peace"`, `tag:history`, `rating:>=4`, `year:1860..1870`,
  `-status:finished`, `tag:none`, `tag:sf OR tag:fantasy`, brackets.
- **The card:** title, authors, series, year, language, publisher, ISBN, genres, annotation, tags,
  rating, status, personal note. Your corrections are stored apart from the data of the file and
  survive every scan. Mark several books to edit them at once. It takes one, two or three columns, depending on the
  width of the window, with the whole annotation and the whole opinion of the AI.
- **Reading:** contents, search, go to page or percent, justified lines, page width. The place is
  remembered as a position in the text, so it survives any window size.
- **Highlights** in six colors and **comments** on the selected text, on a paragraph or on the whole book; bookmarks
  with names. Enter shows the cursor, Shift+arrows or the mouse select. The notes stay at the same words whatever the
  window size is, and find their words again in a new version of the book.
- **The list of notes** of a book (Ctrl+N, or L while reading) and of the whole library, with a filter by word, kind
  and color; saved as Markdown with F2. Searching for books by notes: `notes:any`, `comment:word`.
- **Translation:** T translates the word at the cursor or the selected text in a small window next to it. The dictionaries
  work offline: download free ones from [FreeDict](https://freedict.org) in Library, Dictionaries, or add your own in the
  StarDict, DSL or dictd format. Forms of English, Russian and French words lead to the base word: *went* - *go*.
- **Plugins** add sources of facts, dictionaries, commands, book formats and formats for saving notes. They are
  installed, set up and switched off inside the program, and a faulty one does not stop it.
  [How to use and write them](docs/plugins.md), [ready examples](examples/plugins).
- **Footnotes** open in a window (F), and U returns to the place before any jump.
- **A book with its notes in one file:** Book, Pack with the notes makes a `.dlbook`. Added to a library on another
  computer, it brings the card, the notes and the comments along; notes that are already there are kept.
- **The book folder:** new books are copied into one folder of the library (`Dornix Library` in your home folder, or any
  other), sorted by author. When the copies are checked, the program offers to delete the originals. Files in a calibre
  library and in archives with other files are never offered. You can refuse, and books stay where they are.
- **Backup:** Library, Back up puts the books, cards, notes, virtual libraries, dictionaries, plugins and settings into one
  ZIP file and reads it back to check it. Library, Restore from a backup brings everything back, here or on another computer.
- **Files that move:** a book is recognized by the SHA-256 of its contents. Moved and renamed files
  keep their cards; identical files are shown once; a missing file is marked, and its card stays.
- **Languages:** English, Russian and French (View, Language).

![Reading](docs/reader.png)

![Books are copied, the originals can go](docs/originals.png)

![Translation of a word](docs/translation.png)

![Highlights and comments](docs/notes.png)

![The list of notes](docs/noteslist.png)

![The card](docs/card.png)

![Facts from the internet](docs/online.png)

![The opinion of an AI](docs/ai.png)

![Plugins](docs/plugins.png)

## Keys

| Key | In the list | Key | In a book |
| --- | --- | --- | --- |
| Enter | read | Right, Space, PgDn | next page |
| letters | filter; Esc clears | Left, Backspace, PgUp | previous page |
| F2 | scan folders | Tab | contents |
| F3 | add a book | / and N | find, find next |
| F4 | card | G | go to page or percent |
| F5 | sort | J | justify |
| F6, F7 | status, rating | + and - | page width |
| F8 | remove from the library | 1, 2, 0 | one page, two pages, automatic |
| F9 | continue reading | Esc | back to the list |
| Ins, Ctrl+A | mark | | |
| Ctrl+T | tags | | |
| Ctrl+L | virtual libraries | | |
| Ctrl+D | find facts online | | |
| Ctrl+P, Ctrl+V | ask an AI chat, take its answer | | |
| Tab | to the left panel, the right panel and back | | |
| Ctrl+N | notes of the book | | |
| F10, Alt+X | menu, exit | | |

In a book: Enter - the cursor; then Shift+arrows - select, 1-6 - highlight in a color, C - comment, T - translate,
Del - remove, Y - copy with the author and title, Enter - open the footnote or a menu. Without the cursor: T - translate
a word you type, B - bookmark, L - all notes, F - footnotes of the page, U - back.

F1 shows the full list.

## Where the data is

| | Linux, macOS | Windows |
| --- | --- | --- |
| Library | `~/.local/share/dorlib` | `%APPDATA%\dorlib\library` |
| Settings | `~/.config/dorlib` | `%APPDATA%\dorlib` |

Set `DORLIB_DATA` to keep the library in another folder. Each book has one JSON file in `books/`:
that is all you need to synchronize the cards; highlights, comments and bookmarks are in it too. `index.sqlite` is only a fast index of these files; it
can be deleted at any time and is built again. A card with a mistake does not stop the program: wrong values are left
out, and cards that cannot be read at all are listed in Help, About. Only one window can have the library open; a second
one says so and closes. The program can be stopped at any moment without harm to the cards. Virtual libraries are in `library.json`.

"Remove from the library" keeps the file on the disk, and the card can be returned from
Library, Removed books. Files are deleted only after a question: by Book, Delete the file from disk, and after new books
are copied into the book folder.

The library's own copies of books are in `Dornix Library` in the home folder, or in `files/` of the library if `DORLIB_DATA`
is set; Library, Book folder changes the place and takes the books along.

A backup is an ordinary ZIP. The books are in `files/`, by author, so they can be taken out without the program; the cards
are in `library/books/`. API keys and the options that a plugin marks as secret are not saved. Restoring replaces the
cards, never deletes a book file, and first saves the present cards in `backups/` of the library. Plugins and
dictionaries that are already installed stay as they are.

A `.dlbook` file is an ordinary ZIP: the untouched file of the book in `book/`, `card.json` with the card and the
notes, the cover, and `dlbook.json` with the version of the format. It does not hold the paths of your files.

Downloaded dictionaries are in `dictionaries/` of the library. Plugins are in `plugins/` next to the settings, and
`plugins.log` there tells what went wrong. `dorli --no-plugins` starts without them.

## Development

```sh
pip install . pytest pytest-xdist pyte pyflakes
python -m pytest -n auto tests
```

The tests drive the program in a real pseudo-terminal (a real console on Windows). They run on
Linux, macOS and Windows for every change. The interface and the book parsers come from
[Dornix Editor](https://github.com/mapletale/dornix-editor).

## License

MIT, see [LICENSE](LICENSE).
