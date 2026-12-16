"""
clean_data.py
Reads the demonstration quotes, applies the quality checks and writes
fares_cleaned.csv with a status and a reason for every quote.

Statuses
- Valid: used in the index as quoted.
- Imputed: sold out or missing; the index imputes the item's relative.
- Flagged: an outlier; kept in the audit trail, left out of the index and
  imputed there like a missing quote.
- Excluded: a duplicate; only the first quote of a duplicate key is used.

Outliers, judged on past and same-day data only, so a later quote never
changes an earlier status (robust z: deviation from the median over the
median absolute deviation, MAD, scaled by 1.4826; |z| > 5 is flagged):
- Base days (1-7 July 2026): each item's log fare against the median and MAD
  of its own base-day log fares. These statuses are provisional until the
  base week is complete, then fixed.
- From the 8th day: a same-day price-change check. For each item, c = log
  fare today - log fare of its last accepted quote. On each route and day,
  c is compared with the median and MAD of c over the route's items quoted
  that day, with the MAD floored at 0.01 so repeated identical fares never
  cause a flag. A flagged quote is not accepted: the item's next change is
  measured from its last accepted quote.
The checks are pure functions, tested in test_clean_data.py.
"""

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent

ITEM_KEY = ["route", "airline", "flight", "booking_horizon", "channel"]
DUPLICATE_KEY = ["collection_time", *ITEM_KEY]
MAD_SCALE = 1.4826
OUTLIER_THRESHOLD = 5.0
CHANGE_MAD_FLOOR = 0.01
BASE_DAYS = 7  # the base period, 1-7 July 2026: the first 7 collection days

REASON_DUPLICATE = "Duplicate quote: first quote kept"
REASON_MISSING = "Missing fare: imputed in the index"
REASON_SOLD_OUT = "Sold out at collection time: imputed in the index"
REASON_OUTLIER_BASE = "Outlier: base-week fare unlike the item's other base-week fares (robust z beyond 5); imputed in the index"
REASON_OUTLIER = "Outlier: price change unlike the route's other items that day (robust z beyond 5); imputed in the index"


def robust_z(log_fares):
    """
    Robust z of each value against its row (one item over time): (x - median)
    / (1.4826 x MAD). NaN values are ignored and stay NaN. A row with MAD 0
    gives z 0 for values at the median and infinity for any other value.
    """
    log_fares = np.asarray(log_fares, dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN rows have no median
        median = np.nanmedian(log_fares, axis=1, keepdims=True)
        mad = MAD_SCALE * np.nanmedian(np.abs(log_fares - median), axis=1, keepdims=True)
        deviation = log_fares - median
        z = np.where(deviation == 0, 0.0, deviation / mad)
    return np.where(np.isnan(log_fares), np.nan, z)


def outlier_mask(fares, route_ids, base_days=BASE_DAYS):
    """
    True where a quote is an outlier (items x days; NaN = no quote to test).
    Base days: robust z of each item's log fare against its own base-day
    log fares. Later days: robust z of each item's log change since its last
    accepted quote against the same-day changes of the route's items, with
    the MAD floored at CHANGE_MAD_FLOOR.
    """
    with np.errstate(invalid="ignore", divide="ignore"):
        logs = np.log(np.asarray(fares, dtype=float))
    route_ids = np.asarray(route_ids)
    n_items, n_days = logs.shape
    flagged = np.zeros((n_items, n_days), dtype=bool)

    base = logs[:, :base_days]
    flagged[:, :base_days] = np.abs(np.nan_to_num(robust_z(base), nan=0.0)) > OUTLIER_THRESHOLD

    last_accepted = np.full(n_items, np.nan)
    for t in range(min(base_days, n_days)):
        accepted = ~np.isnan(logs[:, t]) & ~flagged[:, t]
        last_accepted[accepted] = logs[accepted, t]
    for t in range(base_days, n_days):
        change = logs[:, t] - last_accepted          # NaN: no quote today or none accepted yet
        for route in np.unique(route_ids):
            rows = (route_ids == route) & ~np.isnan(change)
            if not rows.any():
                continue
            c = change[rows]
            median = np.median(c)
            mad = max(MAD_SCALE * np.median(np.abs(c - median)), CHANGE_MAD_FLOOR)
            flagged[rows, t] = np.abs(c - median) / mad > OUTLIER_THRESHOLD
        accepted = ~np.isnan(logs[:, t]) & ~flagged[:, t]
        last_accepted[accepted] = logs[accepted, t]
    return flagged


def _mark(df, mask, status, reason):
    df.loc[mask, "quality_status"] = status
    df.loc[mask, "exclusion_reason"] = reason


def flag_duplicates(df):
    df = df.copy()
    _mark(df, df.duplicated(subset=DUPLICATE_KEY, keep="first"), "Excluded", REASON_DUPLICATE)
    return df


def mark_missing(df):
    df = df.copy()
    _mark(df, (df["quality_status"] == "Valid") & df["total_fare"].isna(), "Imputed", REASON_MISSING)
    return df


def mark_sold_out(df):
    df = df.copy()
    _mark(df, (df["quality_status"] == "Valid") & (df["availability"] == "Sold Out"), "Imputed", REASON_SOLD_OUT)
    return df


def flag_outliers(df):
    """Outlier check on the quotes still Valid (outlier_mask); every collection day is a column."""
    df = df.copy()
    valid = df[df["quality_status"] == "Valid"]
    if valid.empty:
        return df
    days = sorted(df["collection_time"].unique())       # every collection day, so positions are dates
    panel = (valid.pivot_table(index=ITEM_KEY, columns="collection_time", values="total_fare", aggfunc="first")
             .reindex(columns=days))
    route_ids = pd.factorize(panel.index.get_level_values("route"))[0]
    flags = pd.DataFrame(outlier_mask(panel.to_numpy(), route_ids), index=panel.index, columns=panel.columns)
    flagged = flags.stack()
    flagged = flagged[flagged].index
    keys = pd.MultiIndex.from_frame(valid[ITEM_KEY + ["collection_time"]])
    hit = df.index.isin(valid.index[keys.isin(flagged)])
    base_days = set(days[:BASE_DAYS])
    in_base = df["collection_time"].isin(base_days)
    _mark(df, hit & in_base, "Flagged", REASON_OUTLIER_BASE)
    _mark(df, hit & ~in_base, "Flagged", REASON_OUTLIER)
    return df


def clean(df):
    df = df.copy()
    df["quality_status"] = "Valid"
    df["exclusion_reason"] = ""
    df = flag_duplicates(df)
    df = mark_missing(df)
    df = mark_sold_out(df)
    return flag_outliers(df)


if __name__ == "__main__":
    raw = pd.read_csv(HERE / "fares_synthetic.csv")
    print(f"Loaded {len(raw)} quotes.")
    cleaned = clean(raw)
    cleaned.to_csv(HERE / "fares_cleaned.csv", index=False)
    print("\nData quality summary:")
    print(cleaned["quality_status"].value_counts())
    print("\nSaved cleaned data to: fares_cleaned.csv")
