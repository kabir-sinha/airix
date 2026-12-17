"""
pipeline.py
Runs the AIRIX pipeline stages once, in order, each as a subprocess from the
backend folder, and stops at the first failure.

    python pipeline.py                 rebuild with the current basket
    python pipeline.py --basket FILE   check FILE, install it as config/basket.csv, rebuild
    python pipeline.py --basket dgca   go back to the DGCA basket, rebuild
    python pipeline.py --source filed-tariffs FILE
                                       rebuild with the fares filed as tariffs in
                                       FILE added (see adapters/filed_tariffs.py)

A basket file has the columns route, weight and an optional source (see
basket.py for the checks).
"""

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_STAGES = [
    "generate_data.py",
    "clean_data.py",
    "calculate_dgca_weights.py",
    "calculate_index.py",
    "backtest_index.py",
    "load_to_database.py",
    "export_snapshot.py",
]
REPLACE_BASKET_FLAG = "--replace-basket"
SOURCES = {"filed-tariffs": "--filed-tariffs"}  # optional source -> clean_data.py flag


def run_pipeline(stage_args=None):
    """Runs every stage; returns True when all of them succeed."""
    stage_args = stage_args or {}
    print(f"[{datetime.now().isoformat()}] Starting AIRIX pipeline run...")
    for stage in PIPELINE_STAGES:
        print(f"  -> {stage}")
        result = subprocess.run([sys.executable, str(HERE / stage), *stage_args.get(stage, [])], cwd=HERE)
        if result.returncode != 0:
            print(f"  !! {stage} failed with exit code {result.returncode}; aborting run.")
            return False
    print(f"[{datetime.now().isoformat()}] Pipeline run complete.")
    return True


def install_basket(path):
    """Checks a basket file and copies it, unchanged, to config/basket.csv."""
    import pandas as pd
    from basket import BASKET_PATH, check_routes_in_data, read_basket

    basket = read_basket(path)
    cleaned = HERE / "fares_cleaned.csv"
    if cleaned.exists():
        check_routes_in_data(basket, pd.read_csv(cleaned, usecols=["route"])["route"].unique())
    BASKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, BASKET_PATH)
    print(f"Installed basket: {len(basket)} routes from {Path(path).name}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the AIRIX pipeline once.")
    parser.add_argument("--basket", help="basket file to install before the run, or 'dgca' for the DGCA basket")
    parser.add_argument("--source", nargs=2, metavar=("NAME", "FILE"),
                        help="add an optional source to the run; NAME is filed-tariffs")
    args = parser.parse_args(argv)

    stage_args = {}
    if args.source:
        name, path = args.source
        if name not in SOURCES:
            print(f"Unknown source {name!r}; available: {', '.join(SOURCES)}")
            return 1
        path = Path(path).resolve()
        if not path.is_file():
            print(f"Source file not found: {path.name}")
            return 1
        stage_args["clean_data.py"] = [SOURCES[name], str(path)]
    if args.basket == "dgca":
        stage_args["calculate_dgca_weights.py"] = [REPLACE_BASKET_FLAG]
    elif args.basket:
        from basket import BasketError
        try:
            install_basket(args.basket)
        except (BasketError, OSError) as error:
            print(f"Basket not installed: {error}")
            return 1
    return 0 if run_pipeline(stage_args) else 1


if __name__ == "__main__":
    sys.exit(main())
