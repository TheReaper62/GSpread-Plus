import pytest
from fake import Sheet
from GSpreadPlus import Spreadclient

D = [["id", "name", "age"], ["1", "a", "10"]]


def make(data=D, **kw):
    c = Spreadclient.__new__(Spreadclient)
    c.client = c.document = object()
    c.sheet = Sheet(data, **kw)
    c.commits, c.listed, c.orientation, c.header_depth, c.block_width = (
        [],
        None,
        "vertical",
        1,
        0,
    )
    c.refresh_sheet()
    return c


def test_column_letter_and_int_value():
    c = make()
    assert c.get_row_by_column("a", "B") == D[1]
    assert c.get_row_by_column(10, "C") == D[1]


def test_batched_appends_use_one_write():
    c = make()
    c.commit_new_row(["2"], refresh=False)
    c.commit_new_row(["3"], refresh=False)
    c.refresh_sheet()
    assert [r[0] for r in c.listed] == ["id", "1", "2", "3"] and c.sheet.writes == 1


def test_dict_offset():
    cells = make().commit_new_row({"age": 5}, offset=1)
    assert (cells[0].row, cells[0].col) == (3, 3)


def test_new_column():
    c = make()
    c.commit_new_column(["x", "y"])
    c.refresh_sheet()
    assert c.listed[1][3] == "y"


def test_revert_edit_is_kept():
    c = make()
    c.update_horizontal_entry({"id": 1, "name": "b"}, "id")
    c.update_horizontal_entry({"id": 1, "name": "a"}, "id")
    c.refresh_sheet()
    assert c.listed == D


def test_empty_sheet_starts_at_row_one():
    c = make([])
    c.commit_new_row(["h"])
    c.refresh_sheet()
    assert c.listed == [["h"]]


def test_grid_grows():
    c = make(rows=2, cols=3)
    c.commit_new_row(["2", "b", "3", "extra"])
    c.refresh_sheet()
    assert c.sheet.row_count == 3 and c.sheet.col_count == 4


def test_delete_flushes_first():
    c = make()
    c.commit_new_row(["2"], refresh=False)
    c.delete_rows(1)
    assert [r[0] for r in c.listed] == ["id", "2"]


def test_horizontal_lookup():
    c = make([["id", "1", "2"], ["name", "a", "b"]])
    c.orientation = "horizontal"
    assert c.get_dime_by_header("b", "name") == ["2", "b"]


def test_unknown_key_warns():
    with pytest.warns(UserWarning):
        make().commit_new_row({"nope": 1})
