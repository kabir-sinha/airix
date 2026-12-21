"""
calculate_dgca_weights.py
Reads DGCA city-pair passenger traffic (dgca_data/city_traffic.csv) and
computes a weight for each AIRIX route: its passengers in both directions
over November 2025 - October 2026, divided by the total for all routes in
the basket. The weights are rounded to 6 decimal places by the largest
remainder, so they sum to exactly 1.

Outputs: route_weights.csv (passengers and weights, for audit) and the
basket file config/basket.csv, which the index reads. The basket file is
written only while it is the DGCA basket: a basket installed from another
source (pipeline.py --basket FILE) is kept. --replace-basket writes the
DGCA basket in any case.
"""

import sys

from pathlib import Path

import pandas as pd
from basket import BASKET_PATH, DGCA_SOURCE, write_basket, written_by_dgca_stage
from index_math import normalise_weights

HERE = Path(__file__).resolve().parent
WINDOW = ("2025-11", "2026-10")  # 12 months, inclusive

# Airport codes mapped to the city names used in the DGCA data, including
# older names and the two Mumbai airports reported separately from 2026.
CITY_NAMES = {
    "DEL": ["DELHI"],
    "BOM": ["MUMBAI", "BOMBAY", "MUMBAI (MUMBAI)", "MUMBAI (NAVI MUMBAI)"],
    "BLR": ["BENGALURU", "BANGALORE"],
    "CCU": ["KOLKATA", "CALCUTTA"],
    "HYD": ["HYDERABAD"],
    "MAA": ["CHENNAI", "MADRAS"],
}

ROUTES = [
    ("DEL", "BOM"), ("DEL", "BLR"), ("BOM", "BLR"), ("DEL", "CCU"), ("DEL", "HYD"),
    ("BOM", "HYD"), ("BLR", "HYD"), ("DEL", "MAA"), ("BOM", "MAA"), ("CCU", "BLR"),
]


def window_traffic(df, start=WINDOW[0], end=WINDOW[1]):
    """Rows in the window, with total passengers in both directions."""
    month = df["Year"].astype(int).astype(str) + "-" + df["Month"].astype(int).map("{:02d}".format)
    recent = df[(month >= start) & (month <= end)].copy()
    months = sorted(set(month[recent.index]))
    expected = pd.period_range(start, end, freq="M").strftime("%Y-%m").tolist()
    if months != expected:
        raise SystemExit(f"traffic data does not cover every month of {start} to {end}")
    recent["total_pax"] = recent["PaxToCity2"].fillna(0) + recent["PaxFromCity2"].fillna(0)
    return recent


def route_traffic(recent, code_a, code_b):
    names_a, names_b = CITY_NAMES[code_a], CITY_NAMES[code_b]
    # A pair is recorded in one direction (City1, City2): check both orderings.
    mask = (
        (recent["City1"].isin(names_a) & recent["City2"].isin(names_b))
        | (recent["City1"].isin(names_b) & recent["City2"].isin(names_a))
    )
    return float(recent.loc[mask, "total_pax"].sum())


def coverage_pct(recent, traffic):
    """Share of all passengers in the window, on every city pair in the file, that fly the given routes, in %."""
    return sum(traffic.values()) / float(recent["total_pax"].sum()) * 100


def basket_weights(routes, start, end):
    """
    DGCA weights of the given routes over another window, by the same method.
    None when a route is not between the cities named above or has no traffic.
    """
    pairs = {route: route.split("-") for route in routes}
    if any(code not in CITY_NAMES for pair in pairs.values() for code in pair):
        return None
    recent = window_traffic(pd.read_csv(HERE / "dgca_data" / "city_traffic.csv"), start, end)
    traffic = {route: route_traffic(recent, a, b) for route, (a, b) in pairs.items()}
    return normalise_weights(traffic) if min(traffic.values()) > 0 else None


def main():
    df = pd.read_csv(HERE / "dgca_data" / "city_traffic.csv")
    recent = window_traffic(df)
    print(f"Using {len(recent)} city-pair records, {WINDOW[0]} to {WINDOW[1]}.")

    traffic = {f"{a}-{b}": route_traffic(recent, a, b) for a, b in ROUTES}
    if min(traffic.values()) <= 0:
        raise SystemExit("a basket route has no traffic in the window; check the city names")
    weights = normalise_weights(traffic)
    print(f"The routes carry {int(sum(traffic.values())):,} of {int(recent['total_pax'].sum()):,} passengers "
          f"in the window ({coverage_pct(recent, traffic):.2f} %).")

    out = pd.DataFrame([
        {"route": route, "passengers": int(traffic[route]), "weight": weights[route]}
        for route in traffic
    ])
    out.to_csv(HERE / "route_weights.csv", index=False)
    for row in out.sort_values("weight", ascending=False).itertuples():
        print(f"  {row.route}: {row.passengers:>10,} passengers, weight {row.weight:.6f}")
    print("Saved to: route_weights.csv")

    if "--replace-basket" in sys.argv[1:] or written_by_dgca_stage():
        write_basket(out[["route", "weight"]].assign(source=DGCA_SOURCE))
        print(f"Saved the DGCA basket to: config/{BASKET_PATH.name}")
    else:
        print(f"Kept config/{BASKET_PATH.name}: it holds a basket from another source "
              "(pipeline.py --basket dgca restores the DGCA basket)")


if __name__ == "__main__":
    main()
