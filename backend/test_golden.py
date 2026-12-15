"""
test_golden.py
Runs the full pipeline in a temporary folder and checks the published
numbers. The pipeline is deterministic (fixed random seed), so any change
to these values is a change to the method or the data.
"""

import json
import shutil
import subprocess
import sys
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
    for stage in STAGES:
        subprocess.run([sys.executable, stage], cwd=work, check=True, capture_output=True)
    return work


def read_summary(run_dir):
    lines = (run_dir / "airix_summary.txt").read_text().splitlines()
    return {key.strip(): value.strip() for key, value in (line.split(":", 1) for line in lines)}


def test_headline_numbers(run_dir):
    summary = read_summary(run_dir)
    assert float(summary["AIRIX"]) == 101.8
    assert float(summary["Change vs previous round"]) == -1.2
    assert int(summary["Routes tracked"]) == 10
    assert int(summary["Observations used"]) == 5250


def test_quality_counts(run_dir):
    cleaned = pd.read_csv(run_dir / "fares_cleaned.csv")
    counts = cleaned["quality_status"].value_counts().to_dict()
    assert len(cleaned) == 5250
    assert counts == {"Valid": 4997, "Flagged": 253}


def test_backtest_metrics(run_dir):
    metrics = json.loads((run_dir / "backtest_summary.json").read_text())
    assert metrics["periods_compared"] == 35
    assert round(metrics["mae"], 2) == 0.92
    assert round(metrics["rmse"], 2) == 1.09
    assert metrics["mape_pct"] == pytest.approx(0.91, abs=1e-2)
    assert round(metrics["mean_error"], 2) == -0.08


def test_dgca_weights(run_dir):
    weights = pd.read_csv(run_dir / "route_weights.csv").set_index("route")["weight"]
    assert weights["DEL-BOM"] == pytest.approx(0.2105)
    assert weights["DEL-BLR"] == pytest.approx(0.1498)
    assert weights.sum() == pytest.approx(1.0, abs=1e-3)


def test_base_period_averages_100_per_route(run_dir):
    from scipy.stats import gmean

    indices = pd.read_csv(run_dir / "route_indices_by_round.csv").set_index("collection_round")
    base = indices.loc[1:7]
    for route in base.columns:
        assert gmean(base[route]) == pytest.approx(100.0, abs=0.05), route


def test_contributions_sum_to_the_change(run_dir):
    contributions = pd.read_csv(run_dir / "route_contributions.csv")["contribution_pp"]
    summary = read_summary(run_dir)
    assert contributions.sum() == pytest.approx(float(summary["Change vs previous round"]), abs=0.1)


def test_outlier_rule_flags_only_fares_beyond_2_5_sd():
    from clean_data import flag_outliers

    fares = [1000] * 20 + [5000]
    df = pd.DataFrame({
        "route": ["A"] * len(fares),
        "total_fare": fares,
        "quality_status": ["Valid"] * len(fares),
        "exclusion_reason": [""] * len(fares),
    })
    flagged = flag_outliers(df)
    assert flagged["quality_status"].tolist() == ["Valid"] * 20 + ["Flagged"]
    assert flagged.loc[20, "exclusion_reason"] == "Outlier fare for this route"


def test_outlier_rule_ignores_fares_within_2_5_sd():
    from clean_data import flag_outliers

    df = pd.DataFrame({
        "route": ["A"] * 4,
        "total_fare": [1000, 1100, 900, 1050],
        "quality_status": ["Valid"] * 4,
        "exclusion_reason": [""] * 4,
    })
    assert (flag_outliers(df)["quality_status"] == "Valid").all()
