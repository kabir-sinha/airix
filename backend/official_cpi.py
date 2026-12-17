"""
official_cpi.py
Reads the official CPI (Base: 2024 = 100) All India index for the item
Airfare (07.3.3.1.2.01) from data_official/: one .csv or .xlsx, up to 5 MB
(.xlsm is refused), with columns year, month, sector, index and inflation, as
saved by fetch_cpi_official.py. Only sector "Combined" forms the series; the
Method table also shows Rural and Urban. Nothing is downloaded here, and the
series is shown alone: AIRIX's demonstration figures are not compared with it.

A file that cannot be used gives a fixed reason code and message; the detail
is logged on the server only, never returned.
"""

import calendar
import logging
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OFFICIAL_DIR = HERE / "data_official"
ITEM_CODE = "07.3.3.1.2.01"
ITEM_NAME = "Official CPI Airfare index, All India (Base 2024 = 100)"
READABLE = (".csv", ".xlsx")
REFUSED = (".xlsm",)
MAX_BYTES = 5 * 1024 * 1024
PLACE_FILE = "backend/data_official/"
ACCEPTED = "one .csv or .xlsx file, up to 5 MB, with columns year, month, sector, index and inflation"
COLUMNS = ("year", "month", "sector", "index", "inflation")
SECTORS = ("Rural", "Urban", "Combined")
SERIES_SECTOR = "Combined"
TABLE_MONTHS = 5

MESSAGES = {
    "no_file": "No official CPI file has been placed.",
    "too_many_files": "More than one .csv or .xlsx file is in the folder; place only one.",
    "macro_workbook": "Macro-enabled workbooks are not read.",
    "not_csv_xlsx": "The file is not a .csv or .xlsx file.",
    "too_large": "The file is larger than 5 MB.",
    "unreadable": "The file could not be read as a table.",
    "missing_columns": "The file needs the columns year, month, sector, index and inflation.",
    "no_values": "The file has no Combined month with a numeric index.",
    "duplicate_month": "The file has more than one value for a month and sector.",
}

log = logging.getLogger(__name__)
MONTH_NUMBER = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}


class OfficialFileError(ValueError):
    """The file in data_official/ cannot be used; code is one of MESSAGES."""

    def __init__(self, code):
        if code not in MESSAGES:
            raise KeyError(code)
        super().__init__(code)
        self.code = code


def find_file(folder=OFFICIAL_DIR):
    """The one readable file in the folder, None if there is none; refuses .xlsm and more than one file."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    files = [p for p in sorted(folder.iterdir()) if p.is_file() and not p.name.startswith(".")]
    if any(p.suffix.lower() in REFUSED for p in files):
        raise OfficialFileError("macro_workbook")
    readable = [p for p in files if p.suffix.lower() in READABLE]
    if len(readable) > 1:
        raise OfficialFileError("too_many_files")
    return readable[0] if readable else None


def _month_number(text):
    text = str(text).strip()
    if text.isdigit() and 1 <= int(text) <= 12:
        return int(text)
    return MONTH_NUMBER.get(text.lower())


def read_records(path):
    """
    Every usable row: year, month (YYYY-MM), month name as given, sector,
    index and inflation (None where the source leaves it blank), sorted.
    """
    path = Path(path)
    if path.suffix.lower() in REFUSED:
        raise OfficialFileError("macro_workbook")
    if path.suffix.lower() not in READABLE:
        raise OfficialFileError("not_csv_xlsx")
    if path.stat().st_size > MAX_BYTES:
        raise OfficialFileError("too_large")
    try:
        if path.suffix.lower() == ".csv":
            table = pd.read_csv(path, dtype=str, keep_default_na=False)
        else:
            table = pd.read_excel(path, engine="openpyxl", dtype=str, keep_default_na=False)
    except Exception as error:  # pandas and openpyxl raise many types
        log.warning("official CPI file %s unreadable (%s)", path.name, type(error).__name__)
        raise OfficialFileError("unreadable") from None
    table.columns = [str(c).strip().lower() for c in table.columns]
    if not set(COLUMNS) <= set(table.columns):
        raise OfficialFileError("missing_columns")

    years = pd.to_numeric(table["year"], errors="coerce")
    months = table["month"].map(_month_number)
    index = pd.to_numeric(table["index"], errors="coerce")
    inflation = pd.to_numeric(table["inflation"].replace("", None), errors="coerce")
    records = pd.DataFrame({
        "year": years, "month_number": months, "month_name": table["month"].str.strip(),
        "sector": table["sector"].str.strip(), "index": index, "inflation": inflation,
    })
    records = records[records["sector"].isin(SECTORS)].dropna(subset=["year", "month_number", "index"])
    if records.empty or not (records["sector"] == SERIES_SECTOR).any():
        raise OfficialFileError("no_values")
    records["year"] = records["year"].astype(int)
    records["month_number"] = records["month_number"].astype(int)
    if records.duplicated(["year", "month_number", "sector"]).any():
        raise OfficialFileError("duplicate_month")
    records["month"] = [f"{y:04d}-{m:02d}" for y, m in zip(records["year"], records["month_number"])]
    records["sector_order"] = records["sector"].map(SECTORS.index)
    return records.sort_values(["month", "sector_order"]).reset_index(drop=True)


def _number(value):
    return None if pd.isna(value) else float(value)


def table_rows(records, months=TABLE_MONTHS):
    """
    The latest months: Rural, Urban and Combined index, and the Combined change
    on the previous month in per cent (computed here, to 1 decimal).
    """
    by_month = {}
    for r in records.itertuples():
        by_month.setdefault(r.month, {})[r.sector] = float(r.index)
    combined = [m for m in sorted(by_month) if SERIES_SECTOR in by_month[m]]
    rows = []
    for position, month in enumerate(combined[-months:], start=max(len(combined) - months, 0)):
        previous = by_month[combined[position - 1]][SERIES_SECTOR] if position > 0 else None
        current = by_month[month][SERIES_SECTOR]
        rows.append({
            "month": month,
            "rural": by_month[month].get("Rural"),
            "urban": by_month[month].get("Urban"),
            "combined": current,
            "combined_change_pct": round((current / previous - 1) * 100, 1) if previous else None,
        })
    return rows


def unavailable(code):
    return {"available": False, "reason": code, "message": MESSAGES[code]}


def comparison(folder=OFFICIAL_DIR):
    """
    The Method table's content. Without a usable file: a fixed reason code and
    message. With one: the records (year, month, sector, index, inflation),
    the Combined series and the latest months for the table.
    """
    base = {"item_code": ITEM_CODE, "item": ITEM_NAME, "place_file_in": PLACE_FILE, "accepted": ACCEPTED}
    path = None
    try:
        path = find_file(folder)
        if path is None:
            return {**base, **unavailable("no_file")}
        records = read_records(path)
    except OfficialFileError as error:
        log.warning("official CPI file %s not used: %s", path.name if path else "-", error.code)
        return {**base, **unavailable(error.code)}
    combined = records[records["sector"] == SERIES_SECTOR]
    return {
        **base, "available": True, "file": path.name,
        "first_month": combined["month"].iloc[0], "last_month": combined["month"].iloc[-1],
        "records": [{"year": int(r.year), "month": r.month_name, "sector": r.sector,
                     "index": float(r.index), "inflation": _number(r.inflation)} for r in records.itertuples()],
        "series": [{"month": r.month, "index": float(r.index)} for r in combined.itertuples()],
        "rows": table_rows(records),
    }
