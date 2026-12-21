"""
load_to_database.py
Saves the pipeline outputs to the SQLite database as a new dated snapshot,
so earlier runs stay available.
"""

import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from basket import BASKET_PATH
from calculate_index import METHOD_VERSION
from sqlalchemy import delete, insert, select, text

from database import (
    KEEP_RUNS, RUN_TABLES, SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation,
    PeriodIndex, SoldOutRate, IndexSeries, DataVersion, engine, init_db,
)

HERE = Path(__file__).resolve().parent


def text_or_blank(value):
    """CSV blanks are read as NaN; store them as an empty string."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value)


def number_or_none(value):
    """CSV blanks are read as NaN; store them as NULL."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return float(value)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def quote_row(row):
    """One cleaned quote as a FareObservation row (without run_id)."""
    return {
        "collection_round": int(row["collection_round"]),
        "route": row["route"],
        "airline": row["airline"],
        "flight": text_or_blank(row["flight"]),
        "channel": text_or_blank(row["channel"]),
        "departure_date": row["departure_date"],
        "collection_time": row["collection_time"],
        "booking_horizon": row["booking_horizon"],
        "fare_class": text_or_blank(row.get("fare_class")),
        "base_fare": number_or_none(row["base_fare"]),
        "fuel_surcharge": number_or_none(row.get("fuel_surcharge")),
        "gst": number_or_none(row.get("gst")),
        "airport_charges": number_or_none(row.get("airport_charges")),
        "total_fare": number_or_none(row["total_fare"]),
        "convenience_fee": number_or_none(row.get("convenience_fee")),
        "availability": text_or_blank(row["availability"]),
        "quality_status": row["quality_status"],
        "exclusion_reason": text_or_blank(row.get("exclusion_reason")),
    }


def delete_old_runs(session, keep=KEEP_RUNS):
    """Deletes every run but the latest `keep`, with their rows in every table. Returns the deleted run ids."""
    kept = select(PipelineRun.id).order_by(PipelineRun.id.desc()).limit(keep).scalar_subquery()
    old = [rid for (rid,) in session.execute(select(PipelineRun.id).where(PipelineRun.id.not_in(kept)))]
    if old:
        for model in RUN_TABLES:
            session.execute(delete(model).where(model.run_id.in_(old)))
        session.execute(delete(PipelineRun).where(PipelineRun.id.in_(old)))
    return old


def main():
    init_db()  # ensure tables exist

    airix_trend = pd.read_csv(HERE / "airix_trend.csv")
    route_indices = pd.read_csv(HERE / "route_indices_by_round.csv")
    contributions = pd.read_csv(HERE / "route_contributions.csv")
    cleaned = pd.read_csv(HERE / "fares_cleaned.csv")
    periods = pd.read_csv(HERE / "period_indices.csv")
    series = pd.read_csv(HERE / "index_series.csv")
    sold_out = pd.read_csv(HERE / "soldout_rate_daily.csv")
    round_dates = pd.read_csv(HERE / "round_dates.csv").set_index("collection_round")["date"].to_dict()

    current_airix = float(airix_trend["airix"].iloc[-1])
    route_cols = [c for c in route_indices.columns if c != "collection_round"]
    n_observations = len(cleaned)
    valid_count = int((cleaned["quality_status"] == "Valid").sum())
    data_quality_pct = round((valid_count / n_observations) * 100, 1)

    last_round = int(route_indices["collection_round"].max())
    rows = {
        RouteIndexSnapshot: [
            {"route": route, "collection_round": int(r["collection_round"]),
             "collection_date": round_dates.get(int(r["collection_round"])), "index_value": float(r[route])}
            for r in route_indices.to_dict(orient="records") for route in route_cols
        ],
        RouteContribution: [
            {"route": r["route"], "contribution_pp": float(r["contribution_pp"])}
            for r in contributions.to_dict(orient="records")
        ],
        PeriodIndex: [
            {"freq": r["freq"], "period_start": str(r["period_start"]), "period_end": str(r["period_end"]),
             "series": r["series"], "value": float(r["value"])}
            for r in periods.to_dict(orient="records")
        ],
        DataVersion: [{"data_as_of": round_dates[last_round], "method_version": METHOD_VERSION,
                       "fares_cleaned_sha256": file_sha256(HERE / "fares_cleaned.csv"),
                       "basket_sha256": file_sha256(BASKET_PATH)}],
        IndexSeries: [
            {"index_name": r["index"], "method": r["method"], "freq": r["freq"], "period_start": str(r["period_start"]),
             "period_end": str(r["period_end"]), "series": r["series"], "value": float(r["value"])}
            for r in series.to_dict(orient="records")
        ],
        SoldOutRate: [
            {"collection_round": int(r["collection_round"]), "route": r["route"], "sold_out_rate": float(r["sold_out_rate"])}
            for r in sold_out.to_dict(orient="records")
        ],
        FareObservation: [quote_row(r) for r in cleaned.to_dict(orient="records")],
    }

    session = SessionLocal()
    try:
        # One transaction: the new run, its rows, and the removal of runs beyond the latest KEEP_RUNS.
        run = PipelineRun(run_at=datetime.now(timezone.utc), current_airix=current_airix,
                          routes_tracked=len(route_cols), observations=n_observations,
                          data_quality_pct=data_quality_pct)
        session.add(run)
        session.flush()  # assigns run.id
        run_id = run.id
        for model, table_rows in rows.items():
            session.execute(insert(model), [{"run_id": run_id, **r} for r in table_rows])
        removed = delete_old_runs(session)
        session.commit()
    finally:
        session.close()

    with engine.connect() as connection:  # give the space of deleted runs back to the file system
        connection.execute(text("VACUUM"))
    engine.dispose()

    print(f"Created pipeline run #{run_id}: AIRIX {current_airix:.4f}; removed {len(removed)} older run(s)")
    print(f"Saved {len(route_indices) * len(route_cols)} route index snapshots")
    print(f"Saved {len(series)} index series values and the data version stamp")
    print(f"Saved {len(contributions)} route contributions, {len(periods)} period values, "
          f"{len(sold_out)} daily sold-out rates")
    print(f"Saved {len(cleaned)} fare observations")
    print(f"All data loaded under pipeline run #{run_id}")


if __name__ == "__main__":
    main()
