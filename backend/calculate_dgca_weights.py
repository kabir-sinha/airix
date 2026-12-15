"""
calculate_dgca_weights.py
Reads DGCA city-pair passenger traffic (dgca_data/city_traffic.csv) and
computes a weight for each AIRIX route: its passengers in both directions
divided by the total for all routes in the basket. The weights use
January–May 2026, the latest period in the dataset.
"""

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent

# Airport codes mapped to the city names used in the DGCA data, including
# older names that appear in earlier years.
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

df = pd.read_csv(HERE / "dgca_data" / "city_traffic.csv")
print(f"Loaded {len(df)} DGCA city-pair records.")

# Use the latest year in the dataset (January-May 2026).
latest_year = df["Year"].max()
recent = df[df["Year"] == latest_year].copy()
months = sorted(recent["Month"].unique())
print(f"Using {len(recent)} records from {latest_year}, months {months[0]}-{months[-1]}.")

recent["total_pax"] = recent["PaxToCity2"].fillna(0) + recent["PaxFromCity2"].fillna(0)


def get_route_traffic(code_a, code_b):
    names_a = CITY_NAMES[code_a]
    names_b = CITY_NAMES[code_b]
    # DGCA records a pair in one direction (City1, City2): check both orderings.
    mask = (
        (recent["City1"].isin(names_a) & recent["City2"].isin(names_b)) |
        (recent["City1"].isin(names_b) & recent["City2"].isin(names_a))
    )
    matched = recent[mask]
    return matched["total_pax"].sum()


route_traffic = {}
for a, b in ROUTES:
    traffic = get_route_traffic(a, b)
    route_traffic[f"{a}-{b}"] = traffic
    print(f"  {a}-{b}: {traffic:,.0f} passengers ({latest_year})")

total_traffic = sum(route_traffic.values())

if total_traffic == 0:
    print("\nWARNING: No matching traffic found for any route — check city names in the data.")
else:
    weights = {route: round(pax / total_traffic, 4) for route, pax in route_traffic.items()}
    print("\nDGCA traffic weights (sum to 1.0):")
    for route, w in sorted(weights.items(), key=lambda x: -x[1]):
        print(f"  {route}: {w}")

    weights_df = pd.DataFrame(
        [{"route": r, "passengers": route_traffic[r], "weight": w} for r, w in weights.items()]
    )
    weights_df.to_csv(HERE / "route_weights.csv", index=False)
    print(f"\nSaved to: route_weights.csv")