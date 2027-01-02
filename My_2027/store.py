"""Two small tables (checkins, goals) kept in a Google Sheet, or a local file when no Sheet is set up."""
from __future__ import annotations

import json
import os
from pathlib import Path


class LocalStore:
    private_cloud = False

    def __init__(self, path):
        self.path = Path(path)

    def _all(self):
        return json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def read(self, table):
        return self._all().get(table, [])

    def upsert(self, table, key, rows):
        data = self._all()
        current = data.setdefault(table, [])
        index = {str(r.get(key)): r for r in current}
        for row in rows:
            if str(row[key]) in index:
                index[str(row[key])].update(row)
            else:
                current.append(dict(row))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), "utf-8")
        os.replace(tmp, self.path)


class SheetStore:
    """One worksheet per table, one header row. New fields become new columns on the right."""
    private_cloud = True

    def __init__(self, spreadsheet):
        self.book = spreadsheet

    @classmethod
    def connect(cls, credentials, url):
        import gspread
        return cls(gspread.service_account_from_dict(dict(credentials)).open_by_url(url))

    def _sheet(self, table):
        for ws in self.book.worksheets():
            if ws.title == table:
                return ws
        return self.book.add_worksheet(title=table, rows=500, cols=40)

    def read(self, table):
        values = self._sheet(table).get_all_values()
        if not values:
            return []
        header = values[0]
        rows = [dict(zip(header, line + [""] * (len(header) - len(line)))) for line in values[1:]]
        return [r for r in rows if any(r.values())]

    def upsert(self, table, key, rows):
        # Always works from a fresh read, so rows edited by hand in the Sheet are kept.
        ws = self._sheet(table)
        values = ws.get_all_values() or [[]]
        header = [h for h in values[0]]
        for row in rows:
            header += [k for k in row if k not in header]
        body = [line + [""] * (len(header) - len(line)) for line in values[1:]]
        key_col = header.index(key)
        index = {_norm_key(line[key_col]): i for i, line in enumerate(body) if line[key_col]}
        touched = set()
        for row in rows:
            i = index.get(_norm_key(row[key]))
            if i is None:
                body.append([""] * len(header))
                i = index[_norm_key(row[key])] = len(body) - 1
            for field, value in row.items():
                body[i][header.index(field)] = value
            touched.add(i)
        if ws.row_count < len(body) + 1 or ws.col_count < len(header):
            ws.resize(rows=max(ws.row_count, len(body) + 200), cols=max(ws.col_count, len(header) + 10))
        updates = [{"range": "A1", "values": [header]}] if header != values[0] else []
        updates += [{"range": f"A{i + 2}", "values": [body[i]]} for i in sorted(touched)]
        # RAW keeps typed text as text: "=1+1" in a note never becomes a formula.
        ws.batch_update(updates, value_input_option="RAW")


def _norm_key(value):
    """Match 1/5/2027 (a date retyped in Sheets) with 2027-01-05."""
    text = str(value).strip()
    parts = text.split("/")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f"{int(parts[2]):04d}-{int(parts[0]):02d}-{int(parts[1]):02d}"
    return text
