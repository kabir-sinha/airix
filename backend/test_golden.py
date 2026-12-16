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
    for stage in STAGES:
        subprocess.run([sys.executable, stage], cwd=work, check=True, capture_output=True)
    return work


def read_summary(run_dir):
    lines = (run_dir / "airix_summary.txt").read_text().splitlines()
    return {key.strip(): value.strip() for key, value in (line.split(":", 1) for line in lines)}


def test_headline_numbers(run_dir):
    summary = read_summary(run_dir)
    assert summary["Latest day"] == "2026-08-31"
    assert float(summary["AIRIX"]) == 105.6
    assert float(summary["Change vs previous day"]) == -0.1
    assert int(summary["Routes tracked"]) == 10
    assert int(summary["Items in the index"]) == 360
    assert int(summary["Observations"]) == 22320


def test_quality_counts(run_dir):
    cleaned = pd.read_csv(run_dir / "fares_cleaned.csv")
    assert cleaned["quality_status"].value_counts().to_dict() == {"Valid": 21090, "Imputed": 1144, "Flagged": 86}


def test_recovery_test_metrics(run_dir):
    metrics = json.loads((run_dir / "recovery_test_summary.json").read_text())
    assert metrics["name"] == "recovery test"
    assert metrics["data_source"] == "simulated_true_index"
    assert metrics["periods_compared"] == 62
    assert metrics["mae"] == pytest.approx(0.2171, abs=1e-4)
    assert metrics["rmse"] == pytest.approx(0.2635, abs=1e-4)
    assert metrics["bias"] == pytest.approx(0.0222, abs=1e-4)


def test_dgca_weights(run_dir):
    weights = pd.read_csv(run_dir / "route_weights.csv").set_index("route")["weight"]
    assert weights["DEL-BOM"] == 0.210238
    assert weights["DEL-BLR"] == 0.150984
    assert sum(Decimal(str(w)) for w in weights) == Decimal("1")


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
    assert lead.loc["DEL-BOM", "lead_time_elasticity"] == pytest.approx(-0.1808, abs=1e-4)
    assert lead["lead_time_elasticity"].between(-0.25, -0.12).all()
    assert (lead["premium_t1_pct"] > lead["premium_t21_pct"]).all()
