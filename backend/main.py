"""
main.py
FastAPI service for AIRIX. Serves the latest pipeline run from the SQLite
database, read-only, through GET endpoints.

Headline: AIRIX-21 (T+21 quotes only); AIRIX is the all-horizon composite.
Downloads for NSO and RBI: /api/download/series and /api/download/routes,
daily, weekly or monthly, as CSV or JSON, each with a data-version stamp.
"""

import csv
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Path as PathParam, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func

import basket
import official_cpi
from calculate_index import (
    ALL_INDIA, COMPOSITE, DIRECT, HEADLINE, HEADLINE_HORIZON, HORIZON_ORDER, SHORT_INDEX, lead_time_measures,
)
from database import (
    SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation, PeriodIndex, SoldOutRate,
    IndexSeries, DataVersion,
)
from index_math import weighted_airix

DATA_DIR = Path(__file__).resolve().parent
ROUTE_PATTERN = r"^[A-Z]{3}-[A-Z]{3}$"
FREQUENCIES = ("daily", "weekly", "monthly")
BREAKDOWN_FIELDS = ["base_fare", "fuel_surcharge", "gst", "airport_charges"]
DOWNLOAD_DATASETS = ("series", "routes")
DOWNLOAD_FORMATS = ("csv", "json")
DOWNLOAD_COLUMNS = ["index", "method", "freq", "period_start", "period_end", "series", "value"]
DOWNLOAD_DECIMALS = 6

CLASSIFICATION = {
    "scheme": "COICOP 2018",
    "item_code": "07.3.3.1.2.01",
    "item": "Airfare",
    "class_code": "07.3.3.1",
    "class": "Passenger transport by air, domestic",
    "reference": "CPI 2024 Expert Group report, Annexure 5.2",
}
METHOD = {
    "headline_index": HEADLINE,
    "headline_scope": f"{HEADLINE_HORIZON} quotes only: the 21-day advance-purchase window for domestic air "
                      "travel, CPI 2024 Expert Group report section 3.9",
    "composite_index": COMPOSITE,
    "composite_scope": "all six booking horizons, T+45 to T+1",
    "elementary_index": "Jevons of matched-item price relatives, with imputation as in "
                        "Expert Group section 4.6.4.3",
    "aggregation": "Young (Modified Laspeyres), Expert Group 4.6.2",
    "monthly_short_index": "Jevons of month-on-month matched-item relatives, chained to the previous "
                           "month's index, Expert Group 4.6.1.1; complete months only",
    "base_period": "1-7 July 2026 = 100",
}

API_NAME = "AIRIX API"
API_VERSION = "1.2.0"

app = FastAPI(title=API_NAME, version=API_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET"],
    allow_headers=[],
)


def breakdown_to_total(means, total):
    """
    Average components rounded to whole rupees by the largest remainder, so
    that they add up exactly to the rounded average fare.
    """
    floors = {k: int(np.floor(v)) for k, v in means.items()}
    short = int(round(total)) - sum(floors.values())
    for key in sorted(means, key=lambda k: means[k] - floors[k], reverse=True)[:max(short, 0)]:
        floors[key] += 1
    return floors


@app.get("/")
def get_index():
    """A small index of the API: name, version and the GET endpoints."""
    endpoints = sorted({route.path for route in app.routes
                        if route.path.startswith("/api/") and "GET" in getattr(route, "methods", set())})
    return {"name": API_NAME, "version": API_VERSION, "docs": "/docs", "endpoints": endpoints}


def load_weights():
    return basket.load_weights()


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


def series_values(session, run_id, index_name, method, freq, series=ALL_INDIA):
    """IndexSeries rows of one index, method and frequency, for one series, by period start."""
    rows = (
        session.query(IndexSeries)
        .filter(IndexSeries.run_id == run_id, IndexSeries.index_name == index_name,
                IndexSeries.method == method, IndexSeries.freq == freq, IndexSeries.series == series)
        .order_by(IndexSeries.period_start)
        .all()
    )
    return rows


def data_version(session, run_id):
    """
    The run's data-version stamp: data as-of date (last collection day),
    SHA-256 of fares_cleaned.csv and method version. Rebuilding the same data
    gives the same stamp.
    """
    stamp = session.query(DataVersion).filter(DataVersion.run_id == run_id).first()
    if not stamp:
        raise HTTPException(status_code=404, detail="No data version for the latest run. Run load_to_database.py.")
    return {"data_as_of": stamp.data_as_of, "fares_cleaned_sha256": stamp.fares_cleaned_sha256,
            "method_version": stamp.method_version}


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
        headline = series_values(session, latest.id, HEADLINE, DIRECT, "daily")
        airix_21 = headline[-1].value if headline else None
        airix_21_change = headline[-1].value - headline[-2].value if len(headline) > 1 else None
        return {
            "headline_index": HEADLINE,
            "airix_21": rounded(airix_21, 1),
            "airix_21_change_vs_previous": rounded(airix_21_change, 1),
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
    """
    All-India AIRIX and AIRIX-21 by period. Monthly rows also carry the
    short index (chained month on month) of both.
    """
    check_freq(freq)
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        columns = {"airix": (COMPOSITE, DIRECT), "airix_21": (HEADLINE, DIRECT)}
        if freq == "monthly":
            columns.update({"airix_short_index": (COMPOSITE, SHORT_INDEX),
                            "airix_21_short_index": (HEADLINE, SHORT_INDEX)})
        by_period = {}
        for field, (index_name, method) in columns.items():
            for row in series_values(session, latest.id, index_name, method, freq):
                entry = by_period.setdefault(row.period_start, {"period_start": row.period_start,
                                                                "date": row.period_end})
                entry[field] = round(row.value, 2)
        history = [by_period[start] for start in sorted(by_period)]
        if freq == "daily":
            for entry in history:
                del entry["period_start"]
        return history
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


@app.get("/api/routes/details")
def get_all_route_details():
    """Every tracked route's detail (as /api/routes/{route}) in one response, ordered by route."""
    return [get_route_detail(r["route"]) for r in sorted(get_routes(), key=lambda r: r["route"])]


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
        # Arithmetic averages of the T+21 quotes: each quote's components add up to its total fare,
        # so the averages add up to the average fare, shown with it.
        average_fare = float(t21["total_fare"].mean()) if len(t21) else None
        fare_breakdown = (breakdown_to_total({f: float(t21[f].mean()) for f in BREAKDOWN_FIELDS}, average_fare)
                          if len(t21) else dict.fromkeys(BREAKDOWN_FIELDS))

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
            source = basket.weight_source()
        except basket.BasketError:
            weight_pct, source = None, None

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
            "average_fare_t21": rounded(average_fare, 0),
            "fare_breakdown": fare_breakdown,
            "convenience_fee_avg": rounded(t21["convenience_fee"].mean(), 0) if len(t21) else None,
            "contribution_pp": this_contribution,
            "contribution_rank": rank,
            "total_routes": len(all_contribs),
            "basket_weight_pct": weight_pct,
            "weight_source": source,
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


@app.get("/api/sensitivity")
def get_sensitivity():
    """
    Latest AIRIX-21 and AIRIX under the Jevons, Dutot and Carli elementary
    formulas with the basket weights, and under Jevons with equal weights;
    with the method comparison over simulated runs (method_comparison.json).
    """
    path = DATA_DIR / "sensitivity.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No sensitivity results. Run calculate_index.py first.")
    with open(path) as f:
        latest = json.load(f)
    comparison = None
    comparison_path = DATA_DIR / "method_comparison.json"
    if comparison_path.exists():
        with open(comparison_path) as f:
            study = json.load(f)
        comparison = {
            "runs_per_scenario": study["runs_per_scenario"],
            "scenarios": [{"scenario": name, "description": s["description"], "v1.0": s["v1.0"],
                           "current": s["current"]} for name, s in study["scenarios"].items()],
        }
    return {"date": latest["date"], "latest": latest["rows"], "method_comparison": comparison}


@app.get("/api/cpi-comparison")
def get_cpi_comparison():
    """
    The CPI 2024 all-India Airfare item index (07.3.3.1.2.01), from a file
    placed by hand in backend/data_official/, beside the AIRIX monthly values.
    Shown side by side only; no error metric is computed.
    """
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        monthly = {}
        for field, name in (("airix_21", HEADLINE), ("airix", COMPOSITE)):
            for row in series_values(session, latest.id, name, DIRECT, "monthly"):
                monthly.setdefault(row.period_start[:7], {"airix_21": None, "airix": None})[field] = round(row.value, 2)
    finally:
        session.close()
    return official_cpi.comparison(monthly, folder=DATA_DIR / "data_official")


@app.get("/api/metadata")
def get_metadata():
    """Classification, method and the data-version stamp of the latest run."""
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        try:
            source = basket.weight_source()
        except basket.BasketError:
            source = None
        return {
            "name": "AIRIX, Airfare Intelligence and Price Index",
            "classification": CLASSIFICATION,
            "method": {**METHOD, "weights": source},
            "data_version": data_version(session, latest.id),
        }
    finally:
        session.close()


def download_rows(session, run_id, dataset, freq):
    """Rows of a download: All-India values (series) or route values (routes), both indices and methods."""
    query = session.query(IndexSeries).filter(IndexSeries.run_id == run_id, IndexSeries.freq == freq)
    if dataset == "series":
        query = query.filter(IndexSeries.series == ALL_INDIA)
    else:
        query = query.filter(IndexSeries.series != ALL_INDIA)
    rows = sorted(query.all(), key=lambda r: (r.index_name != HEADLINE, r.method, r.period_start, r.series))
    return [
        {"index": r.index_name, "method": r.method, "freq": r.freq, "period_start": r.period_start,
         "period_end": r.period_end, "series": r.series, "value": round(r.value, DOWNLOAD_DECIMALS)}
        for r in rows
    ]


def download_body(dataset, freq, fmt):
    """The download as (text, media type). Shared by the API and the snapshot export."""
    if dataset not in DOWNLOAD_DATASETS:
        raise HTTPException(status_code=404, detail="dataset must be series or routes")
    check_freq(freq)
    if fmt not in DOWNLOAD_FORMATS:
        raise HTTPException(status_code=400, detail="format must be csv or json")
    session = SessionLocal()
    try:
        latest = get_latest_run(session)
        version = data_version(session, latest.id)
        rows = download_rows(session, latest.id, dataset, freq)
    finally:
        session.close()
    if fmt == "json":
        body = {"dataset": dataset, "freq": freq, "data_version": version, "classification": CLASSIFICATION,
                "base_period": METHOD["base_period"], "columns": DOWNLOAD_COLUMNS, "rows": rows}
        return json.dumps(body, indent=1) + "\n", "application/json"
    out = io.StringIO()
    out.write(f"# AIRIX {dataset}, {freq}; base period {METHOD['base_period']}\n")
    out.write(f"# data_version: data_as_of={version['data_as_of']}; "
              f"fares_cleaned_sha256={version['fares_cleaned_sha256']}; method_version={version['method_version']}\n")
    writer = csv.DictWriter(out, fieldnames=DOWNLOAD_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue(), "text/csv; charset=utf-8"


@app.get("/api/download/{dataset}")
def get_download(dataset: str, freq: str = "daily", format: str = "csv"):
    """
    All-India values (dataset series) or route indices (dataset routes) of
    AIRIX-21 and AIRIX, by frequency, as CSV or JSON, with the data-version
    stamp: data as-of date, SHA-256 of fares_cleaned.csv and method version.
    """
    body, media_type = download_body(dataset, freq, format)
    filename = f"airix-{dataset}-{freq}.{format}"
    return Response(content=body, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
