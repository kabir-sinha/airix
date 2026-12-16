"""
test_clean_data.py
Unit tests for the quality checks in clean_data.py.
"""

import numpy as np
import pandas as pd
import pytest
from clean_data import (
    REASON_DUPLICATE, REASON_MISSING, REASON_OUTLIER, REASON_SOLD_OUT, clean, outlier_mask, robust_z,
)


def quotes(fares, availability=None, flight="6E101", channel="OTA"):
    n = len(fares)
    return pd.DataFrame({
        "collection_round": range(1, n + 1),
        "collection_time": [f"2026-07-{d:02d}" for d in range(1, n + 1)],
        "route": "DEL-BOM", "airline": "IndiGo", "flight": flight,
        "booking_horizon": "T+21", "channel": channel,
        "total_fare": fares,
        "availability": availability or ["Available"] * n,
    })


def test_statuses_are_the_four_defined_ones():
    df = quotes([5000, None, 5100, 5050], ["Available", "", "Sold Out", "Available"])
    assert set(clean(df)["quality_status"]) <= {"Valid", "Imputed", "Flagged", "Excluded"}


def test_duplicate_key_keeps_the_first_quote():
    df = quotes([5000, 5100])
    df["collection_time"] = "2026-07-01"
    result = clean(df)
    assert result["quality_status"].tolist() == ["Valid", "Excluded"]
    assert result.loc[1, "exclusion_reason"] == REASON_DUPLICATE


def test_same_day_on_another_channel_is_not_a_duplicate():
    df = pd.concat([quotes([5000]), quotes([5100], channel="Airline site")], ignore_index=True)
    assert (clean(df)["quality_status"] == "Valid").all()


def test_missing_and_sold_out_are_imputed_with_a_reason():
    df = quotes([5000, None, 5100], ["Available", "", "Sold Out"])
    result = clean(df)
    assert result["quality_status"].tolist() == ["Valid", "Imputed", "Imputed"]
    assert result["exclusion_reason"].tolist() == ["", REASON_MISSING, REASON_SOLD_OUT]


def route_panel(n_items=6, n_days=30, seed=3, spread=0.01):
    """Fares for one route: a shared level with small item noise (about 1 %)."""
    rng = np.random.default_rng(seed)
    return 5000 * np.exp(rng.normal(0, spread, size=(n_items, n_days)))


def route_quotes(panel):
    frames = []
    for i, row in enumerate(panel):
        frame = quotes(list(row), flight=f"6E{100 + i}")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def test_an_injected_x3_quote_is_flagged():
    panel = route_panel()
    panel[2, 17] *= 3
    result = clean(route_quotes(panel))
    hit = (result["flight"] == "6E102") & (result["collection_round"] == 18)
    assert result.loc[hit, "quality_status"].tolist() == ["Flagged"]
    assert result.loc[hit, "exclusion_reason"].tolist() == [REASON_OUTLIER]
    assert (result.loc[~hit, "quality_status"] == "Valid").all()


def test_an_injected_one_third_quote_is_flagged():
    fares = [5000, 5100, 4900, 5050, 4950, 5000, 1700, 5020]
    assert clean(quotes(fares)).loc[6, "quality_status"] == "Flagged"


def test_outliers_are_judged_per_item_not_per_route():
    # A dear T+1 flight is normal for itself, even though it is far above the cheap item.
    cheap = quotes([3000, 3050, 2950, 3020, 2980], flight="6E101")
    dear = quotes([9000, 9100, 8900, 9050, 8950], flight="6E202")
    assert (clean(pd.concat([cheap, dear], ignore_index=True))["quality_status"] == "Valid").all()


def test_robust_z_uses_median_and_scaled_mad():
    z = robust_z(np.array([[1.0, 2.0, 3.0, 4.0, 100.0]]))
    # median 3, MAD 1, scaled 1.4826
    assert z[0, 0] == pytest.approx(-2 / 1.4826)
    assert z[0, 4] == pytest.approx(97 / 1.4826)


ROUTE = np.zeros(6, dtype=int)


# Worked example: log offsets -0.03 ... 0.02 and a candidate x > 0.02. The median is 0 and the
# absolute deviations are 0.03, 0.02, 0.01, 0, 0.01, 0.02 and x, so MAD = 1.4826 x 0.02 = 0.029652
# and the threshold of 5 is crossed at x = 0.14826.
OFFSETS = [-0.03, -0.02, -0.01, 0.0, 0.01, 0.02]


def test_base_week_threshold_is_5():
    for x, expected in ((0.145, False), (0.152, True)):
        row = 5000 * np.exp(np.array([*OFFSETS, x]))       # one item over the 7 base days
        flagged = outlier_mask(row[None, :], [0])
        assert flagged[0, 6] == expected
        assert not flagged[0, :6].any()


def test_base_week_mad_floor_of_0_01():
    # Six base-day fares repeat exactly, so the base-week MAD is 0 and the floor of 0.01 applies.
    for x, expected in ((0.045, False), (0.055, True)):
        row = 5000 * np.exp(np.array([0, 0, 0, 0, 0, 0, x]))
        assert outlier_mask(row[None, :], [0])[0, 6] == expected


def test_repeated_identical_base_week_fares_are_never_flagged():
    row = np.array([[4321.0] * 5 + [4330.0, 4321.0]])     # one small difference: 0.2 % < 5 x 0.01
    assert not outlier_mask(row, [0]).any()


def test_change_threshold_is_5_against_the_route():
    # 7 items on one route; day 8 changes since day 7 are the offsets and the candidate x.
    for x, expected in ((0.145, False), (0.152, True)):
        fares = np.full((7, 8), 5000.0)
        fares[:, 7] = 5000 * np.exp(np.array([*OFFSETS, x]))
        flagged = outlier_mask(fares, np.zeros(7, dtype=int))
        assert flagged[6, 7] == expected
        assert flagged.sum() == int(expected)


def test_mad_floor_of_0_01():
    # Every other item repeats its fare exactly, so the MAD of the changes is 0 and the floor applies.
    fares = np.full((6, 9), 5000.0)
    fares[5, 7] = 5000 * np.exp(0.045)     # 4.5 floors: not flagged
    fares[5, 8] = 5000 * np.exp(0.045 + 0.055)  # change 0.055 from day 8: 5.5 floors, flagged
    flagged = outlier_mask(fares, ROUTE)
    assert not flagged[5, 7]
    assert flagged[5, 8]


def test_repeated_identical_fares_are_never_flagged():
    fares = np.full((6, 40), 4321.0)
    fares[3] = 6000.0                       # one item at its own level, repeated exactly
    assert not outlier_mask(fares, ROUTE).any()
    assert (clean(route_quotes(fares))["quality_status"] == "Valid").all()


def test_a_flagged_quote_is_not_the_items_last_accepted_quote():
    fares = np.full((6, 12), 5000.0)
    fares[0, 9] = 15000.0                   # entry error on day 10
    fares[0, 10] = 5050.0                   # day 11: +1 % from day 9, the last accepted quote
    flagged = outlier_mask(fares, ROUTE)
    assert flagged[0, 9] and not flagged[0, 10]
    assert flagged.sum() == 1


def test_a_genuine_route_wide_move_is_not_flagged():
    fares = np.full((6, 12), 5000.0) * np.exp(np.random.default_rng(1).normal(0, 0.01, (6, 12)))
    fares[:, 9:] *= 1.25                    # every item on the route rises 25 % on day 10
    assert not outlier_mask(fares, ROUTE)[:, 9].any()


def test_statuses_never_depend_on_later_days():
    rng = np.random.default_rng(5)
    fares = route_panel(n_items=8, n_days=40, seed=9, spread=0.04)
    fares[rng.random(fares.shape) < 0.03] *= 3
    route_ids = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    full = outlier_mask(fares, route_ids)
    for cut in (7, 8, 15, 30):
        assert (outlier_mask(fares[:, :cut], route_ids) == full[:, :cut]).all(), cut
