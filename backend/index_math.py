"""
index_math.py
Index functions used by AIRIX: price relatives, the Jevons index, the
geometric base price, rebasing, weighting, contributions, period means and
lead-time elasticity. Kept free of file access so they can be unit tested.
"""

from scipy.stats import gmean


def price_relative(observed_fare, base_fare):
    """Ratio of an observed fare to a reference base fare."""
    if base_fare == 0:
        raise ValueError("base_fare cannot be zero")
    return observed_fare / base_fare


def jevons_index(price_relatives):
    """
    Jevons index: the geometric mean of the price relatives, times 100.
    A doubling and a halving offset exactly.
    """
    if len(price_relatives) == 0:
        raise ValueError("price_relatives cannot be empty")
    return gmean(price_relatives) * 100


def geometric_base_price(fares):
    """
    Base price for one route: the geometric mean of every fare observed in
    the base period. A geometric base keeps the route index consistent with
    the Jevons formula, so the index averages 100 over the base period.
    """
    if len(fares) == 0:
        raise ValueError("fares cannot be empty")
    return float(gmean(fares))


def rebase(values_by_round: dict, base_rounds):
    """
    Rebases a series to 100 over the base period: each value divided by the
    geometric mean of the series over base_rounds, times 100.
    """
    base_values = [values_by_round[r] for r in base_rounds if r in values_by_round]
    if not base_values:
        raise ValueError("series has no values in the base period")
    base = gmean(base_values)
    return {r: value / base * 100 for r, value in values_by_round.items()}


def weighted_airix(route_indices: dict, weights: dict):
    """
    Weighted average of route indices. With every weighted route present,
    the weights are used as given (DGCA shares summing to about 1.0). When a
    route is missing, the remaining weights are rescaled to sum to 1.0, so
    the result stays on the index scale.
    """
    present = [route for route in weights if route in route_indices]
    if not present:
        raise ValueError("no route index has a weight")
    total = sum(route_indices[route] * weights[route] for route in present)
    if len(present) == len(weights):
        return total
    return total / sum(weights[route] for route in present)


def route_contributions(route_index_change: dict, weights: dict):
    """
    Each route's contribution to an AIRIX change, in index points: its index
    change times its weight. The contributions sum to the AIRIX change.
    """
    return {route: change * weights.get(route, 0) for route, change in route_index_change.items()}


def period_geometric_mean(index_values):
    """
    Geometric mean of the daily index values in one period. Used for weekly
    and monthly values, so every frequency uses the same averaging.
    """
    if len(index_values) == 0:
        raise ValueError("index_values cannot be empty")
    return gmean(index_values)


def lead_time_elasticity(fares_by_horizon):
    """
    Slope of fare vs. days-to-departure, expressed as %fare-change per day
    of lead-time reduction (positive = fares rise as departure approaches).
    fares_by_horizon: {"T+45": fare, "T+30": fare, ...}
    """
    if len(fares_by_horizon) < 2:
        raise ValueError("need at least two horizons to compute elasticity")

    points = sorted(
        (int(horizon.replace("T+", "")), fare) for horizon, fare in fares_by_horizon.items()
    )
    days = [p[0] for p in points]
    fares = [p[1] for p in points]
    n = len(points)
    mean_days = sum(days) / n
    mean_fare = sum(fares) / n

    numerator = sum((d - mean_days) * (f - mean_fare) for d, f in points)
    denominator = sum((d - mean_days) ** 2 for d in days)
    if denominator == 0:
        raise ValueError("all horizons have the same days-to-departure")

    slope_per_day = numerator / denominator  # rupees per additional day of lead time
    if mean_fare == 0:
        return 0.0
    return round(-slope_per_day / mean_fare * 100, 3)