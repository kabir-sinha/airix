"""
clean_data.py
Reads the demonstration quotes, adds the collector's quotes from the bundled
booking site (fares_scraped.csv, channel "collector") when present, applies
the quality checks and writes fares_cleaned.csv with a status and a reason
for every quote. Collector quotes are their own matched items (the channel
is part of the item) and go through the same checks. With --filed-tariffs
FILE, fares filed as tariffs are converted by adapters/filed_tariffs.py and
added the same way (channel "filed tariff").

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
  of its own base-day log fares, with the MAD floored at 0.01. These
  statuses are provisional until the base week is complete, then fixed.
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
MAD_FLOOR = 0.01
BASE_DAYS = 7  # the base period, 1-7 July 2026: the first 7 collection days

COLLECTOR_CHANNEL = "collector"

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
    log fares, with the MAD floored at MAD_FLOOR. Later days: robust z of each item's log change since its last
    accepted quote against the same-day changes of the route's items, with
    the MAD floored at MAD_FLOOR.
    """
    with np.errstate(invalid="ignore", divide="ignore"):
        logs = np.log(np.asarray(fares, dtype=float))
    route_ids = np.asarray(route_ids)
    n_items, n_days = logs.shape
    flagged = np.zeros((n_items, n_days), dtype=bool)

    base = logs[:, :base_days]
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # an item with no base-day quote
        base_median = np.nanmedian(base, axis=1, keepdims=True)
        base_mad = np.maximum(MAD_SCALE * np.nanmedian(np.abs(base - base_median), axis=1, keepdims=True),
                              MAD_FLOOR)
        base_z = np.abs(base - base_median) / base_mad
    flagged[:, :base_days] = np.nan_to_num(base_z, nan=0.0) > OUTLIER_THRESHOLD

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
            mad = max(MAD_SCALE * np.median(np.abs(c - median)), MAD_FLOOR)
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


def merge_collector(panel, collected, round_dates):
    """
    The panel with the collector's quotes appended: same columns, channel
    "collector", collection_round from the collection date, record_id
    continuing the panel's numbering.
    """
    return append_quotes(panel, collected, round_dates, COLLECTOR_CHANNEL, "collector")


def append_quotes(panel, quotes, round_dates, channel, source):
    """
    The panel with another source's quotes appended: same columns, the given
    channel, collection_round from the collection date, record_id continuing
    the panel's numbering.
    """
    expected = [c for c in panel.columns if c not in ("record_id", "collection_round")]
    missing = sorted(set(expected) - set(quotes.columns))
    extra = sorted(set(quotes.columns) - set(expected))
    if missing or extra:
        raise ValueError(f"{source} file columns differ: missing {missing}, unexpected {extra}")
    if not (quotes["channel"] == channel).all():
        raise ValueError(f"{source} quotes must have channel {channel!r}")
    rounds = dict(zip(round_dates["date"], round_dates["collection_round"]))
    unknown = sorted(set(quotes["collection_time"]) - set(rounds))
    if unknown:
        raise ValueError(f"{source} quotes on days outside the collection period: {unknown[:3]}")
    quotes = quotes.assign(collection_round=quotes["collection_time"].map(rounds))
    start = int(panel["record_id"].max()) + 1 if len(panel) else 1
    quotes = quotes.assign(record_id=range(start, start + len(quotes)))[list(panel.columns)]
    return pd.concat([panel, quotes], ignore_index=True)


def add_filed_tariffs(panel, path, round_dates, basket_routes):
    """
    The panel with the filed tariffs in path appended (channel "filed
    tariff"), converted by adapters/filed_tariffs.py; also returns the
    rejected rows with their reasons.
    """
    from adapters.filed_tariffs import CHANNEL, convert, read_filed_tariffs

    quotes, rejected = convert(read_filed_tariffs(path), basket_routes, set(round_dates["date"]))
    return append_quotes(panel, quotes, round_dates, CHANNEL, "filed-tariff"), rejected


def load_quotes(folder=HERE):
    """fares_synthetic.csv, plus fares_scraped.csv (collector) when the file is present."""
    panel = pd.read_csv(folder / "fares_synthetic.csv")
    scraped = folder / "fares_scraped.csv"
    if not scraped.exists():
        return panel
    return merge_collector(panel, pd.read_csv(scraped), pd.read_csv(folder / "round_dates.csv"))


def clean(df):
    df = df.copy()
    df["quality_status"] = "Valid"
    df["exclusion_reason"] = ""
    df = flag_duplicates(df)
    df = mark_missing(df)
    df = mark_sold_out(df)
    return flag_outliers(df)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Clean the AIRIX quotes.")
    parser.add_argument("--filed-tariffs", metavar="FILE", help="also add the filed tariffs in FILE (see adapters/filed_tariffs.py)")
    args = parser.parse_args(argv)

    raw = load_quotes()
    collector = int((raw["channel"] == COLLECTOR_CHANNEL).sum())
    print(f"Loaded {len(raw)} quotes ({collector} from the collector).")
    if args.filed_tariffs:
        from adapters.filed_tariffs import FiledTariffError
        from basket import read_basket

        try:
            raw, rejected = add_filed_tariffs(raw, args.filed_tariffs, pd.read_csv(HERE / "round_dates.csv"),
                                              read_basket()["route"])
        except (FiledTariffError, OSError) as error:
            print(f"Filed tariffs not added: {error}")
            return 1
        added = int((raw["channel"] == "filed tariff").sum())
        print(f"Added {added} filed-tariff quotes; rejected {len(rejected)} row(s).")
        for row in rejected.itertuples(index=False):
            print(f"  line {row.line}: {row.reason}")
    cleaned = clean(raw)
    cleaned.to_csv(HERE / "fares_cleaned.csv", index=False)
    print("\nData quality summary:")
    print(cleaned["quality_status"].value_counts())
    print("\nSaved cleaned data to: fares_cleaned.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
