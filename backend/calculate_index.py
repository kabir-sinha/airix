"""
calculate_index.py
Computes the route indices, AIRIX, AIRIX-21, route contributions, weekly and
monthly values, the monthly short index, the daily sold-out rate and the
lead-time measures from the cleaned quotes, using the tested functions in
index_math.py.

Base period: 1-7 July 2026 = 100. Each item's base price is the geometric
mean of its Valid quotes on those days (at least 3). The route index is the
matched-item Jevons index of the item relatives; quotes that are not Valid
(sold out, missing, flagged) are imputed from the route's matched items for
up to 7 days in a row. AIRIX is the Young aggregate (Modified Laspeyres,
CPI 2024 Expert Group report section 4.6.2) of the route indices with the
basket weights (config/basket.csv). Nothing is rounded before aggregation.

Two indices are published with the same method and weights:
- AIRIX-21, the headline: T+21 quotes only, the 21-day advance-purchase
  window of the CPI 2024 Expert Group report (section 3.9) for domestic air
  travel;
- AIRIX, the composite of all six booking horizons.

index_series.csv holds both, long format: index, method, freq,
period_start, period_end, series (a route or All-India), value. Methods:
"direct" (daily values, and weekly and monthly geometric means of each
item's daily relatives against the base period) and "short index" (monthly,
chained month on month, section 4.6.1.1). Weekly and monthly values cover
complete periods only.
"""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from basket import check_routes_in_data, read_basket
from calculate_dgca_weights import basket_weights
from clean_data import BASE_DAYS, ITEM_KEY
from index_math import (
    complete_periods, horizon_premium_pct, item_base_prices, item_relatives,
    ELEMENTARY_FORMULAS, lead_time_elasticity, period_route_index, route_contributions, route_index,
    route_index_by_formula, short_index_chain, weighted_airix,
)

HERE = Path(__file__).resolve().parent
HORIZON_ORDER = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"]
METHOD_VERSION = "1.1"
HEADLINE_HORIZON = "T+21"
COMPOSITE, HEADLINE = "AIRIX", "AIRIX-21"
ALL_INDIA = "All-India"
DIRECT, SHORT_INDEX = "direct", "short index"
COLLECTOR_CHANNEL = "collector"
PRIOR_WINDOW = ("2025-07", "2026-06")  # the 12 months before the base week
PRIOR_WEIGHTS = "DGCA, July 2025 to June 2026"
SERIES_COLUMNS = ["index", "method", "freq", "period_start", "period_end", "series", "value"]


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


def index_series_rows(name, relatives, route_idx, route_ids, routes, weights, days):
    """
    Rows of index_series.csv for one index: daily values, weekly and monthly
    values (direct) and the monthly short index, for each route and for
    All-India (Young aggregation of the route values).
    """
    rows = []

    def add(method, freq, start, end, values):
        by_route = {r: float(v) for r, v in zip(routes, values) if not np.isnan(v)}
        for route, value in by_route.items():
            rows.append((name, method, freq, start, end, route, value))
        rows.append((name, method, freq, start, end, ALL_INDIA, weighted_airix(by_route, weights)))

    for t, day in enumerate(days):
        add(DIRECT, "daily", day, day, route_idx[:, t])
    for freq in ("weekly", "monthly"):
        for start, end, positions in complete_periods(days, freq):
            add(DIRECT, freq, start, end, period_route_index(relatives, route_ids, len(routes), positions))
    months = complete_periods(days, "monthly")
    chain = short_index_chain(relatives, route_ids, len(routes), [positions for _, _, positions in months])
    for (start, end, _), values in zip(months, chain):
        add(SHORT_INDEX, "monthly", start, end, values)
    return rows


def sensitivity_rows(name, base, relatives, route_ids, routes, weights, prior_weights=None):
    """
    Latest-day value of one index under each elementary formula with the
    basket weights, and under Jevons with equal weights and with prior_weights
    (DGCA traffic before the base week; None when the basket is not made of
    DGCA city pairs).
    """
    rows = []
    for formula in ELEMENTARY_FORMULAS:
        values = route_index_by_formula(relatives, base, route_ids, len(routes), formula)[:, -1]
        by_route = {r: float(v) for r, v in zip(routes, values) if not np.isnan(v)}
        rows.append({"index": name, "formula": formula, "weights": "basket", "channels": "all",
                     "value": weighted_airix(by_route, weights)})
    jevons = route_index(relatives, route_ids, len(routes))[:, -1]
    by_route = {r: float(v) for r, v in zip(routes, jevons) if not np.isnan(v)}
    equal = {r: 1 / len(weights) for r in weights}
    alternatives = [("equal", equal)] + ([(PRIOR_WEIGHTS, prior_weights)] if prior_weights else [])
    for label, alternative in alternatives:
        rows.append({"index": name, "formula": "Jevons", "weights": label, "channels": "all",
                     "value": weighted_airix(by_route, alternative)})
    return rows


def without_collector_row(name, items, fares, usable, route_ids, routes, weights):
    """
    Latest-day value of one index from the panel's items only: the same quote
    statuses, with the imputation and the route indices computed again
    without the collector's items.
    """
    panel = (items["channel"] != COLLECTOR_CHANNEL).to_numpy()
    _, _, _, route_idx = index_from_panel(fares[panel], usable[panel], route_ids[panel], len(routes))
    return {"index": name, "formula": "Jevons", "weights": "basket", "channels": "without collector",
            "value": float(airix_series(route_idx[:, -1:], routes, weights)[0])}


def lead_time_measures(latest):
    """
    Lead-time curve, elasticity, premiums and the T+21 fare for one route on
    one day (Valid quotes). A premium pairs each quote with the T+45 quote of
    the same airline, flight and channel, and pools the route's pairs into one
    geometric mean of the fare ratios.
    """
    days = latest["booking_horizon"].str.replace("T+", "", regex=False).astype(int)
    by_horizon = latest.groupby("booking_horizon")["total_fare"].apply(lambda f: float(np.exp(np.log(f).mean())))
    # One quote per flight, channel and horizon, so the pairs do not depend on the order of the rows.
    pair_key = ["airline", "flight", "channel"]
    wide = latest.pivot(index=pair_key, columns="booking_horizon", values="total_fare").reindex(columns=HORIZON_ORDER)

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
    basket = read_basket()
    weights = basket.set_index("route")["weight"].to_dict()
    dates = pd.read_csv(HERE / "round_dates.csv").set_index("collection_round")["date"].to_dict()

    items, rounds, fares, usable = build_panel(cleaned)
    routes = sorted(items["route"].unique())
    check_routes_in_data(basket, routes)
    unweighted = sorted(set(routes) - set(weights))
    if unweighted:
        print(f"Routes in the data but not in the basket (route index only, not in AIRIX): {', '.join(unweighted)}")
    route_ids = items["route"].map({r: k for k, r in enumerate(routes)}).to_numpy()
    base, relatives, imputed, route_idx = index_from_panel(fares, usable, route_ids, len(routes))
    airix = airix_series(route_idx, routes, weights)

    # AIRIX-21: the same method on the T+21 items only.
    headline = (items["booking_horizon"] == HEADLINE_HORIZON).to_numpy()
    base_21, relatives_21, _, route_idx_21 = index_from_panel(
        fares[headline], usable[headline], route_ids[headline], len(routes))
    airix_21 = airix_series(route_idx_21, routes, weights)

    in_index = int((~np.isnan(base)).sum())
    print(f"Items: {len(items)}, in the index: {in_index} (an item needs at least 3 base days).")
    print(f"Imputed relatives: {int(imputed.sum())}; "
          f"item-days with no relative (no base or past the 7-day limit): {int(np.isnan(relatives).sum())}")

    route_df = pd.DataFrame(route_idx.T, index=pd.Index(rounds, name="collection_round"), columns=routes)
    airix_s = pd.Series(airix, index=route_df.index, name="airix")
    airix_21_s = pd.Series(airix_21, index=route_df.index, name="airix_21")

    current, previous = route_df.index[-1], route_df.index[-2]
    change = airix_s[current] - airix_s[previous]
    contributions = route_contributions((route_df.loc[current] - route_df.loc[previous]).to_dict(), weights)
    contrib = pd.Series(contributions, name="contribution_pp").sort_values(ascending=False)
    contrib.index.name = "route"
    change_21 = airix_21_s[current] - airix_21_s[previous]
    print(f"\nAIRIX-21 {dates[current]}: {airix_21_s[current]:.4f}; change {change_21:+.4f} points")
    print(f"AIRIX {dates[current]}: {airix_s[current]:.4f}; change {change:+.4f} points; "
          f"sum of contributions {contrib.sum():+.4f}")

    # Both indices, every frequency and method, routes and All-India.
    days = [date.fromisoformat(dates[r]) for r in rounds]
    series = pd.DataFrame(
        index_series_rows(HEADLINE, relatives_21, route_idx_21, route_ids[headline], routes, weights, days)
        + index_series_rows(COMPOSITE, relatives, route_idx, route_ids, routes, weights, days),
        columns=SERIES_COLUMNS,
    )
    # Weekly and monthly composite values, as before: complete periods only.
    periods = series[(series["index"] == COMPOSITE) & (series["method"] == DIRECT)
                     & series["freq"].isin(["weekly", "monthly"])]
    periods = periods.assign(series=periods["series"].replace(ALL_INDIA, COMPOSITE))[
        ["freq", "period_start", "period_end", "series", "value"]]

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
    series.to_csv(HERE / "index_series.csv", index=False)
    prior_weights = basket_weights(basket["route"], *PRIOR_WINDOW)
    sensitivity = {
        "date": dates[current],
        "rows": [{**row, "value": round(row["value"], 4)} for row in
                 sensitivity_rows(HEADLINE, base_21, relatives_21, route_ids[headline], routes, weights, prior_weights)
                 + [without_collector_row(HEADLINE, items[headline], fares[headline], usable[headline],
                                          route_ids[headline], routes, weights)]
                 + sensitivity_rows(COMPOSITE, base, relatives, route_ids, routes, weights, prior_weights)
                 + [without_collector_row(COMPOSITE, items, fares, usable, route_ids, routes, weights)]],
    }
    with open(HERE / "sensitivity.json", "w") as f:
        json.dump(sensitivity, f, indent=2)
        f.write("\n")
    sold_out.to_csv(HERE / "soldout_rate_daily.csv", index=False)
    lead.astype(float).round(4).to_csv(HERE / "leadtime_by_route.csv")  # published as is, not aggregated

    counts = cleaned["quality_status"].value_counts()
    with open(HERE / "airix_summary.txt", "w") as f:
        f.write(f"Latest day: {dates[current]}\n")
        f.write(f"AIRIX-21: {airix_21_s[current]:.1f}\n")
        f.write(f"AIRIX-21 change vs previous day: {change_21:.1f}\n")
        f.write(f"AIRIX: {airix_s[current]:.1f}\n")
        f.write(f"Change vs previous day: {change:.1f}\n")
        f.write(f"Routes tracked: {len(routes)}\n")
        f.write(f"Items in the index: {in_index}\n")
        f.write(f"Observations: {len(cleaned)}\n")
        for status in ("Valid", "Imputed", "Flagged", "Excluded"):
            f.write(f"{status}: {int(counts.get(status, 0))}\n")

    print("\nWeekly and monthly values, All-India (complete periods):")
    summary = series[(series["series"] == ALL_INDIA) & (series["freq"] != "daily")]
    print(summary.drop(columns="series").round(2).to_string(index=False))
    print("\nLead-time measures, latest day:")
    print(lead[["lead_time_elasticity", "premium_t21_pct", "premium_t1_pct", "sold_out_rate_pct"]].round(3))
    print("\nSaved: route_indices_by_round.csv, airix_trend.csv, route_contributions.csv, period_indices.csv,"
          " index_series.csv, sensitivity.json, soldout_rate_daily.csv, leadtime_by_route.csv, airix_summary.txt")


if __name__ == "__main__":
    main()
