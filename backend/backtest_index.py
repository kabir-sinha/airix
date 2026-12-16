"""
backtest_index.py
Recovery test: compares the computed AIRIX with a reference series and
reports MAE, RMSE, MAPE and bias (mean error), in index points.

Default reference: the simulated true index (true_index_daily.csv), the
common price movement of each route in the demonstration data. Each route is
on base 1-7 July 2026 = 100 and is weighted like AIRIX; the comparison is
daily. data_source: simulated_true_index.

External reference (--reference): a monthly series, such as DGCA monthly
average-fare data, as named in SIH26056, or the CPI 2024 Airfare item index
(07.3.3.1.2.01). Schema, one row per month and series:

    month   YYYY-MM (or date, YYYY-MM-DD, any day in the month)
    route   a basket route such as DEL-BOM, or All-India
    value   an average fare in rupees or an index number

Route rows are rebased and weighted like AIRIX; an All-India row is used as
it is. Both the reference and the monthly AIRIX (complete months) are
rebased to their first common month = 100 before comparison.
"""
import argparse
import json
from pathlib import Path

import pandas as pd
from backtest_metrics import mean_absolute_error, mean_absolute_pct_error, mean_error, root_mean_squared_error
from index_math import rebase, weighted_airix

HERE = Path(__file__).resolve().parent
BASE_ROUNDS = list(range(1, 8))  # 1-7 July 2026, as in calculate_index.py
ALL_INDIA = "All-India"
DEFAULT_SOURCE = "simulated_true_index"


def load_weights():
    return pd.read_csv(HERE / "route_weights.csv").set_index("route")["weight"].to_dict()


def daily_true_airix(reference_path, weights):
    ref = pd.read_csv(reference_path)
    rebased = {}
    for route, group in ref.groupby("route"):
        series = group.set_index("collection_round")["true_index"].to_dict()
        for rnd, value in rebase(series, BASE_ROUNDS).items():
            rebased.setdefault(rnd, {})[route] = value
    return {rnd: weighted_airix(indices, weights) for rnd, indices in rebased.items()}


def monthly_reference(reference_path, weights):
    """{month 'YYYY-MM': reference value} from the documented monthly schema."""
    ref = pd.read_csv(reference_path)
    if "month" in ref.columns:
        ref["month"] = pd.PeriodIndex(ref["month"].astype(str), freq="M").strftime("%Y-%m")
    elif "date" in ref.columns:
        ref["month"] = pd.to_datetime(ref["date"]).dt.strftime("%Y-%m")
    else:
        raise SystemExit("reference needs a month (YYYY-MM) or date column")
    missing = {"route", "value"} - set(ref.columns)
    if missing:
        raise SystemExit(f"reference is missing column(s): {', '.join(sorted(missing))}")
    if (ref["route"] == ALL_INDIA).any():
        return ref[ref["route"] == ALL_INDIA].groupby("month")["value"].mean().to_dict()
    months = sorted(ref["month"].unique())
    rebased = {}
    for route, group in ref.groupby("route"):
        series = group.groupby("month")["value"].mean().to_dict()
        for month, value in rebase(series, months[:1]).items():
            rebased.setdefault(month, {})[route] = value
    return {month: weighted_airix(indices, weights) for month, indices in rebased.items()}


def monthly_airix():
    periods = pd.read_csv(HERE / "period_indices.csv")
    monthly = periods[(periods["freq"] == "monthly") & (periods["series"] == "AIRIX")]
    return {str(start)[:7]: value for start, value in zip(monthly["period_start"], monthly["value"])}


def run_recovery_test(reference_path=None, source_label=DEFAULT_SOURCE):
    weights = load_weights()
    if reference_path is None:
        frequency = "daily"
        reference = daily_true_airix(HERE / "true_index_daily.csv", weights)
        computed = pd.read_csv(HERE / "airix_trend.csv").set_index("collection_round")["airix"].to_dict()
    else:
        frequency = "monthly"
        reference = monthly_reference(reference_path, weights)
        computed = monthly_airix()

    common = sorted(set(reference) & set(computed))
    if not common:
        raise SystemExit("no periods in common between AIRIX and the reference")
    if frequency == "monthly":
        reference = rebase({p: reference[p] for p in common}, common[:1])
        computed = rebase({p: computed[p] for p in common}, common[:1])
    elif len(common) < 30:
        print(f"WARNING: only {len(common)} days in common; the problem statement asks for at least 30.")

    computed_vals = [float(computed[p]) for p in common]
    reference_vals = [float(reference[p]) for p in common]
    metrics = {
        "name": "recovery test",
        "data_source": source_label,
        "frequency": frequency,
        "periods_compared": len(common),
        "mae": round(mean_absolute_error(computed_vals, reference_vals), 4),
        "rmse": round(root_mean_squared_error(computed_vals, reference_vals), 4),
        "mape_pct": round(mean_absolute_pct_error(computed_vals, reference_vals), 4),
        "bias": round(mean_error(computed_vals, reference_vals), 4),
    }
    period_col = "collection_round" if frequency == "daily" else "month"
    pd.DataFrame({
        period_col: common,
        "computed_airix": [round(v, 4) for v in computed_vals],
        "reference_airix": [round(v, 4) for v in reference_vals],
    }).to_csv(HERE / "recovery_test_series.csv", index=False)
    with open(HERE / "recovery_test_summary.json", "w") as f:
        json.dump(metrics, f, indent=2)
        f.write("\n")

    print(f"Recovery test ({source_label}, {frequency}): {len(common)} periods compared.")
    print(f"MAE={metrics['mae']}  RMSE={metrics['rmse']}  MAPE={metrics['mape_pct']}%  bias={metrics['bias']}")
    print("Saved: recovery_test_series.csv, recovery_test_summary.json")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recovery test of AIRIX against a reference series.")
    parser.add_argument("--reference", default=None,
                        help="monthly CSV with month (or date), route (or All-India) and value columns")
    parser.add_argument("--label", default=None,
                        help="data_source recorded in recovery_test_summary.json (required with --reference)")
    args = parser.parse_args()
    if args.reference and not args.label:
        parser.error("--label is required with --reference, to name the reference source")
    run_recovery_test(args.reference, args.label or DEFAULT_SOURCE)
