"""
test_generate_data.py
Checks the collection design of the demonstration data.
"""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from generate_data import AIRLINES, FLIGHTS_PER_AIRLINE, HORIZONS, N_DAYS, ROUTES, simulate, to_records


@pytest.fixture(scope="module")
def records():
    return to_records(simulate())


def test_collection_dates_never_fall_after_the_collection_day(records):
    collected = pd.to_datetime(records["collection_time"])
    departure = pd.to_datetime(records["departure_date"])
    first = pd.Timestamp("2026-07-01")
    assert (collected == first + pd.to_timedelta(records["collection_round"] - 1, unit="D")).all()
    horizon = records["booking_horizon"].str.removeprefix("T+").astype(int)
    assert (departure - collected == pd.to_timedelta(horizon, unit="D")).all()
    assert collected.max() == pd.Timestamp(date(2026, 8, 31))


def test_flight_codes_are_fixed(records):
    per_day = records.groupby("collection_round")["flight"].apply(frozenset)
    assert per_day.nunique() == 1
    assert len(per_day.iloc[0]) == len(ROUTES) * len(AIRLINES) * FLIGHTS_PER_AIRLINE
    # The same codes in every run of the model, and one route per code.
    assert set(to_records(simulate(seed=42))["flight"]) == set(records["flight"])
    assert (records.groupby("flight")["route"].nunique() == 1).all()


def test_channel_is_fixed_per_item(records):
    item = ["route", "airline", "flight", "booking_horizon"]
    assert (records.groupby(item)["channel"].nunique() == 1).all()


def test_design_size_and_rates():
    sim = simulate()
    assert sim.fare.shape == (len(ROUTES) * len(AIRLINES) * FLIGHTS_PER_AIRLINE * len(HORIZONS), N_DAYS)
    assert 0.01 < np.isnan(sim.fare).mean() < 0.03
    short = np.isin(sim.items["horizon"], [1])
    assert sim.sold_out[short].mean() > sim.sold_out[~short].mean()


def test_horizon_premium_doubles_from_t45_to_t1():
    sim = simulate()
    horizon = sim.items["horizon"].to_numpy()
    logs = np.log(sim.fare)
    gap = np.nanmean(logs[horizon == 1]) - np.nanmean(logs[horizon == 45])
    assert 1.7 < np.exp(gap) < 2.3


def test_true_index_base_week_is_100():
    sim = simulate()
    base = np.exp(np.log(sim.true_index.iloc[:7]).mean())
    assert np.allclose(base, 100)
