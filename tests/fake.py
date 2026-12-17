import gspread


class Sheet:
    def __init__(s, data, rows=1000, cols=26):
        s.data = [list(r) for r in data]
        s.row_count = rows
        s.col_count = cols
        s.writes = 0
        s.reads = 0

    def get_all_values(s):
        s.reads += 1
        d = [list(r) for r in s.data]
        while d and not any(d[-1]):
            d.pop()
        if not d:
            return [[]]
        w = max(max([i + 1 for i, v in enumerate(r) if v] + [0]) for r in d)
        return [(r + [""] * w)[:w] for r in d]

    def update_cells(s, cells):
        if any(c.row > s.row_count or c.col > s.col_count for c in cells):
            raise RuntimeError("exceeds grid limits")
        s.writes += 1
        for c in cells:
            while len(s.data) < c.row:
                s.data.append([])
            r = s.data[c.row - 1]
            r += [""] * (c.col - len(r))
            r[c.col - 1] = str(c.value)

    def add_rows(s, n):
        s.row_count += n

    def add_cols(s, n):
        s.col_count += n

    def delete_rows(s, a, b=None):
        del s.data[a - 1 : (b or a)]

    def delete_columns(s, a, b=None):
        for r in s.data:
            del r[a - 1 : (b or a)]
