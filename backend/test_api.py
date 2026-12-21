import csv
import io
import json
import math

import pytest
from fastapi.testclient import TestClient
from database import (
    Base, engine, SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation,
    PeriodIndex, SoldOutRate, IndexSeries, DataVersion,
)
from index_math import weighted_airix
from fare_breakdown import split_total_fare
import main

client = TestClient(main.app)
HORIZONS = [45, 30, 21, 15, 7, 1]
WEIGHTS = {"DEL-BOM": 0.210238, "DEL-BLR": 0.150984}   # from config/basket.csv
SHA = "ab" * 32
BASKET_SHA = "cd" * 32

# Route values of the seeded run: index -> freq -> [(start, end, method, {route: value})].
SEEDED = {
    "AIRIX": {
        "daily": [("2026-07-01", "2026-07-01", "direct", {"DEL-BOM": 100.0, "DEL-BLR": 100.0}),
                  ("2026-07-02", "2026-07-02", "direct", {"DEL-BOM": 102.0, "DEL-BLR": 98.0})],
        "monthly": [("2026-07-01", "2026-07-31", "direct", {"DEL-BOM": 101.234567, "DEL-BLR": 99.5}),
                    ("2026-07-01", "2026-07-31", "short index", {"DEL-BOM": 101.234567, "DEL-BLR": 99.5})],
    },
    "AIRIX-21": {
        "daily": [("2026-07-01", "2026-07-01", "direct", {"DEL-BOM": 100.0, "DEL-BLR": 100.0}),
                  ("2026-07-02", "2026-07-02", "direct", {"DEL-BOM": 103.0, "DEL-BLR": 99.0})],
        "monthly": [("2026-07-01", "2026-07-31", "direct", {"DEL-BOM": 101.9, "DEL-BLR": 99.1}),
                    ("2026-07-01", "2026-07-31", "short index", {"DEL-BOM": 101.8, "DEL-BLR": 99.2})],
    },
}


def all_india(values):
    """Young aggregate of the seeded routes, weights rescaled to the two routes (as the API does)."""
    return weighted_airix(values, WEIGHTS) / sum(WEIGHTS.values())


def seeded_series(run_id):
    rows = []
    for index_name, by_freq in SEEDED.items():
        for freq, periods in by_freq.items():
            for start, end, method, values in periods:
                for route, value in {**values, "All-India": all_india(values)}.items():
                    rows.append(IndexSeries(run_id=run_id, index_name=index_name, method=method, freq=freq,
                                            period_start=start, period_end=end, series=route, value=value))
    return rows


def fare(level, h):
    """Fares with a known lead-time exponent: level x (45 / h) ** 0.2."""
    return round(level * (45 / h) ** 0.2)


def observation(run_id, rnd, route, flight, h, total, status="Valid", availability="Available"):
    parts = split_total_fare(total, route.split("-")[0])
    return FareObservation(
        run_id=run_id, collection_round=rnd, route=route, airline="IndiGo", flight=flight, channel="OTA",
        departure_date="2026-07-23", collection_time=f"2026-07-0{rnd}", booking_horizon=f"T+{h}",
        fare_class="Lowest available economy", total_fare=total, convenience_fee=350,
        availability=availability, quality_status=status, exclusion_reason="", **parts,
    )


@pytest.fixture(scope="module", autouse=True)
def seed_database():
    Base.metadata.create_all(engine)
    session = SessionLocal()
    run = PipelineRun(current_airix=102.5, routes_tracked=2, observations=5, data_quality_pct=95.0)
    session.add(run)
    session.commit()

    session.add_all([
        RouteIndexSnapshot(run_id=run.id, route="DEL-BOM", collection_round=1, collection_date="2026-07-01", index_value=100.0),
        RouteIndexSnapshot(run_id=run.id, route="DEL-BOM", collection_round=2, collection_date="2026-07-02", index_value=102.0),
        RouteIndexSnapshot(run_id=run.id, route="DEL-BLR", collection_round=1, collection_date="2026-07-01", index_value=100.0),
        RouteIndexSnapshot(run_id=run.id, route="DEL-BLR", collection_round=2, collection_date="2026-07-02", index_value=98.0),
        RouteContribution(run_id=run.id, route="DEL-BOM", contribution_pp=0.4),
        RouteContribution(run_id=run.id, route="DEL-BLR", contribution_pp=-0.6),
        PeriodIndex(run_id=run.id, freq="weekly", period_start="2026-07-06", period_end="2026-07-12", series="AIRIX", value=100.61),
        PeriodIndex(run_id=run.id, freq="weekly", period_start="2026-07-06", period_end="2026-07-12", series="DEL-BOM", value=101.234),
        SoldOutRate(run_id=run.id, collection_round=2, route="DEL-BOM", sold_out_rate=0.25),
        DataVersion(run_id=run.id, data_as_of="2026-07-02", fares_cleaned_sha256=SHA, basket_sha256=BASKET_SHA,
                    method_version="1.1"),
        *seeded_series(run.id),
    ])
    # Round 1 is older and must not reach the route detail.
    session.add(observation(run.id, 1, "DEL-BOM", "6E101", 1, 20000))
    for h in HORIZONS:
        session.add(observation(run.id, 2, "DEL-BOM", "6E101", h, fare(4000, h)))
        session.add(observation(run.id, 2, "DEL-BOM", "6E202", h, fare(4400, h)))
        session.add(observation(run.id, 2, "DEL-BLR", "QP303", h, fare(3500, h)))
    # Not Valid: kept in the audit trail, left out of the lead-time measures.
    session.add(observation(run.id, 2, "DEL-BOM", "6E303", 1, 99990, status="Imputed", availability="Sold Out"))
    session.commit()
    session.close()
    yield
    Base.metadata.drop_all(engine)


def test_summary_endpoint():
    body = client.get("/api/summary").json()
    assert body["current_airix"] == 102.5
    assert body["routes_tracked"] == 2
    assert body["latest_date"] == "2026-07-02"


def test_summary_change_is_day_on_day_in_index_points():
    # Weights rescaled to the two seeded routes:
    # (102 x 0.210238 + 98 x 0.150984) / 0.361222 = 100.33 -> +0.3.
    assert client.get("/api/summary").json()["change_vs_previous"] == 0.3


def test_routes_endpoint_returns_latest_day_only():
    routes = {r["route"]: r["current_index"] for r in client.get("/api/routes").json()}
    assert routes == {"DEL-BOM": 102.0, "DEL-BLR": 98.0}


def test_route_detail_not_found():
    assert client.get("/api/routes/AAA-BBB").status_code == 404


def test_route_detail_rejects_malformed_route():
    for bad in ["UNKNOWN-ROUTE", "del-bom", "DEL_BOM", "DEL-BOM1"]:
        assert client.get(f"/api/routes/{bad}").status_code == 422, bad


def test_route_detail_lead_time_measures():
    body = client.get("/api/routes/DEL-BOM").json()
    t21 = math.sqrt(fare(4000, 21) * fare(4400, 21))
    assert body["latest_geomean_fare_t21"] == round(t21)
    assert body["lead_time_elasticity"] == pytest.approx(-0.2, abs=1e-3)
    assert body["premium_t1_pct"] == pytest.approx((45 ** 0.2 - 1) * 100, abs=0.1)
    assert body["premium_t21_pct"] == pytest.approx(((45 / 21) ** 0.2 - 1) * 100, abs=0.1)
    assert body["sold_out_rate_pct"] == 25.0
    assert list(body["fare_by_horizon"]) == ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"]


def test_route_detail_uses_latest_day_valid_quotes_only():
    body = client.get("/api/routes/DEL-BOM").json()
    # Neither the round-1 quote (20 000) nor the sold-out one (99 990) is in the T+1 value.
    assert body["fare_by_horizon"]["T+1"] == round(math.sqrt(fare(4000, 1) * fare(4400, 1)))


def test_route_detail_breakdown_excludes_the_convenience_fee():
    body = client.get("/api/routes/DEL-BOM").json()
    assert set(body["fare_breakdown"]) == {"base_fare", "fuel_surcharge", "gst", "airport_charges"}
    assert body["convenience_fee_avg"] == 350


def test_route_detail_ranks_by_absolute_contribution():
    assert client.get("/api/routes/DEL-BLR").json()["contribution_rank"] == 1
    assert client.get("/api/routes/DEL-BOM").json()["contribution_rank"] == 2


def test_contributions_endpoint_sorted_desc():
    assert [c["route"] for c in client.get("/api/contributions").json()] == ["DEL-BOM", "DEL-BLR"]


def test_summary_headline_is_airix_21():
    body = client.get("/api/summary").json()
    assert body["headline_index"] == "AIRIX-21"
    latest = all_india(SEEDED["AIRIX-21"]["daily"][1][3])
    assert body["airix_21"] == round(latest, 1)
    assert body["airix_21_change_vs_previous"] == round(latest - 100.0, 1)


def test_index_history_daily_carries_both_indices():
    daily = client.get("/api/index/history?freq=daily").json()
    assert [d["date"] for d in daily] == ["2026-07-01", "2026-07-02"]
    assert set(daily[1]) == {"date", "airix", "airix_21"}
    # The same value as the summary's day-on-day comparison from the route snapshots.
    assert daily[1]["airix"] == round(all_india({"DEL-BOM": 102.0, "DEL-BLR": 98.0}), 2)


def test_index_history_monthly_carries_the_short_index():
    (july,) = client.get("/api/index/history?freq=monthly").json()
    assert july["date"] == "2026-07-31" and july["period_start"] == "2026-07-01"
    assert july["airix_21"] == round(all_india({"DEL-BOM": 101.9, "DEL-BLR": 99.1}), 2)
    assert july["airix_21_short_index"] == round(all_india({"DEL-BOM": 101.8, "DEL-BLR": 99.2}), 2)
    assert july["airix_short_index"] == july["airix"]


def test_metadata_names_the_classification_and_aggregation():
    body = client.get("/api/metadata").json()
    assert body["classification"]["item_code"] == "07.3.3.1.2.01"
    assert body["classification"]["item"] == "Airfare"
    assert body["classification"]["class_code"] == "07.3.3.1"
    assert body["classification"]["class"] == "Passenger transport by air, domestic"
    assert body["method"]["aggregation"] == "Young (Modified Laspeyres), Expert Group 4.6.2"
    assert body["method"]["headline_index"] == "AIRIX-21"


# ---- downloads ----

def read_csv_download(path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    lines = response.text.splitlines()
    comments = [line for line in lines if line.startswith("#")]
    rows = list(csv.DictReader(line for line in lines if not line.startswith("#")))
    return comments, rows


def test_download_series_matches_the_history_api():
    _, rows = read_csv_download("/api/download/series?freq=daily&format=csv")
    history = client.get("/api/index/history?freq=daily").json()
    field = {"AIRIX": "airix", "AIRIX-21": "airix_21"}
    for row in rows:
        assert row["series"] == "All-India"
        (entry,) = [h for h in history if h["date"] == row["period_end"]]
        assert round(float(row["value"]), 2) == entry[field[row["index"]]]
    assert len(rows) == 2 * len(history)


def test_download_monthly_matches_the_short_index_in_the_api():
    _, rows = read_csv_download("/api/download/series?freq=monthly&format=csv")
    (july,) = client.get("/api/index/history?freq=monthly").json()
    short = {r["index"]: float(r["value"]) for r in rows if r["method"] == "short index"}
    assert round(short["AIRIX-21"], 2) == july["airix_21_short_index"]
    assert round(short["AIRIX"], 2) == july["airix_short_index"]


def test_download_routes_match_the_route_api():
    _, rows = read_csv_download("/api/download/routes?freq=daily&format=csv")
    latest = {r["route"]: r["current_index"] for r in client.get("/api/routes").json()}
    composite = {r["series"]: float(r["value"]) for r in rows
                 if r["index"] == "AIRIX" and r["period_end"] == "2026-07-02"}
    assert {route: round(v, 1) for route, v in composite.items()} == latest
    assert "All-India" not in {r["series"] for r in rows}


def test_download_json_matches_csv_and_carries_the_version_stamp():
    _, csv_rows = read_csv_download("/api/download/series?freq=daily&format=csv")
    response = client.get("/api/download/series?freq=daily&format=json")
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert [{k: str(v) for k, v in row.items()} for row in body["rows"]] == csv_rows
    assert body["data_version"] == {"data_as_of": "2026-07-02", "fares_cleaned_sha256": SHA,
                                    "basket_sha256": BASKET_SHA, "method_version": "1.1"}
    assert client.get("/api/metadata").json()["data_version"] == body["data_version"]


def test_download_csv_stamp_has_no_host_user_or_path():
    comments, _ = read_csv_download("/api/download/routes?freq=monthly&format=csv")
    stamp = comments[1]
    assert stamp == (f"# data_version: data_as_of=2026-07-02; fares_cleaned_sha256={SHA}; "
                     f"basket_sha256={BASKET_SHA}; method_version=1.1")
    text = "\n".join(comments)
    assert "/" not in text.replace("1-7 July 2026 = 100", "") and "\\" not in text


def test_download_names_the_file_and_rejects_bad_requests():
    response = client.get("/api/download/routes?freq=weekly&format=json")
    assert response.headers["content-disposition"] == 'attachment; filename="airix-routes-weekly.json"'
    assert client.get("/api/download/prices").status_code == 404
    assert client.get("/api/download/series?freq=hourly").status_code == 400
    assert client.get("/api/download/series?format=xlsx").status_code == 400


def test_index_history_rejects_bad_freq():
    assert client.get("/api/index/history?freq=bogus").status_code == 400


def test_heatmap_weekly_uses_period_values():
    body = client.get("/api/heatmap?freq=weekly").json()
    assert body == {"routes": ["DEL-BOM"], "periods": ["2026-07-12"], "matrix": [[101.2]]}


def test_sold_out_endpoint():
    assert client.get("/api/sold-out").json() == [
        {"date": "2026-07-02", "route": "DEL-BOM", "sold_out_rate_pct": 25.0}
    ]


def test_data_quality_counts_every_status():
    body = client.get("/api/data-quality").json()
    assert body["by_status"]["Imputed"] == 1
    assert set(body["by_route"]["DEL-BOM"]) == {"Valid", "Imputed", "Flagged", "Excluded"}


def test_backtest_missing_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    assert client.get("/api/backtest").status_code == 404


def test_backtest_without_series_returns_404(monkeypatch, tmp_path):
    (tmp_path / "recovery_test_summary.json").write_text('{"mae": 1.0}')
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    assert client.get("/api/backtest").status_code == 404


def test_data_files_do_not_depend_on_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    body = client.get("/api/backtest").json()
    assert body["summary"]["name"] == "recovery test"
    body = client.get("/api/routes/DEL-BOM").json()
    assert body["basket_weight_pct"] == 21.0
    assert body["weight_source"] == "DGCA city-pair traffic, November 2025 to October 2026"


def test_cors_allows_get_from_dashboard_only():
    origin = "http://localhost:3000"
    ok = client.options("/api/summary", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == origin
    post = client.options("/api/summary", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert post.status_code == 400
    other = client.get("/api/summary", headers={"Origin": "http://example.com"})
    assert "access-control-allow-origin" not in other.headers


# ---- sensitivity and CPI comparison ----

def test_sensitivity_lists_each_formula_and_weighting(monkeypatch, tmp_path):
    rows = [{"index": i, "formula": f, "weights": w, "value": 100.0}
            for i in ("AIRIX-21", "AIRIX") for f, w in
            (("Jevons", "basket"), ("Dutot", "basket"), ("Carli", "basket"), ("Jevons", "equal"))]
    (tmp_path / "sensitivity.json").write_text(json.dumps({"date": "2026-08-31", "rows": rows}))
    (tmp_path / "method_comparison.json").write_text(json.dumps({
        "runs_per_scenario": 200,
        "scenarios": {"base": {"description": "the published model", "v1.0": {"mae": 0.41}, "current": {"mae": 0.23}}},
    }))
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    body = client.get("/api/sensitivity").json()
    assert body["date"] == "2026-08-31" and body["latest"] == rows
    assert body["method_comparison"]["scenarios"][0]["current"] == {"mae": 0.23}


def test_sensitivity_without_results_is_404(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    assert client.get("/api/sensitivity").status_code == 404


def test_cpi_comparison_without_a_file_says_where_to_place_it(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    body = client.get("/api/cpi-comparison").json()
    assert body["available"] is False and body["place_file_in"] == "backend/data_official/"
    assert body["reason"] == "no_file"


def test_cpi_comparison_shows_the_official_series_alone(monkeypatch, tmp_path):
    (tmp_path / "data_official").mkdir()
    (tmp_path / "data_official" / "cpi.csv").write_text(
        "year,month,sector,index,inflation\n2026,July,Rural,134.43,30.18\n"
        "2026,July,Urban,119.60,18.12\n2026,July,Combined,125.46,22.94\n")
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    body = client.get("/api/cpi-comparison").json()
    assert body["available"] and body["first_month"] == body["last_month"] == "2026-07"
    assert body["series"] == [{"month": "2026-07", "index": 125.46}]
    (row,) = body["rows"]
    assert row == {"month": "2026-07", "rural": 134.43, "urban": 119.6, "combined": 125.46, "combined_change_pct": None}
    assert "airix" not in str(body).lower().replace("airfare", "")


def test_cpi_comparison_never_returns_exception_text(monkeypatch, tmp_path):
    (tmp_path / "data_official").mkdir()
    (tmp_path / "data_official" / "cpi.csv").write_text("year,month,sector,index,inflation\n")
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)

    def broken(*args, **kwargs):
        raise ValueError("secret detail /private/path/cpi.csv line 7")

    monkeypatch.setattr(main.official_cpi.pd, "read_csv", broken)
    response = client.get("/api/cpi-comparison")
    assert response.status_code == 200
    body = response.json()
    assert body == {**{k: body[k] for k in ("item_code", "item", "place_file_in", "accepted")},
                    "available": False, "reason": "unreadable", "message": main.official_cpi.MESSAGES["unreadable"]}
    assert "secret" not in response.text and "/private/" not in response.text


def test_root_lists_the_api():
    body = client.get("/").json()
    assert body["name"] == "AIRIX API" and body["version"] == "1.2.0"
    assert "/api/summary" in body["endpoints"] and "/api/download/{dataset}" in body["endpoints"]
    assert all(path.startswith("/api/") for path in body["endpoints"])


def test_route_breakdown_adds_up_to_the_average_fare_shown():
    body = client.get("/api/routes/DEL-BOM").json()
    assert sum(body["fare_breakdown"].values()) == body["average_fare_t21"]
    assert body["average_fare_t21"] == round((fare(4000, 21) + fare(4400, 21)) / 2)


def test_breakdown_rounding_keeps_the_total():
    # Floors 10 + 20 + 30 = 60; one rupee goes to the largest remainder (a or b, both 0.4).
    parts = main.breakdown_to_total({"a": 10.4, "b": 20.45, "c": 30.15}, 61.0)
    assert parts == {"a": 10, "b": 21, "c": 30}


def test_route_details_in_bulk_match_the_single_route_endpoint():
    bulk = client.get("/api/routes/details")
    assert bulk.status_code == 200
    rows = bulk.json()
    assert [r["route"] for r in rows] == ["DEL-BLR", "DEL-BOM"]
    for row in rows:
        assert row == client.get(f"/api/routes/{row['route']}").json()
