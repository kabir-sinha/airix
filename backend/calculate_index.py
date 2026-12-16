"""
calculate_index.py
Computes the route indices, AIRIX, route contributions, weekly and monthly
values, the daily sold-out rate and the lead-time measures from the cleaned
quotes, using the tested functions in index_math.py.

Base period: 1-7 July 2026 = 100. Each item's base price is the geometric
mean of its Valid quotes on those days (at least 3). The route index is the
matched-item Jevons index of the item relatives; quotes that are not Valid
(sold out, missing, flagged) are imputed from the route's matched items for
up to 7 days in a row. AIRIX is the Young aggregate of the route indices with
the DGCA traffic weights. Nothing is rounded before aggregation.
"""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from clean_data import ITEM_KEY
from index_math import (
    complete_periods, horizon_premium_pct, item_base_prices, item_relatives,
    lead_time_elasticity, period_route_index, route_contributions, route_index, weighted_airix,
)

HERE = Path(__file__).resolve().parent
BASE_DAYS = 7
HORIZON_ORDER = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"]


def index_from_panel(fares, usable, route_ids, n_routes, base_days=BASE_DAYS):
    """Item bases, relatives (with imputation) and route indices for an items x days panel."""
    base = item_base_prices(fares, usable, base_days)
    relatives, imputed = item_relatives(fares, usable, base, route_ids)
    return base, relatives, imputed, route_index(relatives, route_ids, n_routes)


def airix_series(route_indices, routes, weights):
    """AIRIX per day (Young aggregation) from a routes x days array."""
    return np.array([
        weighted_airix({r: route_indices[k, t] for k, r in enumerate(routes)
                        if not np.isnan(route_indices[k, t])}, weights)
        for t in range(route_indices.shape[1])
    ])


def build_panel(cleaned):
    """Items x days arrays of fares and Valid flags. Excluded quotes are left out."""
    kept = cleaned[cleaned["quality_status"] != "Excluded"]
    items = kept[ITEM_KEY].drop_duplicates().sort_values(ITEM_KEY).reset_index(drop=True)
    days = sorted(kept["collection_round"].unique())
    item_pos = {tuple(row): i for i, row in enumerate(items.itertuples(index=False))}
    day_pos = {d: t for t, d in enumerate(days)}
    fares = np.full((len(items), len(days)), np.nan)
    usable = np.zeros((len(items), len(days)), dtype=bool)
    rows = kept[ITEM_KEY].itertuples(index=False, name=None)
    for key, rnd, fare, status in zip(rows, kept["collection_round"], kept["total_fare"], kept["quality_status"]):
        i, t = item_pos[key], day_pos[rnd]
        fares[i, t] = fare
        usable[i, t] = status == "Valid"
    return items, days, fares, usable


def lead_time_measures(latest):
    """Lead-time curve, elasticity, premiums and the T+21 fare for one route on one day (Valid quotes)."""
    days = latest["booking_horizon"].str.replace("T+", "", regex=False).astype(int)
    by_horizon = latest.groupby("booking_horizon")["total_fare"].apply(lambda f: float(np.exp(np.log(f).mean())))
    # One item per flight and horizon, so a flight's quotes at two horizons pair exactly.
    flight_key = ["airline", "flight"]
    wide = latest.pivot_table(index=flight_key, columns="booking_horizon", values="total_fare", aggfunc="first")

    def premium(h):
        pairs = wide[[h, "T+45"]].dropna()
        return horizon_premium_pct(list(pairs.itertuples(index=False, name=None))) if len(pairs) else np.nan

    return {
        **{h: by_horizon.get(h, np.nan) for h in HORIZON_ORDER},
        "latest_geomean_fare_t21": by_horizon.get("T+21", np.nan),
        "lead_time_elasticity": lead_time_elasticity(days.to_numpy(), latest["total_fare"].to_numpy()),
        "premium_t1_pct": premium("T+1"),
        "premium_t21_pct": premium("T+21"),
    }


def main():
    cleaned = pd.read_csv(HERE / "fares_cleaned.csv")
    weights = pd.read_csv(HERE / "route_weights.csv").set_index("route")["weight"].to_dict()
    dates = pd.read_csv(HERE / "round_dates.csv").set_index("collection_round")["date"].to_dict()

    items, rounds, fares, usable = build_panel(cleaned)
    routes = sorted(items["route"].unique())
    route_ids = items["route"].map({r: k for k, r in enumerate(routes)}).to_numpy()
    base, relatives, imputed, route_idx = index_from_panel(fares, usable, route_ids, len(routes))
    airix = airix_series(route_idx, routes, weights)

    in_index = int((~np.isnan(base)).sum())
    print(f"Items: {len(items)}, in the index: {in_index} (an item needs at least 3 base days).")
    print(f"Imputed relatives: {int(imputed.sum())}; "
          f"item-days with no relative (no base or past the 7-day limit): {int(np.isnan(relatives).sum())}")

    route_df = pd.DataFrame(route_idx.T, index=pd.Index(rounds, name="collection_round"), columns=routes)
    airix_s = pd.Series(airix, index=route_df.index, name="airix")

    current, previous = route_df.index[-1], route_df.index[-2]
    change = airix_s[current] - airix_s[previous]
    contributions = route_contributions((route_df.loc[current] - route_df.loc[previous]).to_dict(), weights)
    contrib = pd.Series(contributions, name="contribution_pp").sort_values(ascending=False)
    contrib.index.name = "route"
    print(f"\nAIRIX {dates[current]}: {airix_s[current]:.4f}; change {change:+.4f} points; "
          f"sum of contributions {contrib.sum():+.4f}")

    # Weekly and monthly: complete periods only.
    days = [date.fromisoformat(dates[r]) for r in rounds]
    period_rows = []
    for freq in ("weekly", "monthly"):
        for start, end, positions in complete_periods(days, freq):
            values = period_route_index(relatives, route_ids, len(routes), positions)
            by_route = dict(zip(routes, values))
            for route, value in by_route.items():
                period_rows.append({"freq": freq, "period_start": start, "period_end": end,
                                    "series": route, "value": value})
            period_rows.append({"freq": freq, "period_start": start, "period_end": end,
                                "series": "AIRIX", "value": weighted_airix(by_route, weights)})
    periods = pd.DataFrame(period_rows)

    # Daily sold-out rate per route: sold-out quotes / recorded quotes.
    recorded = cleaned[(cleaned["quality_status"] != "Excluded") & cleaned["total_fare"].notna()]
    sold_out = (recorded.assign(sold_out=recorded["availability"] == "Sold Out")
                .groupby(["collection_round", "route"])["sold_out"].mean().rename("sold_out_rate").reset_index())

    # Lead-time measures on the latest day, Valid quotes.
    latest = cleaned[(cleaned["collection_round"] == current) & (cleaned["quality_status"] == "Valid")]
    lead = pd.DataFrame({route: lead_time_measures(group) for route, group in latest.groupby("route")}).T
    lead["sold_out_rate_pct"] = (sold_out[sold_out["collection_round"] == current]
                                 .set_index("route")["sold_out_rate"] * 100)
    lead.index.name = "route"

    route_df.to_csv(HERE / "route_indices_by_round.csv")
    airix_s.to_csv(HERE / "airix_trend.csv")
    contrib.to_csv(HERE / "route_contributions.csv")
    periods.to_csv(HERE / "period_indices.csv", index=False)
    sold_out.to_csv(HERE / "soldout_rate_daily.csv", index=False)
    lead.astype(float).round(4).to_csv(HERE / "leadtime_by_route.csv")  # published as is, not aggregated

    counts = cleaned["quality_status"].value_counts()
    with open(HERE / "airix_summary.txt", "w") as f:
        f.write(f"Latest day: {dates[current]}\n")
        f.write(f"AIRIX: {airix_s[current]:.1f}\n")
        f.write(f"Change vs previous day: {change:.1f}\n")
        f.write(f"Routes tracked: {len(routes)}\n")
        f.write(f"Items in the index: {in_index}\n")
        f.write(f"Observations: {len(cleaned)}\n")
        for status in ("Valid", "Imputed", "Flagged", "Excluded"):
            f.write(f"{status}: {int(counts.get(status, 0))}\n")

    print("\nWeekly and monthly AIRIX (complete periods):")
    print(periods[periods["series"] == "AIRIX"].round(2).to_string(index=False))
    print("\nLead-time measures, latest day:")
    print(lead[["lead_time_elasticity", "premium_t21_pct", "premium_t1_pct", "sold_out_rate_pct"]].round(3))
    print("\nSaved: route_indices_by_round.csv, airix_trend.csv, route_contributions.csv, period_indices.csv,"
          " soldout_rate_daily.csv, leadtime_by_route.csv, airix_summary.txt")


if __name__ == "__main__":
    main()
