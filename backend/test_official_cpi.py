"""
test_official_cpi.py
The loader for the CPI 2024 Airfare item index placed by hand in
data_official/: what it accepts, what it refuses, and the panel it feeds.
"""

import pandas as pd
import pytest

from official_cpi import MAX_BYTES, OfficialFileError, comparison, find_file, read_series

MONTHLY = {"2026-07": {"airix_21": 101.09, "airix": 100.85}, "2026-08": {"airix_21": 104.44, "airix": 103.99}}


def test_without_a_file_the_panel_says_where_to_place_it(tmp_path):
    panel = comparison(MONTHLY, folder=tmp_path)
    assert panel["available"] is False
    assert panel["place_file_in"] == "backend/data_official/"
    assert "error" not in panel


def test_the_folder_note_is_not_read_as_data(tmp_path):
    (tmp_path / "README.md").write_text("note")
    assert find_file(tmp_path) is None


def test_a_csv_is_shown_beside_airix_with_source_and_range(tmp_path):
    pd.DataFrame({"month": ["2026-06", "2026-07", "2026-08"], "value": [180.2, 181.0, 185.5],
                  "source": "MoSPI CPI release"}).to_csv(tmp_path / "cpi.csv", index=False)
    panel = comparison(MONTHLY, folder=tmp_path)
    assert panel["available"] and panel["source"] == "MoSPI CPI release"
    assert (panel["first_month"], panel["last_month"]) == ("2026-06", "2026-08")
    assert panel["rows"][1] == {"month": "2026-07", "cpi_index": 181.0, "airix_21": 101.09, "airix": 100.85}
    assert panel["rows"][0]["airix"] is None
    assert not {"mae", "rmse", "bias", "error_metric"} & set(panel)


def test_an_xlsx_with_date_and_index_columns_is_read(tmp_path):
    pd.DataFrame({"Date": ["2026-08-01", "2026-07-15"], "Index": [185.5, 181.0]}).to_excel(
        tmp_path / "cpi.xlsx", index=False)
    series, source = read_series(tmp_path / "cpi.xlsx")
    assert series["month"].tolist() == ["2026-07", "2026-08"]
    assert source == "cpi.xlsx"


def test_a_macro_enabled_workbook_is_refused(tmp_path):
    (tmp_path / "cpi.xlsm").write_bytes(b"PK")
    with pytest.raises(OfficialFileError, match="macro-enabled"):
        find_file(tmp_path)
    assert comparison(MONTHLY, folder=tmp_path)["available"] is False
    with pytest.raises(OfficialFileError, match="macro-enabled"):
        read_series(tmp_path / "cpi.xlsm")


def test_a_file_over_5_mb_is_refused(tmp_path):
    big = tmp_path / "cpi.csv"
    big.write_text("month,value\n" + "2026-07,1\n" * (MAX_BYTES // 10 + 1))
    with pytest.raises(OfficialFileError, match="5 MB"):
        read_series(big)


@pytest.mark.parametrize("text, message", [
    ("period,value\n2026-07,1\n", "month"),
    ("month,value\n2026-07,1\n2026-07,2\n", "more than one value"),
    ("month,value\nJuly,n/a\n", "no month"),
])
def test_bad_files_are_refused(tmp_path, text, message):
    (tmp_path / "cpi.csv").write_text(text)
    with pytest.raises(OfficialFileError, match=message):
        read_series(tmp_path / "cpi.csv")


def test_only_one_file_is_read(tmp_path):
    for name in ("a.csv", "b.csv"):
        (tmp_path / name).write_text("month,value\n2026-07,1\n")
    assert "only one" in comparison(MONTHLY, folder=tmp_path)["error"]


def test_workbooks_are_parsed_with_defusedxml():
    import openpyxl.xml
    assert openpyxl.xml.DEFUSEDXML is True
