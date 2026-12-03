"""Exposure lookup against known places and the committed stop release."""
from __future__ import annotations

import pandas as pd
import pytest

from core import exposure
from core.exposure import OutsideNYC


@pytest.fixture(scope="module")
def idx():
    return exposure.default_index()


@pytest.mark.parametrize("name,lat,lon,d_id", [
    ("City Island (whole-island D)", 40.8466, -73.7868, 40),
    ("Broad Channel (whole-island D)", 40.6050, -73.8200, 31),
])
def test_whole_island_d(idx, name, lat, lon, d_id):
    r = idx.lookup(lon, lat)
    assert r["category"] == "D" and r["d_id"] == d_id
    assert r["status"] == "in" and r["dist_to_dc_line_ft"] is None


def test_inland_manhattan_is_not_d(idx):
    r = idx.lookup(-73.9840, 40.7549)  # Times Square
    assert r["category"] in ("B", "C") and r["status"] == "outside" and r["d_id"] is None


def test_outside_nyc_rejected(idx):
    with pytest.raises(OutsideNYC):
        idx.lookup(-71.06, 42.36)  # Boston


def test_matches_release_stops(idx):
    """Every release stop gets the same status and body from the point lookup."""
    ref = pd.read_csv("exposure_d/data/bus_stops/stops_d_overlay.csv")
    for row in ref.itertuples():
        r = idx.lookup(row.stop_lon, row.stop_lat)
        assert r["status"] == row.status, row.stop_id
        assert r["d_id"] == row.d_id, row.stop_id
        if pd.isna(row.dist_to_d_edge_ft):
            assert r["dist_to_dc_line_ft"] is None
        else:
            assert abs(r["dist_to_dc_line_ft"] - row.dist_to_d_edge_ft) <= 2
        assert r["category"] == ("D" if row.status in ("in", "edge") else r["category"])


def test_twenty_times_height_extends_d(idx):
    # A release 'near' stop: outside D but within 300 ft of the D/C line
    ref = pd.read_csv("exposure_d/data/bus_stops/stops_d_overlay.csv")
    near = ref[(ref.status == "near") & (ref.dist_to_d_edge_ft > 100)].iloc[0]
    low = idx.lookup(near.stop_lon, near.stop_lat, height_ft=10)
    assert low["category"] != "D" and low["alternate_category"] == "D"
    # A 60 ft structure has a 1,200 ft D band: 600 ft beyond the mapped line
    tall = idx.lookup(near.stop_lon, near.stop_lat, height_ft=60)
    assert tall["category"] == "D" and "20×" in tall["basis"]


def test_check_city_island_bus_shelter():
    r = exposure.check("bus_shelter", -73.7910, 40.8547)
    assert r["exposure"] == "D" and r["location"]["d_id"] == 40
    # hand calc: 0.00256*1.030*0.85*117^2*0.85*1.3 = 33.90 psf vs 130 mph C rating = 34.50 psf
    assert r["pressure_psf"] == pytest.approx(33.90, abs=0.05)
    assert r["capacity_psf"] == pytest.approx(34.50, abs=0.05)
    assert r["result"] == "OK"


def test_check_unknown_asset():
    with pytest.raises(KeyError):
        exposure.check("rocket", -73.79, 40.85)
