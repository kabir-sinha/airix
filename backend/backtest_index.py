"""
backtest_index.py
Compares the daily AIRIX with a reference index series and reports MAE,
RMSE, MAPE and mean error.

By default the reference is the ground-truth index used to generate the
demonstration data (true_index_daily.csv), labelled
synthetic_proxy_pending_dgca. A DGCA average-fare file can be passed with
--reference; it needs columns [collection_round, route, avg_fare] on the
same round numbering as route_indices_by_round.csv. Each route in the
reference is rebased to 100 over the base period (rounds 1-7) before
weighting, as AIRIX is.
"""
import argparse
import json
from pathlib import Path

import pandas as pd
from index_math import weighted_airix, rebase
from backtest_metrics import (
    mean_absolute_error, root_mean_squared_error, mean_absolute_pct_error, mean_error,
)

HERE = Path(__file__).resolve().parent
BASE_ROUNDS = list(range(1, 8))  # same base period as calculate_index.py


def load_reference_airix(reference_path, weights):
    ref_df = pd.read_csv(reference_path)
    value_col = "true_index" if "true_index" in ref_df.columns else "avg_fare"
    # Rebase each route to 100 over the base period, so a reference in index
    # points or in rupees is compared on the same scale as AIRIX.
    rebased = {}
    for route, group in ref_df.groupby("route"):
        series = group.set_index("collection_round")[value_col].to_dict()
        for rnd, value in rebase(series, BASE_ROUNDS).items():
            rebased.setdefault(rnd, {})[route] = value
    return {rnd: weighted_airix(indices, weights) for rnd, indices in rebased.items()}


def run_backtest(reference_path=HERE / "true_index_daily.csv", source_label="synthetic_proxy_pending_dgca"):
    weights = pd.read_csv(HERE / "route_weights.csv").set_index("route")["weight"].to_dict()
    reference_by_round = load_reference_airix(reference_path, weights)

    computed = pd.read_csv(HERE / "airix_trend.csv").set_index("collection_round")["airix"]
    common_rounds = sorted(set(reference_by_round) & set(computed.index))
    if len(common_rounds) < 30:
        print(f"WARNING: only {len(common_rounds)} overlapping periods available; "
              f"expected at least 30 for the problem statement's back-test requirement.")

    computed_vals = [round(float(computed[r]), 4) for r in common_rounds]
    reference_vals = [round(float(reference_by_round[r]), 4) for r in common_rounds]

    metrics = {
        "data_source": source_label,
        "periods_compared": len(common_rounds),
        "mae": round(mean_absolute_error(computed_vals, reference_vals), 4),
        "rmse": round(root_mean_squared_error(computed_vals, reference_vals), 4),
        "mape_pct": round(mean_absolute_pct_error(computed_vals, reference_vals), 2),
        "mean_error": round(mean_error(computed_vals, reference_vals), 4),
    }

    series_df = pd.DataFrame({
        "collection_round": common_rounds,
        "computed_airix": computed_vals,
        "reference_airix": reference_vals,
    })
    series_df.to_csv(HERE / "backtest_series.csv", index=False)
    with open(HERE / "backtest_summary.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"Backtest ({source_label}): {len(common_rounds)} periods compared.")
    print(f"MAE={metrics['mae']}  RMSE={metrics['rmse']}  MAPE={metrics['mape_pct']}%  "
          f"mean error={metrics['mean_error']}")
    print("Saved: backtest_series.csv, backtest_summary.json")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backtest AIRIX against a reference index series.")
    parser.add_argument("--reference", default=str(HERE / "true_index_daily.csv"),
                         help="CSV with [collection_round, route, true_index|avg_fare]")
    parser.add_argument("--label", default="synthetic_proxy_pending_dgca",
                         help="Label recorded in backtest_summary.json identifying the reference source")
    args = parser.parse_args()
    run_backtest(args.reference, args.label)
