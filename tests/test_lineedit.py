from dorlib.ui import LineEdit


def test_pasting_several_lines_loses_none_of_them():
    e = LineEdit("start end")
    e.fresh, e.pos = False, 6
    assert e.handle(("Paste", "первая\n  second \n\nthird\n"))
    assert e.text == "start первая second thirdend"
    assert e.pos == len("start первая second third")


def test_pasting_one_line_keeps_its_spaces():
    e = LineEdit()
    e.handle(("Paste", " a b "))
    assert e.text == " a b "
