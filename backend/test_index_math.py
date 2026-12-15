"""
test_index_math.py
Unit tests for the index functions in index_math.py.
"""

import pytest
from index_math import (
    price_relative, jevons_index, weighted_airix, route_contributions, period_geometric_mean,
    lead_time_elasticity, geometric_base_price, rebase,
)


# ---- price_relative ----

def test_price_relative_basic():
    # Fare doubled from base -> price relative should be 2.0
    assert price_relative(200, 100) == 2.0

def test_price_relative_no_change():
    # Fare identical to base -> price relative should be exactly 1.0
    assert price_relative(150, 150) == 1.0

def test_price_relative_zero_base_raises():
    # A zero base fare is undefined (division by zero) -> should raise, not crash silently
    with pytest.raises(ValueError):
        price_relative(100, 0)


# ---- jevons_index ----

def test_jevons_index_no_change():
    # If every price relative is exactly 1.0 (no price change anywhere),
    # the index must be exactly 100 (the base level).
    result = jevons_index([1.0, 1.0, 1.0, 1.0])
    assert result == pytest.approx(100.0)

def test_jevons_index_uniform_increase():
    # If every fare rose by exactly 10%, the index should be exactly 110.
    result = jevons_index([1.1, 1.1, 1.1])
    assert result == pytest.approx(110.0)

def test_jevons_index_uses_geometric_not_arithmetic_mean():
    # This is the key property that makes Jevons the right choice:
    # geometric mean of [0.5, 2.0] is 1.0 (100 - unchanged on average),
    # but arithmetic mean would incorrectly give 1.25 (125).
    result = jevons_index([0.5, 2.0])
    assert result == pytest.approx(100.0)

def test_jevons_index_empty_list_raises():
    with pytest.raises(ValueError):
        jevons_index([])


# ---- geometric_base_price and rebase ----

def test_geometric_base_price_is_geometric_mean():
    # gmean(1000, 4000) = 2000; the arithmetic mean would be 2500.
    assert geometric_base_price([1000, 4000]) == pytest.approx(2000.0)

def test_geometric_base_price_empty_raises():
    with pytest.raises(ValueError):
        geometric_base_price([])

def test_rebase_sets_base_period_geometric_mean_to_100():
    series = {1: 4000, 2: 6250, 3: 5500}
    rebased = rebase(series, [1, 2])
    # Base = gmean(4000, 6250) = 5000.
    assert rebased[1] == pytest.approx(80.0)
    assert rebased[2] == pytest.approx(125.0)
    assert rebased[3] == pytest.approx(110.0)

def test_rebase_without_base_values_raises():
    with pytest.raises(ValueError):
        rebase({5: 100.0}, [1, 2])


# ---- weighted_airix ----

def test_weighted_airix_equal_weights():
    indices = {"A": 100, "B": 200}
    weights = {"A": 0.5, "B": 0.5}
    # Simple average when weights are equal: (100*0.5 + 200*0.5) = 150
    assert weighted_airix(indices, weights) == pytest.approx(150.0)

def test_weighted_airix_heavier_route_dominates():
    indices = {"A": 100, "B": 200}
    weights = {"A": 0.9, "B": 0.1}
    # Route A is weighted much more heavily, so result should be much closer to 100 than 150
    result = weighted_airix(indices, weights)
    assert result == pytest.approx(110.0)


def test_weighted_airix_uses_weights_as_given_when_all_routes_present():
    # Weights sum to 0.9999 after rounding; no rescaling with every route present.
    indices = {"A": 100, "B": 100}
    weights = {"A": 0.5, "B": 0.4999}
    assert weighted_airix(indices, weights) == pytest.approx(99.99)

def test_weighted_airix_renormalises_when_a_route_is_missing():
    indices = {"A": 110}
    weights = {"A": 0.25, "B": 0.75}
    # Only A is present: its weight is rescaled to 1.0.
    assert weighted_airix(indices, weights) == pytest.approx(110.0)

def test_weighted_airix_ignores_unweighted_routes():
    indices = {"A": 100, "B": 200, "C": 500}
    weights = {"A": 0.5, "B": 0.5}
    assert weighted_airix(indices, weights) == pytest.approx(150.0)

def test_weighted_airix_without_weighted_routes_raises():
    with pytest.raises(ValueError):
        weighted_airix({"C": 100}, {"A": 1.0})


# ---- route_contributions ----

def test_route_contributions_sum_matches_total_change():
    changes = {"A": 10, "B": -4}
    weights = {"A": 0.3, "B": 0.7}
    contributions = route_contributions(changes, weights)
    # A's contribution: 10 * 0.3 = 3.0
    # B's contribution: -4 * 0.7 = -2.8
    assert contributions["A"] == pytest.approx(3.0)
    assert contributions["B"] == pytest.approx(-2.8)
    # Contributions should sum to the weighted total change
    assert sum(contributions.values()) == pytest.approx(0.2)


# ---- period_geometric_mean ----

def test_period_geometric_mean_constant_series():
    assert period_geometric_mean([100, 100, 100]) == pytest.approx(100.0)

def test_period_geometric_mean_uses_geometric_mean():
    # gmean([80, 125]) == 100 exactly; the arithmetic mean would give 102.5.
    assert period_geometric_mean([80, 125]) == pytest.approx(100.0)

def test_period_geometric_mean_empty_raises():
    with pytest.raises(ValueError):
        period_geometric_mean([])


# ---- lead_time_elasticity ----

def test_lead_time_elasticity_rises_as_departure_approaches():
    # Fare climbs steadily as horizon shrinks -> positive elasticity
    fares = {"T+45": 900, "T+30": 950, "T+15": 1000, "T+7": 1030, "T+1": 1060}
    result = lead_time_elasticity(fares)
    assert result > 0

def test_lead_time_elasticity_zero_for_flat_fares():
    fares = {"T+45": 1000, "T+30": 1000, "T+15": 1000, "T+7": 1000, "T+1": 1000}
    assert lead_time_elasticity(fares) == pytest.approx(0.0)

def test_lead_time_elasticity_requires_two_horizons():
    with pytest.raises(ValueError):
        lead_time_elasticity({"T+1": 1000})