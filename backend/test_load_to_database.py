"""
test_load_to_database.py
Loads a small set of pipeline outputs into the test database and checks
what is stored.
"""
import math

import pandas as pd
import pytest

import load_to_database
from database import Base, engine, SessionLocal, PipelineRun, FareObservation


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    pd.DataFrame({"collection_round": [1, 2], "airix": [100.0, 101.5]}).to_csv(
        tmp_path / "airix_trend.csv", index=False)
    pd.DataFrame({"collection_round": [1, 2], "DEL-BOM": [100.0, 101.5]}).to_csv(
        tmp_path / "route_indices_by_round.csv", index=False)
    pd.DataFrame({"route": ["DEL-BOM"], "contribution_pp": [1.5]}).to_csv(
        tmp_path / "route_contributions.csv", index=False)
    pd.DataFrame({"collection_round": [1, 2], "date": ["2026-07-01", "2026-07-02"]}).to_csv(
        tmp_path / "round_dates.csv", index=False)
    pd.DataFrame([{
        "collection_round": 2, "route": "DEL-BOM", "airline": "IndiGo", "flight": "IN101",
        "departure_date": "2026-08-16", "collection_time": "2026-08-15", "booking_horizon": "T+1",
        "base_fare": 3800, "fuel_surcharge": 300, "udf": 150, "convenience_fee": 250, "gst": 500,
        "total_fare": 5000, "availability": "Available", "source": "OTA",
        "quality_status": "Valid", "exclusion_reason": "",
    }]).to_csv(tmp_path / "fares_cleaned.csv", index=False)
    monkeypatch.setattr(load_to_database, "HERE", tmp_path)
    yield
    Base.metadata.drop_all(engine)


def test_blank_reason_is_stored_as_empty_string(outputs):
    load_to_database.main()
    session = SessionLocal()
    try:
        fare = session.query(FareObservation).one()
        assert fare.exclusion_reason == ""
        run = session.query(PipelineRun).one()
        assert run.current_airix == 101.5
        assert run.data_quality_pct == 100.0
    finally:
        session.close()


def test_text_or_blank_and_number_or_zero():
    assert load_to_database.text_or_blank(math.nan) == ""
    assert load_to_database.text_or_blank(None) == ""
    assert load_to_database.text_or_blank("Sold out") == "Sold out"
    assert load_to_database.number_or_zero(math.nan) == 0.0
    assert load_to_database.number_or_zero(12) == 12.0
