"""Import data from the legacy Excel workbook (.xlsx / .xlsm)."""
from __future__ import annotations

import re
import warnings
from datetime import date, datetime, timedelta

from . import logic


class ImportResult:
    def __init__(self):
        self.tracker_rows: list[dict] = []
        self.tracker_sheets: list[str] = []
        self.registers: dict[int, list[dict]] = {}
        self.warnings: list[str] = []


def _cell_date(v, row_vals=None):
    """Converts a cell to ISO date text, keeps 'n/a', resolves '=P5+1' formulas."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (int, float)):
        # Excel serial date
        if 20000 < v < 80000:
            return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
        return None
    s = str(v).strip()
    if not s:
        return None
    if s.lower() in ("n/a", "na"):
        return "n/a"
    m = re.fullmatch(r"=\s*([A-Z]+)(\d+)\s*([+-])\s*(\d+)", s.upper())
    if m and row_vals is not None:
        col = _col_index(m.group(1))
        base = logic.to_date(row_vals.get(col)) if isinstance(row_vals, dict) else None
        if base:
            delta = int(m.group(4)) * (1 if m.group(3) == "+" else -1)
            return (base + timedelta(days=delta)).isoformat()
        return None
    d = logic.to_date(s.split("\n")[0])
    return d.isoformat() if d else None


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _text(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = str(v).strip()
    return s or None


def is_tracker_sheet(ws) -> bool:
    a1 = str(ws.cell(1, 1).value or "").lower()
    return "vo received" in a1 or ("received" in a1 and "wsp" in a1)


def is_register_sheet(ws) -> bool:
    a1 = str(ws.cell(1, 1).value or "").strip().upper()
    return a1 == "VO REGISTER"


def read_workbook(path: str) -> ImportResult:
    import openpyxl
    res = ImportResult()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb_val = openpyxl.load_workbook(path, data_only=True, read_only=False)
        wb_raw = openpyxl.load_workbook(path, data_only=False, read_only=False)

    for ws in wb_val.worksheets:
        if is_tracker_sheet(ws):
            res.tracker_sheets.append(ws.title)
            res.tracker_rows.extend(_read_tracker(ws, wb_raw[ws.title], res))
        elif is_register_sheet(ws):
            year = _sheet_year(ws.title)
            if year:
                res.registers[year] = _read_register(ws, year)
    if not res.tracker_sheets:
        res.warnings.append("No VO tracker sheet (header 'VO Received by WSP Date' in A1) was found.")
    return res


def _sheet_year(title: str):
    m = re.search(r"(20\d\d)", title)
    return int(m.group(1)) if m else None


def _read_tracker(ws, ws_raw, res: ImportResult) -> list[dict]:
    rows = []
    max_col = 32
    for r in range(2, ws.max_row + 1):
        vals = {c: ws.cell(r, c).value for c in range(1, max_col + 1)}
        if not any(v not in (None, "") for v in vals.values()):
            continue
        raw = {c: ws_raw.cell(r, c).value for c in range(1, max_col + 1)}
        # where cached value is missing but a formula exists, use formula text
        for c in vals:
            if vals[c] is None and isinstance(raw[c], str) and raw[c].startswith("="):
                vals[c] = raw[c]
        vo = {}
        for c in range(1, max_col + 1):
            key = logic.COL_TO_KEY[c]
            kind = logic.FIELD_KIND[key]
            v = vals[c]
            if kind == "date":
                vo[key] = _cell_date(v, vals)
            elif kind in ("money", "pct"):
                vo[key] = logic.to_num(v)
            else:
                vo[key] = _text(v)
        if vo.get("vo_type"):
            vo["vo_type"] = logic.norm_type(vo["vo_type"])
        if not vo.get("received_date") and not vo.get("project") and not vo.get("subject"):
            continue
        rows.append(vo)
    return rows


REG_MAP = {
    "date": "entry_date", "no.": "seq", "project": "project", "contract no.": "contract_no",
    "vo no.": "vo_no", "description": "description", "amount lkr": "amount", "amount": "amount",
    "copies": "copies", "voc meeting date": "voc_dates", "comments": "comments",
    "comments received": "comments_received",
    "approved vo decisions sent to pmu": "sent_pmu",
}


def _read_register(ws, year) -> list[dict]:
    header_row = 3
    headers = {}
    for c in range(1, ws.max_column + 1):
        h = ws.cell(header_row, c).value
        if h is not None:
            headers[c] = " ".join(str(h).split())
    rows = []
    last = {"entry_date": None, "project": None, "contract_no": None}
    for r in range(header_row + 1, ws.max_row + 1):
        vals = {c: ws.cell(r, c).value for c in range(1, ws.max_column + 1)}
        if not any(v not in (None, "") for v in vals.values()):
            continue
        rec = {"officers": {}}
        for c, v in vals.items():
            if v in (None, ""):
                continue
            h = headers.get(c, f"Column {c}")
            key = REG_MAP.get(h.strip().lower())
            text = logic.fmt_date(v) if isinstance(v, datetime) else _text(v)
            if key:
                rec[key] = text
            else:
                rec["officers"][h] = text
        if rec.get("amount") is not None:
            n = logic.to_num(rec["amount"])
            if n is not None:
                rec["amount"] = logic.fmt_money(n)
        # fill-down grouped cells
        for k in ("entry_date", "project", "contract_no"):
            if rec.get(k):
                last[k] = rec[k]
            else:
                rec[k] = last[k]
        if not (rec.get("description") or rec.get("vo_no")):
            continue
        d = logic.to_date(rec.get("entry_date"))
        rec["entry_iso"] = d.isoformat() if d else None
        rows.append(rec)
    return rows
