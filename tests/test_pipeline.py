"""Pipeline tests.

Synthetic-geometry tests pin the algorithm; release tests check that the committed
deliverable is internally consistent and that the code reproduces it.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from core.geo import CRS_FT
from pipeline import config
from pipeline import stops as S
from pipeline import zones as Z

RELEASE_STOPS_CSV = config.RELEASE_STOPS_DIR / "stops_d_overlay.csv"
DC_LINE = config.DERIVED / "d_dc_line.geojson"


def gdf(geoms, **cols):
    return gpd.GeoDataFrame(cols, geometry=list(geoms), crs=CRS_FT)


# ---------------------------------------------------------------- synthetic world
# Two boroughs side by side on a 20,000 x 10,000 ft landmass. Water is everything else.
# The D shoreline runs along the south edge (y=0) of the west half only.
@pytest.fixture
def world():
    boroughs = gdf([box(0, 0, 10_000, 10_000), box(10_000, 0, 20_000, 10_000)],
                   borocode=[1, 2], boroname=["West", "East"])
    shoreline = gdf([LineString([(0, 0), (12_000, 0)])], id=[1])
    island = gdf([box(30_000, 0, 31_000, 1_000)], id=[1], name=["Rock"])
    # the island is land too
    boroughs.loc[1, "geometry"] = shapely.union_all([boroughs.geometry[1], island.geometry[0]])
    return boroughs, shoreline, island


def test_d_band_is_600ft_clipped_to_land(world):
    boroughs, shore, island = world
    zones = Z.build_d_zones(shore, island, boroughs)
    assert len(zones) == 2  # band + island
    band = zones.loc[zones.area.idxmax()]
    # 12,000 ft of shoreline, 600 ft inland; the rounded end cap at x=12,000 adds a quarter circle
    expected = 12_000 * 600 + np.pi * 600**2 / 4
    assert band.geometry.area == pytest.approx(expected, rel=1e-3)
    assert band.geometry.bounds[3] == pytest.approx(600)


def test_borough_is_largest_overlap(world):
    boroughs, shore, island = world
    zones = Z.build_d_zones(shore, island, boroughs)
    band = zones.loc[zones.area.idxmax()]
    assert band.boroname == "West"  # 10,000 ft in West vs ~2,000 ft in East
    rock = zones.loc[zones.area.idxmin()]
    assert rock.boroname == "East"


def test_ids_stable_against_previous_release(world):
    boroughs, shore, island = world
    first = Z.build_d_zones(shore, island, boroughs)
    prev = first.copy()
    prev["d_id"] = [7, 42]
    again = Z.build_d_zones(shore, island, boroughs, previous=prev)
    by_area = again.sort_values("acres")
    assert by_area.d_id.tolist() == prev.sort_values("acres").d_id.tolist()


def test_dc_line_excludes_waterline_and_whole_island(world):
    boroughs, shore, island = world
    zones = Z.build_d_zones(shore, island, boroughs)
    dc = Z.build_dc_line(shore, island, boroughs, zones)
    assert len(dc) == 1  # the island body has no D/C line
    line = dc.geometry.iloc[0]
    assert line.distance(Point(5_000, 600)) < 1      # inland offset is the D/C line
    assert line.distance(Point(5_000, 0)) > 590      # the waterline is not


def test_classify_stop_statuses(world):
    boroughs, shore, island = world
    zones = Z.build_d_zones(shore, island, boroughs)
    dc = Z.build_dc_line(shore, island, boroughs, zones)
    pts = {
        "a_in": (5_000, 100),      # 500 ft from D/C line, inside
        "b_edge": (5_000, 450),    # 150 ft from line, inside
        "c_near": (5_000, 800),    # 200 ft outside the line
        "d_far": (5_000, 2_000),   # not reported
        "e_island": (30_500, 500), # whole-island D: in, no distance
    }
    stops = gdf([Point(*p) for p in pts.values()], stop_id=list(pts), stop_name=list(pts),
                stop_lat=0.0, stop_lon=0.0, routes="X1")
    res = S.classify_stops(stops, zones, dc).set_index("stop_id")
    assert "d_far" not in res.index
    assert res.loc["a_in", "status"] == "in" and res.loc["a_in", "dist_to_d_edge_ft"] == 500
    assert res.loc["b_edge", "status"] == "edge" and res.loc["b_edge", "dist_to_d_edge_ft"] == 150
    assert res.loc["c_near", "status"] == "near" and res.loc["c_near", "dist_to_d_edge_ft"] == 200
    assert res.loc["e_island", "status"] == "in" and np.isnan(res.loc["e_island", "dist_to_d_edge_ft"])


def test_route_natural_sort():
    assert S.join_routes(["SIM10", "B3", "SIM9", "B100", "B3"]) == "B3 B100 SIM9 SIM10"


# ---------------------------------------------------------------- committed release
@pytest.fixture(scope="module")
def release():
    zones = gpd.read_file(config.RELEASE_ZONES)
    zones["d_id"] = zones.d_id.astype(int)
    stops = pd.read_csv(RELEASE_STOPS_CSV, dtype={"stop_id": str})
    return zones, stops


def test_release_shape(release):
    zones, stops = release
    assert len(zones) == 66 and sorted(zones.d_id) == list(range(1, 67))
    assert len(stops) == 485
    assert stops.status.value_counts().to_dict() == {"near": 231, "in": 128, "edge": 126}


@pytest.mark.parametrize("name", ["d_counts_by_body.csv", "d_counts_by_borough.csv"])
def test_counts_reproduce_from_release_stops(release, name):
    zones, stops = release
    by_body = S.counts_by_body(zones, stops)
    got = by_body if name == "d_counts_by_body.csv" else S.counts_by_borough(by_body)
    want = pd.read_csv(config.RELEASE_COUNTS_DIR / name)
    for col in want.columns:
        if col == "routes_in_d":  # compare as sets: the release used plain sort here
            a = got[col].fillna("").str.split().apply(set).tolist()
            b = want[col].fillna("").str.split().apply(set).tolist()
            assert a == b
        elif col == "acres":
            assert np.allclose(got[col], want[col])
        else:
            assert got[col].tolist() == want[col].tolist(), col


def test_classification_reproduces_release(release):
    """Re-classify the release stop points: status, body and distance must match."""
    zones, ref = release
    dc = gpd.read_file(DC_LINE).to_crs(CRS_FT)
    pts = gpd.GeoDataFrame(ref.drop(columns=["status", "d_id", "boroname", "dist_to_d_edge_ft"]),
                           geometry=gpd.points_from_xy(ref.stop_lon, ref.stop_lat), crs=4326)
    res = S.classify_stops(pts, zones, dc)
    m = ref.merge(pd.DataFrame(res.drop(columns="geometry")), on="stop_id", suffixes=("_ref", "_new"))
    assert len(m) == len(ref)
    assert (m.status_ref == m.status_new).all()
    assert (m.d_id_ref == m.d_id_new).all()
    both = m.dist_to_d_edge_ft_ref.notna()
    assert (m.dist_to_d_edge_ft_new.notna() == both).all()
    # release coordinates are rounded to 6 decimals (~0.3 ft)
    assert (m.dist_to_d_edge_ft_ref[both] - m.dist_to_d_edge_ft_new[both]).abs().max() <= 2


@pytest.mark.data
def test_zone_rebuild_matches_release(release):
    boro_cache = config.CACHE / "borough_boundaries.geojson"
    if not boro_cache.exists():
        pytest.skip("borough boundaries not downloaded; run `python -m pipeline zones` once")
    from pipeline import sources
    zones, _ = release
    shore = gpd.read_file(config.SOURCE_D_SHORELINE)
    islands = gpd.read_file(config.SOURCE_WHOLE_ISLAND_D)
    new = Z.build_d_zones(shore, islands, sources.borough_boundaries(), previous=zones)
    assert len(new) == len(zones)
    m = new.merge(zones.drop(columns="geometry"), on="d_id", suffixes=("_new", "_rel"))
    assert (m.boroname_new == m.boroname_rel).all()
    assert (m.acres_new - m.acres_rel).abs().max() < 1.0
    diff = shapely.union_all(new.geometry.values).symmetric_difference(shapely.union_all(zones.geometry.values))
    assert diff.area / 43_560 < 10  # boundary-version drift only
