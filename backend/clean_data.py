"""
clean_data.py
Reads the demonstration fare data, applies the quality checks and writes
fares_cleaned.csv with a status and reason for every observation.
Excluded observations (missing fare, duplicate) are removed from the
index; flagged observations (sold out, outlier) are retained and marked.
The checks are pure functions, tested in test_clean_data.py.
"""

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def merge_scraped(synthetic_df, scraped_df):
    """
    Appends scraped observations to the demonstration dataset, in the latest
    collection round and with new record_ids. Not called by default: see
    the note in __main__.
    """
    if scraped_df.empty:
        return synthetic_df
    latest_round = synthetic_df["collection_round"].max()
    next_id = synthetic_df["record_id"].max() + 1

    scraped_df = scraped_df.copy()
    scraped_df["collection_round"] = latest_round
    scraped_df["record_id"] = range(next_id, next_id + len(scraped_df))
    return pd.concat([synthetic_df, scraped_df], ignore_index=True)


def flag_missing_fares(df):
    df = df.copy()
    missing_fare = df["total_fare"].isna()
    df.loc[missing_fare, "quality_status"] = "Excluded"
    df.loc[missing_fare, "exclusion_reason"] = "Missing fare"
    return df


def flag_sold_out(df):
    df = df.copy()
    sold_out = df["availability"] == "Sold Out"
    df.loc[sold_out & (df["quality_status"] == "Valid"), "quality_status"] = "Flagged"
    df.loc[sold_out & (df["exclusion_reason"] == ""), "exclusion_reason"] = "Sold out at collection time"
    return df


def flag_duplicates(df):
    df = df.copy()
    duplicate_mask = df.duplicated(
        subset=["collection_round", "route", "airline", "flight", "booking_horizon"],
        keep="first"
    )
    df.loc[duplicate_mask, "quality_status"] = "Excluded"
    df.loc[duplicate_mask, "exclusion_reason"] = "Duplicate observation"
    return df


def flag_outliers(df):
    df = df.copy()
    route_mean = df.groupby("route")["total_fare"].transform("mean")
    route_std = df.groupby("route")["total_fare"].transform("std")

    is_outlier = (df["total_fare"] - route_mean).abs() > 2.5 * route_std
    still_valid = df["quality_status"] == "Valid"
    outlier_mask = is_outlier & still_valid & route_std.notna() & (route_std != 0)

    df.loc[outlier_mask, "quality_status"] = "Flagged"
    df.loc[outlier_mask, "exclusion_reason"] = "Outlier fare for this route"
    return df


if __name__ == "__main__":
    synthetic = pd.read_csv(HERE / "fares_synthetic.csv")

    # merge_scraped() is not called: fares from the bundled booking site run
    # 60-100% above the demonstration data at every horizon, so merging them
    # would move the index without any change in price. Calibrate the two
    # sources to a comparable scale before merging.
    df = synthetic

    print(f"Loaded {len(df)} raw records.")

    df["quality_status"] = "Valid"
    df["exclusion_reason"] = ""

    df = flag_missing_fares(df)
    df = flag_sold_out(df)
    df = flag_duplicates(df)
    df = flag_outliers(df)

    df.to_csv(HERE / "fares_cleaned.csv", index=False)

    summary = df["quality_status"].value_counts()
    print("\nData quality summary:")
    print(summary)
    print(f"\nSaved cleaned data to: fares_cleaned.csv")
