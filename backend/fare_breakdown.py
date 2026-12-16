"""
fare_breakdown.py
Splits a total fare into its components, for generate_data.py and
scraper/scrape_real_data.py.

The total fare is the price AIRIX indexes: the lowest bookable one-way
economy fare including taxes and mandatory charges. It is made of

    total = base fare + fuel surcharge + GST + airport charges

- GST: 5 % of the airline fare (base fare + fuel surcharge), the rate for
  economy-class air travel (PIB GST FAQ, September 2025).
- Airport charges: user development fee and aviation security fee of the
  origin airport, from config/airport_charges.csv (demonstration values).

The convenience fee depends on the booking channel and payment method, so it
is not a mandatory charge: it is recorded separately and is not part of the
total fare.
"""

import csv
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
AIRPORT_CHARGES_FILE = HERE / "config" / "airport_charges.csv"

GST_RATE_ECONOMY = 0.05
FUEL_SURCHARGE_SHARE = 0.10  # share of the airline fare shown as fuel surcharge (demonstration value)

# Convenience fee per booking, by channel (demonstration values). Not part of
# the total fare.
CONVENIENCE_FEE = {"Airline site": 250, "OTA": 350}

COMPONENTS = ("base_fare", "fuel_surcharge", "gst", "airport_charges")


@lru_cache(maxsize=None)
def airport_charges():
    """{airport: udf + asf} from config/airport_charges.csv."""
    with open(AIRPORT_CHARGES_FILE, newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {row["airport"]: int(row["udf"]) + int(row["asf"]) for row in rows}


def split_total_fare(total_fare, origin):
    """
    Splits a total fare (whole rupees) into base fare, fuel surcharge, GST and
    the origin airport's charges. The components sum to total_fare exactly.
    """
    charges = airport_charges()
    if origin not in charges:
        raise ValueError(f"no airport charges for {origin!r}")
    if total_fare <= charges[origin]:
        raise ValueError("total_fare must be larger than the airport charges")
    airline_fare = round((total_fare - charges[origin]) / (1 + GST_RATE_ECONOMY))
    fuel_surcharge = round(airline_fare * FUEL_SURCHARGE_SHARE)
    return {
        "base_fare": airline_fare - fuel_surcharge,
        "fuel_surcharge": fuel_surcharge,
        # GST takes the rounding remainder, so the components sum exactly.
        "gst": total_fare - charges[origin] - airline_fare,
        "airport_charges": charges[origin],
    }


def convenience_fee(channel):
    """Convenience fee for a booking channel; 0 for an unknown channel."""
    return CONVENIENCE_FEE.get(channel, 0)
