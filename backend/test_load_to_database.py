"""
test_load_to_database.py
Loads a small set of pipeline outputs into the test database and checks
what is stored.
"""
import hashlib
import math

import pandas as pd
import pytest

import load_to_database
from basket import BASKET_PATH
from database import (
    Base, engine, SessionLocal, PipelineRun, FareObservation, PeriodIndex, SoldOutRate, IndexSeries, DataVersion,
)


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
    pd.DataFrame([{"freq": "weekly", "period_start": "2026-07-06", "period_end": "2026-07-12",
                   "series": "AIRIX", "value": 100.6}]).to_csv(tmp_path / "period_indices.csv", index=False)
    pd.DataFrame([{"collection_round": 2, "route": "DEL-BOM", "sold_out_rate": 0.05}]).to_csv(
        tmp_path / "soldout_rate_daily.csv", index=False)
    pd.DataFrame([{"index": "AIRIX-21", "method": "short index", "freq": "monthly", "period_start": "2026-07-01",
                   "period_end": "2026-07-31", "series": "All-India", "value": 101.03}]).to_csv(
        tmp_path / "index_series.csv", index=False)
    base = {
        "collection_round": 2, "route": "DEL-BOM", "airline": "IndiGo", "flight": "6E101", "channel": "OTA",
        "departure_date": "2026-07-03", "collection_time": "2026-07-02", "booking_horizon": "T+1",
        "fare_class": "Lowest available economy",
    }
    pd.DataFrame([
        {**base, "base_fare": 3800, "fuel_surcharge": 422, "gst": 211, "airport_charges": 376,
         "total_fare": 4809, "convenience_fee": 350, "availability": "Available",
         "quality_status": "Valid", "exclusion_reason": ""},
        {**base, "booking_horizon": "T+7", "total_fare": None, "convenience_fee": 350, "availability": "",
         "quality_status": "Imputed", "exclusion_reason": "Missing fare: imputed in the index"},
    ]).to_csv(tmp_path / "fares_cleaned.csv", index=False)
    monkeypatch.setattr(load_to_database, "HERE", tmp_path)
    yield
    Base.metadata.drop_all(engine)


def test_outputs_are_stored(outputs):
    load_to_database.main()
    session = SessionLocal()
    try:
        valid, missing = session.query(FareObservation).order_by(FareObservation.id).all()
        assert valid.exclusion_reason == "" and valid.channel == "OTA" and valid.airport_charges == 376
        assert missing.total_fare is None and missing.quality_status == "Imputed"
        run = session.query(PipelineRun).one()
        assert run.current_airix == 101.5
        assert run.data_quality_pct == 50.0
        assert session.query(PeriodIndex).one().value == 100.6
        assert session.query(SoldOutRate).one().sold_out_rate == 0.05
        stored = session.query(IndexSeries).one()
        assert (stored.index_name, stored.method, stored.series, stored.value) == (
            "AIRIX-21", "short index", "All-India", 101.03)
        stamp = session.query(DataVersion).one()
        expected = hashlib.sha256(load_to_database.HERE.joinpath("fares_cleaned.csv").read_bytes()).hexdigest()
        assert stamp.fares_cleaned_sha256 == expected
        assert stamp.basket_sha256 == hashlib.sha256(BASKET_PATH.read_bytes()).hexdigest()
        assert stamp.data_as_of == "2026-07-02"          # the last collection day
        assert stamp.method_version == "1.1"
        assert stamp.run_id == run.id
    finally:
        session.close()


def test_text_or_blank_and_number_or_none():
    assert load_to_database.text_or_blank(math.nan) == ""
    assert load_to_database.text_or_blank(None) == ""
    assert load_to_database.text_or_blank("Sold out") == "Sold out"
    assert load_to_database.number_or_none(math.nan) is None
    assert load_to_database.number_or_none(12) == 12.0


def test_only_the_latest_three_runs_are_kept(outputs):
    from database import KEEP_RUNS, RUN_TABLES
    for _ in range(KEEP_RUNS + 2):
        load_to_database.main()
    session = SessionLocal()
    try:
        runs = [r.id for r in session.query(PipelineRun).order_by(PipelineRun.id).all()]
        assert len(runs) == KEEP_RUNS == 3
        assert runs == list(range(runs[0], runs[0] + 3))       # the latest three, in order
        for model in RUN_TABLES:
            stored = {rid for (rid,) in session.query(model.run_id).distinct()}
            assert stored == set(runs), model.__tablename__
    finally:
        session.close()


def test_a_database_made_before_the_basket_stamp_gains_the_column(outputs):
    from sqlalchemy import text
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE data_stamps DROP COLUMN basket_sha256"))
    load_to_database.main()
    session = SessionLocal()
    try:
        assert len(session.query(DataVersion).one().basket_sha256) == 64
    finally:
        session.close()


def test_every_run_id_column_is_indexed():
    from database import Base
    for table in Base.metadata.sorted_tables:
        if "run_id" in table.columns:
            assert any(list(ix.columns.keys())[0] == "run_id" for ix in table.indexes), table.name
