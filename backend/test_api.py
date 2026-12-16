import math

import pytest
from fastapi.testclient import TestClient
from database import (
    Base, engine, SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation,
    PeriodIndex, SoldOutRate,
)
from fare_breakdown import split_total_fare
import main

client = TestClient(main.app)
HORIZONS = [45, 30, 21, 15, 7, 1]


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


def test_index_history_daily_and_weekly():
    daily = client.get("/api/index/history?freq=daily").json()
    assert [d["date"] for d in daily] == ["2026-07-01", "2026-07-02"]
    weekly = client.get("/api/index/history?freq=weekly").json()
    assert weekly == [{"date": "2026-07-12", "period_start": "2026-07-06", "airix": 100.61}]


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
    assert client.get("/api/routes/DEL-BOM").json()["dgca_weight_pct"] == 21.0


def test_cors_allows_get_from_dashboard_only():
    origin = "http://localhost:3000"
    ok = client.options("/api/summary", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == origin
    post = client.options("/api/summary", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert post.status_code == 400
    other = client.get("/api/summary", headers={"Origin": "http://example.com"})
    assert "access-control-allow-origin" not in other.headers
