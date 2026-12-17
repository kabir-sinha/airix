"""
Tests for adapters/filed_tariffs.py, the --filed-tariffs cleaning option and
pipeline.py --source. They use tests_fixtures/sample_filed_tariffs.csv, a
made-up sample file (see tests_fixtures/README.md).
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from adapters.filed_tariffs import (
    CHANNEL, QUOTE_COLUMNS, SCHEMA, FiledTariffError, check_row, convert, read_filed_tariffs,
)
from basket import read_basket
from clean_data import add_filed_tariffs, clean
from pipeline import main as pipeline_main

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "tests_fixtures" / "sample_filed_tariffs.csv"
BASKET_ROUTES = set(read_basket()["route"])
PERIOD = {d.strftime("%Y-%m-%d") for d in pd.date_range("2026-07-01", "2026-08-31")}


def sample():
    return read_filed_tariffs(SAMPLE)


def good_row(**changes):
    row = {"carrier": "IndiGo", "flight": "6E901", "route": "DEL-BOM", "departure_date": "2026-08-31",
           "fare_class": "Saver", "base_fare": "3100", "gst": "155", "airport_charges": "376",
           "total_fare": "3631", "filed_on": "2026-08-10"}
    return {**row, **changes}


def test_the_sample_converts_to_the_quote_schema_the_cleaning_step_reads():
    quotes, rejected = convert(sample(), BASKET_ROUTES, PERIOD)
    panel_columns = pd.read_csv(HERE / "fares_scraped.csv", nrows=0).columns
    assert list(quotes.columns) == list(QUOTE_COLUMNS) == list(panel_columns)
    assert len(quotes) == 4 and len(rejected) == 5
    assert (quotes["channel"] == CHANNEL).all()
    first = quotes.iloc[0]
    assert first["airline"] == "IndiGo" and first["collection_time"] == "2026-08-10"
    assert first["booking_horizon"] == "T+21" and first["fuel_surcharge"] == 0
    assert (quotes["base_fare"] + quotes["gst"] + quotes["airport_charges"] == quotes["total_fare"]).all()


def test_each_bad_sample_row_is_rejected_with_its_reason():
    _, rejected = convert(sample(), BASKET_ROUTES, PERIOD)
    reasons = dict(zip(rejected["line"], rejected["reason"]))
    assert "total_fare 3600 does not equal base_fare + gst + airport_charges (3526)" in reasons[6]
    assert "departure_date is not a date" in reasons[7]
    assert "route DEL-GOI is not in the basket" in reasons[8]
    assert "booking horizon T+10 is not one of" in reasons[9]
    assert "gst is negative" in reasons[10]


@pytest.mark.parametrize("changes, reason", [
    ({"filed_on": "2026-09-01", "departure_date": "2026-09-22"}, "filed_on is outside the collection period"),
    ({"departure_date": "2026-08-01"}, "departure_date is before filed_on"),
    ({"filed_on": "10/08/2026"}, "filed_on is not a date"),
    ({"base_fare": "0", "total_fare": "531"}, "base_fare is not above zero"),
    ({"total_fare": "abc"}, "total_fare is not a number"),
    ({"carrier": " "}, "carrier is blank"),
])
def test_a_row_breaking_one_check_gets_that_reason(changes, reason):
    assert check_row(good_row(), BASKET_ROUTES, PERIOD) == []
    reasons = check_row(good_row(**changes), BASKET_ROUTES, PERIOD)
    assert any(r.startswith(reason) for r in reasons), reasons


def test_a_file_without_the_schema_columns_is_refused(tmp_path):
    path = tmp_path / "filed.csv"
    path.write_text(",".join(c for c in SCHEMA if c != "filed_on") + "\n")
    with pytest.raises(FiledTariffError, match="missing column"):
        read_filed_tariffs(path)
    path.write_text(",".join(SCHEMA) + ",fuel\n")
    with pytest.raises(FiledTariffError, match="unknown column"):
        read_filed_tariffs(path)


def test_filed_tariffs_join_the_panel_and_go_through_the_same_checks():
    panel = pd.read_csv(HERE / "fares_scraped.csv").head(20)
    panel.insert(0, "collection_round", 1)
    panel.insert(0, "record_id", range(1, len(panel) + 1))
    round_dates = pd.DataFrame({"collection_round": range(1, 63), "date": sorted(PERIOD)})
    merged, rejected = add_filed_tariffs(panel, SAMPLE, round_dates, BASKET_ROUTES)
    filed = merged[merged["channel"] == CHANNEL]
    assert len(filed) == 4 and len(rejected) == 5
    assert filed["record_id"].tolist() == [21, 22, 23, 24]
    assert (filed["collection_round"] == 41).all()  # 10 August 2026
    cleaned = clean(merged)
    assert set(cleaned.loc[cleaned["channel"] == CHANNEL, "quality_status"]) <= {"Valid", "Flagged"}


def test_the_pipeline_passes_a_filed_tariff_source_to_the_cleaning_step():
    with patch("pipeline.subprocess.run") as run:
        run.return_value = MagicMock(returncode=0)
        assert pipeline_main(["--source", "filed-tariffs", str(SAMPLE)]) == 0
        args = {Path(call.args[0][1]).name: call.args[0][2:] for call in run.call_args_list}
    assert args["clean_data.py"] == ["--filed-tariffs", str(SAMPLE.resolve())]
    assert args["calculate_index.py"] == []


def test_the_pipeline_refuses_an_unknown_source_or_a_missing_file(tmp_path):
    with patch("pipeline.subprocess.run") as run:
        assert pipeline_main(["--source", "airline-feed", str(SAMPLE)]) == 1
        assert pipeline_main(["--source", "filed-tariffs", str(tmp_path / "none.csv")]) == 1
        run.assert_not_called()
