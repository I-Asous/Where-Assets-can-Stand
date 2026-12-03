"""Shared geospatial constants and helpers.

All distance math happens in EPSG:2263 (NY State Plane Long Island, US survey feet).
EPSG:4326 is only used at the edges: GeoJSON for the browser and lat/lon in the API.
"""
from __future__ import annotations

from functools import lru_cache

from pyproj import Transformer

CRS_FT = 2263
CRS_WGS84 = 4326

# NYC Building Code §1609.4.3
D_BAND_FT = 600          # D applies within 600 ft (or 20x height) inland of a D shoreline
C_BAND_FT = 2600         # C covers sites within 2,600 ft (or 20x height) of the shoreline
HEIGHT_MULTIPLIER = 20   # "or 20 times the height of the building, whichever is greater"
C_LOW_FT = 1500          # B may be reduced to 1,500 ft of upwind roughness for structures <= 30 ft
LOW_RISE_FT = 30

# Screening threshold for georeferencing error: stops/points within this distance of the
# inland D/C line are flagged for field verification.
EDGE_FT = 300

# Buffers were built in QGIS with 8 segments per quarter circle; matching it reproduces
# the committed dist_to_d_edge_ft values to within rounding (0.5 ft).
QUAD_SEGS = 8

# NYC bounding box (lon/lat) used to reject obviously wrong input coordinates.
NYC_BBOX = (-74.2591, 40.4774, -73.7004, 40.9176)


def bc_category(band: str, height_ft: float | None, dist_to_shore_ft: float | None = None) -> str:
    """Resolve a derived B/C band to a category for a structure of the given height (outside D).

    §1609.4.3 / ASCE 7-16 §26.7.3: B needs B-roughness upwind for max(2,600 ft, 20h); for
    h <= 30 ft, 1,500 ft is enough. C applies wherever B (or D) does not.
      C1500  (s <= 1,500)         -> C
      C2600  (1,500 < s <= 2,600) -> C if h > 30 ft else B
      B      (s > 2,600)          -> C if 20h >= s else B
    """
    h = height_ft or 0
    if band == "C1500":
        return "C"
    if band == "C2600":
        return "C" if h > LOW_RISE_FT else "B"
    if dist_to_shore_ft is not None and HEIGHT_MULTIPLIER * h >= dist_to_shore_ft:
        return "C"
    return "B"


@lru_cache(maxsize=None)
def _transformer(src: int, dst: int) -> Transformer:
    return Transformer.from_crs(src, dst, always_xy=True)


def to_ft(lon: float, lat: float) -> tuple[float, float]:
    """WGS84 lon/lat -> EPSG:2263 x/y in feet."""
    return _transformer(CRS_WGS84, CRS_FT).transform(lon, lat)


def to_lonlat(x: float, y: float) -> tuple[float, float]:
    """EPSG:2263 x/y in feet -> WGS84 lon/lat."""
    return _transformer(CRS_FT, CRS_WGS84).transform(x, y)


def in_nyc_bbox(lon: float, lat: float) -> bool:
    w, s, e, n = NYC_BBOX
    return w <= lon <= e and s <= lat <= n
