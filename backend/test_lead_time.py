"""test_lead_time.py: the lead-time premiums of one route on one day (calculate_index.lead_time_measures)."""

import math
from pathlib import Path

import pandas as pd
import pytest

from calculate_index import lead_time_measures
from calculate_dgca_weights import basket_weights


BACKEND = Path(__file__).resolve().parent


def quotes():
    """Two flights in two channels; each channel has its own fare level and its own premium."""
    rows = []
    for flight, channel, t45, t21, t1 in [
        ("6E101", "OTA", 4000, 4400, 8000),
        ("6E101", "collector", 5000, 6000, 9000),
        ("AI202", "Airline site", 3000, 3300, 6600),
        ("AI202", "collector", 3500, None, 7000),
    ]:
        for horizon, fare in (("T+45", t45), ("T+21", t21), ("T+1", t1)):
            if fare is not None:
                rows.append({"airline": flight[:2], "flight": flight, "channel": channel,
                             "booking_horizon": horizon, "total_fare": float(fare)})
    return pd.DataFrame(rows)


def test_premiums_pair_within_the_channel_and_pool_every_pair():
    measures = lead_time_measures(quotes())
    t1 = [8000 / 4000, 9000 / 5000, 6600 / 3000, 7000 / 3500]
    t21 = [4400 / 4000, 6000 / 5000, 3300 / 3000]            # the pair with no T+21 quote is left out
    assert measures["premium_t1_pct"] == pytest.approx((math.prod(t1) ** (1 / 4) - 1) * 100)
    assert measures["premium_t21_pct"] == pytest.approx((math.prod(t21) ** (1 / 3) - 1) * 100)


def test_premiums_do_not_depend_on_the_order_of_the_quotes():
    ordered = lead_time_measures(quotes())
    for seed in range(20):
        shuffled = lead_time_measures(quotes().sample(frac=1, random_state=seed))
        for name in ("premium_t1_pct", "premium_t21_pct"):
            assert shuffled[name] == ordered[name]           # identical, not approximately equal


def test_published_premiums_do_not_depend_on_the_order_of_the_quotes():
    cleaned = pd.read_csv(BACKEND / "fares_cleaned.csv")
    latest = cleaned[(cleaned["collection_round"] == cleaned["collection_round"].max())
                     & (cleaned["quality_status"] == "Valid")]
    published = pd.read_csv(BACKEND / "leadtime_by_route.csv").set_index("route")
    for route, group in latest.groupby("route"):
        shuffled = lead_time_measures(group.sample(frac=1, random_state=1))
        for name in ("premium_t1_pct", "premium_t21_pct"):
            assert shuffled[name] == lead_time_measures(group)[name]
            assert round(shuffled[name], 4) == published.loc[route, name]


def test_a_horizon_with_no_quotes_has_no_premium():
    only = quotes()
    measures = lead_time_measures(only[only["booking_horizon"] != "T+21"])
    assert math.isnan(measures["premium_t21_pct"]) and not math.isnan(measures["premium_t1_pct"])


def test_prior_weights_need_dgca_city_pairs():
    weights = basket_weights(["DEL-BOM", "BOM-BLR"], "2025-07", "2026-06")
    assert sum(weights.values()) == pytest.approx(1) and weights["DEL-BOM"] > weights["BOM-BLR"]
    assert basket_weights(["DEL-BOM", "GOI-BOM"], "2025-07", "2026-06") is None
