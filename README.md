# GSpreadPlus

A wrapper around [gspread](https://pypi.org/project/gspread/) for using a Google Sheet as a simple database.

## Contents
1. [Installation](#installation)
2. [Google credentials](#google-credentials)
3. [Quick start](#quick-start)
4. [Key ideas](#key-ideas)
5. [Connecting](#connecting)
6. [Reading](#reading)
7. [Writing](#writing)
8. [Deleting](#deleting)
9. [Utilities and errors](#utilities-and-errors)

## Installation
Requires Python 3.10 or newer. gspread is installed automatically.

From this repository:
```bash
git clone https://github.com/TheReaper62/GSpread-Plus
cd GSpread-Plus
python -m pip install .
```
From PyPI:
```bash
python -m pip install GSpreadPlus
```

## Google credentials
1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/).
2. Enable the **Google Sheets API** and **Google Drive API**.
3. Create a **service account**, then create and download a **JSON key** for it.
4. Share your spreadsheet with the `client_email` in that file, as **Editor**.

Never commit the key file to Git.

## Quick start
The examples in this guide use this tab, named `Staff`:

| id | name | food |
|----|------|------|
| 1  | Ann  | pizza |
| 2  | Ben  | sushi |

```python
from GSpreadPlus import Spreadclient

client = Spreadclient("credentials.json")
client.connect_document("My Spreadsheet")
client.connect_sheet("Staff")

print(client.get_dime_by_header("Ann", "name"))   # ['1', 'Ann', 'pizza']
client.commit_new_row({"id": 3, "name": "Cat", "food": "ramen"})
client.refresh_sheet()                            # writes the new row
```

## Key ideas
- **Changes are queued.** Call `refresh_sheet()` to write them. Unwritten changes are lost if your script ends.
- **Reads use a local copy** (`client.listed`), which includes queued changes.
- **All values read back as strings.**
- **Indices start at 0.** The exceptions are `header_depth`, `gspread.Cell` objects and `convert_notation`, which count from 1.
- **Searches include the header row** and are case-sensitive.

## Connecting

### `Spreadclient(credentials)`
| Parameter | Type | Description |
|---|---|---|
| `credentials` | `str` or `dict` | Path to the JSON key file, or its parsed contents. |

```python
import json
with open("credentials.json") as f:
    client = Spreadclient(json.load(f))
```

### `connect_document(identifier)`
| Parameter | Type | Description |
|---|---|---|
| `identifier` | `str` | Spreadsheet key, name or full URL. |

### `connect_sheet(identifier="Sheet1", orientation="vertical", header_depth=1, block_width=0)`
| Parameter | Type | Description |
|---|---|---|
| `identifier` | `str` or `int` | Tab name, or position (0 is the first tab). |
| `orientation` | `str` | `"vertical"`: each row is a record. `"horizontal"`: each column is a record. |
| `header_depth` | `int` | Which row (vertical) or column (horizontal) holds the headers. Starts at 1. |
| `block_width` | `int` | Size of each block for `get_block_by_id`. 0 disables it. |

Switching tabs or documents writes any queued changes first.

### `refresh_sheet()`
Writes queued changes, then reloads the tab. No parameters. Text starting with `=` is stored as text, not as a formula.

### Properties
| Property | Description |
|---|---|
| `listed` | All data as a list of rows. |
| `verlisted` | The same data as a list of columns. |
| `headers` | Header names, following `orientation` and `header_depth`. |

## Reading
Where a method has `refresh` (default `False`), `True` calls `refresh_sheet()` first, which also writes queued changes.

### `get_row_by_column(value, column=0, refresh=False)`
Returns the first row with `value` in `column`, or `None`.
- `value` (`str | int`): what to search for.
- `column` (`str | int`): a letter (`"B"`) or index (`1`).

```python
client.get_row_by_column("Ben", "B")   # ['2', 'Ben', 'sushi']
```

### `get_column_by_row(value, row=0, refresh=False)`
Returns the first column with `value` in `row`, or `None`.
- `value` (`str | int`): what to search for.
- `row` (`int`): row index.

```python
client.get_column_by_row("name")   # ['name', 'Ann', 'Ben']
```

### `get_dime_by_header(value, header, refresh=False)`
Searches under a header name. Returns a row (vertical) or column (horizontal), or `None`.
- `value` (`str | int`): what to search for.
- `header` (`str`): header name.

```python
client.get_dime_by_header("sushi", "food")   # ['2', 'Ben', 'sushi']
```

### `get_rows_by_func(function, refresh=False)`
Returns every row for which `function` returns true.
- `function` (callable): takes one row (a list of strings) and returns a `bool`.

```python
food = client.get_header_index("food")
client.get_rows_by_func(lambda row: "pizza" in row[food])   # [['1', 'Ann', 'pizza']]
```

### `get_header_index(header, refresh=False)`
Returns the position of `header` (`str`). Raises `IdentificationError` if it is missing.

```python
client.get_header_index("food")   # 2
```

### `get_block_by_id(identifier)`
Returns `block_width` fields from every record, starting at `identifier`. The header record is included.
- `identifier` (`str | int`): header name or starting index.

```python
client.connect_sheet("Staff", block_width=2)
client.get_block_by_id("name")   # [['name', 'food'], ['Ann', 'pizza'], ['Ben', 'sushi']]
```

## Writing
These parameters are shared by the three append methods:
- `offset` (`int`, default 0): columns to skip from the left (rows from the top when adding a column). With a dictionary, only headers after the offset are matched.
- `refresh` (`bool`, default `True`): sync with the live sheet first. Use `False` when queuing many appends.

Each returns the list of queued `gspread.Cell` objects. Unknown dictionary keys are skipped with a warning.

### `commit_new_row(values, offset=0, refresh=True)`
- `values` (`list | tuple | dict`): cells in order, or `{header: value}`. Dictionaries need vertical orientation.

```python
client.commit_new_row([3, "Cat", "ramen"])
client.refresh_sheet()
```

### `commit_new_multiple_rows(values, offset=0, refresh=True)`
- `values` (`list`): all lists/tuples, or all dictionaries.

With `refresh=True`, rows are written **immediately**. With `False`, they are queued.

```python
client.commit_new_multiple_rows([{"id": 4, "name": "Dan"}, {"id": 5, "name": "Eve"}])
```

### `commit_new_column(values, offset=0, refresh=True)`
- `values` (`list | tuple | dict`): cells from top to bottom, or `{header: value}`. Dictionaries need horizontal orientation.

```python
client.commit_new_column(["city", "Oslo", "Rome"])
client.refresh_sheet()
```

### `update_horizontal_entry(data, primary_key, refresh=False)`
Queues changes to one existing row. Needs vertical orientation.
- `data` (`dict`): `{header: new value}`. It must include the primary key. Keys that aren't headers are ignored.
- `primary_key` (`str`): header used to find the row.
- `refresh` (`bool`): sync first.

```python
client.update_horizontal_entry({"id": 2, "food": "tacos"}, primary_key="id")
client.refresh_sheet()
```

## Deleting
Deletions happen **immediately**, after any queued changes are written.

### `delete_rows(rows)` and `delete_columns(cols)`
The single parameter accepts:

| Form | Meaning |
|---|---|
| `2` | index 2 only |
| `(1, 3)` | indices 1 to 3, inclusive |
| `[1, 3]` | indices 1 and 3 only |

```python
client.delete_rows(1)          # first record below the header
client.delete_columns([0, 2])
```

## Utilities and errors

### `convert_notation(value)`
Converts between A1 notation and `(row, column)`, both starting at 1.
- `value` (`str | tuple | list`)

```python
client.convert_notation("B3")     # (3, 2)
client.convert_notation((3, 2))   # 'B3'
```

### Errors
```python
from GSpreadPlus.errors import IdentificationError, SetupError
```
| Error | Raised when |
|---|---|
| `IdentificationError` | A document, tab, header or row can't be found. |
| `SetupError` | Something isn't connected or configured. |
| `ValueError` / `TypeError` | A parameter is invalid. |
