"""Interface translation. Source strings are English; Russian and French are tables."""

LANGUAGES = [("en", "English"), ("ru", "Русский"), ("fr", "Français")]

_lang = "en"


def set_language(lang):
    global _lang
    _lang = lang if lang in _TABLES or lang == "en" else "en"


def get_language():
    return _lang


def _(s):
    """Translate a string into the current language."""
    if _lang == "en":
        return s
    return _TABLES[_lang].get(s, s)


def N_(s):
    """Mark a string for translation (translated later, when shown)."""
    return s


RU = {
    'The library has books in this folder, but now it is empty or not there:\n%s\n\nIs its disk connected? Library, Book folder can copy the new books later.': 'В этой папке есть книги библиотеки, но сейчас она пуста или недоступна:\n%s\n\nПодключён ли её диск? Новые книги можно скопировать позже: Библиотека, Папка книг.',
    '&Copy anyway': '&Всё равно копировать',
    'the library is already open in another window; close the program there first': 'библиотека уже открыта в другом окне; сначала закройте программу там',
    'Facts from the file again': 'Сведения из файла заново',
    'Stop? What is already changed stays changed.': 'Остановить? Что уже изменено, останется изменённым.',
    'another copy of the program is busy with the library; wait until it has finished and try again': 'с библиотекой сейчас работает другая копия программы; подождите, пока она закончит, и повторите',
    'Changing the cards': 'Изменение карточек',
    'Cards that cannot be read: %d. Help, About lists them': 'Карточек, которые не читаются: %d. Список: Справка, О программе',
    'and %d more': 'и ещё %d',
    '* edited by you': '* изменено вами',
    'Answer': 'Ответ',
    'As in the file': 'Как в файле',
    'Ask AI': 'Спросить ИИ',
    'Back': 'Назад',
    'Books': 'Книги',
    'Difficulty': 'Сложность',
    'Edit': 'Изменить',
    'Enter - write it, F7 - look for it online': 'Enter - написать, F7 - найти в сети',
    'Fame': 'Известность',
    'Filter': 'Фильтр',
    'More tags are in the card': 'Остальные теги в карточке',
    'My notes': 'Мои пометки',
    'No tags yet: Ctrl+T': 'Тегов пока нет: Ctrl+T',
    'Online': 'В сети',
    'Open the card': 'Открыть карточку',
    'Read it': 'Читать',
    'Score': 'Оценка',
    'Show the books with': 'Показать книги, где',
    'The book': 'Книга',
    '1. Paste it into any AI chat.': '1. Вставьте его в любой чат с ИИ.',
    '2. Copy the whole answer.': '2. Скопируйте ответ целиком.',
    '3. Come back and press Ctrl+V, here or later in the list of books.':
        '3. Вернитесь и нажмите Ctrl+V здесь или позже в списке книг.',
    'AI opinion': 'Мнение ИИ',
    'About the book': 'О книге',
    'Age': 'Возраст',
    'Ask an A&I: copy the request': 'С&просить ИИ: скопировать запрос',
    'Ask an AI about the book': 'Спросить ИИ о книге',
    'Assessment: %s': 'Отзыв: %s',
    'Copy the whole answer of the AI and press Ctrl+V here.': 'Скопируйте ответ ИИ целиком и нажмите здесь Ctrl+V.',
    'Ctrl+V - take the answer   Esc - back': 'Ctrl+V - взять ответ   Esc - назад',
    'Ctrl+V - take the answer   F2 - save the request   Esc - later':
        'Ctrl+V - взять ответ   F2 - сохранить запрос   Esc - позже',
    'Enter - choose what to save, Esc - do not save': 'Enter - выбрать, что сохранить, Esc - не сохранять',
    'Enter - copy a request for an AI chat': 'Enter - скопировать запрос для чата с ИИ',
    'Esc - back': 'Esc - назад',
    'First published: %s': 'Первое издание: %s',
    'Genres: %s': 'Жанры: %s',
    'How well known it is': 'Насколько известна',
    'In short': 'Коротко',
    'One request can hold up to %d books: with more, the answers get poor. Mark fewer books.':
        'В одном запросе может быть до %d книг: если больше, ответы получаются слабыми. Отметьте меньше книг.',
    'Original title: %s': 'Название в оригинале: %s',
    'Remove the opinion of the AI from the card?': 'Убрать мнение ИИ из карточки?',
    'Score of the AI': 'Оценка ИИ',
    'Score: %d of 10': 'Оценка: %d из 10',
    'Series: %s': 'Серия: %s',
    'Strong points': 'Сильные стороны',
    'Tag': 'Тег',
    'Tags: %s': 'Теги: %s',
    'Take the &answer of the AI...': '&Вставить ответ ИИ...',
    'The AI %s.': 'ИИ %s.',
    'The AI calls this book: %s': 'ИИ называет эту книгу так: %s',
    'The AI has not said anything about this book.': 'ИИ ничего не сказал об этой книге.',
    'The answer is about the book:\n%s\n\nSelect its line in the list and paste the answer again.':
        'Ответ о книге:\n%s\n\nВыберите её в списке и вставьте ответ ещё раз.',
    'The answer is about the book:\n%s\n\nThe selected book is:\n%s\n\nIs it the same book?':
        'Ответ о книге:\n%s\n\nВыбрана книга:\n%s\n\nЭто одна и та же книга?',
    'The answer of the AI': 'Ответ ИИ',
    'The answer was about another book. It is saved in its card.':
        'Ответ был о другой книге. Он сохранён в её карточке.',
    'The clipboard is empty or cannot be read here. Paste with the keys of your terminal, usually Ctrl+Shift+V or Cmd+V.':
        'Буфер обмена пуст или недоступен. Вставьте клавишами вашего терминала, обычно Ctrl+Shift+V или Cmd+V.',
    'The clipboard is not available here. F2 saves the request to a file: copy it from there.':
        'Буфер обмена здесь недоступен. F2 сохранит запрос в файл: скопируйте его оттуда.',
    'The end of the answer is missing. Here is what has arrived.': 'У ответа нет конца. Показано то, что пришло.',
    'The request is copied.': 'Запрос скопирован.',
    'There is no assessment in this text. Copy the whole answer of the AI, from the first { to the last }.':
        'В этом тексте нет отзыва о книге. Скопируйте ответ ИИ целиком, от первой { до последней }.',
    'This is the opinion of an AI, it can be wrong.': 'Это мнение ИИ, он может ошибаться.',
    'This is the request itself. Paste it into an AI chat first, then copy its answer.':
        'Это сам запрос. Сначала вставьте его в чат с ИИ, а потом скопируйте ответ.',
    'Weak points': 'Слабые стороны',
    'What it is about': 'О чём она',
    'What to read next': 'Что почитать ещё',
    'Who had better skip it': 'Кому не стоит читать',
    'Who will like it': 'Кому понравится',
    'age %d+': 'возраст %d+',
    'does not know the book: this is a guess': 'не знает эту книгу: это догадка',
    'easy to read': 'читается легко',
    'famous': 'знаменитая',
    'hard to read': 'читается трудно',
    'known to fans of the genre': 'известна любителям жанра',
    'knows a little about the book': 'мало знает об этой книге',
    'knows the book well': 'хорошо знает эту книгу',
    'little known': 'малоизвестная',
    'of medium difficulty': 'средней сложности',
    'request to an AI': 'запрос к ИИ',
    'well known': 'известная',
    'world classic': 'мировая классика',
    'yes': 'есть',
    'no answer': 'нет ответа',
    'The annotation did not arrive: %s': 'Аннотация не пришла: %s',
    '%s is opened in another program':
        '%s открыта в другой программе',
    '&Book panel':
        'Панель &книги',
    '&Change':
        '&Изменить',
    '&Delete':
        '&Удалить',
    '&Delete the tag':
        '&Удалить тег',
    '&Rename':
        '&Переименовать',
    '&Tags of the library...':
        '&Теги библиотеки...',
    '&Tags panel':
        'Панель &тегов',
    '&Virtual libraries...':
        '&Виртуальные библиотеки...',
    '(needs a free key)':
        '(нужен бесплатный ключ)',
    'API key (made for free in Google Cloud Console):':
        'Ключ API (бесплатно создаётся в Google Cloud Console):',
    'All books':
        'Все книги',
    'Asking: %s':
        'Запрос: %s',
    'Book %d of %d':
        'Книга %d из %d',
    'Books of this type cannot be read here yet, and no other program was found to open them. The file:\n%s':
        'Книги этого типа здесь пока нельзя читать, а другая программа для них не найдена. Файл:\n%s',
    'Books that match the search (F1 on the list explains):':
        'Книги, подходящие под запрос (правила - F1 в списке):',
    'Books with any of the tags':
        'Книги с любым из тегов',
    'Books with this tag: %d':
        'Книг с этим тегом: %d',
    'Change or delete':
        'Изменить или удалить',
    'Change or delete...':
        'Изменить или удалить...',
    'Change the search...':
        'Изменить запрос...',
    'Changed cards: %d':
        'Изменено карточек: %d',
    'Enter - look closer, Esc - back':
        'Enter - подробнее, Esc - назад',
    'Enter - on/off or save, Esc - back':
        'Enter - отметить или сохранить, Esc - назад',
    'Enter - on/off, letters - filter, Esc - done':
        'Enter - отметить, буквы - фильтр, Esc - готово',
    'Enter - open, Esc - back':
        'Enter - открыть, Esc - назад',
    'Enter - rename or remove, Esc - back':
        'Enter - переименовать или удалить, Esc - назад',
    'Facts &from the file again':
        'Св&едения из файла заново',
    'Find facts &online...':
        '&Найти сведения в сети...',
    'Find facts online':
        'Поиск сведений в сети',
    'Formats':
        'Форматы',
    'Languages':
        'Языки',
    'Leave this book as it is':
        'Оставить эту книгу как есть',
    'New from a search...':
        'Новая по запросу...',
    'New from tags...':
        'Новая по тегам...',
    'New name (a name that exists joins the two tags):':
        'Новое имя (имя другого тега объединит их):',
    'New: %s':
        'Новый: %s',
    'Nothing was found':
        'Ничего не найдено',
    'Read again: %d of %d':
        'Прочитано заново: %d из %d',
    'Reading: %d of %d':
        'Чтение: %d из %d',
    'S&ources of facts...':
        '&Источники сведений...',
    'Save the marked fields':
        'Сохранить отмеченные поля',
    'Sources of facts':
        'Источники сведений',
    'Ta&gs...':
        '&Теги...',
    'Tags of the library':
        'Теги библиотеки',
    'Tags: %d books':
        'Теги: книг - %d',
    'The card already has all of this.':
        'В карточке всё это уже есть.',
    'The panel is shown when the window has at least %d columns':
        'Панель видна, когда в окне не меньше %d столбцов',
    'The title, the author and the ISBN of the book will be sent to: %s. Nothing else is sent, and only when you search. Continue?':
        'Название, автор и ISBN книги будут отправлены в: %s. Больше ничего не отправляется, и только когда вы ищете. Продолжить?',
    'There are no tags yet. Ctrl+T adds them to a book.':
        'Тегов пока нет. Добавить их книге: Ctrl+T.',
    'There is already a virtual library with this name. Replace it?':
        'Виртуальная библиотека с таким именем уже есть. Заменить её?',
    'This virtual library is empty.':
        'Эта виртуальная библиотека пуста.',
    'Type a new tag or a part of a name. Enter - on/off, Esc - done':
        'Введите новый тег или часть имени. Enter - отметить, Esc - готово',
    'Virtual libraries':
        'Виртуальные библиотеки',
    'Virtual library':
        'Виртуальная библиотека',
    'nothing was found':
        'ничего не найдено',
    'now: %s':
        'сейчас: %s',
    'the answer cannot be understood':
        'непонятный ответ',
    'the contents do not match the file type':
        'содержимое не соответствует типу файла',
    'too many requests, try again later':
        'слишком много запросов, попробуйте позже',
    'Book card': 'Карточка книги',
    'Sort by': 'Сортировать по',
    '  (without text files)': '  (без текстовых файлов)',
    ' %d of %d ': ' %d из %d ',
    ' Marked: %d ': ' Отмечено: %d ',
    ' Page %s of %d  %d%% ': ' Страница %s из %d  %d%% ',
    '%d of %d, new books: %d': '%d из %d, новых книг: %d',
    '%s\n\n%s\n\nThe file will be deleted for good. Delete it?':
        '%s\n\n%s\n\nФайл будет удалён навсегда. Удалить?',
    '%s\n\nThe file stays on the disk. The card can be returned: Library, Removed books.':
        '%s\n\nФайл останется на диске. Карточку можно вернуть: Библиотека, Убранные книги.',
    '%s\n%s\n\nIs it a new version of the same book? Its card and the place in it will be kept.':
        '%s\n%s\n\nЭто новая версия той же книги? Её карточка и место чтения сохранятся.',
    '%s\nTake text files too (TXT, HTML, Markdown)? Answer No if the folder has many files that are not books.':
        '%s\nБрать и текстовые файлы (TXT, HTML, Markdown)? Ответьте «Нет», если в папке много файлов, которые не книги.',
    '%s (separate with a semicolon):': '%s (через точку с запятой):',
    '&About': '&О программе',
    '&Add a book...': '&Добавить книгу...',
    '&Another book': '&Другая книга',
    '&Book': '&Книга',
    '&Cancel': '&Отмена',
    '&Card...': '&Карточка...',
    '&Color theme...': '&Цветовая тема...',
    '&Continue reading...': '&Продолжить чтение...',
    '&Delete the file from disk...': '&Удалить файл с диска...',
    '&Folders...': '&Папки...',
    '&Function key bar': 'Строка &функциональных клавиш',
    '&Help': '&Справка',
    '&Keys and commands': '&Клавиши и команды',
    '&Language...': '&Язык / Language...',
    '&Later': '&Позже',
    '&Library': '&Библиотека',
    '&Mark': '&Отметить',
    '&Mouse': '&Мышь',
    '&No': '&Нет',
    '&Read': '&Читать',
    '&Removed books...': '&Убранные книги...',
    '&Reverse the order': 'О&братный порядок',
    '&Same book': '&Та же книга',
    '&Scan folders': '&Сканировать папки',
    '&Sort...': '&Сортировка...',
    '&Status...': '&Статус...',
    '&Stop scanning it': '&Не сканировать её',
    '&Text files on/off': '&Текстовые файлы вкл/выкл',
    '&Unmark all': 'С&нять отметки',
    '&View': '&Вид',
    '&Where is the file...': '&Где файл...',
    '&Yes': '&Да',
    '(all: %d) ': '(всего: %d) ',
    '. (choose this folder)': '. (выбрать эту папку)',
    '<DIR>': '<ПАПКА>',
    '<UP>': '<ВВЕРХ>',
    '<different>': '<разные>',
    'About': 'О программе',
    'Add': 'Добав.',
    'Add a book': 'Добавить книгу',
    'Add a folder...': 'Добавить папку...',
    'Added: %d': 'Добавлено: %d',
    'Adding...': 'Добавляю...',
    'Annotation': 'Аннотация',
    'Author': 'Автор',
    'Authors': 'Авторы',
    'Books without a file: %d': 'Книг без файла: %d',
    'Books: %d': 'Книг: %d',
    'Building the list of books: %d of %d': 'Строю список книг: %d из %d',
    'Cannot open the book:\n%s\n%s': 'Не удалось открыть книгу:\n%s\n%s',
    'Card': 'Карт.',
    'Card files that cannot be read (they are left as they are):':
        'Файлы карточек, которые не читаются (они не тронуты):',
    'Card: %d books': 'Карточка: книг %d',
    'Classic (Lexicon)': 'Классическая (Лексикон)',
    'Clear this field in %d books?': 'Очистить это поле у книг: %d?',
    'Color theme': 'Цветовая тема',
    'Contents': 'Оглавление',
    'Continue reading': 'Продолжить чтение',
    'Could not be read: %d': 'Не удалось прочитать: %d',
    'Could not be read: %d (the list is next)': 'Не удалось прочитать: %d (список дальше)',
    'Cover': 'Обложка',
    'Date added': 'Дата добавления',
    'Delete the file from disk': 'Удалить файл с диска',
    'Discard the changes?': 'Отбросить изменения?',
    'Dornix Library - a console book library and reader.':
        'Dornix Library: консольная библиотека и чтение книг.',
    'E&xit': 'В&ыход',
    'Enter - OK   Esc - cancel   Tab - next field':
        'Enter - OK   Esc - отмена   Tab - следующее поле',
    'Enter - change, Esc - back': 'Enter - изменить, Esc - назад',
    'Enter - go to chapter, Esc - back': 'Enter - перейти к главе, Esc - назад',
    'Enter - open  Backspace - up  Esc - cancel  ~ - home':
        'Enter - открыть  Backspace - вверх  Esc - отмена  ~ - домой',
    'Enter - read, Esc - back': 'Enter - читать, Esc - назад',
    'Enter - return to the library': 'Enter - вернуть в библиотеку',
    'Error': 'Ошибка',
    'Esc - stop': 'Esc - остановить',
    'F10 - menu, F1 - help': 'F10 - меню, F1 - справка',
    'F2 - choose a folder with books and scan it':
        'F2 - выбрать папку с книгами и просканировать её',
    'F2 - save   Esc - cancel   Enter - new line':
        'F2 - сохранить   Esc - отмена   Enter - новая строка',
    'F3 - add one book': 'F3 - добавить одну книгу',
    'File': 'Файл',
    'Files checked: %d': 'Проверено файлов: %d',
    'Filter: ': 'Фильтр: ',
    'Find': 'Поиск',
    'Finished': 'Прочитана',
    'Folder with books': 'Папка с книгами',
    'Folders to scan': 'Папки для сканирования',
    'Format': 'Формат',
    'Genres': 'Жанры',
    'Go to page': 'Перейти к странице',
    'Help': 'Помощь',
    'ISBN': 'ISBN',
    'Key %s is not assigned': 'Клавиша %s не назначена',
    'Keys and commands': 'Клавиши и команды',
    'L&ist': 'Спис&ок',
    'Language': 'Язык',
    'Last opened': 'Последнее чтение',
    'Library: %s': 'Библиотека: %s',
    'Light': 'Светлая',
    'Looking for files...': 'Ищу файлы...',
    'Mark &all on the list': 'Отметить &все в списке',
    'Marked: %d': 'Отмечено: %d',
    'Menu': 'Меню',
    'Missing': 'Нет файла',
    'Modern dark': 'Современная тёмная',
    'Moved, copied or updated: %d': 'Перемещено, скопировано, обновлено: %d',
    'Name:': 'Имя:',
    'New books: %d': 'Новых книг: %d',
    'No program to show pictures was found. The cover is saved to the file:\n%s':
        'Не нашлось программы для показа картинок. Обложка сохранена в файл:\n%s',
    'No rating': 'Без оценки',
    'No. in series': 'Номер в серии',
    'Not found: %s': 'Не найдено: %s',
    'Not started': 'Не начата',
    'Nothing matches the filter. Esc clears it.':
        'Под фильтр ничего не подходит. Esc очистит его.',
    'On hold': 'Отложена',
    'Opening the book...': 'Открываю книгу...',
    'Page (1-%d) or percent (50%%):': 'Страница (1-%d) или процент (50%%):',
    'Percent read': 'Процент прочитанного',
    'Publisher': 'Издательство',
    'Ra&ting...': '&Оценка...',
    'Rating': 'Оценка',
    'Re&move from the library': 'У&брать из библиотеки',
    'Read': 'Чтение',
    'Reading': 'Читаю',
    'Reading mode': 'Режим чтения',
    'Recent': 'Недавн.',
    'Remove': 'Убрать',
    'Remove from the library': 'Убрать из библиотеки',
    'Removed books': 'Убранные книги',
    'Same for a&ll': 'Так для &всех',
    'Scan': 'Скан.',
    'Scan the folders now?': 'Просканировать папки сейчас?',
    'Scanning': 'Сканирование',
    'Scanning finished.': 'Сканирование закончено.',
    'Scanning was stopped.': 'Сканирование остановлено.',
    'Search wrapped to the start of the book': 'Поиск продолжен с начала книги',
    'Series': 'Серия',
    'Settings: %s': 'Настройки: %s',
    'Show co&ver': 'Показать обло&жку',
    'Sort': 'Сорт.',
    'Start typing to filter': 'Начните печатать для фильтра',
    'Status': 'Статус',
    'Stop scanning? The books already found stay in the library.':
        'Остановить сканирование? Уже найденные книги останутся в библиотеке.',
    'Tags': 'Теги',
    'Terminal colors': 'Цвета терминала',
    'Text:': 'Текст:',
    'The book is inside an archive with other books:\n%s':
        'Книга лежит в архиве вместе с другими:\n%s',
    'The books already found stay in the library in any case.':
        'Уже найденные книги в любом случае останутся в библиотеке.',
    'The card cannot be read.': 'Карточка не читается.',
    'The contents of this file are different. Is it a new version of the same book?':
        'Содержимое этого файла другое. Это новая версия той же книги?',
    'The cover is opened in another program': 'Обложка открыта в другой программе',
    'The file has changed': 'Файл изменился',
    'The file is already missing.': 'Файла и так уже нет.',
    'The file is deleted': 'Файл удалён',
    'The file is found': 'Файл найден',
    'The file of this book is missing. Show where it is now?':
        'Файл этой книги пропал. Показать, где он теперь?',
    'The last page. Mark the book as finished?':
        'Последняя страница. Отметить книгу прочитанной?',
    'The library is empty.': 'Библиотека пуста.',
    'The old place was not found in the text; starting from the beginning':
        'Прежнее место в тексте не нашлось; открываю с начала',
    'There are no removed books.': 'Убранных книг нет.',
    'This book has no chapters.': 'В этой книге нет глав.',
    'This book has no cover, or its file is missing.':
        'У этой книги нет обложки или пропал её файл.',
    'This book is already in the library': 'Эта книга уже есть в библиотеке',
    'This book is protected (DRM). The library can keep its card, but cannot open it.':
        'Книга защищена (DRM). Библиотека хранит её карточку, но открыть не может.',
    'This is the file of another book.': 'Это файл другой книги.',
    'Title': 'Название',
    'Where is the file': 'Где файл',
    'Window too small': 'Окно слишком мало',
    'Year': 'Год',
    'You have not opened any books yet.': 'Вы ещё не открывали ни одной книги.',
    '[missing] ': '[нет файла] ',
    'books to add (one book is opened at once) or folders to scan':
        'книги, которые нужно добавить (одна сразу откроется), или папки для сканирования',
    'damaged file: %s': 'файл повреждён: %s',
    'dorli: a terminal is required\n': 'dorli: нужен терминал\n',
    'no book inside the archive': 'в архиве нет книги',
    'no text found': 'текст не найден',
    'not a text file': 'это не текстовый файл',
    'not an EPUB: no package file': 'это не EPUB: нет файла описания',
    'protected (DRM)': 'защищена (DRM)',
    'the file has changed; scan the folder or show where the file is':
        'файл изменился; просканируйте папку или укажите, где файл',
    'the file is too large': 'файл слишком большой',
    'the folder is not available': 'папка недоступна',
    'this format is not supported yet': 'этот формат пока не поддерживается',
    ' Enter go  Tab kind  F2 export  F3 on the book  F4 edit  F6 color  Del delete':
        ' Enter перейти  Tab вид  F2 экспорт  F3 о книге  F4 правка  F6 цвет  Del удалить',
    ' Words selected: %d ': ' Выделено слов: %d ',
    '&Notes and highlights...': '&Заметки и выделения...',
    '&Notes of all the books...': '&Заметки всех книг...',
    '&Pack with the notes (.dlbook)...': 'Уп&аковать с заметками (.dlbook)...',
    '<- -> turn  Enter select  Tab contents  L notes  / find  F1 keys ':
        '<- -> листать  Enter курсор  Tab главы  L заметки  / поиск  F1 клавиши ',
    'Add a comment': 'Добавить комментарий',
    'Address of a site': 'Адрес сайта',
    'All': 'Все',
    'All notes of the book...': 'Все заметки книги...',
    'Another color...': 'Другой цвет...',
    'Bookmark': 'Закладка',
    'Bookmark...': 'Закладка...',
    'Bookmarks': 'Закладки',
    'Color': 'Цвет',
    'Comment': 'Комментарий',
    'Comment on the &book...': 'Комментар&ий к книге...',
    'Comment on the book': 'Комментарий к книге',
    'Comment on the paragraph': 'Комментарий к абзацу',
    'Comment on the paragraph...': 'Комментарий к абзацу...',
    'Comment on the selected text': 'Комментарий к выделенному тексту',
    'Comment on the selected text...': 'Комментарий к выделенному тексту...',
    'Comment on the whole book': 'Комментарий ко всей книге',
    'Comments': 'Комментарии',
    'Copied: %s': 'Скопировано: %s',
    'Copy the text only': 'Копировать только текст',
    'Copy with the author and the title': 'Копировать с автором и названием',
    'Delete the highlight and its comment?': 'Удалить выделение вместе с комментарием?',
    'Delete the note': 'Удалить заметку',
    'Delete this note?': 'Удалить эту заметку?',
    'E&xport the notes...': '&Экспорт заметок...',
    'Edit the comment': 'Изменить комментарий',
    'Enter - choose, Esc - back': 'Enter - выбрать, Esc - назад',
    'Export the notes': 'Экспорт заметок',
    'Footnote %s': 'Сноска %s',
    'Footnotes and links': 'Сноски и ссылки',
    'G - go to it, Esc - close': 'G - перейти к ней, Esc - закрыть',
    'Highlight in another color...': 'Выделить другим цветом...',
    'Highlight: %s': 'Выделить: %s',
    'Highlighted: %s.  C - comment, Del - remove': 'Выделено: %s.  C - комментарий, Del - убрать',
    'In a book: Enter shows the cursor, 1-6 highlight, C comments, B adds a bookmark.':
        'В книге: Enter - курсор, 1-6 - выделить, C - комментарий, B - закладка.',
    'Name (may be left empty):': 'Название (можно оставить пустым):',
    'Notes': 'Заметки',
    'Notes are kept only for books of the library': 'Заметки хранятся только для книг библиотеки',
    'Notes of all the books': 'Заметки всех книг',
    'Notes: %d': 'Заметок: %d',
    'Notes: %s': 'Заметки: %s',
    'On the whole book:': 'Ко всей книге:',
    'Pack with the notes': 'Упаковать с заметками',
    'Remove the bookmark?': 'Убрать закладку?',
    'Save to the file:': 'Сохранить в файл:',
    'Saved: %s': 'Сохранено: %s',
    'Shift+arrows select  1-6 color  C comment  Enter menu ':
        'Shift+стрелки выделить  1-6 цвет  C комментарий  Enter меню ',
    'The bookmark is removed': 'Закладка убрана',
    'The bookmark is saved.  L - all notes': 'Закладка сохранена.  L - все заметки',
    'The clipboard is not available': 'Буфер обмена недоступен',
    'The comment is saved: * in the margin': 'Комментарий сохранён: * на полях',
    'The file already exists. Replace it?\n%s': 'Файл уже существует. Заменить его?\n%s',
    'The file of this book is missing or has changed.': 'Файл этой книги пропал или изменился.',
    'The file will hold the book, the card, the tags and all your notes and comments. Add your place in the book, the status and the rating too?':
        'В файле будут книга, карточка, теги и все ваши заметки и комментарии. Добавить также место чтения, статус и оценку?',
    'The note is deleted': 'Заметка удалена',
    'The place of this note was not found in the text. The note itself is kept.':
        'Место этой заметки в тексте не найдено. Сама заметка сохранена.',
    'There are no footnotes or links on this page': 'На этой странице нет сносок и ссылок',
    'There are no notes yet.': 'Заметок пока нет.',
    'There is nowhere to go back to': 'Возвращаться некуда',
    'This is the file of the book itself.': 'Это файл самой книги.',
    'blue': 'голубой',
    'comment': 'комментарий',
    'green': 'зелёный',
    'lost': 'нет',
    'orange': 'оранжевый',
    'pink': 'розовый',
    'purple': 'фиолетовый',
    'the file was made by a newer version of Dornix Library': 'файл сделан более новой версией Dornix Library',
    'yellow': 'жёлтый',
    '%d words': 'слов: %d',
    '%s\n\nA plugin is a program with all your rights: it can read and change your files. Install only what you trust. Continue?':
        '%s\n\nПлагин - это программа со всеми вашими правами: он может читать и менять ваши файлы. Устанавливайте только то, чему доверяете. Продолжить?',
    '&Another word': '&Другое слово',
    '&Close': '&Закрыть',
    '&Dictionaries...': 'С&ловари...',
    '&Manage plugins...': '&Управление плагинами...',
    '&Plugins': '&Плагины',
    'A number is needed here.': 'Здесь нужно число.',
    'A plugin is a file with the ending .py or a folder. How to write one: github.com/mapletale/dornix-library, docs/plugins.md':
        'Плагин - это файл с окончанием .py или папка. Как его написать: github.com/mapletale/dornix-library, docs/plugins.md',
    'Add from a file...': 'Добавить из файла...',
    'Adding: %d of %d words': 'Добавляется: %d из %d слов',
    'Another word...': 'Другое слово...',
    'Author: %s': 'Автор: %s',
    'Book format': 'Формат книг',
    'Command': 'Команда',
    'Delete the files of this plugin?': 'Удалить файлы этого плагина?',
    'Delete this dictionary?': 'Удалить этот словарь?',
    'Delete...': 'Удалить...',
    'Details...': 'Подробнее...',
    'Dictionaries': 'Словари',
    'Dictionary': 'Словарь',
    'Dictionary: StarDict, DSL, dictd or an archive': 'Словарь: StarDict, DSL, dictd или архив',
    'Download from FreeDict...': 'Скачать с FreeDict...',
    'Error: %s': 'Ошибка: %s',
    'Event': 'Событие',
    'Export of notes': 'Сохранение заметок',
    'FILE': 'ФАЙЛ',
    'File: %s': 'Файл: %s',
    'Folder: %s': 'Папка: %s',
    'Free dictionaries of the FreeDict project': 'Бесплатные словари проекта FreeDict',
    'In a book: Enter shows the cursor, T translates the word.': 'В книге: Enter показывает курсор, T переводит слово.',
    'Install from a file...': 'Установить из файла...',
    'Install the plugin': 'Установка плагина',
    'Load again': 'Загрузить заново',
    'Loading the plugin: %s': 'Загружается плагин: %s',
    'Log': 'Журнал',
    'Plugin: %s': 'Плагин: %s',
    'Plugin: a .py or .zip file': 'Плагин: файл .py или .zip',
    'Plugins': 'Плагины',
    'Plugins that do not work: %s. See Plugins, Manage plugins':
        'Не работают плагины: %s. Смотрите Плагины, Управление плагинами',
    'Reading the dictionary...': 'Читается словарь...',
    'Settings...': 'Настройки...',
    'Similar words. Enter - open, Esc - close': 'Похожие слова. Enter - открыть, Esc - закрыть',
    'Something went wrong in the program: %s\nYour data is safe. The details are in the file:\n%s':
        'В программе случилась ошибка: %s\nВаши данные целы. Подробности в файле:\n%s',
    'Source of facts': 'Источник сведений',
    'Switch off': 'Выключить',
    'Switch on': 'Включить',
    'T - another word, Esc - close': 'T - другое слово, Esc - закрыть',
    'The dictionary is added: %s': 'Словарь добавлен: %s',
    'The file has changed and may hold another book now. Scan the folder first:\n%s':
        'Файл изменился, теперь в нём может быть другая книга. Сначала пересканируйте папку:\n%s',
    'The file is damaged. Parts that cannot be read are left out: %d':
        'Файл повреждён. Пропущено частей, которые не читаются: %d',
    'The plugin works: %s': 'Плагин работает: %s',
    'The program was started without plugins': 'Программа запущена без плагинов',
    'There are no dictionaries yet. Choose one now? They are free and work without the internet.':
        'Словарей пока нет. Выбрать сейчас? Они бесплатные и работают без интернета.',
    'Translate': 'Перевести',
    'Translation': 'Перевод',
    'What it adds': 'Что он добавляет',
    'Where the plugins are': 'Где лежат плагины',
    'Word or phrase:': 'Слово или фраза:',
    'it needs a newer version of Dornix Library': 'ему нужна более новая версия Dornix Library',
    'load a plugin, say what it adds and exit': 'загрузить плагин, показать, что он добавляет, и выйти',
    'start without plugins': 'запустить без плагинов',
    'the connection was lost': 'связь прервалась',
    'the dictionary is empty': 'словарь пустой',
    'the file arrived damaged, try again': 'файл пришёл повреждённым, попробуйте ещё раз',
    'the loading was interrupted; it is switched off': 'загрузка прервана, плагин выключен',
    'the plugin that reads this format is missing or switched off':
        'плагин, который читает этот формат, выключен или удалён',
    'the program ended while it was being loaded; it is switched off':
        'программа завершилась во время его загрузки, плагин выключен',
    'there is no dictionary in the archive': 'в архиве нет словаря',
    'this is not a dictionary': 'это не словарь',
    'this is not a plugin': 'это не плагин',
    'About the dictionary...': 'О словаре...',
    'All the sources are switched off. Choose the ones to use?':
        'Все источники выключены. Выбрать, какие включить?',
    'All your dictionaries are switched off. Switch them on?': 'Все ваши словари выключены. Включить их?',
    'Enter - on/off, Esc - done. More sources: menu Plugins':
        'Enter - вкл/выкл, Esc - готово. Ещё источники: меню Плагины',
    'Look up a word...': 'Найти слово...',
    'Switched off: %s': 'Выключено: %s',
    'Switched on: %s': 'Включено: %s',
    'error': 'ошибка',
    'off': 'выкл',
    'on': 'вкл',
    '&Book folder...': 'Папка &книг...',
    '&Copy': '&Копировать',
    '&Keep': '&Оставить',
    '&Leave them there': '&Оставить там',
    '&Library only': '&Только библиотеку',
    '&List': '&Список',
    '&Move': '&Перенести',
    '&Never ask': '&Не спрашивать',
    '&With the books': '&С книгами',
    '.dlbook files are kept: they hold notes': 'файлы .dlbook остаются: в них заметки',
    'All the books that have files are in the book folder': 'Все книги, у которых есть файлы, уже в папке книг',
    'Another &folder...': 'Другая &папка...',
    'Another folder...': 'Другая папка...',
    'Ask about deleting the originals: %s': 'Предлагать удалить оригиналы: %s',
    'Bac&k up...': '&Резервная копия...',
    'Back up the library': 'Резервная копия библиотеки',
    'Book folder': 'Папка книг',
    'Book folder: %s': 'Папка книг: %s',
    'Books stay where they are. Library, Book folder changes this':
        'Книги остаются на своих местах. Изменить: Библиотека, Папка книг',
    'Books without a file: %d (only their cards are saved; the list is next)':
        'Книг без файла: %d (сохранены только карточки; список дальше)',
    'Copied into the book folder: %d': 'Скопировано в папку книг: %d',
    'Copied: %d. The originals stay: %s': 'Скопировано: %d. Оригиналы остаются: %s',
    'Copy into the folder %s?\nBooks: %d, %s': 'Копировать в папку %s?\nКниг: %d, %s',
    'Copy new books: %s': 'Копировать новые книги: %s',
    'Copy the books that are not there yet (%d)': 'Скопировать книги, которых там ещё нет (%d)',
    'Copying books': 'Копирование книг',
    'Delete the originals for good?': 'Удалить оригиналы насовсем?',
    'Do &not copy': '&Не копировать',
    'Files taken out of the backup: %d': 'Файлов взято из копии: %d',
    'Folder (a new one will be made):': 'Папка (новая будет создана):',
    'GB': 'ГБ',
    'MB': 'МБ',
    'Made: %s\nBooks: %d, with files: %d\n\nThe cards of the library as it is now (%d) will be replaced with those of the backup. The present cards are saved first, so that you can come back. No book file is deleted.':
        'Создана: %s\nКниг: %d, с файлами: %d\n\nКарточки нынешней библиотеки (%d) заменятся карточками из копии. Сначала нынешние карточки сохранятся, чтобы можно было вернуться. Файлы книг не удаляются.',
    'Move the books from the old folder?\n%s\nBooks: %d, %s': 'Перенести книги из старой папки?\n%s\nКниг: %d, %s',
    'Not done: %d': 'Не удалось: %d',
    'Nothing was changed': 'Ничего не изменено',
    'One ZIP file with everything: the books, the cards, tags, highlights, comments, places in books, virtual libraries, dictionaries, plugins and settings. Keys and passwords are not saved.\n\nBooks: %d, %s':
        'Один ZIP-файл, в котором всё: книги, карточки, теги, выделения, комментарии, места в книгах, виртуальные библиотеки, словари, плагины и настройки. Ключи и пароли не сохраняются.\n\nКниг: %d, %s',
    'Original files': 'Исходные файлы',
    'Originals deleted: %d': 'Удалено оригиналов: %d',
    'Other files stay, %d: %s.': 'Другие файлы остаются, %d: %s.',
    'Plugins start working after you start the program again.': 'Плагины заработают после перезапуска программы.',
    'R&estore from a backup...': 'В&осстановить из копии...',
    'Restore from a backup': 'Восстановить из копии',
    'Size: %s': 'Размер: %s',
    'Stop copying? The books already copied stay in the book folder.':
        'Остановить копирование? Уже скопированные книги останутся в папке книг.',
    'Stop deleting?': 'Остановить удаление?',
    'Stop? The library stays as it was.': 'Остановить? Библиотека останется как была.',
    'Stop? The unfinished file will be deleted.': 'Остановить? Недописанный файл будет удалён.',
    'The backup is ready and checked.': 'Копия готова и проверена.',
    'The backup was not made': 'Копия не сделана',
    'The books are copied and the copies are checked: %d.\nNow the library does not need the original files: %d, %s.':
        'Книги скопированы, копии проверены: %d.\nИсходные файлы библиотеке больше не нужны: %d, %s.',
    'The folder cannot be written to.': 'В эту папку нельзя записывать.',
    'The library can keep its own copies of books in one folder. Then they do not depend on where the files came from.\n\nFolder: %s\nNew books: %d, %s\n\nCopy them there, and the books you add later?':
        'Библиотека может хранить свои копии книг в одной папке. Тогда они не зависят от того, откуда взяты файлы.\n\nПапка: %s\nНовых книг: %d, %s\n\nКопировать туда их и те книги, что вы добавите потом?',
    'The library is restored.': 'Библиотека восстановлена.',
    'The originals stay. Library, Book folder changes this': 'Оригиналы остаются. Изменить: Библиотека, Папка книг',
    'There is not enough free space: %s is needed, %s is free.\n%s': 'Не хватает места: нужно %s, свободно %s.\n%s',
    'This is a calibre library. Choose a folder of its own for the books.':
        'Это библиотека calibre. Выберите для книг отдельную папку.',
    'What was before is saved in the file:\n%s': 'То, что было раньше, сохранено в файле:\n%s',
    'With the &settings': 'С &настройками',
    'With the settings come plugins: %s. They are programs; take them only from a backup of your own.':
        'Вместе с настройками вернутся плагины: %s. Это программы, берите их только из своей копии.',
    'Without the &books': '&Без книг',
    'the archives hold other files too': 'в архивах есть и другие файлы',
    'the backup was written with errors; is the disk all right?': 'копия записалась с ошибками; в порядке ли диск?',
    'the file is missing or has changed': 'файла нет, или он изменился',
    'there is no good copy in the book folder': 'в папке книг нет целой копии',
    'they belong to a calibre library, which needs them': 'они принадлежат библиотеке calibre и нужны ей',
    'this is a backup of a library: Library, Restore from a backup':
        'это копия библиотеки: Библиотека, Восстановить из копии',
    'this is not a backup of a library': 'это не копия библиотеки',
}

FR = {
    'The library has books in this folder, but now it is empty or not there:\n%s\n\nIs its disk connected? Library, Book folder can copy the new books later.': "La bibliothèque a des livres dans ce dossier, mais il est vide ou absent :\n%s\n\nSon disque est-il branché ? Les nouveaux livres peuvent être copiés plus tard : Bibliothèque, Dossier des livres.",
    '&Copy anyway': '&Copier quand même',
    'the library is already open in another window; close the program there first': "la bibliothèque est déjà ouverte dans une autre fenêtre ; fermez-y d'abord le programme",
    'Facts from the file again': 'Relire les données du fichier',
    'Stop? What is already changed stays changed.': 'Arrêter ? Ce qui est déjà modifié le reste.',
    'another copy of the program is busy with the library; wait until it has finished and try again': "une autre copie du programme utilise la bibliothèque ; attendez qu'elle ait fini et recommencez",
    'Changing the cards': 'Modification des fiches',
    'Cards that cannot be read: %d. Help, About lists them': 'Fiches illisibles : %d. Liste : Aide, À propos',
    'and %d more': 'et %d de plus',
    '* edited by you': '* modifié par vous',
    'Answer': 'Réponse',
    'As in the file': 'Comme dans le fichier',
    'Ask AI': "Demander à l'IA",
    'Back': 'Retour',
    'Books': 'Livres',
    'Difficulty': 'Difficulté',
    'Edit': 'Modifier',
    'Enter - write it, F7 - look for it online': 'Entrée - écrire, F7 - chercher en ligne',
    'Fame': 'Notoriété',
    'Filter': 'Filtrer',
    'More tags are in the card': 'Les autres étiquettes sont dans la fiche',
    'My notes': 'Mes notes',
    'No tags yet: Ctrl+T': "Pas encore d'étiquettes : Ctrl+T",
    'Online': 'En ligne',
    'Open the card': 'Ouvrir la fiche',
    'Read it': 'Lire',
    'Score': 'Note',
    'Show the books with': 'Afficher les livres avec',
    'The book': 'Le livre',
    '1. Paste it into any AI chat.': "1. Collez-la dans n'importe quel chat d'IA.",
    '2. Copy the whole answer.': '2. Copiez toute la réponse.',
    '3. Come back and press Ctrl+V, here or later in the list of books.':
        '3. Revenez et appuyez sur Ctrl+V, ici ou plus tard dans la liste.',
    'AI opinion': "Avis de l'IA",
    'About the book': 'À propos du livre',
    'Age': 'Âge',
    'Ask an A&I: copy the request': '&Demander à une IA : copier la demande',
    'Ask an AI about the book': 'Demander à une IA',
    'Assessment: %s': 'Avis : %s',
    'Copy the whole answer of the AI and press Ctrl+V here.':
        "Copiez toute la réponse de l'IA et appuyez ici sur Ctrl+V.",
    'Ctrl+V - take the answer   Esc - back': 'Ctrl+V : prendre la réponse   Échap : retour',
    'Ctrl+V - take the answer   F2 - save the request   Esc - later':
        'Ctrl+V : prendre la réponse   F2 : enregistrer   Échap : plus tard',
    'Enter - choose what to save, Esc - do not save': 'Entrée : choisir quoi garder, Échap : ne rien garder',
    'Enter - copy a request for an AI chat': "Entrée : copier une demande pour un chat d'IA",
    'Esc - back': 'Échap : retour',
    'First published: %s': 'Première parution : %s',
    'Genres: %s': 'Genres : %s',
    'How well known it is': 'Sa notoriété',
    'In short': 'En bref',
    'One request can hold up to %d books: with more, the answers get poor. Mark fewer books.':
        'Une demande contient au plus %d livres : au-delà, les réponses sont pauvres. Marquez moins de livres.',
    'Original title: %s': 'Titre original : %s',
    'Remove the opinion of the AI from the card?': "Retirer l'avis de l'IA de la fiche ?",
    'Score of the AI': "Note de l'IA",
    'Score: %d of 10': 'Note : %d sur 10',
    'Series: %s': 'Série : %s',
    'Strong points': 'Points forts',
    'Tag': 'Étiquette',
    'Tags: %s': 'Étiquettes : %s',
    'Take the &answer of the AI...': "&Prendre la réponse de l'IA...",
    'The AI %s.': "L'IA %s.",
    'The AI calls this book: %s': "L'IA appelle ce livre : %s",
    'The AI has not said anything about this book.': "L'IA n'a rien dit de ce livre.",
    'The answer is about the book:\n%s\n\nSelect its line in the list and paste the answer again.':
        'La réponse parle du livre :\n%s\n\nChoisissez-le dans la liste et collez à nouveau la réponse.',
    'The answer is about the book:\n%s\n\nThe selected book is:\n%s\n\nIs it the same book?':
        'La réponse parle du livre :\n%s\n\nLe livre choisi est :\n%s\n\nEst-ce le même livre ?',
    'The answer of the AI': "La réponse de l'IA",
    'The answer was about another book. It is saved in its card.':
        "La réponse parlait d'un autre livre. Elle est enregistrée dans sa fiche.",
    'The clipboard is empty or cannot be read here. Paste with the keys of your terminal, usually Ctrl+Shift+V or Cmd+V.':
        'Le presse-papiers est vide ou illisible ici. Collez avec les touches de votre terminal, souvent Ctrl+Maj+V ou Cmd+V.',
    'The clipboard is not available here. F2 saves the request to a file: copy it from there.':
        'Le presse-papiers est indisponible ici. F2 enregistre la demande dans un fichier : copiez-la de là.',
    'The end of the answer is missing. Here is what has arrived.':
        'La fin de la réponse manque. Voici ce qui est arrivé.',
    'The request is copied.': 'La demande est copiée.',
    'There is no assessment in this text. Copy the whole answer of the AI, from the first { to the last }.':
        "Ce texte ne contient pas d'avis. Copiez toute la réponse de l'IA, de la première { à la dernière }.",
    'This is the opinion of an AI, it can be wrong.': "C'est l'avis d'une IA, elle peut se tromper.",
    'This is the request itself. Paste it into an AI chat first, then copy its answer.':
        "C'est la demande elle-même. Collez-la d'abord dans un chat d'IA, puis copiez la réponse.",
    'Weak points': 'Points faibles',
    'What it is about': 'De quoi il parle',
    'What to read next': 'Que lire ensuite',
    'Who had better skip it': 'Qui devrait passer son chemin',
    'Who will like it': 'À qui il plaira',
    'age %d+': 'dès %d ans',
    'does not know the book: this is a guess': 'ne connaît pas ce livre : ce sont des suppositions',
    'easy to read': 'facile à lire',
    'famous': 'célèbre',
    'hard to read': 'difficile à lire',
    'known to fans of the genre': 'connu des amateurs du genre',
    'knows a little about the book': 'connaît un peu ce livre',
    'knows the book well': 'connaît bien ce livre',
    'little known': 'peu connu',
    'of medium difficulty': 'de difficulté moyenne',
    'request to an AI': 'demande à une IA',
    'well known': 'bien connu',
    'world classic': 'classique mondial',
    'yes': 'oui',
    'no answer': 'pas de réponse',
    'The annotation did not arrive: %s': "L'annotation n'est pas arrivée : %s",
    '%s is opened in another program':
        '%s est ouvert dans un autre programme',
    '&Book panel':
        'Panneau du li&vre',
    '&Change':
        '&Modifier',
    '&Delete':
        '&Supprimer',
    '&Delete the tag':
        "&Supprimer l'étiquette",
    '&Rename':
        '&Renommer',
    '&Tags of the library...':
        'É&tiquettes de la bibliothèque...',
    '&Tags panel':
        'Panneau des éti&quettes',
    '&Virtual libraries...':
        'Bibliothèques &virtuelles...',
    '(needs a free key)':
        '(clé gratuite nécessaire)',
    'API key (made for free in Google Cloud Console):':
        'Clé API (créée gratuitement dans Google Cloud Console) :',
    'All books':
        'Tous les livres',
    'Asking: %s':
        'Interrogation : %s',
    'Book %d of %d':
        'Livre %d sur %d',
    'Books of this type cannot be read here yet, and no other program was found to open them. The file:\n%s':
        "Ce type de livre ne peut pas encore être lu ici, et aucun autre programme n'a été trouvé pour l'ouvrir. Le fichier :\n%s",
    'Books that match the search (F1 on the list explains):':
        'Livres qui correspondent à la recherche (voir F1 dans la liste) :',
    'Books with any of the tags':
        "Livres avec l'une des étiquettes",
    'Books with this tag: %d':
        'Livres avec cette étiquette : %d',
    'Change or delete':
        'Modifier ou supprimer',
    'Change or delete...':
        'Modifier ou supprimer...',
    'Change the search...':
        'Modifier la recherche...',
    'Changed cards: %d':
        'Fiches modifiées : %d',
    'Enter - look closer, Esc - back':
        'Entrée - voir de près, Échap - retour',
    'Enter - on/off or save, Esc - back':
        'Entrée - cocher ou enregistrer, Échap - retour',
    'Enter - on/off, letters - filter, Esc - done':
        'Entrée - cocher, lettres - filtrer, Échap - terminé',
    'Enter - open, Esc - back':
        'Entrée - ouvrir, Échap - retour',
    'Enter - rename or remove, Esc - back':
        'Entrée - renommer ou supprimer, Échap - retour',
    'Facts &from the file again':
        'Relire les infor&mations du fichier',
    'Find facts &online...':
        'Chercher en l&igne...',
    'Find facts online':
        "Recherche d'informations en ligne",
    'Formats':
        'Formats',
    'Languages':
        'Langues',
    'Leave this book as it is':
        'Laisser ce livre tel quel',
    'New from a search...':
        "Nouvelle à partir d'une recherche...",
    'New from tags...':
        "Nouvelle à partir d'étiquettes...",
    'New name (a name that exists joins the two tags):':
        'Nouveau nom (un nom existant réunit les deux) :',
    'New: %s':
        'Nouveau : %s',
    'Nothing was found':
        "Rien n'a été trouvé",
    'Read again: %d of %d':
        'Relus : %d sur %d',
    'Reading: %d of %d':
        'Lecture : %d sur %d',
    'S&ources of facts...':
        "S&ources d'informations...",
    'Save the marked fields':
        'Enregistrer les champs cochés',
    'Sources of facts':
        "Sources d'informations",
    'Ta&gs...':
        'Éti&quettes...',
    'Tags of the library':
        'Étiquettes de la bibliothèque',
    'Tags: %d books':
        'Étiquettes : %d livres',
    'The card already has all of this.':
        'La fiche contient déjà tout cela.',
    'The panel is shown when the window has at least %d columns':
        'Le panneau apparaît quand la fenêtre a au moins %d colonnes',
    'The title, the author and the ISBN of the book will be sent to: %s. Nothing else is sent, and only when you search. Continue?':
        "Le titre, l'auteur et l'ISBN du livre seront envoyés à : %s. Rien d'autre n'est envoyé, et seulement quand vous cherchez. Continuer ?",
    'There are no tags yet. Ctrl+T adds them to a book.':
        "Pas encore d'étiquettes. Ctrl+T en ajoute à un livre.",
    'There is already a virtual library with this name. Replace it?':
        'Une bibliothèque virtuelle porte déjà ce nom. La remplacer ?',
    'This virtual library is empty.':
        'Cette bibliothèque virtuelle est vide.',
    'Type a new tag or a part of a name. Enter - on/off, Esc - done':
        'Tapez une étiquette ou une partie du nom. Entrée - cocher, Échap - terminé',
    'Virtual libraries':
        'Bibliothèques virtuelles',
    'Virtual library':
        'Bibliothèque virtuelle',
    'nothing was found':
        "rien n'a été trouvé",
    'now: %s':
        'actuellement : %s',
    'the answer cannot be understood':
        'réponse incompréhensible',
    'the contents do not match the file type':
        'le contenu ne correspond pas au type du fichier',
    'too many requests, try again later':
        'trop de requêtes, réessayez plus tard',
    'Book card': 'Fiche du livre',
    'Sort by': 'Trier par',
    '  (without text files)': '  (sans les fichiers texte)',
    ' %d of %d ': ' %d sur %d ',
    ' Marked: %d ': ' Marqués : %d ',
    ' Page %s of %d  %d%% ': ' Page %s sur %d  %d%% ',
    '%d of %d, new books: %d': '%d sur %d, nouveaux livres : %d',
    '%s\n\n%s\n\nThe file will be deleted for good. Delete it?':
        '%s\n\n%s\n\nLe fichier sera supprimé définitivement. Le supprimer ?',
    '%s\n\nThe file stays on the disk. The card can be returned: Library, Removed books.':
        '%s\n\nLe fichier reste sur le disque. La fiche peut être rétablie : Bibliothèque, Livres retirés.',
    '%s\n%s\n\nIs it a new version of the same book? Its card and the place in it will be kept.':
        '%s\n%s\n\nEst-ce une nouvelle version du même livre ? Sa fiche et la position de lecture seront conservées.',
    '%s\nTake text files too (TXT, HTML, Markdown)? Answer No if the folder has many files that are not books.':
        '%s\nPrendre aussi les fichiers texte (TXT, HTML, Markdown) ? Répondez Non si le dossier contient beaucoup de fichiers qui ne sont pas des livres.',
    '%s (separate with a semicolon):': '%s (séparés par un point-virgule) :',
    '&About': 'À &propos',
    '&Add a book...': '&Ajouter un livre...',
    '&Another book': '&Autre livre',
    '&Book': '&Livre',
    '&Cancel': '&Annuler',
    '&Card...': '&Fiche...',
    '&Color theme...': '&Thème de couleurs...',
    '&Continue reading...': '&Continuer la lecture...',
    '&Delete the file from disk...': '&Supprimer le fichier du disque...',
    '&Folders...': '&Dossiers...',
    '&Function key bar': 'Barre des touches de &fonction',
    '&Help': 'A&ide',
    '&Keys and commands': '&Touches et commandes',
    '&Language...': '&Langue / Language...',
    '&Later': '&Plus tard',
    '&Library': '&Bibliothèque',
    '&Mark': '&Marquer',
    '&Mouse': '&Souris',
    '&No': '&Non',
    '&Read': '&Lire',
    '&Removed books...': 'Livres &retirés...',
    '&Reverse the order': "&Inverser l'ordre",
    '&Same book': '&Même livre',
    '&Scan folders': '&Scanner les dossiers',
    '&Sort...': 'T&rier...',
    '&Status...': 'S&tatut...',
    '&Stop scanning it': '&Ne plus le scanner',
    '&Text files on/off': '&Fichiers texte oui/non',
    '&Unmark all': '&Tout démarquer',
    '&View': '&Affichage',
    '&Where is the file...': '&Où est le fichier...',
    '&Yes': '&Oui',
    '(all: %d) ': '(total : %d) ',
    '. (choose this folder)': '. (choisir ce dossier)',
    '<DIR>': '<DOSS>',
    '<UP>': '<HAUT>',
    '<different>': '<différents>',
    'About': 'À propos',
    'Add': 'Ajouter',
    'Add a book': 'Ajouter un livre',
    'Add a folder...': 'Ajouter un dossier...',
    'Added: %d': 'Ajoutés : %d',
    'Adding...': 'Ajout...',
    'Annotation': 'Résumé',
    'Author': 'Auteur',
    'Authors': 'Auteurs',
    'Books without a file: %d': 'Livres sans fichier : %d',
    'Books: %d': 'Livres : %d',
    'Building the list of books: %d of %d': 'Construction de la liste : %d sur %d',
    'Cannot open the book:\n%s\n%s': "Impossible d'ouvrir le livre :\n%s\n%s",
    'Card': 'Fiche',
    'Card files that cannot be read (they are left as they are):':
        'Fiches illisibles (laissées telles quelles) :',
    'Card: %d books': 'Fiche : %d livres',
    'Classic (Lexicon)': 'Classique (Lexicon)',
    'Clear this field in %d books?': 'Effacer ce champ dans %d livres ?',
    'Color theme': 'Thème de couleurs',
    'Contents': 'Sommaire',
    'Continue reading': 'Continuer la lecture',
    'Could not be read: %d': 'Illisibles : %d',
    'Could not be read: %d (the list is next)': 'Illisibles : %d (la liste suit)',
    'Cover': 'Couverture',
    'Date added': "Date d'ajout",
    'Delete the file from disk': 'Supprimer le fichier du disque',
    'Discard the changes?': 'Abandonner les modifications ?',
    'Dornix Library - a console book library and reader.':
        'Dornix Library : bibliothèque et lecteur de livres en console.',
    'E&xit': 'Q&uitter',
    'Enter - OK   Esc - cancel   Tab - next field':
        'Entrée - OK   Échap - annuler   Tab - champ suivant',
    'Enter - change, Esc - back': 'Entrée - modifier, Échap - retour',
    'Enter - go to chapter, Esc - back': 'Entrée - aller au chapitre, Échap - retour',
    'Enter - open  Backspace - up  Esc - cancel  ~ - home':
        'Entrée - ouvrir  Retour - haut  Échap - annuler  ~ - accueil',
    'Enter - read, Esc - back': 'Entrée - lire, Échap - retour',
    'Enter - return to the library': 'Entrée - remettre dans la bibliothèque',
    'Error': 'Erreur',
    'Esc - stop': 'Échap - arrêter',
    'F10 - menu, F1 - help': 'F10 - menu, F1 - aide',
    'F2 - choose a folder with books and scan it':
        'F2 - choisir un dossier de livres et le scanner',
    'F2 - save   Esc - cancel   Enter - new line':
        'F2 - enregistrer   Échap - annuler   Entrée - nouvelle ligne',
    'F3 - add one book': 'F3 - ajouter un livre',
    'File': 'Fichier',
    'Files checked: %d': 'Fichiers vérifiés : %d',
    'Filter: ': 'Filtre : ',
    'Find': 'Rechercher',
    'Finished': 'Terminé',
    'Folder with books': 'Dossier de livres',
    'Folders to scan': 'Dossiers à scanner',
    'Format': 'Format',
    'Genres': 'Genres',
    'Go to page': 'Aller à la page',
    'Help': 'Aide',
    'ISBN': 'ISBN',
    'Key %s is not assigned': 'Touche %s non attribuée',
    'Keys and commands': 'Touches et commandes',
    'L&ist': 'Li&ste',
    'Language': 'Langue',
    'Last opened': 'Dernière lecture',
    'Library: %s': 'Bibliothèque : %s',
    'Light': 'Claire',
    'Looking for files...': 'Recherche des fichiers...',
    'Mark &all on the list': 'Marquer t&oute la liste',
    'Marked: %d': 'Marqués : %d',
    'Menu': 'Menu',
    'Missing': 'Absent',
    'Modern dark': 'Moderne sombre',
    'Moved, copied or updated: %d': 'Déplacés, copiés ou mis à jour : %d',
    'Name:': 'Nom :',
    'New books: %d': 'Nouveaux livres : %d',
    'No program to show pictures was found. The cover is saved to the file:\n%s':
        'Aucun programme pour afficher les images. La couverture est enregistrée dans :\n%s',
    'No rating': 'Sans note',
    'No. in series': 'N° dans la série',
    'Not found: %s': 'Introuvable : %s',
    'Not started': 'Non commencé',
    'Nothing matches the filter. Esc clears it.':
        "Rien ne correspond au filtre. Échap l'efface.",
    'On hold': 'En pause',
    'Opening the book...': 'Ouverture du livre...',
    'Page (1-%d) or percent (50%%):': 'Page (1-%d) ou pourcentage (50%%) :',
    'Percent read': 'Pourcentage lu',
    'Publisher': 'Éditeur',
    'Ra&ting...': '&Note...',
    'Rating': 'Note',
    'Re&move from the library': '&Retirer de la bibliothèque',
    'Read': 'Lu',
    'Reading': 'En cours',
    'Reading mode': 'Mode lecture',
    'Recent': 'Récents',
    'Remove': 'Retirer',
    'Remove from the library': 'Retirer de la bibliothèque',
    'Removed books': 'Livres retirés',
    'Same for a&ll': 'Même chose pour &tous',
    'Scan': 'Scanner',
    'Scan the folders now?': 'Scanner les dossiers maintenant ?',
    'Scanning': 'Analyse',
    'Scanning finished.': 'Analyse terminée.',
    'Scanning was stopped.': 'Analyse interrompue.',
    'Search wrapped to the start of the book': 'Recherche reprise au début du livre',
    'Series': 'Série',
    'Settings: %s': 'Réglages : %s',
    'Show co&ver': 'Afficher la cou&verture',
    'Sort': 'Trier',
    'Start typing to filter': 'Tapez pour filtrer',
    'Status': 'Statut',
    'Stop scanning? The books already found stay in the library.':
        "Arrêter l'analyse ? Les livres déjà trouvés restent dans la bibliothèque.",
    'Tags': 'Étiquettes',
    'Terminal colors': 'Couleurs du terminal',
    'Text:': 'Texte :',
    'The book is inside an archive with other books:\n%s':
        "Le livre est dans une archive avec d'autres livres :\n%s",
    'The books already found stay in the library in any case.':
        'Les livres déjà trouvés restent de toute façon dans la bibliothèque.',
    'The card cannot be read.': 'La fiche est illisible.',
    'The contents of this file are different. Is it a new version of the same book?':
        'Le contenu de ce fichier est différent. Est-ce une nouvelle version du même livre ?',
    'The cover is opened in another program':
        'La couverture est ouverte dans un autre programme',
    'The file has changed': 'Le fichier a changé',
    'The file is already missing.': 'Le fichier est déjà absent.',
    'The file is deleted': 'Le fichier est supprimé',
    'The file is found': 'Le fichier est retrouvé',
    'The file of this book is missing. Show where it is now?':
        'Le fichier de ce livre est absent. Indiquer où il se trouve ?',
    'The last page. Mark the book as finished?':
        'Dernière page. Marquer le livre comme terminé ?',
    'The library is empty.': 'La bibliothèque est vide.',
    'The old place was not found in the text; starting from the beginning':
        "L'ancienne position est introuvable ; reprise au début",
    'There are no removed books.': 'Aucun livre retiré.',
    'This book has no chapters.': "Ce livre n'a pas de chapitres.",
    'This book has no cover, or its file is missing.':
        "Ce livre n'a pas de couverture, ou son fichier est absent.",
    'This book is already in the library': 'Ce livre est déjà dans la bibliothèque',
    'This book is protected (DRM). The library can keep its card, but cannot open it.':
        "Ce livre est protégé (DRM). La bibliothèque garde sa fiche, mais ne peut pas l'ouvrir.",
    'This is the file of another book.': "C'est le fichier d'un autre livre.",
    'Title': 'Titre',
    'Where is the file': 'Où est le fichier',
    'Window too small': 'Fenêtre trop petite',
    'Year': 'Année',
    'You have not opened any books yet.': "Vous n'avez encore ouvert aucun livre.",
    '[missing] ': '[absent] ',
    'books to add (one book is opened at once) or folders to scan':
        "livres à ajouter (un seul livre s'ouvre aussitôt) ou dossiers à scanner",
    'damaged file: %s': 'fichier endommagé : %s',
    'dorli: a terminal is required\n': 'dorli : un terminal est nécessaire\n',
    'no book inside the archive': "aucun livre dans l'archive",
    'no text found': 'aucun texte trouvé',
    'not a text file': "ce n'est pas un fichier texte",
    'not an EPUB: no package file': "ce n'est pas un EPUB : fichier de description absent",
    'protected (DRM)': 'protégé (DRM)',
    'the file has changed; scan the folder or show where the file is':
        'le fichier a changé ; scannez le dossier ou indiquez où il est',
    'the file is too large': 'le fichier est trop grand',
    'the folder is not available': "le dossier n'est pas accessible",
    'this format is not supported yet': "ce format n'est pas encore pris en charge",
    ' Enter go  Tab kind  F2 export  F3 on the book  F4 edit  F6 color  Del delete':
        ' Entrée aller  Tab genre  F2 exporter  F3 le livre  F4 modifier  F6 couleur  Suppr',
    ' Words selected: %d ': ' Mots choisis : %d ',
    '&Notes and highlights...': 'Not&es et surlignages...',
    '&Notes of all the books...': '&Notes de tous les livres...',
    '&Pack with the notes (.dlbook)...': 'Réunir &avec les notes (.dlbook)...',
    '<- -> turn  Enter select  Tab contents  L notes  / find  F1 keys ':
        '<- -> tourner  Entrée curseur  Tab sommaire  L notes  / chercher  F1 aide ',
    'Add a comment': 'Ajouter un commentaire',
    'Address of a site': "Adresse d'un site",
    'All': 'Tout',
    'All notes of the book...': 'Toutes les notes du livre...',
    'Another color...': 'Autre couleur...',
    'Bookmark': 'Signet',
    'Bookmark...': 'Signet...',
    'Bookmarks': 'Signets',
    'Color': 'Couleur',
    'Comment': 'Commentaire',
    'Comment on the &book...': '&Commentaire sur le livre...',
    'Comment on the book': 'Commentaire sur le livre',
    'Comment on the paragraph': 'Commentaire sur le paragraphe',
    'Comment on the paragraph...': 'Commenter le paragraphe...',
    'Comment on the selected text': 'Commentaire sur la sélection',
    'Comment on the selected text...': 'Commenter la sélection...',
    'Comment on the whole book': 'Commentaire sur tout le livre',
    'Comments': 'Commentaires',
    'Copied: %s': 'Copié : %s',
    'Copy the text only': 'Copier le texte seul',
    'Copy with the author and the title': "Copier avec l'auteur et le titre",
    'Delete the highlight and its comment?': 'Effacer le surlignage et son commentaire ?',
    'Delete the note': 'Effacer la note',
    'Delete this note?': 'Effacer cette note ?',
    'E&xport the notes...': 'E&xporter les notes...',
    'Edit the comment': 'Modifier le commentaire',
    'Enter - choose, Esc - back': 'Entrée - choisir, Échap - retour',
    'Export the notes': 'Exporter les notes',
    'Footnote %s': 'Note %s',
    'Footnotes and links': 'Notes et liens',
    'G - go to it, Esc - close': 'G - y aller, Échap - fermer',
    'Highlight in another color...': "Surligner d'une autre couleur...",
    'Highlight: %s': 'Surligner : %s',
    'Highlighted: %s.  C - comment, Del - remove': 'Surligné : %s.  C - commenter, Suppr - enlever',
    'In a book: Enter shows the cursor, 1-6 highlight, C comments, B adds a bookmark.':
        'Dans un livre : Entrée - curseur, 1-6 - surligner, C - commenter, B - signet.',
    'Name (may be left empty):': 'Nom (peut rester vide) :',
    'Notes': 'Notes',
    'Notes are kept only for books of the library':
        'Les notes ne sont gardées que pour les livres de la bibliothèque',
    'Notes of all the books': 'Notes de tous les livres',
    'Notes: %d': 'Notes : %d',
    'Notes: %s': 'Notes : %s',
    'On the whole book:': 'Sur tout le livre :',
    'Pack with the notes': 'Réunir avec les notes',
    'Remove the bookmark?': 'Enlever le signet ?',
    'Save to the file:': 'Enregistrer dans le fichier :',
    'Saved: %s': 'Enregistré : %s',
    'Shift+arrows select  1-6 color  C comment  Enter menu ':
        'Maj+flèches choisir  1-6 couleur  C commenter  Entrée menu ',
    'The bookmark is removed': 'Le signet est enlevé',
    'The bookmark is saved.  L - all notes': 'Le signet est enregistré.  L - toutes les notes',
    'The clipboard is not available': "Le presse-papiers n'est pas disponible",
    'The comment is saved: * in the margin': 'Le commentaire est enregistré : * en marge',
    'The file already exists. Replace it?\n%s': 'Le fichier existe déjà. Le remplacer ?\n%s',
    'The file of this book is missing or has changed.': 'Le fichier de ce livre est absent ou a changé.',
    'The file will hold the book, the card, the tags and all your notes and comments. Add your place in the book, the status and the rating too?':
        'Le fichier contiendra le livre, la fiche, les étiquettes et toutes vos notes. Ajouter aussi votre position, le statut et la note ?',
    'The note is deleted': 'La note est effacée',
    'The place of this note was not found in the text. The note itself is kept.':
        "L'endroit de cette note est introuvable dans le texte. La note est conservée.",
    'There are no footnotes or links on this page': 'Pas de notes ni de liens sur cette page',
    'There are no notes yet.': 'Pas encore de notes.',
    'There is nowhere to go back to': 'Aucun endroit où revenir',
    'This is the file of the book itself.': "C'est le fichier du livre lui-même.",
    'blue': 'bleu',
    'comment': 'commentaire',
    'green': 'vert',
    'lost': 'perdu',
    'orange': 'orange',
    'pink': 'rose',
    'purple': 'violet',
    'the file was made by a newer version of Dornix Library':
        "le fichier vient d'une version plus récente de Dornix Library",
    'yellow': 'jaune',
    '%d words': '%d mots',
    '%s\n\nA plugin is a program with all your rights: it can read and change your files. Install only what you trust. Continue?':
        "%s\n\nUne extension est un programme avec tous vos droits : elle peut lire et modifier vos fichiers. N'installez que ce dont vous êtes sûr. Continuer ?",
    '&Another word': '&Autre mot',
    '&Close': '&Fermer',
    '&Dictionaries...': 'Dictio&nnaires...',
    '&Manage plugins...': '&Gérer les extensions...',
    '&Plugins': '&Extensions',
    'A number is needed here.': 'Il faut un nombre ici.',
    'A plugin is a file with the ending .py or a folder. How to write one: github.com/mapletale/dornix-library, docs/plugins.md':
        'Une extension est un fichier .py ou un dossier. Comment en écrire une : github.com/mapletale/dornix-library, docs/plugins.md',
    'Add from a file...': 'Ajouter depuis un fichier...',
    'Adding: %d of %d words': 'Ajout : %d mots sur %d',
    'Another word...': 'Un autre mot...',
    'Author: %s': 'Auteur : %s',
    'Book format': 'Format de livre',
    'Command': 'Commande',
    'Delete the files of this plugin?': 'Supprimer les fichiers de cette extension ?',
    'Delete this dictionary?': 'Supprimer ce dictionnaire ?',
    'Delete...': 'Supprimer...',
    'Details...': 'Détails...',
    'Dictionaries': 'Dictionnaires',
    'Dictionary': 'Dictionnaire',
    'Dictionary: StarDict, DSL, dictd or an archive': 'Dictionnaire : StarDict, DSL, dictd ou une archive',
    'Download from FreeDict...': 'Télécharger de FreeDict...',
    'Error: %s': 'Erreur : %s',
    'Event': 'Événement',
    'Export of notes': 'Export des notes',
    'FILE': 'FICHIER',
    'File: %s': 'Fichier : %s',
    'Folder: %s': 'Dossier : %s',
    'Free dictionaries of the FreeDict project': 'Dictionnaires libres du projet FreeDict',
    'In a book: Enter shows the cursor, T translates the word.':
        'Dans un livre : Entrée montre le curseur, T traduit le mot.',
    'Install from a file...': 'Installer depuis un fichier...',
    'Install the plugin': "Installer l'extension",
    'Load again': 'Recharger',
    'Loading the plugin: %s': "Chargement de l'extension : %s",
    'Log': 'Journal',
    'Plugin: %s': 'Extension : %s',
    'Plugin: a .py or .zip file': 'Extension : un fichier .py ou .zip',
    'Plugins': 'Extensions',
    'Plugins that do not work: %s. See Plugins, Manage plugins':
        'Extensions en panne : %s. Voir Extensions, Gérer les extensions',
    'Reading the dictionary...': 'Lecture du dictionnaire...',
    'Settings...': 'Réglages...',
    'Similar words. Enter - open, Esc - close': 'Mots proches. Entrée : ouvrir, Échap : fermer',
    'Something went wrong in the program: %s\nYour data is safe. The details are in the file:\n%s':
        'Une erreur est survenue dans le programme : %s\nVos données sont intactes. Les détails sont dans le fichier :\n%s',
    'Source of facts': "Source d'informations",
    'Switch off': 'Désactiver',
    'Switch on': 'Activer',
    'T - another word, Esc - close': 'T : un autre mot, Échap : fermer',
    'The dictionary is added: %s': 'Dictionnaire ajouté : %s',
    'The file has changed and may hold another book now. Scan the folder first:\n%s':
        "Le fichier a changé et peut contenir un autre livre. Analysez d'abord le dossier :\n%s",
    'The file is damaged. Parts that cannot be read are left out: %d':
        'Le fichier est endommagé. Parties illisibles laissées de côté : %d',
    'The plugin works: %s': "L'extension fonctionne : %s",
    'The program was started without plugins': 'Le programme a été lancé sans extensions',
    'There are no dictionaries yet. Choose one now? They are free and work without the internet.':
        'Pas encore de dictionnaire. En choisir un ? Ils sont gratuits et marchent sans internet.',
    'Translate': 'Traduire',
    'Translation': 'Traduction',
    'What it adds': "Ce qu'elle ajoute",
    'Where the plugins are': 'Où sont les extensions',
    'Word or phrase:': 'Mot ou expression :',
    'it needs a newer version of Dornix Library': 'il faut une version plus récente de Dornix Library',
    'load a plugin, say what it adds and exit': "charger une extension, dire ce qu'elle ajoute et quitter",
    'start without plugins': 'démarrer sans extensions',
    'the connection was lost': 'la connexion a été perdue',
    'the dictionary is empty': 'le dictionnaire est vide',
    'the file arrived damaged, try again': 'le fichier est arrivé endommagé, réessayez',
    'the loading was interrupted; it is switched off': 'le chargement a été interrompu ; elle est désactivée',
    'the plugin that reads this format is missing or switched off':
        "l'extension qui lit ce format est absente ou désactivée",
    'the program ended while it was being loaded; it is switched off':
        "le programme s'est arrêté pendant son chargement ; elle est désactivée",
    'there is no dictionary in the archive': "il n'y a pas de dictionnaire dans l'archive",
    'this is not a dictionary': "ce n'est pas un dictionnaire",
    'this is not a plugin': "ce n'est pas une extension",
    'About the dictionary...': 'À propos du dictionnaire...',
    'All the sources are switched off. Choose the ones to use?':
        'Toutes les sources sont désactivées. Choisir celles à utiliser ?',
    'All your dictionaries are switched off. Switch them on?':
        'Tous vos dictionnaires sont désactivés. Les activer ?',
    'Enter - on/off, Esc - done. More sources: menu Plugins':
        'Entrée : activer ou non, Échap : fin. Plus : menu Extensions',
    'Look up a word...': 'Chercher un mot...',
    'Switched off: %s': 'Désactivé : %s',
    'Switched on: %s': 'Activé : %s',
    'error': 'erreur',
    'off': 'non',
    'on': 'oui',
    '&Book folder...': 'Dossier des &livres...',
    '&Copy': '&Copier',
    '&Keep': '&Garder',
    '&Leave them there': '&Laisser là-bas',
    '&Library only': '&Bibliothèque seule',
    '&List': '&Liste',
    '&Move': '&Déplacer',
    '&Never ask': '&Ne plus demander',
    '&With the books': '&Avec les livres',
    '.dlbook files are kept: they hold notes': 'les fichiers .dlbook restent : ils contiennent des notes',
    'All the books that have files are in the book folder':
        'Tous les livres qui ont un fichier sont dans le dossier des livres',
    'Another &folder...': 'Autre &dossier...',
    'Another folder...': 'Autre dossier...',
    'Ask about deleting the originals: %s': 'Proposer de supprimer les originaux : %s',
    'Bac&k up...': '&Copie de sauvegarde...',
    'Back up the library': 'Sauvegarder la bibliothèque',
    'Book folder': 'Dossier des livres',
    'Book folder: %s': 'Dossier des livres : %s',
    'Books stay where they are. Library, Book folder changes this':
        'Les livres restent à leur place. À changer dans Bibliothèque, Dossier des livres',
    'Books without a file: %d (only their cards are saved; the list is next)':
        'Livres sans fichier : %d (seules leurs fiches sont gardées ; la liste suit)',
    'Copied into the book folder: %d': 'Copiés dans le dossier des livres : %d',
    'Copied: %d. The originals stay: %s': 'Copiés : %d. Les originaux restent : %s',
    'Copy into the folder %s?\nBooks: %d, %s': 'Copier dans le dossier %s ?\nLivres : %d, %s',
    'Copy new books: %s': 'Copier les nouveaux livres : %s',
    'Copy the books that are not there yet (%d)': "Copier les livres qui n'y sont pas encore (%d)",
    'Copying books': 'Copie des livres',
    'Delete the originals for good?': 'Supprimer définitivement les originaux ?',
    'Do &not copy': '&Ne pas copier',
    'Files taken out of the backup: %d': 'Fichiers repris de la sauvegarde : %d',
    'Folder (a new one will be made):': 'Dossier (il sera créé si besoin) :',
    'GB': 'Go',
    'MB': 'Mo',
    'Made: %s\nBooks: %d, with files: %d\n\nThe cards of the library as it is now (%d) will be replaced with those of the backup. The present cards are saved first, so that you can come back. No book file is deleted.':
        "Créée : %s\nLivres : %d, avec fichiers : %d\n\nLes fiches de la bibliothèque actuelle (%d) seront remplacées par celles de la sauvegarde. Elles sont d'abord mises de côté, pour pouvoir revenir en arrière. Aucun fichier de livre n'est supprimé.",
    'Move the books from the old folder?\n%s\nBooks: %d, %s':
        "Déplacer les livres de l'ancien dossier ?\n%s\nLivres : %d, %s",
    'Not done: %d': 'Échecs : %d',
    'Nothing was changed': "Rien n'a été changé",
    'One ZIP file with everything: the books, the cards, tags, highlights, comments, places in books, virtual libraries, dictionaries, plugins and settings. Keys and passwords are not saved.\n\nBooks: %d, %s':
        "Un seul fichier ZIP avec tout : livres, fiches, étiquettes, surlignages, commentaires, positions, bibliothèques virtuelles, dictionnaires, extensions et réglages. Les clés et mots de passe n'y sont pas.\n\nLivres : %d, %s",
    'Original files': "Fichiers d'origine",
    'Originals deleted: %d': 'Originaux supprimés : %d',
    'Other files stay, %d: %s.': 'Autres fichiers conservés, %d : %s.',
    'Plugins start working after you start the program again.':
        'Les extensions fonctionneront après le redémarrage du programme.',
    'R&estore from a backup...': 'R&estaurer une sauvegarde...',
    'Restore from a backup': 'Restaurer une sauvegarde',
    'Size: %s': 'Taille : %s',
    'Stop copying? The books already copied stay in the book folder.':
        'Arrêter la copie ? Les livres déjà copiés restent dans le dossier.',
    'Stop deleting?': 'Arrêter la suppression ?',
    'Stop? The library stays as it was.': 'Arrêter ? La bibliothèque reste comme elle était.',
    'Stop? The unfinished file will be deleted.': 'Arrêter ? Le fichier inachevé sera supprimé.',
    'The backup is ready and checked.': 'La sauvegarde est prête et vérifiée.',
    'The backup was not made': "La sauvegarde n'a pas été faite",
    'The books are copied and the copies are checked: %d.\nNow the library does not need the original files: %d, %s.':
        "Livres copiés, copies vérifiées : %d.\nLa bibliothèque n'a plus besoin des fichiers d'origine : %d, %s.",
    'The folder cannot be written to.': 'On ne peut pas écrire dans ce dossier.',
    'The library can keep its own copies of books in one folder. Then they do not depend on where the files came from.\n\nFolder: %s\nNew books: %d, %s\n\nCopy them there, and the books you add later?':
        "La bibliothèque peut garder ses propres copies des livres dans un seul dossier. Ils ne dépendent plus alors de l'endroit d'où ils viennent.\n\nDossier : %s\nNouveaux livres : %d, %s\n\nLes y copier, ainsi que ceux que vous ajouterez plus tard ?",
    'The library is restored.': 'La bibliothèque est restaurée.',
    'The originals stay. Library, Book folder changes this':
        'Les originaux restent. À changer dans Bibliothèque, Dossier des livres',
    'There is not enough free space: %s is needed, %s is free.\n%s':
        "Il n'y a pas assez de place : il faut %s, il reste %s.\n%s",
    'This is a calibre library. Choose a folder of its own for the books.':
        "C'est une bibliothèque calibre. Choisissez un dossier à part pour les livres.",
    'What was before is saved in the file:\n%s': "L'état précédent est gardé dans le fichier :\n%s",
    'With the &settings': 'Avec les &réglages',
    'With the settings come plugins: %s. They are programs; take them only from a backup of your own.':
        'Avec les réglages viennent des extensions : %s. Ce sont des programmes : ne les prenez que dans votre propre sauvegarde.',
    'Without the &books': '&Sans les livres',
    'the archives hold other files too': "les archives contiennent aussi d'autres fichiers",
    'the backup was written with errors; is the disk all right?':
        'la sauvegarde contient des erreurs ; le disque est-il en bon état ?',
    'the file is missing or has changed': 'le fichier a disparu ou a changé',
    'there is no good copy in the book folder': "il n'y a pas de bonne copie dans le dossier des livres",
    'they belong to a calibre library, which needs them':
        'ils appartiennent à une bibliothèque calibre, qui en a besoin',
    'this is a backup of a library: Library, Restore from a backup':
        "c'est une sauvegarde : Bibliothèque, Restaurer une sauvegarde",
    'this is not a backup of a library': "ce n'est pas une sauvegarde de bibliothèque",
}

_TABLES = {"ru": RU, "fr": FR}
