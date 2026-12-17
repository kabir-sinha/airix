"""
generate_data.py
Generates the demonstration dataset and its true index.

Collection design: on each collection day d (1 July to 31 August 2026, 62
days), the same fixed schedule of flights is quoted for departures on
d + h, for h in HORIZONS. collection_time is always d.

An item is one route x airline x flight x horizon x channel. The channel
(airline site or OTA) is fixed per item. The quoted fare of item i on day t is

    fare = route level x airline level x flight level x horizon premium
           x route common movement(t) x item random walk(t) x quote noise

- airline and flight levels are drawn once;
- the horizon premium is (45 / h) ** beta, with beta set per route so that
  T+1 is about twice T+45;
- each item follows a small random walk (sd 0.4 % a day);
- quote noise is transient (sd 4 %).

The true index of a route is its common movement, with the geometric mean
of the base week (1-7 July) = 100. It is written to true_index_daily.csv.

Quotes can be sold out (more likely near departure and on high draws),
missing (2 %) or mistyped (0.3 %, fare x3 or /3).

simulate() is also used by method_comparison.py, so the published data and
the Monte Carlo runs come from one model.

The bundled booking site (scraper/mock_site/) serves the same model:
site_fares() quotes the same flights on each collection day with their own
transient noise (a separate random stream, so the panel above is unchanged)
and the same seat availability. generate_data.py writes them to
scraper/mock_site/fares.js, and the collector scrapes them as channel
"collector".
"""

import json

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SEED = 42
SITE_SEED_OFFSET = 1_000_000           # separate random stream for the booking site's quotes
SITE_FARES_FILE = HERE.parent / "scraper" / "mock_site" / "fares.js"

ROUTES = [
    "DEL-BOM", "DEL-BLR", "BOM-BLR", "DEL-CCU", "DEL-HYD",
    "BOM-HYD", "BLR-HYD", "DEL-MAA", "BOM-MAA", "CCU-BLR",
]
AIRLINES = {"IndiGo": "6E", "Air India": "AI", "Akasa Air": "QP"}
FLIGHTS_PER_AIRLINE = 2
HORIZONS = [45, 30, 21, 15, 7, 1]
CHANNELS = ["Airline site", "OTA"]

FIRST_DAY = date(2026, 7, 1)
N_DAYS = 62            # 1 July - 31 August 2026
BASE_DAYS = 7          # 1-7 July 2026 = 100

ROUTE_LEVEL_RANGE = (2800, 5500)       # T+45 fare level per route, rupees
T1_OVER_T45_RANGE = (1.8, 2.2)         # horizon premium: T+1 about 2x T+45
AIRLINE_LEVEL_SD = 0.06
FLIGHT_LEVEL_SD = 0.04
ROUTE_DRIFT_RANGE = (-0.002, 0.004)    # common movement: drift per day
ROUTE_SHOCK_SD = 0.003                 # common movement: daily shock
ITEM_WALK_SD = 0.004                   # item random walk, per day
QUOTE_NOISE_SD = 0.04                  # transient quote noise
MISSING_RATE = 0.02
ENTRY_ERROR_RATE = 0.003
# Sold-out probability: logistic in closeness to departure and in the quote's
# noise draw (high draws sell out more often).
SOLD_OUT_INTERCEPT = -5.3              # about 0.5 % at T+45 on an average draw
SOLD_OUT_PROXIMITY = 2.85              # about 8 % at T+1 on an average draw
SOLD_OUT_HIGH_DRAW = 1.0               # per standard deviation of quote noise

FARE_CLASS = "Lowest available economy"


@dataclass(frozen=True)
class Scenario:
    """Multipliers used by method_comparison.py. The default is the published data."""
    sold_out_scale: float = 1.0
    noise_scale: float = 1.0
    short_horizon_missing: float = 0.0   # extra share of T+1 and T+7 quotes missing


@dataclass
class Simulation:
    items: pd.DataFrame        # one row per item: route, airline, flight, horizon, channel
    days: list                 # collection dates
    fare: np.ndarray           # items x days, rupees; NaN where missing
    sold_out: np.ndarray       # items x days, bool
    entry_error: np.ndarray    # items x days, bool (known only to the simulation)
    true_index: pd.DataFrame   # days x routes, base week = 100
    latent_log: np.ndarray     # items x days: log price before quote noise


def flight_schedule(rng):
    """Fixed flight codes: FLIGHTS_PER_AIRLINE per airline per route, unique per airline."""
    codes = {}
    for airline, prefix in AIRLINES.items():
        numbers = rng.choice(np.arange(100, 1000), size=len(ROUTES) * FLIGHTS_PER_AIRLINE, replace=False)
        for r, route in enumerate(ROUTES):
            pair = numbers[r * FLIGHTS_PER_AIRLINE:(r + 1) * FLIGHTS_PER_AIRLINE]
            codes[(route, airline)] = [f"{prefix}{n}" for n in sorted(pair)]
    return codes


def simulate(seed=SEED, scenario=Scenario()):
    """One draw of the model. Every random draw is made in the same order for
    every scenario, so scenarios differ only in the parameter they change."""
    rng = np.random.default_rng(seed)
    schedule = flight_schedule(rng)

    route_level = rng.uniform(*ROUTE_LEVEL_RANGE, size=len(ROUTES))
    beta = np.log(rng.uniform(*T1_OVER_T45_RANGE, size=len(ROUTES))) / np.log(45)
    drift = rng.uniform(*ROUTE_DRIFT_RANGE, size=len(ROUTES))
    shocks = rng.normal(0, ROUTE_SHOCK_SD, size=(len(ROUTES), N_DAYS))
    log_common = drift[:, None] * np.arange(N_DAYS)[None, :] + np.cumsum(shocks, axis=1)

    rows = []
    for r, route in enumerate(ROUTES):
        for airline in AIRLINES:
            airline_level = rng.normal(0, AIRLINE_LEVEL_SD)
            for flight in schedule[(route, airline)]:
                flight_level = rng.normal(0, FLIGHT_LEVEL_SD)
                for h in HORIZONS:
                    rows.append({
                        "route": route, "airline": airline, "flight": flight, "horizon": h,
                        "channel": CHANNELS[rng.integers(len(CHANNELS))],
                        "route_id": r,
                        "log_level": (np.log(route_level[r]) + airline_level + flight_level
                                      + beta[r] * np.log(45 / h)),
                    })
    items = pd.DataFrame(rows)
    n_items = len(items)
    route_id = items["route_id"].to_numpy()
    horizon = items["horizon"].to_numpy()

    walk = np.cumsum(rng.normal(0, ITEM_WALK_SD, size=(n_items, N_DAYS)), axis=1)
    z = rng.normal(0, 1, size=(n_items, N_DAYS))
    u_sold = rng.uniform(size=(n_items, N_DAYS))
    u_missing = rng.uniform(size=(n_items, N_DAYS))
    u_short = rng.uniform(size=(n_items, N_DAYS))
    u_error = rng.uniform(size=(n_items, N_DAYS))
    u_error_dir = rng.uniform(size=(n_items, N_DAYS))

    noise_sd = QUOTE_NOISE_SD * scenario.noise_scale
    log_fare = items["log_level"].to_numpy()[:, None] + log_common[route_id] + walk + noise_sd * z
    fare = np.round(np.exp(log_fare), -1)

    proximity = (np.log(45 / horizon) / np.log(45))[:, None]
    p_sold = 1 / (1 + np.exp(-(SOLD_OUT_INTERCEPT + SOLD_OUT_PROXIMITY * proximity + SOLD_OUT_HIGH_DRAW * z)))
    sold_out = u_sold < np.minimum(1.0, scenario.sold_out_scale * p_sold)

    short = np.isin(horizon, [1, 7])[:, None]
    missing = (u_missing < MISSING_RATE) | (short & (u_short < scenario.short_horizon_missing))

    entry_error = (u_error < ENTRY_ERROR_RATE) & ~missing
    fare = np.where(entry_error, np.round(fare * np.where(u_error_dir < 0.5, 3.0, 1 / 3), -1), fare)
    fare = np.where(missing, np.nan, fare)
    sold_out &= ~missing

    common = np.exp(log_common)
    base = np.exp(np.log(common[:, :BASE_DAYS]).mean(axis=1, keepdims=True))
    days = [FIRST_DAY + timedelta(days=t) for t in range(N_DAYS)]
    true_index = pd.DataFrame((100 * common / base).T, index=days, columns=ROUTES)

    latent_log = items["log_level"].to_numpy()[:, None] + log_common[route_id] + walk
    return Simulation(items=items.drop(columns=["log_level"]), days=days, fare=fare,
                      sold_out=sold_out, entry_error=entry_error, true_index=true_index,
                      latent_log=latent_log)


def site_fares(sim, seed=SEED):
    """
    The booking site's quotes (items x days, rupees): the same latent prices
    as the panel with independent quote noise of the same size. No quote is
    missing or mistyped; availability is the panel's (seats belong to the
    flight, not the channel).
    """
    rng = np.random.default_rng(seed + SITE_SEED_OFFSET)
    z = rng.normal(0, 1, size=sim.latent_log.shape)
    return np.round(np.exp(sim.latent_log + QUOTE_NOISE_SD * z), -1)


def site_table(sim, fares):
    """{date: {route: {horizon: [[airline, flight, fare, sold out 0/1], ...]}}} for the booking site."""
    table = {}
    for t, day in enumerate(sim.days):
        by_route = table.setdefault(day.isoformat(), {})
        for i, item in enumerate(sim.items.itertuples(index=False)):
            by_route.setdefault(item.route, {}).setdefault(str(item.horizon), []).append(
                [item.airline, item.flight, int(fares[i, t]), int(sim.sold_out[i, t])])
    return table


def write_site_fares(sim, path=SITE_FARES_FILE):
    """The booking site's quotes, and the airport charges and rates its fare drawer uses."""
    from fare_breakdown import FUEL_SURCHARGE_SHARE, GST_RATE_ECONOMY, airport_charges

    body = json.dumps(site_table(sim, site_fares(sim)), separators=(",", ":"), sort_keys=True)
    rules = json.dumps({"airport_charges": airport_charges(), "gst_rate": GST_RATE_ECONOMY,
                        "fuel_share": FUEL_SURCHARGE_SHARE}, separators=(",", ":"), sort_keys=True)
    Path(path).write_text("// Generated by backend/generate_data.py: the booking site's quotes.\n"
                          f"window.AIRIX_SITE_FARES = {body};\n"
                          f"window.AIRIX_SITE_RULES = {rules};\n")


def to_records(sim):
    """Long table of quotes, one row per item and collection day."""
    from fare_breakdown import COMPONENTS, convenience_fee, split_total_fare

    n_items, n_days = sim.fare.shape
    rows = []
    for t in range(n_days):
        day = sim.days[t]
        for i, item in enumerate(sim.items.itertuples(index=False)):
            total = sim.fare[i, t]
            recorded = not np.isnan(total)
            components = dict.fromkeys(COMPONENTS)
            if recorded:
                components = split_total_fare(int(total), item.route.split("-")[0])
            rows.append({
                "collection_round": t + 1,
                "collection_time": day.isoformat(),
                "route": item.route,
                "airline": item.airline,
                "flight": item.flight,
                "channel": item.channel,
                "departure_date": (day + timedelta(days=int(item.horizon))).isoformat(),
                "booking_horizon": f"T+{item.horizon}",
                "cabin": "Economy",
                "fare_class": FARE_CLASS,
                **components,
                "total_fare": total,
                "convenience_fee": convenience_fee(item.channel),
                "availability": ("Sold Out" if sim.sold_out[i, t] else "Available") if recorded else "",
            })
    df = pd.DataFrame(rows)
    df.insert(0, "record_id", range(1, len(df) + 1))
    return df


def main():
    sim = simulate()
    df = to_records(sim)
    df.to_csv(HERE / "fares_synthetic.csv", index=False)

    true_long = sim.true_index.copy()
    true_long.index = range(1, len(sim.days) + 1)
    true_long = true_long.rename_axis("collection_round").reset_index().melt(
        id_vars="collection_round", var_name="route", value_name="true_index")
    true_long["true_index"] = true_long["true_index"].round(6)
    true_long.to_csv(HERE / "true_index_daily.csv", index=False)

    pd.DataFrame({
        "collection_round": range(1, len(sim.days) + 1),
        "date": [d.isoformat() for d in sim.days],
    }).to_csv(HERE / "round_dates.csv", index=False)

    if SITE_FARES_FILE.parent.exists():
        write_site_fares(sim)

    print(f"Generated {len(df)} quotes: {len(sim.items)} items x {len(sim.days)} collection days.")
    print("Saved to: fares_synthetic.csv, true_index_daily.csv, round_dates.csv, ../scraper/mock_site/fares.js")


if __name__ == "__main__":
    main()
