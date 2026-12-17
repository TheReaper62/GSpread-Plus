"""
GSpreadPlus: A GSpread Wrapper of a Google Sheets API Wrapper
Description:
This module provides a high-level interface for interacting with Google Sheets as a database
Author: Joel Khor
License: MIT License
"""

from __future__ import annotations
from typing import Optional, Callable, Any, Literal
from functools import wraps
import warnings

import gspread

from .errors import IdentificationError, SetupError
from .types import SheetOrientation

__all__ = ("Spreadclient",)


def requirements_exists(*requirements):
    """Decorator to check if object has requirements"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            nonlocal requirements
            if requirements[0] == "*":
                requirements = ["client", "document", "sheet"]
            if args[0].client is None and "client" in requirements:
                raise SetupError("Client has not been initialised")
            if args[0].document is None and "document" in requirements:
                raise SetupError("Document has not been connected")
            if args[0].sheet is None and "sheet" in requirements:
                raise SetupError("Sheet within document has not been connected")
            return func(*args, **kwargs)

        return wrapper

    return decorator


class Spreadclient:
    """The base GSpreadPlus Client to interact with Google Sheets"""

    def __init__(self, credentials: str | dict[str, str]):
        if isinstance(credentials, str):  # Name of Credentials File (.json)
            self.client = gspread.service_account(filename=credentials)
        elif isinstance(credentials, dict):  # Dictionary of Credentials
            self.client = gspread.service_account_from_dict(credentials)
        else:
            self.client = None
            raise SetupError(f"Invalid Credentials of type '{type(credentials)}'")

        self.document: Optional[gspread.Spreadsheet] = None
        self.sheet: Optional[gspread.Worksheet] = None
        self.listed: Optional[list[list[Any]]] = None
        self.blocklisted: Optional[dict[str, list[list[Any]]]] = None
        self.commits: list[gspread.Cell] = []
        self.orientation: SheetOrientation = "vertical"
        self.header_depth: int = 0
        self.block_width: int = 0

    @property
    def verlisted(self) -> Optional[list[list[Any]]]:
        """Column-wise view of `listed`, built only when asked for"""
        if self.listed is None:
            return None
        return [list(col) for col in zip(*self.listed)]

    @requirements_exists("client")
    def connect_document(self, identifier: str) -> None:
        """Connect to a Google Sheets Document by key, name or url"""
        if self.commits:
            self.refresh_sheet()  # write pending changes before leaving the sheet

        if identifier.startswith(("http://", "https://")):
            methods = [self.client.open_by_url]
        else:
            methods = [self.client.open_by_key, self.client.open]
        for method in methods:
            try:
                document = method(identifier)
                break
            except gspread.SpreadsheetNotFound:
                continue
        else:
            raise IdentificationError(
                f"Document <{identifier}> not found by key, name or url"
            )

        self.document = document
        self.sheet = None
        self.listed = None
        self.blocklisted = None
        self.orientation = "vertical"
        self.header_depth = 0
        self.block_width = 0

    @requirements_exists("client", "document")
    def connect_sheet(
        self,
        identifier: str | int = "Sheet1",
        orientation: SheetOrientation = "vertical",
        header_depth: int = 1,
        block_width: int = 0,
    ) -> None:
        """Connect to sheet within the connected document by name or index"""
        if orientation not in ("vertical", "horizontal"):
            raise ValueError(
                f"orientation <{orientation}> must be 'vertical' or 'horizontal'"
            )
        if not isinstance(header_depth, int) or header_depth < 1:
            raise ValueError(
                f"header_depth <{header_depth}> must be a positive integer"
            )
        if not isinstance(block_width, int) or block_width < 0:
            raise ValueError(
                f"block_width <{block_width}> must be 0 or a positive integer"
            )
        if not isinstance(identifier, (str, int)):
            raise TypeError(f"Invalid sheet identifier of type '{type(identifier)}'")

        if self.commits:
            self.refresh_sheet()  # pending cells belong to the OLD sheet
        try:
            if isinstance(identifier, str):
                sheet = self.document.worksheet(identifier)
            else:
                sheet = self.document.get_worksheet(identifier)
        except gspread.WorksheetNotFound as e:
            raise IdentificationError(f"Sheet <{identifier}> not found") from e

        self.sheet = sheet
        self.orientation = orientation
        self.header_depth = header_depth
        self.block_width = block_width
        self.refresh_sheet()

    def _flush(self) -> None:
        """Send all pending cells in one request, growing the grid if needed"""
        if not self.commits:
            return
        extra_rows = max(c.row for c in self.commits) - self.sheet.row_count
        extra_cols = max(c.col for c in self.commits) - self.sheet.col_count
        if extra_rows > 0:
            self.sheet.add_rows(extra_rows)
        if extra_cols > 0:
            self.sheet.add_cols(extra_cols)
        self.sheet.update_cells(self.commits)
        self.commits = []

    def _fetch(self) -> None:
        values = self.sheet.get_all_values()
        self.listed = [] if values == [[]] else values

    def _queue(self, cells: list[tuple[int, int, Any]]) -> list[gspread.Cell]:
        """Queue (row, col, value) triples (1-based) and mirror them in the cache"""
        added = [gspread.Cell(row=r, col=c, value=v) for r, c, v in cells]
        self.commits.extend(added)
        for r, c, v in cells:
            if v is None:  # the API leaves such cells untouched
                continue
            width = max(c, len(self.listed[0]) if self.listed else 0)
            while len(self.listed) < r:
                self.listed.append([""] * width)
            for row in self.listed:
                row.extend([""] * (width - len(row)))
            self.listed[r - 1][c - 1] = (
                str(v).upper() if isinstance(v, bool) else str(v)
            )
        return added

    @requirements_exists("*")
    def refresh_sheet(self) -> None:
        """Push pending changes and fetch the latest data from the sheet"""
        self._flush()
        self._fetch()

    @staticmethod
    def _column_index(column: str | int) -> int:
        if isinstance(column, int):
            return column
        if isinstance(column, str) and column.isascii() and column.isalpha():
            return gspread.utils.a1_to_rowcol(f"{column}1")[1] - 1
        raise TypeError(f"Invalid Column identifier <{column!r}>")

    @requirements_exists("*")
    def get_row_by_column(
        self, value: str | int, column: str | int = 0, refresh: bool = False
    ) -> Optional[list[Any]]:
        """Get the first row that matches the value in the specified column"""
        if refresh:
            self.refresh_sheet()
        index = self._column_index(column)
        value = str(value)  # the sheet returns every cell as a string
        return next((row for row in self.listed if row[index] == value), None)

    @requirements_exists("*")
    def get_rows_by_func(self, function: Callable, refresh: bool = False) -> list[Any]:
        """Get all rows that match the condition specified in the function"""
        if refresh:
            self.refresh_sheet()
        return [row for row in self.listed if function(row)]

    @requirements_exists("*")
    def get_column_by_row(
        self, value: str | int, row: int = 0, refresh: bool = False
    ) -> Optional[list[Any]]:
        """Get the first column that matches the value in the specified row"""
        if refresh:
            self.refresh_sheet()
        if not isinstance(row, int):
            raise TypeError(f"Invalid row identifier of type '{type(row)}'")
        value = str(value)
        if not self.listed or value not in self.listed[row]:
            return None
        index = self.listed[row].index(value)
        return [r[index] for r in self.listed]

    @requirements_exists("*")
    def get_dime_by_header(
        self, value: str | int, header: str | int, refresh: bool = False
    ) -> Optional[list[Any]]:
        """Get the first row/column that matches the value in the specified header"""
        index = self.get_header_index(header, refresh=refresh)
        if self.orientation == "vertical":
            return self.get_row_by_column(value, index)
        return self.get_column_by_row(value, index)

    @requirements_exists("*")
    def get_block_by_id(self, identifier: str | int) -> list[list[Any]]:
        """Get a block of data by its identifier"""
        if self.block_width == 0:
            raise SetupError("Block Width is not set, cannot get block by ID")
        if isinstance(identifier, str):
            start = self.get_header_index(identifier)
        elif isinstance(identifier, int):
            start = identifier
        else:
            raise TypeError(f"Invalid Block Identifier of type '{type(identifier)}'")
        end = start + self.block_width
        records = self.listed if self.orientation == "vertical" else self.verlisted
        return [record[start:end] for record in records]

    @requirements_exists("*")
    def get_header_index(self, header: str | int, refresh: bool = False) -> int:
        """Get the index of the specified header"""
        if refresh:
            self.refresh_sheet()
        headers = self.headers
        try:
            return headers.index(str(header))
        except ValueError:
            raise IdentificationError(
                f"Header '{header}' not found at depth {self.header_depth} in "
                f"{self.orientation} orientation. Headers: {headers[:5]}"
            ) from None

    def _place(self, records: list, offset: int, start: int, along: str) -> list:
        """Turn records into (row, col, value). along='row' appends rows"""
        is_dict = isinstance(records[0], dict)
        if any(
            isinstance(r, dict) != is_dict or not isinstance(r, (list, tuple, dict))
            for r in records
        ):
            raise TypeError("values must be all lists/tuples or all dicts")
        if is_dict:
            needed = "vertical" if along == "row" else "horizontal"
            if self.orientation != needed:
                raise SetupError(
                    f"Appending a {along} by header needs {needed} orientation"
                )
            positions = {}
            for i, name in enumerate(self.headers[offset:], offset):
                positions.setdefault(name, i)
            if not positions:
                raise SetupError(f"No headers found (offset={offset})")

        cells = []
        for n, record in enumerate(records):
            if is_dict:
                unknown = [k for k in record if str(k) not in positions]
                if unknown:
                    warnings.warn(
                        f"Keys {unknown} not found in headers, skipped", stacklevel=3
                    )
                pairs = [
                    (positions[str(k)], v)
                    for k, v in record.items()
                    if str(k) in positions
                ]
            else:
                pairs = list(enumerate(record, offset))
            for i, v in pairs:
                line = start + n + 1
                cells.append((line, i + 1, v) if along == "row" else (i + 1, line, v))
        return cells

    @requirements_exists("*")
    def commit_new_row(
        self, values: list | tuple | dict, offset: int = 0, refresh: bool = True
    ) -> list[gspread.Cell]:
        """
        Queue one new row and return the queued cells. It is written on the next
        refresh_sheet(). `refresh=True` (default) first syncs with the live sheet;
        use `refresh=False` when appending repeatedly to avoid extra requests.
        `offset` is the number of columns to skip from the left.
        """
        if refresh:
            self.refresh_sheet()
        return self._queue(self._place([values], offset, len(self.listed), "row"))

    @requirements_exists("*")
    def commit_new_multiple_rows(
        self, values: list, offset: int = 0, refresh: bool = True
    ) -> list[gspread.Cell]:
        """
        Queue several rows and return the queued cells. With `refresh=True`
        (default) they are written immediately.
        """
        if not values:
            return []
        if refresh:
            self.refresh_sheet()
        added = self._queue(self._place(list(values), offset, len(self.listed), "row"))
        if refresh:
            self.refresh_sheet()
        return added

    @requirements_exists("*")
    def commit_new_column(
        self, values: list | tuple | dict, offset: int = 0, refresh: bool = True
    ) -> list[gspread.Cell]:
        """
        Queue one new column and return the queued cells.
        `offset` is the number of rows to skip from the top.
        """
        if refresh:
            self.refresh_sheet()
        width = len(self.listed[0]) if self.listed else 0
        return self._queue(self._place([values], offset, width, "column"))

    @requirements_exists("*")
    def update_horizontal_entry(
        self, data: dict[str, Any], primary_key: str, refresh: bool = False
    ) -> None:
        """Queue updates to a row (in vertical data), found by its primary key"""
        if not isinstance(data, dict):
            raise TypeError(f"data should be a dict, not {type(data)}")
        if self.orientation != "vertical":
            raise SetupError("update_horizontal_entry needs vertical orientation")
        if refresh:
            self.refresh_sheet()
        key_col = self.get_header_index(primary_key)
        key = str(data[primary_key])
        for row_index in range(self.header_depth, len(self.listed)):
            if self.listed[row_index][key_col] == key:
                break
        else:
            raise IdentificationError(f"No row with {primary_key} = {key!r}")

        headers, row = self.headers, self.listed[row_index]
        cells = []
        for k, v in data.items():
            if str(k) in headers:
                col = headers.index(str(k))
                if v is not None and row[col] != str(v):
                    cells.append((row_index + 1, col + 1, v))
        self._queue(cells)

    def convert_notation(self, value: str | tuple | list):
        """Util to convert between A1 Notation and [row,col] Notation"""
        if isinstance(value, str):
            return gspread.utils.a1_to_rowcol(value)
        elif isinstance(value, list) or isinstance(value, tuple):
            return gspread.utils.rowcol_to_a1(value[0], value[1])
        else:
            raise TypeError(f"Invalid Input <{value}> not A1 Notation or [row,col]")

    def _delete(self, items: int | list[int] | tuple[int, int], dimension: str) -> None:
        if isinstance(items, int):
            spans = [(items, items)]
        elif isinstance(items, tuple) and len(items) == 2:
            spans = [items]
        elif isinstance(items, list):
            spans = [(i, i) for i in set(items)]
        else:
            raise TypeError(
                "Expected an index, a (start, end) tuple or a list of indices"
            )
        if any(start < 0 or end < start for start, end in spans):
            raise ValueError(f"Invalid indices: {items}")

        self._flush()  # pending cells must land before indices shift
        delete = (
            self.sheet.delete_rows if dimension == "ROWS" else self.sheet.delete_columns
        )
        if len(spans) == 1:
            delete(spans[0][0] + 1, spans[0][1] + 1)
        elif spans:
            # one atomic request, bottom-up so earlier indices stay valid
            self.document.batch_update(
                {
                    "requests": [
                        {
                            "deleteDimension": {
                                "range": {
                                    "sheetId": self.sheet.id,
                                    "dimension": dimension,
                                    "startIndex": start,
                                    "endIndex": end + 1,
                                }
                            }
                        }
                        for start, end in sorted(spans, reverse=True)
                    ]
                }
            )
        self._fetch()

    @requirements_exists("*")
    def delete_rows(self, rows: int | list[int] | tuple[int, int]) -> None:
        """Delete rows (0-based): an index, an inclusive (start, end) tuple or a list"""
        self._delete(rows, "ROWS")

    @requirements_exists("*")
    def delete_columns(self, cols: int | list[int] | tuple[int, int]) -> None:
        """Delete columns (0-based): an index, an inclusive (start, end) tuple or a list"""
        self._delete(cols, "COLUMNS")

    @property
    @requirements_exists("*")
    def headers(self) -> list[str]:
        """Get the headers considering orientation and header depth"""
        depth = self.header_depth - 1
        if self.orientation == "vertical":
            return self.listed[depth] if depth < len(self.listed) else []
        return (
            [row[depth] for row in self.listed]
            if self.listed and depth < len(self.listed[0])
            else []
        )
