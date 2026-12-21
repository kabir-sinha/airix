"""
test_golden.py
Runs the full pipeline in a temporary folder and checks the published
numbers. The pipeline is deterministic (fixed random seed), so any change
to these values is a change to the method or the data.
"""

import json
import math
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parent
STAGES = [
    "generate_data.py",
    "clean_data.py",
    "calculate_dgca_weights.py",
    "calculate_index.py",
    "backtest_index.py",
]


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    work = tmp_path_factory.mktemp("pipeline")
    for script in BACKEND.glob("*.py"):
        if not script.name.startswith("test_") and script.name != "conftest.py":
            shutil.copy(script, work / script.name)
    shutil.copytree(BACKEND / "dgca_data", work / "dgca_data")
    shutil.copytree(BACKEND / "config", work / "config")
    shutil.copy(BACKEND / "fares_scraped.csv", work / "fares_scraped.csv")   # the collector's quotes
    for stage in STAGES:
        subprocess.run([sys.executable, stage], cwd=work, check=True, capture_output=True)
    return work


def read_summary(run_dir):
    lines = (run_dir / "airix_summary.txt").read_text().splitlines()
    return {key.strip(): value.strip() for key, value in (line.split(":", 1) for line in lines)}


def test_headline_numbers(run_dir):
    summary = read_summary(run_dir)
    assert summary["Latest day"] == "2026-08-31"
    assert float(summary["AIRIX-21"]) == 106.7
    assert float(summary["AIRIX-21 change vs previous day"]) == 0.5
    assert float(summary["AIRIX"]) == 105.7
    assert float(summary["Change vs previous day"]) == 0.0
    assert int(summary["Routes tracked"]) == 10
    assert int(summary["Items in the index"]) == 720
    assert int(summary["Observations"]) == 44640


def test_quality_counts(run_dir):
    cleaned = pd.read_csv(run_dir / "fares_cleaned.csv")
    assert (cleaned["channel"] == "collector").sum() == 22320
    assert cleaned["quality_status"].value_counts().to_dict() == {"Valid": 42672, "Imputed": 1839, "Flagged": 129}


def test_recovery_test_metrics(run_dir):
    metrics = json.loads((run_dir / "recovery_test_summary.json").read_text())
    assert metrics["name"] == "recovery test"
    assert metrics["data_source"] == "simulated_true_index"
    assert metrics["periods_compared"] == 62
    assert metrics["mae"] == pytest.approx(0.1435, abs=1e-4)
    assert metrics["rmse"] == pytest.approx(0.1971, abs=1e-4)
    assert metrics["bias"] == pytest.approx(-0.0275, abs=1e-4)
    assert metrics["max_error"] == pytest.approx(0.5687, abs=1e-4)


def test_recovery_test_scores_the_headline_too(run_dir):
    headline = json.loads((run_dir / "recovery_test_summary.json").read_text())["airix_21"]
    assert headline["mae"] == pytest.approx(0.4287, abs=1e-4)
    assert headline["rmse"] == pytest.approx(0.5258, abs=1e-4)
    assert headline["max_error"] == pytest.approx(1.2027, abs=1e-4)
    assert headline["bias"] == pytest.approx(0.2149, abs=1e-4)
    # The same figures from the published files.
    reference = pd.read_csv(run_dir / "recovery_test_series.csv")["reference_airix"].to_numpy()
    published = all_india(pd.read_csv(run_dir / "index_series.csv"), "AIRIX-21").to_numpy()
    assert np.abs(published - reference).mean() == pytest.approx(headline["mae"], abs=1e-4)


def test_dgca_weights(run_dir):
    weights = pd.read_csv(run_dir / "route_weights.csv").set_index("route")["weight"]
    assert weights["DEL-BOM"] == 0.210238
    assert weights["DEL-BLR"] == 0.150984
    assert sum(Decimal(str(w)) for w in weights) == Decimal("1")


def test_basket_share_of_dgca_traffic(run_dir):
    """The figure given in docs/methodology.md and on the Method page."""
    from calculate_dgca_weights import coverage_pct, window_traffic

    traffic = pd.read_csv(run_dir / "route_weights.csv").set_index("route")["passengers"].to_dict()
    recent = window_traffic(pd.read_csv(run_dir / "dgca_data" / "city_traffic.csv"))
    assert sum(traffic.values()) == 32_639_833
    assert recent["total_pax"].sum() == 165_131_036
    assert round(coverage_pct(recent, traffic), 2) == 19.77


def test_sensitivity_variants(run_dir):
    rows = json.loads((run_dir / "sensitivity.json").read_text())["rows"]
    value = {(r["index"], r["formula"], r["weights"], r["channels"]): r["value"] for r in rows}
    assert len(value) == len(rows) == 12
    assert value["AIRIX-21", "Jevons", "basket", "all"] == 106.6685
    assert value["AIRIX", "Jevons", "basket", "all"] == 105.6527
    for index_name in ("AIRIX-21", "AIRIX"):
        published = value[index_name, "Jevons", "basket", "all"]
        assert value[index_name, "Jevons", "DGCA, July 2025 to June 2026", "all"] != published
        assert value[index_name, "Jevons", "basket", "without collector"] != published


def test_base_week_averages_about_100_per_route(run_dir):
    from scipy.stats import gmean

    indices = pd.read_csv(run_dir / "route_indices_by_round.csv").set_index("collection_round")
    for route in indices.columns:
        assert gmean(indices.loc[1:7, route]) == pytest.approx(100.0, abs=0.15), route


def test_contributions_sum_to_the_change(run_dir):
    contributions = pd.read_csv(run_dir / "route_contributions.csv")["contribution_pp"]
    airix = pd.read_csv(run_dir / "airix_trend.csv")["airix"]
    assert math.fsum(contributions) == pytest.approx(airix.iloc[-1] - airix.iloc[-2], abs=1e-9)


def test_weekly_and_monthly_are_complete_periods_only(run_dir):
    periods = pd.read_csv(run_dir / "period_indices.csv", parse_dates=["period_start", "period_end"])
    airix = periods[periods["series"] == "AIRIX"]
    weekly, monthly = airix[airix["freq"] == "weekly"], airix[airix["freq"] == "monthly"]
    assert len(weekly) == 8 and (weekly["period_start"].dt.dayofweek == 0).all()
    assert ((weekly["period_end"] - weekly["period_start"]).dt.days == 6).all()
    assert monthly["period_start"].dt.strftime("%Y-%m").tolist() == ["2026-07", "2026-08"]


def test_lead_time_measures(run_dir):
    lead = pd.read_csv(run_dir / "leadtime_by_route.csv").set_index("route")
    assert lead.loc["DEL-BOM", "lead_time_elasticity"] == pytest.approx(-0.1752, abs=1e-4)
    assert lead["lead_time_elasticity"].between(-0.25, -0.12).all()
    assert (lead["premium_t1_pct"] > lead["premium_t21_pct"]).all()


def all_india(series, index_name, method="direct", freq="daily"):
    rows = series[(series["index"] == index_name) & (series["method"] == method)
                  & (series["freq"] == freq) & (series["series"] == "All-India")]
    return rows.set_index("period_start")["value"]


def test_index_series_matches_the_published_trend(run_dir):
    series = pd.read_csv(run_dir / "index_series.csv")
    airix = pd.read_csv(run_dir / "airix_trend.csv")["airix"]
    assert all_india(series, "AIRIX").to_numpy() == pytest.approx(airix.to_numpy(), abs=1e-9)
    assert all_india(series, "AIRIX-21").iloc[-1] == pytest.approx(106.6685, abs=1e-4)


def test_monthly_short_index(run_dir):
    series = pd.read_csv(run_dir / "index_series.csv")
    short_21 = all_india(series, "AIRIX-21", "short index", "monthly")
    short = all_india(series, "AIRIX", "short index", "monthly")
    assert short_21.index.tolist() == ["2026-07-01", "2026-08-01"]
    assert short_21.round(2).tolist() == [100.95, 104.27]
    assert short.round(2).tolist() == [100.77, 103.97]
    # Every item is priced in both months, so the chain equals the direct monthly values.
    assert short.to_numpy() == pytest.approx(all_india(series, "AIRIX", "direct", "monthly").to_numpy())


def test_airix_21_uses_only_t21_quotes(run_dir, tmp_path):
    """Changing every other horizon leaves AIRIX-21 as it is; changing T+21 moves it."""
    def rerun(change):
        work = tmp_path / change
        shutil.copytree(run_dir, work)
        cleaned = pd.read_csv(work / "fares_cleaned.csv")
        t21 = cleaned["booking_horizon"] == "T+21"
        rows = t21 if change == "t21" else ~t21
        # A different movement for each item and day, so no change cancels in the relatives.
        factor = 1 + (cleaned["collection_round"] % 5) * 0.03 + (cleaned.index % 7) * 0.01
        cleaned.loc[rows, "total_fare"] *= factor[rows]
        cleaned.to_csv(work / "fares_cleaned.csv", index=False)
        subprocess.run([sys.executable, "calculate_index.py"], cwd=work, check=True, capture_output=True)
        return pd.read_csv(work / "index_series.csv")

    original = pd.read_csv(run_dir / "index_series.csv")
    other_horizons = rerun("others")
    headline = original["index"] == "AIRIX-21"
    assert other_horizons[headline]["value"].to_numpy() == pytest.approx(original[headline]["value"].to_numpy(),
                                                                         rel=1e-12)
    assert not np.allclose(other_horizons[~headline]["value"], original[~headline]["value"])
    t21_moved = rerun("t21")
    assert not np.allclose(t21_moved[headline]["value"], original[headline]["value"])


def test_basket_file_is_the_dgca_basket(run_dir):
    basket = pd.read_csv(run_dir / "config" / "basket.csv").set_index("route")["weight"]
    weights = pd.read_csv(run_dir / "route_weights.csv").set_index("route")["weight"]
    assert basket.to_dict() == weights.to_dict()


@pytest.mark.parametrize("cutoff_round, cutoff_date", [(31, "2026-07-31"), (46, "2026-08-15")])
def test_no_revision_when_later_days_arrive(run_dir, tmp_path, cutoff_round, cutoff_date):
    """
    Data truncated at a day give, for every earlier date, the same statuses
    and the same daily, weekly and monthly values (AIRIX, AIRIX-21, every
    route) as the full run.
    """
    work = tmp_path / f"to_{cutoff_round}"
    shutil.copytree(run_dir, work)
    for name in ("fares_synthetic.csv", "round_dates.csv"):
        table = pd.read_csv(work / name)
        table[table["collection_round"] <= cutoff_round].to_csv(work / name, index=False)
    scraped = pd.read_csv(work / "fares_scraped.csv")
    scraped[scraped["collection_time"] <= cutoff_date].to_csv(work / "fares_scraped.csv", index=False)
    for stage in ("clean_data.py", "calculate_index.py"):
        subprocess.run([sys.executable, stage], cwd=work, check=True, capture_output=True)

    full_quotes = pd.read_csv(run_dir / "fares_cleaned.csv")
    part_quotes = pd.read_csv(work / "fares_cleaned.csv")
    earlier = full_quotes[full_quotes["collection_round"] <= cutoff_round].reset_index(drop=True)
    assert part_quotes["quality_status"].tolist() == earlier["quality_status"].tolist()

    key = ["index", "method", "freq", "period_start", "period_end", "series"]
    full = pd.read_csv(run_dir / "index_series.csv")
    part = pd.read_csv(work / "index_series.csv")
    expected = full[full["period_end"] <= cutoff_date].set_index(key)["value"].sort_index()
    published = part.set_index(key)["value"].sort_index()
    assert published.index.equals(expected.index)
    assert (published.to_numpy() == expected.to_numpy()).all()   # identical, not approximately equal
    assert set(part["freq"]) == {"daily", "weekly", "monthly"}


def test_two_rebuilds_publish_byte_identical_files(run_dir, tmp_path):
    """Loading and exporting the same data twice gives the same snapshot and download files."""
    import hashlib
    import os

    work = tmp_path / "rebuild" / "backend"
    shutil.copytree(run_dir, work)
    env = {**os.environ, "AIRIX_DB_URL": f"sqlite:///{work / 'rebuild.db'}"}
    snapshot = work.parent / "frontend" / "public" / "snapshot"
    hashes = []
    for _ in range(2):
        for stage in ("load_to_database.py", "export_snapshot.py"):
            subprocess.run([sys.executable, stage], cwd=work, env=env, check=True, capture_output=True)
        hashes.append({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(snapshot.iterdir())})
    assert len(hashes[0]) == 38
    assert hashes[0] == hashes[1]
