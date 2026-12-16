"""
method_comparison.py
Monte Carlo comparison of the v1.0 index method with the current one, on the
same simulated data (the model in generate_data.py), 200 runs per scenario.

v1.0 method, as published in 1.0.0:
- one pooled base per route: the geometric mean of every quote on the route
  in the base period;
- route index = 100 x geometric mean of every quote that day / route base;
- missing fares dropped; sold-out and outlier quotes kept;
- route indices and AIRIX rounded to one decimal place.

Current method: the quality checks in clean_data.py and the matched-item
Jevons index with imputation in index_math.py (see calculate_index.py).

Each run is scored against the simulated true AIRIX (route common movements,
Young-aggregated with the same weights) over all 62 days:
- mae, rmse: mean absolute and root mean squared error, index points;
- bias: mean error (computed - true), index points;
- day_to_day_noise: root mean square of the error in the day-on-day change
  (computed change - true change), index points.
Figures are means over the runs. Results: method_comparison.json.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from calculate_index import BASE_DAYS, airix_series, index_from_panel
from clean_data import outlier_mask
from generate_data import ROUTES, Scenario, simulate

HERE = Path(__file__).resolve().parent
RUNS = 200
FIRST_SEED = 1000
SCENARIOS = {
    "base": Scenario(),
    "sold_out_x2": Scenario(sold_out_scale=2.0),
    "noise_x2": Scenario(noise_scale=2.0),
    "short_horizon_missing_20pct": Scenario(short_horizon_missing=0.2),
}
SCENARIO_NOTES = {
    "base": "the published model",
    "sold_out_x2": "sold-out probability doubled",
    "noise_x2": "transient quote noise doubled (sd 8 %)",
    "short_horizon_missing_20pct": "a further 20 % of T+1 and T+7 quotes missing",
}


def current_method(sim, weights, counts=None):
    """AIRIX by the current method; appends the number of flagged quotes to `counts` if given."""
    recorded = ~np.isnan(sim.fare)
    eligible = recorded & ~sim.sold_out
    route_ids = sim.items["route_id"].to_numpy()
    flagged = outlier_mask(np.where(eligible, sim.fare, np.nan), route_ids)
    usable = eligible & ~flagged
    if counts is not None:
        counts.append(int(flagged.sum()))
    _, _, _, route_idx = index_from_panel(sim.fare, usable, route_ids, len(ROUTES))
    return airix_series(route_idx, ROUTES, weights)


def v1_method(sim, weights):
    route_ids = sim.items["route_id"].to_numpy()
    log_fare = np.log(sim.fare)                      # NaN where missing: dropped
    airix = []
    route_base = {}
    for k, route in enumerate(ROUTES):
        rows = log_fare[route_ids == k]
        route_base[route] = np.nanmean(rows[:, :BASE_DAYS])
    for t in range(sim.fare.shape[1]):
        indices = {}
        for k, route in enumerate(ROUTES):
            day = log_fare[route_ids == k, t]
            indices[route] = round(100 * float(np.exp(np.nanmean(day) - route_base[route])), 1)
        airix.append(round(sum(indices[r] * weights[r] for r in ROUTES), 1))
    return np.array(airix)


def true_airix(sim, weights):
    return sim.true_index[ROUTES].to_numpy() @ np.array([weights[r] for r in ROUTES])


def score(computed, truth):
    error = computed - truth
    return {
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error ** 2))),
        "bias": float(np.mean(error)),
        "day_to_day_noise": float(np.sqrt(np.mean(np.diff(error) ** 2))),
    }


def main():
    weights = pd.read_csv(HERE / "route_weights.csv").set_index("route")["weight"].to_dict()
    results = {}
    for name, scenario in SCENARIOS.items():
        scores = {"v1.0": [], "current": []}
        flags = []
        for run in range(RUNS):
            sim = simulate(seed=FIRST_SEED + run, scenario=scenario)
            truth = true_airix(sim, weights)
            scores["v1.0"].append(score(v1_method(sim, weights), truth))
            scores["current"].append(score(current_method(sim, weights, flags), truth))
        results[name] = {
            "description": SCENARIO_NOTES[name],
            **{method: {metric: round(float(np.mean([s[metric] for s in runs])), 4)
                        for metric in ("mae", "rmse", "bias", "day_to_day_noise")}
               for method, runs in scores.items()},
        }
        results[name]["current"]["flagged_quotes_per_run"] = round(float(np.mean(flags)), 1)
        v1, cur = results[name]["v1.0"], results[name]["current"]
        print(f"{name:30s} MAE {v1['mae']:.2f} -> {cur['mae']:.2f}   RMSE {v1['rmse']:.2f} -> {cur['rmse']:.2f}"
              f"   bias {v1['bias']:+.2f} -> {cur['bias']:+.2f}"
              f"   noise {v1['day_to_day_noise']:.2f} -> {cur['day_to_day_noise']:.2f}")

    output = {
        "runs_per_scenario": RUNS,
        "seeds": f"{FIRST_SEED}-{FIRST_SEED + RUNS - 1}",
        "days": int(simulate().fare.shape[1]),
        "units": "index points (base 1-7 July 2026 = 100)",
        "metrics": {
            "mae": "mean absolute error against the true AIRIX",
            "rmse": "root mean squared error against the true AIRIX",
            "bias": "mean error (computed - true)",
            "day_to_day_noise": "root mean square error of the day-on-day change",
            "flagged_quotes_per_run": "outliers flagged by the current method, mean per run",
        },
        "methods": {
            "v1.0": "pooled route base; sold-out and outlier quotes kept; rounded to 0.1 before aggregation",
            "current": "matched-item Jevons; sold-out, missing and flagged quotes imputed; no rounding; "
                       "outliers by the same-day price-change check",
        },
        "scenarios": results,
    }
    with open(HERE / "method_comparison.json", "w") as f:
        json.dump(output, f, indent=2)
        f.write("\n")
    print("Saved: method_comparison.json")


if __name__ == "__main__":
    main()
