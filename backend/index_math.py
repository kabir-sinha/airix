"""
index_math.py
Index functions used by AIRIX, kept free of file access so they can be unit
tested. Arrays are items x days.

Elementary level: matched-item Jevons. Each item (route x airline x flight x
horizon x channel) has its own base price, the geometric mean of its quotes
on the base days. Its daily relative is quote / base. The route index is 100
x the geometric mean of the item relatives on that day.

Missing, sold-out and flagged quotes are imputed as in the CPI 2024 Expert
Group report (section 4.6.4.3): the item's previous relative times the
geometric mean of the day-on-day change of the matched items observed on the
route on both days. An item is imputed for at most MAX_IMPUTED_DAYS days in a
row; after that it drops out until it is observed again.

Upper level: Young (Modified Laspeyres) aggregation (section 4.6.2), AIRIX =
sum of weight x route index, with weights summing to 1. Nothing is rounded
before aggregation.

Monthly short index (section 4.6.1.1): each month's route index is the
previous month's times the Jevons index of the month-on-month relatives of
the items priced in both months (short_index_chain).
"""

import math
import warnings
from datetime import date

import numpy as np
from scipy.stats import gmean

MAX_IMPUTED_DAYS = 7
MIN_BASE_DAYS = 3


def price_relative(observed_fare, base_fare):
    """Ratio of an observed fare to a reference base fare."""
    if base_fare == 0:
        raise ValueError("base_fare cannot be zero")
    return observed_fare / base_fare


def jevons_index(price_relatives):
    """100 x the geometric mean of the price relatives. A doubling and a halving offset exactly."""
    if len(price_relatives) == 0:
        raise ValueError("price_relatives cannot be empty")
    return float(gmean(price_relatives)) * 100


def rebase(values_by_period: dict, base_periods):
    """Each value divided by the geometric mean of the series over base_periods, times 100."""
    base_values = [values_by_period[p] for p in base_periods if p in values_by_period]
    if not base_values:
        raise ValueError("series has no values in the base period")
    base = gmean(base_values)
    return {p: value / base * 100 for p, value in values_by_period.items()}


def _log(values):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log(np.asarray(values, dtype=float))


def item_base_prices(fares, usable, base_days, min_base_days=MIN_BASE_DAYS):
    """
    Base price per item: the geometric mean of its usable quotes on the first
    base_days days. NaN for an item with fewer than min_base_days usable base
    quotes; such an item is left out of the index.
    """
    logs = np.where(usable[:, :base_days], _log(fares[:, :base_days]), np.nan)
    count = np.sum(~np.isnan(logs), axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(np.isnan(logs), 0.0, logs).sum(axis=1) / count
    return np.where(count >= min_base_days, np.exp(mean), np.nan)


def item_relatives(fares, usable, base, route_ids, max_imputed_days=MAX_IMPUTED_DAYS):
    """
    Daily relatives per item (items x days) and a mask of imputed relatives.

    Observed: fare / base. Not observed: previous relative x the geometric
    mean of fare(t) / fare(t-1) over the route's items in the index that are
    observed on both days, for at most max_imputed_days days in a row. Items
    without a base, and items past the imputation limit, have NaN.
    """
    n_items, n_days = fares.shape
    route_ids = np.asarray(route_ids)
    n_routes = route_ids.max() + 1
    in_index = ~np.isnan(base)
    observed = usable & in_index[:, None] & ~np.isnan(fares)
    log_fares = _log(fares)

    relatives = np.full((n_items, n_days), np.nan)
    imputed = np.zeros((n_items, n_days), dtype=bool)
    run = np.zeros(n_items, dtype=int)
    for t in range(n_days):
        obs = observed[:, t]
        relatives[obs, t] = fares[obs, t] / base[obs]
        run[obs] = 0
        if t == 0:
            continue
        matched = obs & observed[:, t - 1]
        change = np.where(matched, log_fares[:, t] - log_fares[:, t - 1], 0.0)
        totals = np.bincount(route_ids, weights=change, minlength=n_routes)
        counts = np.bincount(route_ids, weights=matched.astype(float), minlength=n_routes)
        with np.errstate(invalid="ignore", divide="ignore"):
            route_change = np.exp(totals / counts)          # NaN where no matched item
        fill = (~obs & in_index & ~np.isnan(relatives[:, t - 1])
                & (run < max_imputed_days) & (counts[route_ids] > 0))
        relatives[fill, t] = relatives[fill, t - 1] * route_change[route_ids[fill]]
        imputed[fill, t] = True
        run[fill] += 1
        run[~obs & ~fill] = 0
    return relatives, imputed


def route_index(relatives, route_ids, n_routes):
    """Routes x days: 100 x geometric mean of the item relatives present on each day."""
    logs = _log(relatives)
    present = ~np.isnan(logs)
    totals = np.zeros((n_routes, logs.shape[1]))
    counts = np.zeros((n_routes, logs.shape[1]))
    np.add.at(totals, np.asarray(route_ids), np.where(present, logs, 0.0))
    np.add.at(counts, np.asarray(route_ids), present.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * np.exp(totals / counts)


ELEMENTARY_FORMULAS = ("Jevons", "Dutot", "Carli")


def route_index_by_formula(relatives, base, route_ids, n_routes, formula):
    """
    Routes x days under an elementary formula, over the item relatives
    present each day (observed or imputed):
    Jevons 100 x geometric mean of relatives; Carli 100 x arithmetic mean of
    relatives; Dutot 100 x sum of prices / sum of base prices, where an
    item's price is its base price x relative.
    """
    if formula == "Jevons":
        return route_index(relatives, route_ids, n_routes)
    if formula not in ELEMENTARY_FORMULAS:
        raise ValueError(f"formula must be one of {ELEMENTARY_FORMULAS}")
    route_ids = np.asarray(route_ids)
    present = ~np.isnan(relatives)
    if formula == "Carli":
        numerator, denominator = np.where(present, relatives, 0.0), present.astype(float)
    else:
        numerator = np.where(present, relatives * base[:, None], 0.0)
        denominator = np.where(present, base[:, None], 0.0)
    totals = np.zeros((n_routes, relatives.shape[1]))
    weights = np.zeros((n_routes, relatives.shape[1]))
    np.add.at(totals, route_ids, numerator)
    np.add.at(weights, route_ids, denominator)
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * totals / weights


def weighted_airix(route_indices: dict, weights: dict):
    """
    Young aggregation: sum of weight x route index. With every weighted route
    present the weights are used as given (they sum to 1). When a route is
    missing, the remaining weights are rescaled to sum to 1.
    """
    present = [route for route in weights if route in route_indices]
    if not present:
        raise ValueError("no route index has a weight")
    total = math.fsum(route_indices[route] * weights[route] for route in present)
    if len(present) == len(weights):
        return total
    return total / math.fsum(weights[route] for route in present)


def route_contributions(route_index_change: dict, weights: dict):
    """Each route's contribution to an AIRIX change, in index points: weight x route index change."""
    return {route: change * weights.get(route, 0) for route, change in route_index_change.items()}


def normalise_weights(values: dict, decimals=6):
    """
    Shares of a total, rounded to `decimals` places by the largest-remainder
    method, so that the rounded shares sum to exactly 1.
    """
    total = math.fsum(values.values())
    if total <= 0:
        raise ValueError("values must have a positive total")
    unit = 10 ** decimals
    raw = {key: value / total * unit for key, value in values.items()}
    floors = {key: math.floor(v) for key, v in raw.items()}
    short = unit - sum(floors.values())
    for key in sorted(raw, key=lambda k: raw[k] - floors[k], reverse=True)[:short]:
        floors[key] += 1
    return {key: count / unit for key, count in floors.items()}


def complete_periods(days, freq):
    """
    Complete calendar periods covered by `days` (consecutive dates): weeks
    Monday-Sunday or calendar months. Returns [(start, end, [day positions])].
    """
    if freq not in ("weekly", "monthly"):
        raise ValueError("freq must be weekly or monthly")
    positions = {d: i for i, d in enumerate(days)}
    periods = {}
    for d in days:
        if freq == "weekly":
            start = date.fromordinal(d.toordinal() - d.weekday())
            end = date.fromordinal(start.toordinal() + 6)
        else:
            start = d.replace(day=1)
            next_month = date(d.year + d.month // 12, d.month % 12 + 1, 1)
            end = date.fromordinal(next_month.toordinal() - 1)
        periods[(start, end)] = None
    result = []
    for start, end in periods:
        span = [date.fromordinal(o) for o in range(start.toordinal(), end.toordinal() + 1)]
        if all(d in positions for d in span):
            result.append((start, end, [positions[d] for d in span]))
    return result


def period_route_index(relatives, route_ids, n_routes, day_positions):
    """
    Route index for one period: each item's geometric mean relative over the
    period's days, then 100 x the geometric mean across items.
    """
    item_logs = _period_item_logs(relatives, day_positions)
    present = ~np.isnan(item_logs)
    totals = np.bincount(route_ids, weights=np.where(present, item_logs, 0.0), minlength=n_routes)
    counts = np.bincount(route_ids, weights=present.astype(float), minlength=n_routes)
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * np.exp(totals / counts)


def _period_item_logs(relatives, day_positions):
    """Each item's mean log relative over the period's days (NaN for an item with none)."""
    logs = _log(relatives[:, day_positions])
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # an item with no relative in the period
        return np.nanmean(logs, axis=1)


def short_index_chain(relatives, route_ids, n_routes, periods):
    """
    Short-term (chained) route indices, CPI 2024 Expert Group report section
    4.6.1.1: for each period after the first, the index is the previous
    period's index times the Jevons index of the period-on-period relatives
    of the items priced in both periods. An item's period price is the
    geometric mean of its daily relatives over the period (the item's base
    price cancels in the ratio). The first period is linked to the base
    period in the same way, every item in the index having relative 1 there.

    periods: list of day-position lists, consecutive and in order.
    Returns a list of routes-arrays, one per period.
    """
    route_ids = np.asarray(route_ids)
    chain, previous_logs, level = [], None, np.full(n_routes, 100.0)
    for positions in periods:
        item_logs = _period_item_logs(relatives, positions)
        if previous_logs is None:
            change = item_logs                      # link to the base period, where log relative = 0
        else:
            change = item_logs - previous_logs      # NaN unless priced in both periods
        matched = ~np.isnan(change)
        totals = np.bincount(route_ids, weights=np.where(matched, change, 0.0), minlength=n_routes)
        counts = np.bincount(route_ids, weights=matched.astype(float), minlength=n_routes)
        with np.errstate(invalid="ignore", divide="ignore"):
            level = level * np.exp(totals / counts)  # NaN for a route with no matched item, and after
        chain.append(level.copy())
        previous_logs = item_logs
    return chain


def lead_time_elasticity(days_to_departure, fares):
    """
    Lead-time elasticity: the least-squares slope of log fare on log days to
    departure. -0.18 means a 1 % shorter lead time goes with a fare about
    0.18 % higher.
    """
    x = _log(days_to_departure)
    y = _log(fares)
    if len(x) != len(y):
        raise ValueError("days_to_departure and fares must be the same length")
    if len(set(np.asarray(days_to_departure).tolist())) < 2:
        raise ValueError("need at least two different horizons")
    x_mean, y_mean = x.mean(), y.mean()
    return float(np.sum((x - x_mean) * (y - y_mean)) / np.sum((x - x_mean) ** 2))


def horizon_premium_pct(paired_fares):
    """
    Premium of one horizon over another, in %: the geometric mean of the
    ratios of paired fares (same flight, same day) minus 1.
    paired_fares: [(fare at the horizon, fare at the reference horizon), ...]
    """
    if not paired_fares:
        raise ValueError("paired_fares cannot be empty")
    return (gmean([a / b for a, b in paired_fares]) - 1) * 100
