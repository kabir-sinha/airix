import pytest
from fastapi.testclient import TestClient
from database import Base, engine, SessionLocal, PipelineRun, RouteIndexSnapshot, RouteContribution, FareObservation
import main

client = TestClient(main.app)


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
    ])
    session.add_all([
        RouteContribution(run_id=run.id, route="DEL-BOM", contribution_pp=0.4),
        RouteContribution(run_id=run.id, route="DEL-BLR", contribution_pp=-0.6),
    ])
    # Round 1 fares are older and must not reach the route detail.
    session.add(FareObservation(
        run_id=run.id, collection_round=1, route="DEL-BOM", airline="IndiGo", flight="6E101",
        departure_date="2026-08-15", collection_time="2026-08-14", booking_horizon="T+1",
        base_fare=7600, fuel_surcharge=600, udf=300, convenience_fee=500, gst=1000, total_fare=10000,
        availability="Available", source="Airline Site", quality_status="Valid", exclusion_reason="",
    ))
    for horizon, fare in [("T+45", 4000), ("T+30", 4200), ("T+15", 4500), ("T+7", 4800), ("T+1", 5200)]:
        session.add(FareObservation(
            run_id=run.id, collection_round=2, route="DEL-BOM", airline="IndiGo", flight="6E101",
            departure_date="2026-08-15", collection_time="2026-07-01", booking_horizon=horizon,
            base_fare=fare * 0.76, fuel_surcharge=fare * 0.06, udf=fare * 0.03,
            convenience_fee=fare * 0.05, gst=fare * 0.10, total_fare=fare,
            availability="Available", source="Airline Site", quality_status="Valid", exclusion_reason="",
        ))
    for horizon, fare in [("T+45", 3500), ("T+30", 3600), ("T+15", 3900), ("T+7", 4100), ("T+1", 4400)]:
        session.add(FareObservation(
            run_id=run.id, collection_round=2, route="DEL-BLR", airline="Akasa", flight="AK202",
            departure_date="2026-08-15", collection_time="2026-07-01", booking_horizon=horizon,
            base_fare=fare * 0.76, fuel_surcharge=fare * 0.06, udf=fare * 0.03,
            convenience_fee=fare * 0.05, gst=fare * 0.10, total_fare=fare,
            availability="Available", source="OTA", quality_status="Valid", exclusion_reason="",
        ))
    session.commit()
    session.close()
    yield
    Base.metadata.drop_all(engine)


def test_summary_endpoint():
    res = client.get("/api/summary")
    assert res.status_code == 200
    body = res.json()
    assert body["current_airix"] == 102.5
    assert body["routes_tracked"] == 2


def test_summary_change_is_round_on_round_in_index_points():
    # Round 2 against round 1 in the same run, DGCA weights rescaled to the
    # two seeded routes: (102 x 0.2105 + 98 x 0.1498) / 0.3603 = 100.3.
    body = client.get("/api/summary").json()
    assert body["change_vs_previous"] == 0.3


def test_routes_endpoint_returns_latest_round_only():
    res = client.get("/api/routes")
    assert res.status_code == 200
    routes = {r["route"]: r["current_index"] for r in res.json()}
    assert routes == {"DEL-BOM": 102.0, "DEL-BLR": 98.0}


def test_route_detail_not_found():
    res = client.get("/api/routes/AAA-BBB")
    assert res.status_code == 404


def test_route_detail_rejects_malformed_route():
    for bad in ["UNKNOWN-ROUTE", "del-bom", "DEL_BOM", "DEL-BOM1"]:
        assert client.get(f"/api/routes/{bad}").status_code == 422, bad


def test_route_detail_success_includes_elasticity_and_breakdown():
    res = client.get("/api/routes/DEL-BOM")
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "DEL-BOM"
    assert body["current_average_fare"] == 5200
    assert "elasticity_pct_per_day" in body
    assert set(body["fare_breakdown"].keys()) == {"base_fare", "fuel_surcharge", "udf", "convenience_fee", "gst"}


def test_route_detail_uses_latest_round_only():
    body = client.get("/api/routes/DEL-BOM").json()
    assert body["fare_by_horizon"]["T+1"] == 5200
    assert body["fare_breakdown"]["base_fare"] == round(5200 * 0.76)


def test_route_detail_ranks_by_absolute_contribution():
    # DEL-BLR pulls the index down by 0.6, more than DEL-BOM's +0.4.
    assert client.get("/api/routes/DEL-BLR").json()["contribution_rank"] == 1
    assert client.get("/api/routes/DEL-BOM").json()["contribution_rank"] == 2


def test_contributions_endpoint_sorted_desc():
    res = client.get("/api/contributions")
    assert res.status_code == 200
    body = res.json()
    assert [c["route"] for c in body] == ["DEL-BOM", "DEL-BLR"]


def test_index_history_rejects_bad_freq():
    res = client.get("/api/index/history?freq=bogus")
    assert res.status_code == 400


def test_backtest_missing_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    res = client.get("/api/backtest")
    assert res.status_code == 404


def test_backtest_without_series_returns_404(monkeypatch, tmp_path):
    (tmp_path / "backtest_summary.json").write_text('{"mae": 1.0}')
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    res = client.get("/api/backtest")
    assert res.status_code == 404


def test_data_files_do_not_depend_on_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert client.get("/api/backtest").status_code == 200
    assert client.get("/api/routes/DEL-BOM").json()["dgca_weight_pct"] == 21.1


def test_cors_allows_get_from_dashboard_only():
    origin = "http://localhost:3000"
    ok = client.options("/api/summary", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == origin
    post = client.options("/api/summary", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST"})
    assert post.status_code == 400
    other = client.get("/api/summary", headers={"Origin": "http://example.com"})
    assert "access-control-allow-origin" not in other.headers
