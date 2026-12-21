"""Help screens in three languages. Lines that start with "## " are headings."""

HELP_EN = """\
## The list of books
Enter            read the book from the place where you stopped
letters          filter by author, title, series, tags or file name
Backspace, Esc   shorten the filter, clear it
Ins, Space       mark a book (Space - while the filter is empty)
Ctrl+A           mark all the books on the list; Esc removes the marks
F9               continue reading: the last books you opened
F5, Shift+F5     sort by any column, reverse the order
                 (or click a column title)

## Adding books
F2               scan the folders: only new and changed files
F3               add one book: FB2, EPUB, DOCX, ODT, HTML, MD, TXT, ZIP
Library, Folders which folders are scanned, with or without text files
A book is recognized by its contents. If its file is moved or renamed,
the card and the place stay with it after the next scan.
Files are never changed. A book file is deleted only by the command
Book, Delete the file from disk.

## The card
F4               the card of the book, or of all the marked books
Enter            edit the field; scanning keeps your version
Del              go back to what the book file says
F5               show the cover in another program
F6, F7           status and rating, also for the marked books
F8               remove from the library; the file stays on the disk
Status "Missing" the file is gone: Book, Where is the file

## Reading
Right, PgDn, Space       next page
Left, PgUp, Backspace    previous page
Home, End                start and end of the book
Tab                      contents
G                        go to a page or a percent (50%)
/, N                     find, find next
J                        justify the lines
+, -                     page width
1, 2, 0                  one page, two pages, automatic
Esc, Q                   back to the list; the place is remembered

## Program
F10, Alt+letter  menu
View, Language   interface language
Alt+X, Ctrl+Q    exit
"""

HELP_RU = """\
## Список книг
Enter            читать книгу с места, где вы остановились
буквы            фильтр по автору, названию, серии, тегам и имени файла
Backspace, Esc   укоротить фильтр, очистить его
Ins, пробел      отметить книгу (пробел - пока фильтр пуст)
Ctrl+A           отметить все книги в списке; Esc снимает отметки
F9               продолжить чтение: последние открытые книги
F5, Shift+F5     сортировка по любому столбцу, обратный порядок
                 (или щёлкните по заголовку столбца)

## Добавление книг
F2               сканировать папки: только новые и изменённые файлы
F3               добавить: FB2, EPUB, DOCX, ODT, HTML, MD, TXT, ZIP
Библиотека, Папки   какие папки сканировать и брать ли текстовые файлы
Книга узнаётся по содержимому. Если файл переместили или переименовали,
карточка и место чтения останутся при нём после следующего сканирования.
Файлы книг никогда не меняются. Удаляет файл только команда
Книга, Удалить файл с диска.

## Карточка
F4               карточка книги или сразу всех отмеченных книг
Enter            изменить поле; при сканировании ваш вариант сохранится
Del              вернуть то, что записано в файле книги
F5               показать обложку в другой программе
F6, F7           статус и оценка, в том числе для отмеченных книг
F8               убрать из библиотеки; файл останется на диске
Статус «Нет файла»   файл пропал: Книга, Где файл

## Чтение
Вправо, PgDn, пробел     следующая страница
Влево, PgUp, Backspace   предыдущая страница
Home, End                начало и конец книги
Tab                      оглавление
G                        перейти к странице или проценту (50%)
/, N                     поиск, искать дальше
J                        выравнивание по ширине
+, -                     ширина страницы
1, 2, 0                  одна страница, разворот, автоматически
Esc, Q                   назад к списку; место запоминается

## Программа
F10, Alt+буква   меню
Вид, Язык        язык интерфейса
Alt+X, Ctrl+Q    выход
"""

HELP_FR = """\
## La liste des livres
Entrée           lire le livre là où vous l'avez laissé
lettres          filtrer par auteur, titre, série, étiquettes, fichier
Retour, Échap    raccourcir le filtre, l'effacer
Inser, Espace    marquer un livre (Espace : tant que le filtre est vide)
Ctrl+A           marquer toute la liste ; Échap enlève les marques
F9               continuer la lecture : les derniers livres ouverts
F5, Maj+F5       trier par n'importe quelle colonne, inverser l'ordre
                 (ou cliquez sur le titre d'une colonne)

## Ajouter des livres
F2               scanner les dossiers : fichiers nouveaux ou modifiés
F3               ajouter : FB2, EPUB, DOCX, ODT, HTML, MD, TXT, ZIP
Bibliothèque, Dossiers   dossiers à scanner, avec ou sans textes
Un livre est reconnu à son contenu. Si son fichier est déplacé ou
renommé, l'analyse suivante lui rend sa fiche et la position.
Les fichiers ne sont jamais modifiés. Seule la commande
Livre, Supprimer le fichier du disque efface un fichier.

## La fiche
F4               la fiche du livre, ou de tous les livres marqués
Entrée           modifier le champ ; l'analyse garde votre version
Suppr            revenir à ce que dit le fichier du livre
F5               afficher la couverture dans un autre programme
F6, F7           statut et note, aussi pour les livres marqués
F8               retirer de la bibliothèque ; le fichier reste
Statut « Absent »   le fichier a disparu : Livre, Où est le fichier

## Lecture
Droite, PgSuiv, Espace   page suivante
Gauche, PgPréc, Retour   page précédente
Début, Fin               début et fin du livre
Tab                      sommaire
G                        aller à une page ou à un pourcentage (50%)
/, N                     chercher, chercher la suite
J                        justifier les lignes
+, -                     largeur de page
1, 2, 0                  une page, deux pages, automatique
Échap, Q                 retour à la liste ; la position est retenue

## Programme
F10, Alt+lettre  menu
Affichage, Langue   langue de l'interface
Alt+X, Ctrl+Q    quitter
"""

_HELP = {"en": HELP_EN, "ru": HELP_RU, "fr": HELP_FR}


def help_text(lang):
    return _HELP.get(lang, HELP_EN).rstrip("\n")
