"""
fare_breakdown.py
Splits a total fare into base fare, fuel surcharge, user development fee
(UDF), convenience fee and GST, using fixed shares. Used by
generate_data.py and scraper/scrape_real_data.py, so both produce the
same columns.
"""

FARE_COMPONENT_SHARES = {
    "base_fare": 0.76,
    "fuel_surcharge": 0.06,
    "udf": 0.03,
    "convenience_fee": 0.05,
    "gst": 0.10,
}


def split_total_fare(total_fare):
    """Splits a total fare into components that sum back to total_fare exactly."""
    if total_fare <= 0:
        raise ValueError("total_fare must be positive")
    components = {
        name: round(total_fare * share)
        for name, share in FARE_COMPONENT_SHARES.items()
    }
    # Rounding each component independently can drift the sum by a rupee or
    # two — correct it on base_fare so components always sum exactly.
    drift = total_fare - sum(components.values())
    components["base_fare"] += drift
    return components
