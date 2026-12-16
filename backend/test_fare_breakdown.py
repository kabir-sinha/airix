import pytest
from fare_breakdown import (
    COMPONENTS, CONVENIENCE_FEE, GST_RATE_ECONOMY, airport_charges, convenience_fee, split_total_fare,
)


def test_components_sum_to_the_total_fare():
    for total in (2500, 4321, 7250, 15000):
        assert sum(split_total_fare(total, "DEL").values()) == total


def test_gst_is_5_percent_of_the_airline_fare():
    parts = split_total_fare(5000, "BOM")
    airline_fare = parts["base_fare"] + parts["fuel_surcharge"]
    assert GST_RATE_ECONOMY == 0.05
    assert parts["gst"] == pytest.approx(airline_fare * 0.05, abs=1)


def test_airport_charges_come_from_the_origin_in_the_config():
    charges = airport_charges()
    assert set(charges) == {"DEL", "BOM", "BLR", "HYD", "MAA", "CCU"}
    assert split_total_fare(5000, "BLR")["airport_charges"] == charges["BLR"]


def test_convenience_fee_is_separate_from_the_total_fare():
    assert set(COMPONENTS) == {"base_fare", "fuel_surcharge", "gst", "airport_charges"}
    assert "convenience_fee" not in split_total_fare(5000, "DEL")
    assert convenience_fee("OTA") == CONVENIENCE_FEE["OTA"]
    assert convenience_fee("unknown") == 0


def test_rejects_a_fare_not_above_the_airport_charges_and_an_unknown_airport():
    with pytest.raises(ValueError):
        split_total_fare(airport_charges()["DEL"], "DEL")
    with pytest.raises(ValueError):
        split_total_fare(5000, "XXX")
