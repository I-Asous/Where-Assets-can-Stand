"""Exposure B/C derivation and building classification (M5)."""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from core import exposure
from core.geo import CRS_FT, bc_category
from pipeline import buildings as B
from pipeline import exposure_bc as BC


# ------------------------------------------------------------------ the rule
@pytest.mark.parametrize("band,h,dist,want", [
    ("C1500", 10, None, "C"), ("C1500", 300, None, "C"),
    ("C2600", 10, None, "B"), ("C2600", 30, None, "B"), ("C2600", 31, None, "C"),
    ("B", 10, None, "B"), ("B", 100, 3000, "B"), ("B", 150, 3000, "C"), ("B", 150, None, "B"),
])
def test_bc_category(band, h, dist, want):
    assert bc_category(band, h, dist) == want


# ------------------------------------------------------------------ synthetic city
# Land 0..20,000 x 0..20,000 ft. City limits (with water) extend 5,000 ft south into water;
# the north, east and west edges are land borders with a neighbouring county.
@pytest.fixture
def world():
    land = box(0, 0, 20_000, 20_000)
    city = box(0, -5_000, 20_000, 20_000)
    d_zones = gpd.GeoDataFrame({"d_id": [1]}, geometry=[box(0, 0, 2_000, 600)], crs=CRS_FT)
    dc = gpd.GeoDataFrame({"d_id": [1]}, geometry=[LineString([(0, 600), (2_000, 600)])], crs=CRS_FT)
    return land, city, d_zones, dc


def test_shoreline_is_water_edge_only(world):
    land, city, *_ = world
    shore = BC.shoreline(land, city)
    assert shore.length == pytest.approx(20_000, rel=0.01)       # south edge only
    assert shore.distance(Point(10_000, 0)) < 1
    assert shore.distance(Point(0, 10_000)) > 9_000               # west land border is not shore


def test_bands(world):
    land, city, d_zones, _ = world
    bands = BC.build_bands(land, BC.shoreline(land, city), d_zones).set_index("band")
    assert bands.loc["C1500"].geometry.contains(Point(10_000, 1_000))
    assert bands.loc["C2600"].geometry.contains(Point(10_000, 2_000))
    assert bands.loc["B"].geometry.contains(Point(10_000, 5_000))
    assert not bands.loc["C1500"].geometry.contains(Point(1_000, 300))   # D is carved out
    total = sum(g.area for g in bands.geometry) + d_zones.area.sum()
    assert total == pytest.approx(land.area, rel=1e-6)


def test_classify_buildings(world):
    land, city, d_zones, dc = world
    shore = BC.shoreline(land, city)
    bands = BC.build_bands(land, shore, d_zones)
    sq = lambda x, y: box(x - 20, y - 20, x + 20, y + 20)  # noqa: E731
    cases = {
        "d_zone":      (sq(1_000, 300), 20, "D"),
        "c_1500":      (sq(10_000, 1_000), 20, "C"),
        "b_lowrise":   (sq(10_000, 2_000), 20, "B"),
        "c_midrise":   (sq(10_000, 2_000), 40, "C"),
        "b_far":       (sq(10_000, 5_000), 100, "B"),
        "c_tall":      (sq(10_000, 5_000), 300, "C"),  # 20h = 6,000 ft reaches the shore
        "offland":     (sq(10_000, -3_000), 20, "C"),
    }
    # Footprint edge is 1,180 - 600 = 580 ft past the D/C line; the D band reaches it when 20h - 600 >= 580.
    cases["d_by_height"] = (sq(1_000, 1_200), 60, "D")
    cases["c_not_tall_enough"] = (sq(1_000, 1_200), 58, "C")
    b = gpd.GeoDataFrame({"bin": list(cases), "height_roof": [c[1] for c in cases.values()],
                          "base_bbl": "1000010001"}, geometry=[c[0] for c in cases.values()], crs=CRS_FT)
    res = B.classify(b, d_zones, dc, bands, shore).set_index("bin")
    for k, (_, _, want) in cases.items():
        assert res.loc[k, "category"] == want, (k, res.loc[k, "basis"])
    assert (res.boroname == "Manhattan").all()


def test_summary_totals():
    df = gpd.GeoDataFrame({"boroname": ["Bronx", "Bronx", "Queens"], "category": ["B", "D", "C"]})
    s = B.summary(df).set_index("borough")
    assert s.loc["Total", "total"] == 3 and s.loc["Bronx", "D"] == 1


# ------------------------------------------------------------------ committed derived layers
@pytest.fixture(scope="module")
def idx():
    i = exposure.default_index()
    if not i.bc_mapped:
        pytest.skip("data/derived/exposure_bc.geojson not built")
    return i


@pytest.mark.parametrize("name,lat,lon,h,want", [
    ("Battery Park", 40.7033, -74.0170, 10, "C"),
    ("Times Square, low-rise", 40.7549, -73.9840, 10, "B"),
    ("Times Square, 300 ft", 40.7549, -73.9840, 300, "C"),   # 20h = 6,000 ft reaches the river
    ("Queens/Nassau border", 40.7357, -73.7055, 10, "B"),    # land border is not shoreline
    ("Bronx/Westchester border", 40.9030, -73.8560, 10, "B"),
])
def test_lookup_bc(idx, name, lat, lon, h, want):
    assert idx.lookup(lon, lat, h)["category"] == want, name


def test_buildings_summary_committed():
    import pandas as pd
    from pipeline import config
    p = config.DERIVED / "buildings_summary.csv"
    if not p.exists():
        pytest.skip("buildings not classified")
    s = pd.read_csv(p).set_index("borough")
    assert s.loc["Total", "total"] > 1_000_000
    assert np.array_equal(s.loc["Total", ["B", "C", "D"]].to_numpy().sum(), s.loc["Total", "total"])
