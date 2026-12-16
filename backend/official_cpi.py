"""
official_cpi.py
Reads the CPI 2024 all-India Airfare item index (07.3.3.1.2.01) from a file
placed by hand in data_official/ (one .csv or .xlsx, up to 5 MB; .xlsm is
refused). Nothing is downloaded. The series is shown beside the AIRIX
monthly values; no error metric is computed between them.
"""

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OFFICIAL_DIR = HERE / "data_official"
ITEM_CODE = "07.3.3.1.2.01"
ITEM_NAME = "CPI 2024 all-India Airfare item index"
READABLE = (".csv", ".xlsx")
REFUSED = (".xlsm",)
MAX_BYTES = 5 * 1024 * 1024
PLACE_FILE = "backend/data_official/"
ACCEPTED = "one .csv or .xlsx file, up to 5 MB, with columns month (or date) and value (or index)"


class OfficialFileError(ValueError):
    """The file in data_official/ cannot be used."""


def find_file(folder=OFFICIAL_DIR):
    """The one readable file in the folder, None if there is none; refuses .xlsm and more than one file."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    files = [p for p in sorted(folder.iterdir())
             if p.is_file() and not p.name.startswith(".") and p.name != "README.md"]
    refused = [p.name for p in files if p.suffix.lower() in REFUSED]
    if refused:
        raise OfficialFileError(f"macro-enabled workbooks are not read: {refused[0]}")
    readable = [p for p in files if p.suffix.lower() in READABLE]
    if len(readable) > 1:
        raise OfficialFileError("place only one .csv or .xlsx file in data_official/")
    return readable[0] if readable else None


def read_series(path):
    """Month (YYYY-MM) and value, sorted, plus the source text."""
    path = Path(path)
    if path.suffix.lower() in REFUSED:
        raise OfficialFileError(f"macro-enabled workbooks are not read: {path.name}")
    if path.suffix.lower() not in READABLE:
        raise OfficialFileError(f"not a .csv or .xlsx file: {path.name}")
    if path.stat().st_size > MAX_BYTES:
        raise OfficialFileError(f"{path.name} is larger than 5 MB")
    table = pd.read_csv(path) if path.suffix.lower() == ".csv" else pd.read_excel(path, engine="openpyxl")
    table.columns = [str(c).strip().lower() for c in table.columns]

    month_column = "month" if "month" in table else "date" if "date" in table else None
    value_column = "value" if "value" in table else "index" if "index" in table else None
    if month_column is None or value_column is None:
        raise OfficialFileError("the file needs a month (or date) column and a value (or index) column")
    months = pd.to_datetime(table[month_column].astype(str), errors="coerce").dt.strftime("%Y-%m")
    values = pd.to_numeric(table[value_column], errors="coerce")
    series = pd.DataFrame({"month": months, "value": values}).dropna()
    if series.empty:
        raise OfficialFileError("no month with a numeric value in the file")
    if series["month"].duplicated().any():
        raise OfficialFileError("more than one value for a month")
    sources = sorted({str(s).strip() for s in table.get("source", pd.Series(dtype=str)).dropna() if str(s).strip()})
    source = "; ".join(sources) if sources else path.name
    return series.sort_values("month").reset_index(drop=True), source


def comparison(airix_monthly, folder=OFFICIAL_DIR):
    """
    The panel's content. airix_monthly: {month: {"airix_21": v, "airix": v}}.
    Without a file: where to place it. With one: its source, month range and
    the rows side by side.
    """
    base = {"item_code": ITEM_CODE, "item": ITEM_NAME, "place_file_in": PLACE_FILE, "accepted": ACCEPTED}
    try:
        path = find_file(folder)
        if path is None:
            return {**base, "available": False}
        series, source = read_series(path)
    except OfficialFileError as error:
        return {**base, "available": False, "error": str(error)}
    rows = [{"month": m, "cpi_index": round(float(v), 4), **airix_monthly.get(m, {"airix_21": None, "airix": None})}
            for m, v in zip(series["month"], series["value"])]
    return {**base, "available": True, "file": path.name, "source": source,
            "first_month": rows[0]["month"], "last_month": rows[-1]["month"], "rows": rows}
