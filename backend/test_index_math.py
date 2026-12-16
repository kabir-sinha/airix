"""
test_index_math.py
Unit tests for the index functions in index_math.py.
"""

import math
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest
from index_math import (
    complete_periods, horizon_premium_pct, item_base_prices, item_relatives, jevons_index,
    lead_time_elasticity, normalise_weights, period_route_index, price_relative, rebase,
    route_contributions, route_index, route_index_by_formula, short_index_chain, weighted_airix,
)


# ---- price_relative and jevons_index ----

def test_price_relative_basic():
    assert price_relative(200, 100) == 2.0


def test_price_relative_zero_base_raises():
    with pytest.raises(ValueError):
        price_relative(100, 0)


def test_jevons_index_uniform_increase():
    assert jevons_index([1.1, 1.1, 1.1]) == pytest.approx(110.0)


def test_jevons_index_uses_geometric_not_arithmetic_mean():
    # gmean(0.5, 2.0) = 1.0; the arithmetic mean would give 125.
    assert jevons_index([0.5, 2.0]) == pytest.approx(100.0)


def test_jevons_index_empty_list_raises():
    with pytest.raises(ValueError):
        jevons_index([])


def test_rebase_sets_base_period_geometric_mean_to_100():
    rebased = rebase({1: 4000, 2: 6250, 3: 5500}, [1, 2])  # base = gmean(4000, 6250) = 5000
    assert rebased == pytest.approx({1: 80.0, 2: 125.0, 3: 110.0})


# ---- matched-item Jevons ----

def panel(rows):
    fares = np.array(rows, dtype=float)
    return fares, ~np.isnan(fares)


def test_item_base_is_geometric_mean_of_base_days():
    fares, usable = panel([[1000, 4000, 2000, 9999]])
    base = item_base_prices(fares, usable, base_days=3)
    assert base[0] == pytest.approx(2000.0)  # gmean(1000, 4000, 2000)


def test_item_with_fewer_than_3_base_days_is_left_out():
    fares, usable = panel([[1000, np.nan, np.nan, 1000], [1000, 1000, 1000, 1000]])
    base = item_base_prices(fares, usable, base_days=3)
    assert np.isnan(base[0]) and base[1] == pytest.approx(1000.0)
    relatives, _ = item_relatives(fares, usable, base, route_ids=[0, 0])
    assert np.isnan(relatives[0]).all()


def test_removing_an_item_leaves_the_route_index_unchanged_when_the_others_do_not_move():
    # Three items at very different price levels (T+45, T+21, T+1). On day 2
    # every fare is 5 % above its base. Dropping the dearest item must leave
    # the route index at 105; a pooled route base would fall instead.
    fares = np.array([[2000, 2100], [3000, 3150], [6000, 6300]], dtype=float)
    usable = np.ones_like(fares, dtype=bool)
    base = item_base_prices(fares, usable, base_days=1, min_base_days=1)
    relatives, _ = item_relatives(fares, usable, base, route_ids=[0, 0, 0])
    full = route_index(relatives, [0, 0, 0], 1)[0, 1]

    relatives_without = relatives.copy()
    relatives_without[2, 1] = np.nan
    reduced = route_index(relatives_without, [0, 0, 0], 1)[0, 1]
    assert full == pytest.approx(105.0)
    assert reduced == pytest.approx(105.0)

    pooled = 100 * math.exp(np.log(fares[:2, 1]).mean() - np.log(fares[:, 0]).mean())
    assert pooled != pytest.approx(105.0)


def test_imputation_worked_example():
    # Base 1 000 for every item (base day 1). On day 2, item C is sold out
    # (not usable); A and B are observed on days 1 and 2 and rise 10 % and
    # 21 %. The route change is gmean(1.10, 1.21) = 1.1537; C's relative on
    # day 2 = 1.00 x 1.1537.
    fares = np.array([[1000, 1100], [1000, 1210], [1000, 5000]], dtype=float)
    usable = np.array([[True, True], [True, True], [True, False]])
    base = item_base_prices(fares, usable, base_days=1, min_base_days=1)
    relatives, imputed = item_relatives(fares, usable, base, route_ids=[0, 0, 0])
    change = math.sqrt(1.10 * 1.21)
    assert relatives[2, 1] == pytest.approx(change)
    assert imputed.tolist() == [[False, False], [False, False], [False, True]]
    # Route index = 100 x gmean(1.10, 1.21, 1.1537) = 100 x 1.1537.
    assert route_index(relatives, [0, 0, 0], 1)[0, 1] == pytest.approx(100 * change)


def test_imputation_stops_after_7_days_and_resumes_on_observation():
    days = 10
    fares = np.full((2, days), 1000.0)
    usable = np.ones_like(fares, dtype=bool)
    usable[1, 1:9] = False            # item 1 missing on days 2-9 (8 days)
    base = item_base_prices(fares, usable, base_days=1, min_base_days=1)
    relatives, imputed = item_relatives(fares, usable, base, route_ids=[0, 0])
    assert imputed[1].tolist() == [False] + [True] * 7 + [False, False]
    assert np.isnan(relatives[1, 8])  # 8th day in a row: dropped
    assert relatives[1, 9] == pytest.approx(1.0)  # observed again: back from its base


def test_imputation_uses_only_matched_items_of_the_same_route():
    fares = np.array([[1000, 1100], [1000, 2000], [1000, 9999]], dtype=float)
    usable = np.array([[True, True], [True, True], [True, False]])
    base = item_base_prices(fares, usable, base_days=1, min_base_days=1)
    # Item 1 is on another route: only item 0 (+10 %) drives item 2's imputation.
    relatives, _ = item_relatives(fares, usable, base, route_ids=[0, 1, 0])
    assert relatives[2, 1] == pytest.approx(1.10)


# ---- Young aggregation, contributions and weights ----

def test_weighted_airix_young_aggregation():
    assert weighted_airix({"A": 100, "B": 200}, {"A": 0.9, "B": 0.1}) == pytest.approx(110.0)


def test_weighted_airix_renormalises_when_a_route_is_missing():
    assert weighted_airix({"A": 110}, {"A": 0.25, "B": 0.75}) == pytest.approx(110.0)


def test_weighted_airix_without_weighted_routes_raises():
    with pytest.raises(ValueError):
        weighted_airix({"C": 100}, {"A": 1.0})


def test_contributions_sum_exactly_to_the_airix_change():
    rng = np.random.default_rng(7)
    routes = [f"R{i}" for i in range(10)]
    weights = normalise_weights(dict(zip(routes, rng.uniform(1, 10, size=10))))
    before = dict(zip(routes, rng.uniform(90, 110, size=10)))
    after = dict(zip(routes, rng.uniform(90, 110, size=10)))
    change = weighted_airix(after, weights) - weighted_airix(before, weights)
    contributions = route_contributions({r: after[r] - before[r] for r in routes}, weights)
    assert math.fsum(contributions.values()) == pytest.approx(change, abs=1e-12)


def test_weights_sum_to_exactly_1():
    weights = normalise_weights({"A": 1, "B": 1, "C": 1})
    assert sum(Decimal(str(w)) for w in weights.values()) == Decimal("1")
    assert weights == {"A": 0.333334, "B": 0.333333, "C": 0.333333}


def test_weights_reject_a_zero_total():
    with pytest.raises(ValueError):
        normalise_weights({"A": 0})


# ---- periods ----

def test_no_partial_periods():
    days = [date(2026, 7, 1) + timedelta(days=i) for i in range(62)]  # Wed 1 July - Mon 31 August
    weeks = complete_periods(days, "weekly")
    assert weeks[0][:2] == (date(2026, 7, 6), date(2026, 7, 12))     # first full Monday-Sunday week
    assert weeks[-1][:2] == (date(2026, 8, 24), date(2026, 8, 30))
    assert len(weeks) == 8 and all(len(p) == 7 for _, _, p in weeks)
    months = complete_periods(days, "monthly")
    assert [m[:2] for m in months] == [(date(2026, 7, 1), date(2026, 7, 31)), (date(2026, 8, 1), date(2026, 8, 31))]
    assert complete_periods(days[:30], "monthly") == []


def test_period_index_is_geometric_mean_of_item_relatives():
    relatives = np.array([[1.0, 1.21], [1.0, 1.0]])
    # item 0: gmean(1, 1.21) = 1.1; item 1: 1.0; route: 100 x gmean(1.1, 1.0)
    value = period_route_index(relatives, np.array([0, 0]), 1, [0, 1])[0]
    assert value == pytest.approx(100 * math.sqrt(1.1))


# ---- elementary formulas (sensitivity) ----

def test_jevons_dutot_and_carli_on_a_worked_example():
    # Two items on one route: base prices 1000 and 3000, relatives 2.0 and 0.5.
    base = np.array([1000.0, 3000.0])
    relatives = np.array([[2.0], [0.5]])
    ids = np.array([0, 0])
    assert route_index_by_formula(relatives, base, ids, 1, "Jevons")[0, 0] == pytest.approx(100.0)
    assert route_index_by_formula(relatives, base, ids, 1, "Carli")[0, 0] == pytest.approx(125.0)
    # Dutot: (2000 + 1500) / (1000 + 3000) = 0.875
    assert route_index_by_formula(relatives, base, ids, 1, "Dutot")[0, 0] == pytest.approx(87.5)


def test_formulas_skip_items_without_a_relative():
    base = np.array([1000.0, 3000.0])
    relatives = np.array([[1.2], [np.nan]])
    for formula in ("Jevons", "Dutot", "Carli"):
        assert route_index_by_formula(relatives, base, np.array([0, 0]), 1, formula)[0, 0] == pytest.approx(120.0)


def test_unknown_formula_is_rejected():
    with pytest.raises(ValueError):
        route_index_by_formula(np.ones((1, 1)), np.ones(1), np.array([0]), 1, "Fisher")


# ---- monthly short index (Expert Group 4.6.1.1) ----

def test_short_index_chains_on_a_worked_example():
    # One route, three items, two "months" of two days each.
    #   item A: month 1 relatives 1.00, 1.21 -> 1.1;  month 2 1.21, 1.4641 -> 1.331 (link 1.21)
    #   item B: month 1 1.00, 1.00 -> 1.0;            month 2 not priced (dropped)
    #   item C: month 1 not priced;                   month 2 0.90, 0.90 (new item)
    # Month 1 = 100 x gmean(1.1, 1.0) = 104.881 (linked to the base, relative 1).
    # Month 2 = month 1 x link of the items priced in both months (A only): 104.881 x 1.21.
    nan = np.nan
    relatives = np.array([
        [1.00, 1.21, 1.21, 1.4641],
        [1.00, 1.00, nan, nan],
        [nan, nan, 0.90, 0.90],
    ])
    month_1, month_2 = short_index_chain(relatives, np.array([0, 0, 0]), 1, [[0, 1], [2, 3]])
    assert month_1[0] == pytest.approx(100 * math.sqrt(1.1))
    assert month_2[0] == pytest.approx(100 * math.sqrt(1.1) * 1.21)
    # The direct month-2 value compares different items (A and C) with the base instead.
    direct = period_route_index(relatives, np.array([0, 0, 0]), 1, [2, 3])[0]
    assert direct == pytest.approx(100 * math.sqrt(1.331 * 0.9))


def test_short_index_equals_direct_for_a_fixed_set_of_items():
    rng = np.random.default_rng(7)
    relatives = np.exp(rng.normal(0, 0.05, size=(6, 9)))
    route_ids = np.array([0, 0, 0, 1, 1, 1])
    months = [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
    chain = short_index_chain(relatives, route_ids, 2, months)
    for positions, chained in zip(months, chain):
        assert chained == pytest.approx(period_route_index(relatives, route_ids, 2, positions))


def test_short_index_carries_each_link_into_the_next_month():
    relatives = np.array([[1.1, 1.1, 1.21, 1.21, 1.21, 1.21]])   # links 1.1, 1.1, 1.0
    chain = short_index_chain(relatives, np.array([0]), 1, [[0, 1], [2, 3], [4, 5]])
    assert [c[0] for c in chain] == pytest.approx([110.0, 121.0, 121.0])


# ---- lead time ----

def test_elasticity_recovers_a_known_exponent():
    days = np.array([45, 30, 21, 15, 7, 1] * 3)
    fares = 3000 * (45 / days) ** 0.2 * np.repeat([0.9, 1.0, 1.1], 6)
    assert lead_time_elasticity(days, fares) == pytest.approx(-0.2)


def test_elasticity_needs_two_horizons():
    with pytest.raises(ValueError):
        lead_time_elasticity([7, 7], [1000, 1100])


def test_horizon_premium_pct():
    # Same flights: ratios 2.0 and 1.8 -> gmean 1.897 -> premium 89.7 %.
    assert horizon_premium_pct([(8000, 4000), (9000, 5000)]) == pytest.approx((math.sqrt(3.6) - 1) * 100)
