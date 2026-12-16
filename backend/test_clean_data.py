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


def test_an_injected_x3_quote_is_flagged():
    # A fixed series with about 2 % spread, so only the injected quote stands out.
    fares = [5000, 5100, 4900, 5050, 4950, 5150, 4850, 5000, 5080, 4920] * 3
    fares[17] *= 3
    result = clean(quotes(fares))
    assert result.loc[17, "quality_status"] == "Flagged"
    assert result.loc[17, "exclusion_reason"] == REASON_OUTLIER
    assert (result.drop(index=17)["quality_status"] == "Valid").all()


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


def test_outlier_mask_threshold_is_3_5():
    base = np.log(np.array([1000.0, 1000, 1000, 1010, 990, 1005, 995]))
    mad = 1.4826 * np.median(np.abs(base - np.median(base)))
    just_in = np.exp(np.median(base) + 3.4 * mad)
    just_out = np.exp(np.median(base) + 3.6 * mad)
    mask = outlier_mask(np.array([[*np.exp(base), just_in, just_out]]))
    assert mask[0].tolist()[-2:] == [False, True]
