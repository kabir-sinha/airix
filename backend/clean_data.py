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

Outliers: robust z of the log fare per item over time, with the median and
the median absolute deviation (MAD) scaled by 1.4826; |z| > 3.5 is flagged.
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
ROBUST_Z_THRESHOLD = 3.5

REASON_DUPLICATE = "Duplicate quote: first quote kept"
REASON_MISSING = "Missing fare: imputed in the index"
REASON_SOLD_OUT = "Sold out at collection time: imputed in the index"
REASON_OUTLIER = "Outlier: robust z of log fare beyond 3.5 for this item; imputed in the index"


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


def outlier_mask(fares):
    """True where |robust z| of the log fare exceeds the threshold (items x days)."""
    with np.errstate(invalid="ignore"):
        z = robust_z(np.log(fares))
        return np.abs(z) > ROBUST_Z_THRESHOLD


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
    """Robust z per item over time, on the quotes still Valid."""
    df = df.copy()
    valid = df[df["quality_status"] == "Valid"]
    if valid.empty:
        return df
    panel = valid.pivot_table(index=ITEM_KEY, columns="collection_time", values="total_fare", aggfunc="first")
    flags = pd.DataFrame(outlier_mask(panel.to_numpy()), index=panel.index, columns=panel.columns)
    flagged = flags.stack()
    flagged = flagged[flagged].index
    keys = pd.MultiIndex.from_frame(valid[ITEM_KEY + ["collection_time"]])
    _mark(df, df.index.isin(valid.index[keys.isin(flagged)]), "Flagged", REASON_OUTLIER)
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
