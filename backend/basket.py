"""
basket.py
The AIRIX basket: the routes and their weights, read from one file,
config/basket.csv, with columns route, weight and an optional source.

By default calculate_dgca_weights.py writes the file from DGCA traffic. A
basket given by the PSD, or any other file with the same columns, replaces
it: `python pipeline.py --basket FILE` checks the file, installs it and
rebuilds every output. calculate_dgca_weights.py never overwrites a basket
that it did not write itself.

Checks: the columns are route and weight (and source, which may be blank);
route codes are AAA-BBB with no duplicates; weights are numbers above zero
that sum to 1 within 1e-9; and every basket route is in the fare data.
"""

import math
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
BASKET_PATH = HERE / "config" / "basket.csv"
REQUIRED_COLUMNS = ("route", "weight")
OPTIONAL_COLUMNS = ("source",)
ROUTE_PATTERN = re.compile(r"^[A-Z]{3}-[A-Z]{3}$")
SUM_TOLERANCE = 1e-9
DGCA_SOURCE = "DGCA city-pair traffic, November 2025 to October 2026"


class BasketError(ValueError):
    """The basket file breaks one of the checks."""


def read_basket(path=BASKET_PATH):
    """The basket file as a table with route, weight and source columns, checked."""
    path = Path(path)
    if not path.exists():
        raise BasketError(f"basket file not found: {path.name}")
    df = pd.read_csv(path, dtype={"route": str, "source": str}, keep_default_na=False, na_values={"weight": [""]})
    return check_basket(df)


def check_basket(df):
    """Checks a basket table and returns it with a source column (blank where not given)."""
    columns = list(df.columns)
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise BasketError(f"basket is missing column(s): {', '.join(missing)}")
    unknown = [c for c in columns if c not in REQUIRED_COLUMNS + OPTIONAL_COLUMNS]
    if unknown:
        raise BasketError(f"basket has unknown column(s): {', '.join(unknown)}")
    if df.empty:
        raise BasketError("basket has no routes")

    df = df.copy()
    df["route"] = df["route"].astype(str).str.strip()
    bad_codes = [r for r in df["route"] if not ROUTE_PATTERN.match(r)]
    if bad_codes:
        raise BasketError(f"route code(s) not in the form AAA-BBB: {', '.join(bad_codes)}")
    duplicates = sorted(df.loc[df["route"].duplicated(), "route"].unique())
    if duplicates:
        raise BasketError(f"duplicate route(s): {', '.join(duplicates)}")

    weights = pd.to_numeric(df["weight"], errors="coerce")
    if weights.isna().any():
        raise BasketError("every weight must be a number")
    if (weights <= 0).any():
        raise BasketError("every weight must be above zero")
    total = math.fsum(weights)
    if abs(total - 1) > SUM_TOLERANCE:
        raise BasketError(f"weights sum to {total!r}, not 1 within {SUM_TOLERANCE}")
    df["weight"] = weights.astype(float)
    df["source"] = df["source"].fillna("").astype(str).str.strip() if "source" in df else ""
    return df[["route", "weight", "source"]].reset_index(drop=True)


def check_routes_in_data(basket, data_routes):
    """Every basket route must be in the fare data."""
    absent = sorted(set(basket["route"]) - set(data_routes))
    if absent:
        raise BasketError(f"basket route(s) not in the fare data: {', '.join(absent)}")


def load_weights(path=BASKET_PATH):
    """Route -> weight from the basket file."""
    return read_basket(path).set_index("route")["weight"].to_dict()


def weight_source(path=BASKET_PATH):
    """The basket's source text: one value if every route shares it, else 'mixed sources'."""
    sources = {s for s in read_basket(path)["source"] if s}
    if not sources:
        return "basket file (no source given)"
    return sources.pop() if len(sources) == 1 else "mixed sources"


def written_by_dgca_stage(path=BASKET_PATH):
    """True when the basket file is missing or was written by calculate_dgca_weights.py."""
    path = Path(path)
    if not path.exists():
        return True
    try:
        sources = set(read_basket(path)["source"])
    except BasketError:
        return False
    return sources == {DGCA_SOURCE}


def write_basket(basket, path=BASKET_PATH):
    """Writes a checked basket table."""
    basket = check_basket(basket)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    basket.to_csv(path, index=False)
