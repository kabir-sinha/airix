"""
adapters/filed_tariffs.py
Reads fares filed as tariffs (a CSV in the schema below) and converts them to
the quote schema the cleaning step reads (the columns of fares_synthetic.csv
without record_id and collection_round, which clean_data.py assigns).

Filed-tariff schema, one row per filed fare:
    carrier          airline name, e.g. IndiGo
    flight           flight number, e.g. 6E742
    route            AAA-BBB, must be a basket route
    departure_date   YYYY-MM-DD
    fare_class       the filed fare class
    base_fare        rupees, above zero
    gst              rupees, zero or more
    airport_charges  rupees, zero or more
    total_fare       rupees; must equal base_fare + gst + airport_charges
    filed_on         YYYY-MM-DD; the date the fare applies from, used as the
                     collection date

Conversion: airline = carrier, collection_time = filed_on, channel
"filed tariff", booking_horizon T+n with n = departure_date - filed_on in
days (one of the standard horizons), cabin Economy, fuel_surcharge 0 (a
filed break-up carries no separate fuel line), convenience_fee 0,
availability Available.

Every row is checked; a row that fails is rejected with its reasons and the
rest are converted. Checks: all columns present, dates parse, departure not
before filing, horizon is a standard one, route in the basket, filing date
in the collection period (when given), amounts are numbers (base fare above
zero, the others zero or more), and the total equals the parts.
"""

import math

import pandas as pd

SCHEMA = (
    "carrier", "flight", "route", "departure_date", "fare_class",
    "base_fare", "gst", "airport_charges", "total_fare", "filed_on",
)
AMOUNTS = ("base_fare", "gst", "airport_charges", "total_fare")
QUOTE_COLUMNS = (
    "collection_time", "route", "airline", "flight", "channel", "departure_date",
    "booking_horizon", "cabin", "fare_class", "base_fare", "fuel_surcharge", "gst",
    "airport_charges", "total_fare", "convenience_fee", "availability",
)
CHANNEL = "filed tariff"
HORIZONS = (45, 30, 21, 15, 7, 1)
TOTAL_TOLERANCE = 0.005  # rupees


class FiledTariffError(ValueError):
    """The file cannot be read as filed tariffs at all."""


def read_filed_tariffs(path):
    """The file as text columns, checked for the schema's columns."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in SCHEMA if c not in df.columns]
    if missing:
        raise FiledTariffError(f"filed-tariff file is missing column(s): {', '.join(missing)}")
    unknown = [c for c in df.columns if c not in SCHEMA]
    if unknown:
        raise FiledTariffError(f"filed-tariff file has unknown column(s): {', '.join(unknown)}")
    return df[list(SCHEMA)]


def _date(text):
    try:
        return pd.Timestamp(pd.to_datetime(text.strip(), format="%Y-%m-%d"))
    except (ValueError, AttributeError):
        return None


def _amount(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def check_row(row, basket_routes, collection_days=None):
    """The reasons a filed-tariff row is rejected; an empty list when it is accepted."""
    reasons = []
    for column in ("carrier", "flight", "route", "fare_class"):
        if not str(row[column]).strip():
            reasons.append(f"{column} is blank")

    route = str(row["route"]).strip()
    if route and route not in basket_routes:
        reasons.append(f"route {route} is not in the basket")

    departure, filed = _date(row["departure_date"]), _date(row["filed_on"])
    if departure is None:
        reasons.append("departure_date is not a date in the form YYYY-MM-DD")
    if filed is None:
        reasons.append("filed_on is not a date in the form YYYY-MM-DD")
    if departure is not None and filed is not None:
        days = (departure - filed).days
        if days < 0:
            reasons.append("departure_date is before filed_on")
        elif days not in HORIZONS:
            reasons.append(f"booking horizon T+{days} is not one of {', '.join(f'T+{h}' for h in HORIZONS)}")
    if filed is not None and collection_days is not None and filed.strftime("%Y-%m-%d") not in collection_days:
        reasons.append("filed_on is outside the collection period")

    amounts = {c: _amount(row[c]) for c in AMOUNTS}
    for column, value in amounts.items():
        if value is None:
            reasons.append(f"{column} is not a number")
        elif column == "base_fare" and value <= 0:
            reasons.append("base_fare is not above zero")
        elif value < 0:
            reasons.append(f"{column} is negative")
    if None not in amounts.values():
        parts = amounts["base_fare"] + amounts["gst"] + amounts["airport_charges"]
        if abs(parts - amounts["total_fare"]) > TOTAL_TOLERANCE:
            reasons.append(f"total_fare {amounts['total_fare']:g} does not equal base_fare + gst + airport_charges ({parts:g})")
    return reasons


def to_quote(row):
    """One accepted filed-tariff row as a quote."""
    departure, filed = _date(row["departure_date"]), _date(row["filed_on"])
    return {
        "collection_time": filed.strftime("%Y-%m-%d"),
        "route": row["route"].strip(),
        "airline": row["carrier"].strip(),
        "flight": row["flight"].strip(),
        "channel": CHANNEL,
        "departure_date": departure.strftime("%Y-%m-%d"),
        "booking_horizon": f"T+{(departure - filed).days}",
        "cabin": "Economy",
        "fare_class": row["fare_class"].strip(),
        "base_fare": float(row["base_fare"]),
        "fuel_surcharge": 0.0,
        "gst": float(row["gst"]),
        "airport_charges": float(row["airport_charges"]),
        "total_fare": float(row["total_fare"]),
        "convenience_fee": 0,
        "availability": "Available",
    }


def convert(filed, basket_routes, collection_days=None):
    """
    (quotes, rejected): the accepted rows in the quote schema, and the
    rejected rows with their line number in the file and a reason column.
    """
    basket_routes = set(basket_routes)
    collection_days = set(collection_days) if collection_days is not None else None
    quotes, rejected = [], []
    for position, row in enumerate(filed.to_dict("records")):
        reasons = check_row(row, basket_routes, collection_days)
        if reasons:
            rejected.append({"line": position + 2, **row, "reason": "; ".join(reasons)})
        else:
            quotes.append(to_quote(row))
    return (pd.DataFrame(quotes, columns=list(QUOTE_COLUMNS)),
            pd.DataFrame(rejected, columns=["line", *SCHEMA, "reason"]))
