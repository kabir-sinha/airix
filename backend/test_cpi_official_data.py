"""
test_cpi_official_data.py
The committed official CPI Airfare file (data_official/, saved by
fetch_cpi_official.py): its count and codes, and that it is unchanged from
the fetch. No network is used.
"""

import csv
import hashlib
import json

import pytest

import fetch_cpi_official as fetch
import official_cpi

JSON_SHA256 = "e9e595ed69addfacb525da7833d8f9b7184167015b6386cbaa505c8c0d97137a"
CSV_SHA256 = "7be2484f26f07454e5962c6f0ad445e1ff8b6220d771b6bbf0a252d4546ac057"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def response():
    return json.loads(fetch.JSON_PATH.read_text(encoding="utf-8"))


def test_the_saved_files_are_unchanged_from_the_fetch():
    assert sha256(fetch.JSON_PATH) == JSON_SHA256
    assert sha256(fetch.CSV_PATH) == CSV_SHA256


def test_69_records_for_airfare_on_base_2024(response):
    records = response["data"]
    assert len(records) == 69 == response["meta_data"]["totalRecords"]
    assert {r["item"] for r in records} == {"Airfare"}
    assert {r["code"] for r in records} == {"07.3.3.1.2.01"}
    assert {r["base_year"] for r in records} == {"2024"}
    assert {r["state"] for r in records} == {"All India"}
    assert {r["sector"] for r in records} == {"Rural", "Urban", "Combined"}
    assert fetch.check(response) == records


def test_the_json_and_csv_are_as_the_fetch_script_writes_them(response, tmp_path):
    assert fetch.json_text(fetch.sorted_response(response)) == fetch.JSON_PATH.read_text(encoding="utf-8")
    fetch.write_csv(fetch.csv_rows(response), tmp_path / "rebuilt.csv")
    assert (tmp_path / "rebuilt.csv").read_bytes() == fetch.CSV_PATH.read_bytes()
    with open(fetch.CSV_PATH, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 69 and tuple(rows[0]) == fetch.CSV_COLUMNS


def test_the_reader_uses_the_committed_csv():
    panel = official_cpi.comparison()
    assert panel["available"] and panel["file"] == fetch.CSV_PATH.name
    assert len(panel["records"]) == 69 and len(panel["series"]) == 23


@pytest.mark.parametrize("change, message", [
    (lambda r: r["data"].pop(), "expected 69"),
    (lambda r: r["data"][0].update(item="Bus fare"), "unexpected item"),
    (lambda r: r["data"][0].update(code="07.3.2"), "unexpected item code"),
    (lambda r: r["data"][0].update(base_year="2012"), "unexpected base year"),
])
def test_the_fetch_fails_loudly_on_a_different_series(response, change, message):
    altered = json.loads(json.dumps(response))
    change(altered)
    with pytest.raises(fetch.FetchError, match=message):
        fetch.check(altered)


def test_the_fetch_uses_https_only():
    with pytest.raises(fetch.FetchError, match="HTTPS"):
        fetch.fetch("http://api.mospi.gov.in/api/cpi/getCPIData")
