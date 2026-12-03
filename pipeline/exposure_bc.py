"""Derive Exposure B/C distance bands from the shoreline (README objective 2).

NYC BC §1609.4.3 / ASCE 7-16 §26.7.3:
  - B needs B-type surface roughness upwind for 2,600 ft or 20x height (whichever is greater);
    for structures with mean roof height <= 30 ft that distance may be reduced to 1,500 ft.
  - C applies wherever B or D does not; the code figures show C within 2,600 ft of the shoreline.

So, outside D, the category depends on distance to the shoreline s and height h:
    h <= 30 ft : C if s <= 1,500 ft, else B
    h  > 30 ft : C if s <= max(2,600, 20h), else B

Output bands (land only, outside D):
    band C1500  s <= 1,500           -> C for every structure
    band C2600  1,500 < s <= 2,600   -> C if h > 30 ft, else B
    band B      s > 2,600            -> B unless 20h > s (h > 130 ft)

The shoreline is the land/water edge inside the city limits: the boundary of the water-excluded
borough polygons where it touches water in the water-included city limits. Land borders with
Nassau and Westchester are therefore not shoreline.

LIMITATION: this is derived from distance only. It does not read the figures' C/B lines or
look at actual upwind terrain (parks, wide open land can also be C).
"""
from __future__ import annotations

import logging

import geopandas as gpd
import shapely

from core.geo import C_BAND_FT, C_LOW_FT, CRS_FT, QUAD_SEGS
from pipeline import config, io, sources

log = logging.getLogger(__name__)

WATER_URL = "https://data.cityofnewyork.us/resource/wh2p-dxnf.geojson"
SIMPLIFY_FT = 5  # web output only
SLIVER_FT = 10

BAND_BASIS = {
    "C1500": "Within 1,500 ft of shoreline: C (derived from distance)",
    "C2600": "1,500-2,600 ft from shoreline: C if height > 30 ft, else B (derived)",
    "B": "More than 2,600 ft from shoreline: B unless 20x height reaches the shore (derived)",
}


def city_with_water(refresh: bool = False) -> shapely.Geometry:
    path = sources.download(WATER_URL, config.CACHE / "borough_boundaries_with_water.geojson", refresh=refresh)
    g = gpd.read_file(path).to_crs(CRS_FT)
    return shapely.union_all(g.geometry.make_valid().values)


def shoreline(land: shapely.Geometry, city: shapely.Geometry) -> shapely.Geometry:
    """Land boundary segments that face water within the city limits."""
    water = city.difference(land)
    # The two boundary datasets don't share vertices, so "water" includes hairline slivers along
    # the land borders with Nassau/Westchester. Morphological opening drops anything < 20 ft wide.
    water = water.buffer(-SLIVER_FT).buffer(SLIVER_FT + 2)
    return land.boundary.intersection(water)


def build_bands(land: shapely.Geometry, shore: shapely.Geometry, d_zones: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    d = shapely.union_all(d_zones.to_crs(CRS_FT).geometry.values)
    b1500 = shore.buffer(C_LOW_FT, quad_segs=QUAD_SEGS)
    b2600 = shore.buffer(C_BAND_FT, quad_segs=QUAD_SEGS)
    non_d = land.difference(d)
    c1500 = non_d.intersection(b1500)
    c2600 = non_d.intersection(b2600).difference(b1500)
    b = non_d.difference(b2600)
    rows = [("C1500", "C", c1500), ("C2600", "C", c2600), ("B", "B", b)]
    gdf = gpd.GeoDataFrame(
        {"band": [r[0] for r in rows], "category": [r[1] for r in rows],
         "basis": [BAND_BASIS[r[0]] for r in rows]},
        geometry=[shapely.make_valid(r[2]) for r in rows], crs=CRS_FT)
    gdf["acres"] = (gdf.area / 43_560).round(1)
    return gdf


def run(args) -> None:
    boro = sources.borough_boundaries(refresh=args.refresh)
    land = sources.land(boro)
    city = city_with_water(refresh=args.refresh)
    shore = shoreline(land, city)
    zones = gpd.read_file(config.RELEASE_ZONES)
    bands = build_bands(land, shore, zones)
    log.info("bands: %s", dict(zip(bands.band, bands.acres)))

    out = config.OUTPUTS / "derived"
    web = bands.copy()
    web["geometry"] = web.geometry.simplify(SIMPLIFY_FT, preserve_topology=True)
    files = io.write_layer(web, out, "exposure_bc", shapefile=False)
    shore_gdf = gpd.GeoDataFrame({"kind": ["shoreline"]},
                                 geometry=[shore.simplify(SIMPLIFY_FT / 5)], crs=CRS_FT)
    files += io.write_layer(shore_gdf, out, "shoreline", shapefile=False)
    # Full-resolution copies for the building classifier
    bands.to_parquet(config.OUTPUTS / "bc_bands.parquet")
    gpd.GeoDataFrame(geometry=[shore], crs=CRS_FT).to_parquet(config.OUTPUTS / "shoreline.parquet")
    if args.publish:
        io.publish(files, out, config.DERIVED)
        log.info("published B/C bands to %s", config.DERIVED)
