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
from calculate_index import METHOD_VERSION
from database import (
    SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation,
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

    session = SessionLocal()
    try:
        run = PipelineRun(
            run_at=datetime.now(timezone.utc),
            current_airix=current_airix,
            routes_tracked=len(route_cols),
            observations=n_observations,
            data_quality_pct=data_quality_pct,
        )
        session.add(run)
        session.commit()  # commit now so run.id is generated
        run_id = run.id
        print(f"Created pipeline run #{run_id}: AIRIX {current_airix:.4f}")

        for _, row in route_indices.iterrows():
            rnd = int(row["collection_round"])
            for route in route_cols:
                session.add(RouteIndexSnapshot(
                    run_id=run_id, route=route, collection_round=rnd,
                    collection_date=round_dates.get(rnd), index_value=float(row[route]),
                ))

        for _, row in contributions.iterrows():
            session.add(RouteContribution(
                run_id=run_id, route=row["route"], contribution_pp=float(row["contribution_pp"]),
            ))

        for _, row in periods.iterrows():
            session.add(PeriodIndex(
                run_id=run_id, freq=row["freq"], period_start=str(row["period_start"]),
                period_end=str(row["period_end"]), series=row["series"], value=float(row["value"]),
            ))

        last_round = int(route_indices["collection_round"].max())
        session.add(DataVersion(
            run_id=run_id, data_as_of=round_dates[last_round],
            fares_cleaned_sha256=file_sha256(HERE / "fares_cleaned.csv"), method_version=METHOD_VERSION,
        ))

        session.add_all([
            IndexSeries(run_id=run_id, index_name=r["index"], method=r["method"], freq=r["freq"],
                        period_start=str(r["period_start"]), period_end=str(r["period_end"]),
                        series=r["series"], value=float(r["value"]))
            for r in series.to_dict(orient="records")
        ])

        for _, row in sold_out.iterrows():
            session.add(SoldOutRate(
                run_id=run_id, collection_round=int(row["collection_round"]), route=row["route"],
                sold_out_rate=float(row["sold_out_rate"]),
            ))

        for _, row in cleaned.iterrows():
            session.add(FareObservation(
                run_id=run_id,
                collection_round=int(row["collection_round"]),
                route=row["route"],
                airline=row["airline"],
                flight=text_or_blank(row["flight"]),
                channel=text_or_blank(row["channel"]),
                departure_date=row["departure_date"],
                collection_time=row["collection_time"],
                booking_horizon=row["booking_horizon"],
                fare_class=text_or_blank(row.get("fare_class")),
                base_fare=number_or_none(row["base_fare"]),
                fuel_surcharge=number_or_none(row.get("fuel_surcharge")),
                gst=number_or_none(row.get("gst")),
                airport_charges=number_or_none(row.get("airport_charges")),
                total_fare=number_or_none(row["total_fare"]),
                convenience_fee=number_or_none(row.get("convenience_fee")),
                availability=text_or_blank(row["availability"]),
                quality_status=row["quality_status"],
                exclusion_reason=text_or_blank(row.get("exclusion_reason")),
            ))

        session.commit()
    finally:
        session.close()
        engine.dispose()

    print(f"Saved {len(route_indices) * len(route_cols)} route index snapshots")
    print(f"Saved {len(series)} index series values and the data version stamp")
    print(f"Saved {len(contributions)} route contributions, {len(periods)} period values, "
          f"{len(sold_out)} daily sold-out rates")
    print(f"Saved {len(cleaned)} fare observations")
    print(f"All data loaded under pipeline run #{run_id}")


if __name__ == "__main__":
    main()
