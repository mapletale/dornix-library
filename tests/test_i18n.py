import ast
import pathlib
import re

import pytest

from dorlib import i18n
from dorlib.app import App, BIND, MENU_ALT
from dorlib.helptext import help_text
from dorlib.themes import THEMES
from dorlib.ui import parse_hot

SRC = pathlib.Path(__file__).resolve().parent.parent / "dorlib"


def _literals():
    found = {t["title"] for t in THEMES.values()}
    for f in SRC.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("_", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant)):
                found.add(node.args[0].value)
    return found


@pytest.mark.parametrize("lang", ["ru", "fr"])
def test_all_strings_translated(lang):
    table = i18n._TABLES[lang]
    assert _literals() == set(table)
    for s, t in table.items():
        assert re.findall(r"%[\d.]*[sd%]", s) == re.findall(r"%[\d.]*[sd%]", t), s
        assert ("&" in s) == ("&" in t), s


@pytest.mark.parametrize("lang", ["en", "ru", "fr"])
def test_menus(lang):
    i18n.set_language(lang)
    try:
        menus = App._build_menus(App.__new__(App))
        tops = [parse_hot(t)[0][parse_hot(t)[1]].lower() for t, _x in menus]
        assert len(set(tops)) == len(tops) == len(MENU_ALT), tops
        for title, items in menus:
            items = [it for it in items if it]
            hots = [parse_hot(label)[0][parse_hot(label)[1]].lower() for label, _cmd in items]
            assert len(set(hots)) == len(hots), (title, hots)
            assert all(hasattr(App, "cmd_" + cmd) for _l, cmd in items)
        assert all(hasattr(App, "cmd_" + cmd) for cmd in BIND.values())
    finally:
        i18n.set_language("en")


def test_help_fits_the_screen():
    texts = {lang: help_text(lang).split("\n") for lang in ("en", "ru", "fr")}
    assert len({sum(l.startswith("## ") for l in t) for t in texts.values()}) == 1
    for lines in texts.values():
        assert max(map(len, lines)) <= 72
