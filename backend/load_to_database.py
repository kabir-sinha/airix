"""
load_to_database.py
Saves the pipeline outputs to the SQLite database as a new dated snapshot,
so earlier runs stay available.
"""

import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from database import (
    SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation, engine, init_db,
)

HERE = Path(__file__).resolve().parent


def text_or_blank(value):
    """CSV blanks are read as NaN; store them as an empty string."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value)


def number_or_zero(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0.0
    return float(value)


def main():
    init_db()  # ensure tables exist

    airix_trend = pd.read_csv(HERE / "airix_trend.csv")
    route_indices = pd.read_csv(HERE / "route_indices_by_round.csv")
    contributions = pd.read_csv(HERE / "route_contributions.csv")
    cleaned = pd.read_csv(HERE / "fares_cleaned.csv")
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
        print(f"Created pipeline run #{run_id}: AIRIX {current_airix}")

        for _, row in route_indices.iterrows():
            rnd = int(row["collection_round"])
            for route in route_cols:
                session.add(RouteIndexSnapshot(
                    run_id=run_id,
                    route=route,
                    collection_round=rnd,
                    collection_date=round_dates.get(rnd),
                    index_value=float(row[route]),
                ))

        for _, row in contributions.iterrows():
            session.add(RouteContribution(
                run_id=run_id,
                route=row["route"],
                contribution_pp=float(row["contribution_pp"]),
            ))

        for _, row in cleaned.iterrows():
            session.add(FareObservation(
                run_id=run_id,
                collection_round=int(row["collection_round"]),
                route=row["route"],
                airline=row["airline"],
                flight=text_or_blank(row["flight"]),
                departure_date=row["departure_date"],
                collection_time=row["collection_time"],
                booking_horizon=row["booking_horizon"],
                base_fare=number_or_zero(row["base_fare"]),
                fuel_surcharge=number_or_zero(row.get("fuel_surcharge")),
                udf=number_or_zero(row.get("udf")),
                convenience_fee=number_or_zero(row.get("convenience_fee")),
                gst=number_or_zero(row.get("gst")),
                total_fare=number_or_zero(row["total_fare"]),
                availability=text_or_blank(row["availability"]),
                source=text_or_blank(row["source"]),
                quality_status=row["quality_status"],
                exclusion_reason=text_or_blank(row.get("exclusion_reason")),
            ))

        session.commit()
    finally:
        session.close()
        engine.dispose()

    print(f"Saved {len(route_indices) * len(route_cols)} route index snapshots")
    print(f"Saved {len(contributions)} route contributions")
    print(f"Saved {len(cleaned)} fare observations")
    print(f"All data loaded under pipeline run #{run_id}")


if __name__ == "__main__":
    main()
