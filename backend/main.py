"""
main.py
FastAPI service for AIRIX. Serves the latest pipeline run from the SQLite
database, read-only, through GET endpoints.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func

from calculate_index import HORIZON_ORDER, lead_time_measures
from database import (
    SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation, PeriodIndex, SoldOutRate,
)
from index_math import weighted_airix

DATA_DIR = Path(__file__).resolve().parent
ROUTE_PATTERN = r"^[A-Z]{3}-[A-Z]{3}$"
FREQUENCIES = ("daily", "weekly", "monthly")
BREAKDOWN_FIELDS = ["base_fare", "fuel_surcharge", "gst", "airport_charges"]

app = FastAPI(title="AIRIX API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET"],
    allow_headers=[],
)


def load_weights():
    return pd.read_csv(DATA_DIR / "route_weights.csv").set_index("route")["weight"].to_dict()


def get_latest_run(session):
    run = session.query(PipelineRun).order_by(PipelineRun.id.desc()).first()
    if not run:
        raise HTTPException(status_code=404, detail="No pipeline runs found. Run load_to_database.py first.")
    return run


def latest_round(session, run_id):
    return (
        session.query(func.max(RouteIndexSnapshot.collection_round))
        .filter(RouteIndexSnapshot.run_id == run_id)
        .scalar()
    )


def snapshots_by_round(session, run_id):
    by_round, dates = {}, {}
    for s in session.query(RouteIndexSnapshot).filter(RouteIndexSnapshot.run_id == run_id).all():
        by_round.setdefault(s.collection_round, {})[s.route] = s.index_value
        dates[s.collection_round] = s.collection_date
    return by_round, dates


def check_freq(freq):
    if freq not in FREQUENCIES:
        raise HTTPException(status_code=400, detail="freq must be daily, weekly, or monthly")


def rounded(value, digits):
    """Round for display; NaN (no data) becomes None."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return round(float(value), digits)


@app.get("/api/summary")
def get_summary():
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        max_round = latest_round(session, latest.id)
        by_round, dates = snapshots_by_round(session, latest.id)
        weights = load_weights()
        # Change on the previous day, from unrounded values: the same comparison as calculate_index.py.
        change = None
        if max_round in by_round and max_round - 1 in by_round:
            change = weighted_airix(by_round[max_round], weights) - weighted_airix(by_round[max_round - 1], weights)
        latest_quotes = (
            session.query(FareObservation.availability)
            .filter(FareObservation.run_id == latest.id, FareObservation.collection_round == max_round,
                    FareObservation.quality_status != "Excluded", FareObservation.total_fare.isnot(None))
            .all()
        )
        sold_out = sum(1 for (a,) in latest_quotes if a == "Sold Out")
        return {
            "current_airix": round(latest.current_airix, 1),
            "change_vs_previous": rounded(change, 1),
            "latest_date": dates.get(max_round),
            "routes_tracked": latest.routes_tracked,
            "observations": latest.observations,
            "data_quality_pct": latest.data_quality_pct,
            "sold_out_rate_pct": round(sold_out / len(latest_quotes) * 100, 1) if latest_quotes else None,
        }
    finally:
        session.close()


@app.get("/api/index/history")
def get_index_history(freq: str = "daily"):
    check_freq(freq)
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        if freq == "daily":
            weights = load_weights()
            by_round, dates = snapshots_by_round(session, latest.id)
            return [
                {"date": dates[rnd], "airix": round(weighted_airix(by_round[rnd], weights), 2)}
                for rnd in sorted(by_round) if dates.get(rnd)
            ]
        rows = (
            session.query(PeriodIndex)
            .filter(PeriodIndex.run_id == latest.id, PeriodIndex.freq == freq, PeriodIndex.series == "AIRIX")
            .order_by(PeriodIndex.period_start)
            .all()
        )
        return [{"date": p.period_end, "period_start": p.period_start, "airix": round(p.value, 2)} for p in rows]
    finally:
        session.close()


@app.get("/api/routes")
def get_routes():
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        max_round = latest_round(session, latest.id)
        snaps = (
            session.query(RouteIndexSnapshot)
            .filter(RouteIndexSnapshot.run_id == latest.id, RouteIndexSnapshot.collection_round == max_round)
            .all()
        )
        return [{"route": s.route, "current_index": round(s.index_value, 1)} for s in snaps]
    finally:
        session.close()


@app.get("/api/routes/{route}")
def get_route_detail(route: str = PathParam(pattern=ROUTE_PATTERN)):
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        max_round = latest_round(session, latest.id)
        snaps = {
            s.collection_round: s.index_value
            for s in session.query(RouteIndexSnapshot).filter(
                RouteIndexSnapshot.run_id == latest.id,
                RouteIndexSnapshot.route == route,
                RouteIndexSnapshot.collection_round.in_([max_round - 1, max_round]),
            )
        }
        if max_round not in snaps:
            raise HTTPException(status_code=404, detail=f"Route '{route}' not found")
        own_index_change = snaps[max_round] - snaps[max_round - 1] if max_round - 1 in snaps else None

        # Valid quotes of the latest collection day, as in leadtime_by_route.csv.
        fares = (
            session.query(FareObservation)
            .filter(
                FareObservation.run_id == latest.id,
                FareObservation.route == route,
                FareObservation.collection_round == max_round,
                FareObservation.quality_status == "Valid",
            )
            .all()
        )
        if not fares:
            raise HTTPException(status_code=404, detail=f"No fare data for '{route}'")
        quotes = pd.DataFrame([{
            "airline": f.airline, "flight": f.flight, "channel": f.channel,
            "booking_horizon": f.booking_horizon, "total_fare": f.total_fare,
            **{field: getattr(f, field) for field in BREAKDOWN_FIELDS},
            "convenience_fee": f.convenience_fee,
        } for f in fares])
        lead = lead_time_measures(quotes)

        t21 = quotes[quotes["booking_horizon"] == "T+21"]
        fare_breakdown = {field: rounded(t21[field].mean(), 0) if len(t21) else None for field in BREAKDOWN_FIELDS}

        sold_out = (
            session.query(SoldOutRate.sold_out_rate)
            .filter(SoldOutRate.run_id == latest.id, SoldOutRate.route == route,
                    SoldOutRate.collection_round == max_round)
            .scalar()
        )

        # Rank by size of contribution, rising or falling.
        all_contribs = sorted(
            session.query(RouteContribution).filter(RouteContribution.run_id == latest.id).all(),
            key=lambda c: abs(c.contribution_pp),
            reverse=True,
        )
        rank, this_contribution = None, 0.0
        for i, c in enumerate(all_contribs):
            if c.route == route:
                rank, this_contribution = i + 1, round(c.contribution_pp, 2)
                break

        try:
            weight_pct = round(float(load_weights().get(route, 0)) * 100, 1)
        except FileNotFoundError:
            weight_pct = None

        return {
            "route": route,
            "current_index": round(snaps[max_round], 1),
            "own_index_change": rounded(own_index_change, 2),
            "latest_geomean_fare_t21": rounded(lead["latest_geomean_fare_t21"], 0),
            "fare_by_horizon": {h: rounded(lead[h], 0) for h in HORIZON_ORDER},
            "premium_t1_pct": rounded(lead["premium_t1_pct"], 1),
            "premium_t21_pct": rounded(lead["premium_t21_pct"], 1),
            "lead_time_elasticity": rounded(lead["lead_time_elasticity"], 3),
            "sold_out_rate_pct": rounded(sold_out * 100 if sold_out is not None else None, 1),
            "fare_breakdown": fare_breakdown,
            "convenience_fee_avg": rounded(t21["convenience_fee"].mean(), 0) if len(t21) else None,
            "contribution_pp": this_contribution,
            "contribution_rank": rank,
            "total_routes": len(all_contribs),
            "dgca_weight_pct": weight_pct,
        }
    finally:
        session.close()


@app.get("/api/contributions")
def get_contributions():
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        contribs = (
            session.query(RouteContribution)
            .filter(RouteContribution.run_id == latest.id)
            .order_by(RouteContribution.contribution_pp.desc())
            .all()
        )
        return [{"route": c.route, "contribution_pp": round(c.contribution_pp, 2)} for c in contribs]
    finally:
        session.close()


@app.get("/api/sold-out")
def get_sold_out():
    """Daily sold-out rate per route: sold-out quotes as a share of recorded quotes, in %."""
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        _, dates = snapshots_by_round(session, latest.id)
        rows = (
            session.query(SoldOutRate)
            .filter(SoldOutRate.run_id == latest.id)
            .order_by(SoldOutRate.collection_round, SoldOutRate.route)
            .all()
        )
        return [
            {"date": dates.get(r.collection_round), "route": r.route, "sold_out_rate_pct": round(r.sold_out_rate * 100, 2)}
            for r in rows
        ]
    finally:
        session.close()


@app.get("/api/data-quality")
def get_data_quality():
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        fares = session.query(FareObservation).filter(FareObservation.run_id == latest.id).all()

        by_status, by_reason, by_route = {}, {}, {}
        for f in fares:
            by_status[f.quality_status] = by_status.get(f.quality_status, 0) + 1
            if f.quality_status != "Valid" and f.exclusion_reason:
                by_reason[f.exclusion_reason] = by_reason.get(f.exclusion_reason, 0) + 1
            if f.route not in by_route:
                by_route[f.route] = {"Valid": 0, "Imputed": 0, "Flagged": 0, "Excluded": 0}
            by_route[f.route][f.quality_status] = by_route[f.route].get(f.quality_status, 0) + 1

        valid_count = by_status.get("Valid", 0)
        return {
            "total_observations": len(fares),
            "quality_pct": round((valid_count / len(fares)) * 100, 1) if fares else 0,
            "by_status": by_status,
            "by_reason": by_reason,
            "by_route": by_route,
        }
    finally:
        session.close()


@app.get("/api/backtest")
def get_backtest():
    """Recovery test results (backtest_index.py)."""
    summary_path = DATA_DIR / "recovery_test_summary.json"
    series_path = DATA_DIR / "recovery_test_series.csv"
    if not summary_path.exists() or not series_path.exists():
        raise HTTPException(status_code=404, detail="No recovery test results found. Run backtest_index.py first.")
    with open(summary_path) as f:
        summary = json.load(f)
    return {"summary": summary, "series": pd.read_csv(series_path).to_dict(orient="records")}


@app.get("/api/heatmap")
def get_heatmap(freq: str = "weekly"):
    check_freq(freq)
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        if freq == "daily":
            snaps = session.query(RouteIndexSnapshot).filter(RouteIndexSnapshot.run_id == latest.id).all()
            df = pd.DataFrame([{"route": s.route, "period": s.collection_date, "value": s.index_value}
                               for s in snaps if s.collection_date])
        else:
            rows = (
                session.query(PeriodIndex)
                .filter(PeriodIndex.run_id == latest.id, PeriodIndex.freq == freq, PeriodIndex.series != "AIRIX")
                .all()
            )
            df = pd.DataFrame([{"route": p.series, "period": p.period_end, "value": p.value} for p in rows])
        if df.empty:
            return {"routes": [], "periods": [], "matrix": []}
        wide = df.pivot_table(index="route", columns="period", values="value", aggfunc="first").sort_index()
        wide = wide[sorted(wide.columns)]
        return {
            "routes": wide.index.tolist(),
            "periods": wide.columns.tolist(),
            "matrix": [[rounded(v, 1) for v in row] for row in wide.to_numpy()],
        }
    finally:
        session.close()
