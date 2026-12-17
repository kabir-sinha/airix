"""
test_official_cpi.py
The reader for the official CPI Airfare file in data_official/: what it
accepts, what it refuses (with fixed reason codes, never error text), and the
table it feeds.
"""

import logging

import pandas as pd
import pytest

import official_cpi
from official_cpi import MAX_BYTES, MESSAGES, OfficialFileError, comparison, find_file, read_records, table_rows

HEADER = "year,month,sector,index,inflation\n"


def official_csv(months):
    """Rows for Rural, Urban and Combined for each (year, month name, combined index)."""
    lines = [f"{y},{m},{s},{v + d:.2f},\n" for y, m, v in months for s, d in (("Rural", 10), ("Urban", -5), ("Combined", 0))]
    return HEADER + "".join(lines)


SIX_MONTHS = [(2026, "June", 120.0), (2026, "July", 125.46), (2026, "August", 135.49),
              (2026, "September", 136.69), (2026, "October", 154.95), (2026, "November", 148.0)]


def test_without_a_file_the_panel_says_where_to_place_it(tmp_path):
    panel = comparison(folder=tmp_path)
    assert panel["available"] is False and panel["reason"] == "no_file"
    assert panel["place_file_in"] == "backend/data_official/"


def test_notes_and_the_saved_json_are_not_read_as_data(tmp_path):
    for name in ("README.md", "SOURCE.md", "cpi2024_airfare_all_india.json"):
        (tmp_path / name).write_text("{}")
    assert find_file(tmp_path) is None
    (tmp_path / "cpi.csv").write_text(official_csv(SIX_MONTHS))
    assert find_file(tmp_path).name == "cpi.csv"


def test_the_official_file_gives_the_combined_series_and_the_latest_five_months(tmp_path):
    (tmp_path / "cpi.csv").write_text(official_csv(SIX_MONTHS))
    panel = comparison(folder=tmp_path)
    assert panel["available"] and panel["file"] == "cpi.csv"
    assert (panel["first_month"], panel["last_month"]) == ("2026-06", "2026-11")
    assert [p["index"] for p in panel["series"]] == [v for _, _, v in SIX_MONTHS]
    assert [r["month"] for r in panel["rows"]] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert panel["rows"][0] == {"month": "2026-07", "rural": 135.46, "urban": 120.46, "combined": 125.46,
                                "combined_change_pct": round((125.46 / 120.0 - 1) * 100, 1)}
    assert panel["rows"][-1]["combined_change_pct"] == -4.5
    assert set(panel["records"][0]) == {"year", "month", "sector", "index", "inflation"}
    assert len(panel["records"]) == 18 and panel["records"][0]["inflation"] is None
    assert not {"mae", "rmse", "bias", "error_metric"} & set(panel)
    assert not any("airix" in key for row in panel["rows"] for key in row)


def test_month_on_month_change_needs_the_previous_month(tmp_path):
    (tmp_path / "cpi.csv").write_text(official_csv(SIX_MONTHS[:2]))
    rows = table_rows(read_records(tmp_path / "cpi.csv"))
    assert rows[0]["combined_change_pct"] is None and rows[1]["combined_change_pct"] == 4.5


def test_an_xlsx_is_read(tmp_path):
    pd.DataFrame({"Year": ["2026", "2026"], "Month": ["August", "July"], "Sector": ["Combined", "Combined"],
                  "Index": ["135.49", "125.46"], "Inflation": ["20.85", "22.94"]}).to_excel(tmp_path / "cpi.xlsx", index=False)
    records = read_records(tmp_path / "cpi.xlsx")
    assert records["month"].tolist() == ["2026-07", "2026-08"]
    assert records["inflation"].tolist() == [22.94, 20.85]


def test_a_macro_enabled_workbook_is_refused(tmp_path):
    (tmp_path / "cpi.xlsm").write_bytes(b"PK")
    with pytest.raises(OfficialFileError) as caught:
        find_file(tmp_path)
    assert caught.value.code == "macro_workbook"
    assert comparison(folder=tmp_path)["reason"] == "macro_workbook"


def test_a_file_over_5_mb_is_refused(tmp_path):
    big = tmp_path / "cpi.csv"
    big.write_text(HEADER + "2026,July,Combined,1,\n" * (MAX_BYTES // 20 + 1))
    assert comparison(folder=tmp_path)["reason"] == "too_large"


@pytest.mark.parametrize("text, code", [
    ("month,value\n2026-07,1\n", "missing_columns"),
    (HEADER + "2026,July,Combined,1,\n2026,July,Combined,2,\n", "duplicate_month"),
    (HEADER + "2026,July,Combined,n/a,\n", "no_values"),
    (HEADER + "2026,July,Rural,1,\n", "no_values"),
])
def test_bad_files_are_refused_with_a_fixed_code(tmp_path, text, code):
    (tmp_path / "cpi.csv").write_text(text)
    panel = comparison(folder=tmp_path)
    assert panel["available"] is False and panel["reason"] == code and panel["message"] == MESSAGES[code]


def test_only_one_file_is_read(tmp_path):
    for name in ("a.csv", "b.csv"):
        (tmp_path / name).write_text(official_csv(SIX_MONTHS))
    assert comparison(folder=tmp_path)["reason"] == "too_many_files"


def test_a_file_of_another_type_is_refused(tmp_path):
    (tmp_path / "cpi.txt").write_text("x")
    with pytest.raises(OfficialFileError) as caught:
        read_records(tmp_path / "cpi.txt")
    assert caught.value.code == "not_csv_xlsx"


def test_read_errors_become_unreadable_and_their_text_stays_in_the_log(tmp_path, monkeypatch, caplog):
    (tmp_path / "cpi.csv").write_text(HEADER)
    secret = "secret detail /private/path/cpi.csv"

    def broken(*args, **kwargs):
        raise ValueError(secret)

    monkeypatch.setattr(official_cpi.pd, "read_csv", broken)
    with caplog.at_level(logging.WARNING, logger="official_cpi"):
        panel = comparison(folder=tmp_path)
    assert panel["reason"] == "unreadable" and panel["message"] == MESSAGES["unreadable"]
    assert secret not in str(panel) and "/private/" not in str(panel)
    assert "cpi.csv" in caplog.text and secret not in caplog.text and str(tmp_path) not in caplog.text


def test_every_refusal_returns_only_fixed_text(tmp_path):
    for code, message in MESSAGES.items():
        error = OfficialFileError(code)
        assert str(error) == code and error.code == code and message.endswith(".")
    with pytest.raises(KeyError):
        OfficialFileError("anything else")


def test_workbooks_are_parsed_with_defusedxml():
    import openpyxl.xml
    assert openpyxl.xml.DEFUSEDXML is True
