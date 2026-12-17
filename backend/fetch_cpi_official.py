"""
fetch_cpi_official.py
Fetches the official CPI (Base: 2024 = 100) All India index for the item
Airfare (07.3.3.1.2.01) from MoSPI's getCPIData API and saves it unchanged in
data_official/: the response as JSON (records sorted, pretty-printed) and a
CSV with year, month, sector, index, inflation and imputation.

Run by hand: python fetch_cpi_official.py
Standard library only; one HTTPS request; no API key.
"""

import calendar
import csv
import json
import sys
import urllib.request
from pathlib import Path

URL = ("https://api.mospi.gov.in/api/cpi/getCPIData"
       "?base_year=2024&series=Current&state_code=1&item_code=294&limit=100")
TIMEOUT_SECONDS = 30
EXPECTED_RECORDS = 69
EXPECTED_ITEM = "Airfare"
EXPECTED_CODE = "07.3.3.1.2.01"
EXPECTED_BASE_YEAR = "2024"
SECTORS = ("Rural", "Urban", "Combined")
CSV_COLUMNS = ("year", "month", "sector", "index", "inflation", "imputation")

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "data_official"
JSON_PATH = OUT_DIR / "cpi2024_airfare_all_india.json"
CSV_PATH = OUT_DIR / "cpi2024_airfare_all_india.csv"

MONTH_NUMBER = {name: number for number, name in enumerate(calendar.month_name) if name}


class FetchError(RuntimeError):
    """The response is not the expected series."""


def record_key(record):
    """Year, calendar month, then Rural, Urban, Combined."""
    return (int(record["year"]), MONTH_NUMBER[record["month"]], SECTORS.index(record["sector"]))


def check(response):
    """Fail loudly unless the response is the 69-record Airfare series on base 2024."""
    records = response.get("data")
    if not isinstance(records, list):
        raise FetchError("the response has no data list")
    if len(records) != EXPECTED_RECORDS:
        raise FetchError(f"expected {EXPECTED_RECORDS} records, got {len(records)}")
    for record in records:
        if record.get("item") != EXPECTED_ITEM:
            raise FetchError(f"unexpected item: {record.get('item')!r}")
        if record.get("code") != EXPECTED_CODE:
            raise FetchError(f"unexpected item code: {record.get('code')!r}")
        if record.get("base_year") != EXPECTED_BASE_YEAR:
            raise FetchError(f"unexpected base year: {record.get('base_year')!r}")
        if record.get("sector") not in SECTORS or record.get("month") not in MONTH_NUMBER:
            raise FetchError(f"unexpected sector or month: {record.get('sector')!r} {record.get('month')!r}")
    keys = [record_key(r) for r in records]
    if len(set(keys)) != len(keys):
        raise FetchError("more than one record for a month and sector")
    months = {k[:2] for k in keys}
    if len(months) * len(SECTORS) != EXPECTED_RECORDS:
        raise FetchError("every month must have Rural, Urban and Combined")
    return records


def sorted_response(response):
    """The response with its records in year, month, sector order; values unchanged."""
    records = check(response)
    return {**response, "data": sorted(records, key=record_key)}


def json_text(response):
    return json.dumps(response, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def csv_rows(response):
    return [{column: record[column] for column in CSV_COLUMNS} for record in response["data"]]


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fetch(url=URL):
    if not url.startswith("https://"):
        raise FetchError("only HTTPS is used")
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as reply:
        if reply.status != 200:
            raise FetchError(f"HTTP {reply.status}")
        return json.loads(reply.read().decode("utf-8"))


def main():
    response = sorted_response(fetch())
    OUT_DIR.mkdir(exist_ok=True)
    JSON_PATH.write_text(json_text(response), encoding="utf-8")
    write_csv(csv_rows(response), CSV_PATH)
    print(f"{len(response['data'])} records saved to {JSON_PATH.name} and {CSV_PATH.name}")


if __name__ == "__main__":
    try:
        main()
    except (FetchError, OSError, ValueError, KeyError) as error:
        print(f"fetch failed: {error}", file=sys.stderr)
        sys.exit(1)
