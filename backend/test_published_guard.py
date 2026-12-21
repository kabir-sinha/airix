"""
test_published_guard.py
The published headline figures, read from the committed outputs and from the
snapshot the dashboard shows. test_golden.py checks the same figures on a
fresh pipeline run; this file checks that what is published still says so.
"""

import json
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent
SNAPSHOT = BACKEND.parent / "frontend" / "public" / "snapshot"


def snapshot(name):
    return json.loads((SNAPSHOT / f"{name}.json").read_text())


def test_headline_and_composite():
    summary = snapshot("summary")
    assert summary["latest_date"] == "2026-08-31"
    assert summary["airix_21"] == 106.7
    assert summary["current_airix"] == 105.7
    text = (BACKEND / "airix_summary.txt").read_text()
    assert "\nAIRIX-21: 106.7\n" in text
    assert "\nAIRIX: 105.7\n" in text


def test_recovery_error():
    published = json.loads((BACKEND / "recovery_test_summary.json").read_text())
    assert published["mae"] == 0.1435
    assert snapshot("backtest")["summary"]["mae"] == 0.1435


def test_quote_counts():
    quality = snapshot("data-quality")
    assert quality["total_observations"] == 44640
    assert quality["by_status"] == {"Valid": 42672, "Imputed": 1839, "Flagged": 129}
    cleaned = pd.read_csv(BACKEND / "fares_cleaned.csv", usecols=["channel", "quality_status"])
    assert cleaned["quality_status"].value_counts().to_dict() == {"Valid": 42672, "Imputed": 1839, "Flagged": 129}
    assert (cleaned["channel"] == "collector").sum() == 22320
