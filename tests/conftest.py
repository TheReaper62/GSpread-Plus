import pytest
from fake import Sheet
from GSpreadPlus import Spreadclient


@pytest.fixture
def client():
    c = Spreadclient.__new__(Spreadclient)  # skips the Google login
    c.client = c.document = object()
    c.sheet = Sheet([["id", "name"], ["1", "a"]])
    c.commits, c.orientation, c.header_depth, c.block_width = [], "vertical", 1, 0
    c.refresh_sheet()
    return c


def test_find_row(client):
    assert client.get_row_by_column("a", "B") == ["1", "a"]


def test_missing_header(client):
    from GSpreadPlus.errors import IdentificationError

    with pytest.raises(IdentificationError):
        client.get_header_index("nope")
