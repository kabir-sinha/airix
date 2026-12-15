"""
aggregate_frequency.py
Aggregates a daily index series into weekly or monthly values: the
geometric mean of the daily values in each period.
"""

from index_math import period_geometric_mean

PANDAS_FREQ = {"daily": "D", "weekly": "W", "monthly": "ME"}


def aggregate_series(daily_series, freq):
    """
    daily_series: pandas Series indexed by pandas Timestamp, values = index numbers.
    freq: one of "daily", "weekly", "monthly".
    Returns a Series indexed by period-end date.
    """
    if freq not in PANDAS_FREQ:
        raise ValueError(f"freq must be one of {list(PANDAS_FREQ)}")
    if freq == "daily":
        return daily_series.sort_index()

    grouped = daily_series.sort_index().resample(PANDAS_FREQ[freq])
    return grouped.apply(
        lambda values: round(period_geometric_mean(values.tolist()), 1) if len(values) else None
    ).dropna()
