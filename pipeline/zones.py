"""Build Exposure D zones and the inland D/C line from the traced source layers.

Codifies exposure_d/README.md, "Method" step 3:
  traced D shorelines -> buffer 600 ft -> clip to land -> merge whole-island D ->
  fix -> dissolve -> split into bodies -> tag borough by largest overlap.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import shapely

from core.geo import CRS_FT, D_BAND_FT, QUAD_SEGS

SQFT_PER_ACRE = 43_560
BASIS_D = "1609.4.3 (600 ft)"
ISLAND_TOL_FT = 5


def build_d_zones(
    d_shoreline: gpd.GeoDataFrame,
    whole_island_d: gpd.GeoDataFrame,
    boroughs: gpd.GeoDataFrame,
    previous: gpd.GeoDataFrame | None = None,
) -> gpd.GeoDataFrame:
    """Return D bodies with d_id, borocode, boroname, acres, basis (EPSG:2263).

    If `previous` (an earlier release) is given, bodies keep the d_id of the previous body
    they overlap most, so ids stay stable across rebuilds.
    """
    _check_crs(d_shoreline, whole_island_d, boroughs)
    land = shapely.union_all(boroughs.geometry.values)

    band = shapely.union_all(d_shoreline.geometry.buffer(D_BAND_FT, quad_segs=QUAD_SEGS).values)
    band = band.intersection(land)
    islands = shapely.union_all(whole_island_d.geometry.values)
    merged = shapely.make_valid(shapely.union_all([band, islands]))

    bodies = (
        gpd.GeoDataFrame(geometry=[merged], crs=CRS_FT)
        .explode(index_parts=False)
        .reset_index(drop=True)
    )
    bodies = bodies[bodies.geom_type.isin(["Polygon", "MultiPolygon"]) & (bodies.area > 0)]
    bodies = bodies.reset_index(drop=True)

    bodies[["borocode", "boroname"]] = _largest_overlap_borough(bodies, boroughs)
    bodies["acres"] = (bodies.area / SQFT_PER_ACRE).round(2)
    bodies["basis"] = BASIS_D
    bodies["d_id"] = _assign_ids(bodies, previous)
    bodies = bodies.sort_values("d_id").reset_index(drop=True)
    return bodies[["d_id", "borocode", "boroname", "acres", "basis", "geometry"]]


def build_dc_line(
    d_shoreline: gpd.GeoDataFrame,
    whole_island_d: gpd.GeoDataFrame,
    boroughs: gpd.GeoDataFrame,
    zones: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """The inland D/C boundary: the 600 ft offset of the D shoreline, on land, outside
    whole-island D. Waterlines are not part of it. One row per d_id (EPSG:2263).

    Bodies that are entirely whole-island D (City Island, Broad Channel, ...) have no
    D/C line, so they get no row.
    """
    _check_crs(d_shoreline, whole_island_d, boroughs, zones)
    land = shapely.union_all(boroughs.geometry.values)
    ring = shapely.union_all(
        d_shoreline.geometry.buffer(D_BAND_FT, quad_segs=QUAD_SEGS).values
    ).boundary
    islands = shapely.union_all(whole_island_d.geometry.values)
    # Tolerance: the traced island outlines don't match the borough waterline exactly, so the
    # offset ring can graze an island edge and leave few-foot slivers. Drop those too.
    line = ring.intersection(land).difference(islands.buffer(ISLAND_TOL_FT))

    parts = [g for g in shapely.get_parts(shapely.line_merge(_lines_only(line))) if g.length > 0]
    if not parts:
        return gpd.GeoDataFrame({"d_id": []}, geometry=[], crs=CRS_FT)
    # Each connected piece of the line lies on exactly one body's boundary: assign by nearest.
    tree = shapely.STRtree(zones.geometry.values)
    owner = [int(zones["d_id"].iloc[int(tree.nearest(p))]) for p in parts]
    out = gpd.GeoDataFrame({"d_id": owner}, geometry=parts, crs=CRS_FT)
    out = out.dissolve(by="d_id", as_index=False)
    out["geometry"] = out.geometry.apply(shapely.line_merge)
    return out[["d_id", "geometry"]]


def _lines_only(geom: shapely.Geometry) -> shapely.Geometry:
    parts = [g for g in shapely.get_parts(geom) if g.geom_type in ("LineString", "MultiLineString")]
    return shapely.union_all(parts) if parts else shapely.MultiLineString()


def _largest_overlap_borough(bodies: gpd.GeoDataFrame, boroughs: gpd.GeoDataFrame):
    out = []
    for geom in bodies.geometry:
        areas = boroughs.geometry.intersection(geom).area.to_numpy()
        if areas.max() > 0:
            i = int(np.argmax(areas))
        else:  # body entirely off land (should not happen); fall back to nearest borough
            i = int(np.argmin(boroughs.geometry.distance(geom).to_numpy()))
        out.append((int(boroughs.borocode.iloc[i]), boroughs.boroname.iloc[i]))
    return out


def _assign_ids(bodies: gpd.GeoDataFrame, previous: gpd.GeoDataFrame | None) -> list[int]:
    ids: list[int | None] = [None] * len(bodies)
    taken: set[int] = set()
    if previous is not None and len(previous):
        prev = previous.to_crs(CRS_FT)
        # Greedy by overlap area, largest first, so big bodies claim their ids before slivers.
        pairs = []
        for i, geom in enumerate(bodies.geometry):
            for pid, pgeom in zip(prev["d_id"].astype(int), prev.geometry):
                if geom.intersects(pgeom):
                    a = geom.intersection(pgeom).area
                    if a > 0:
                        pairs.append((a, i, pid))
        for _, i, pid in sorted(pairs, reverse=True):
            if ids[i] is None and pid not in taken:
                ids[i] = pid
                taken.add(pid)
    nxt = max(taken, default=0) + 1
    # New bodies: deterministic order (borough, then largest first)
    order = sorted(range(len(bodies)), key=lambda i: (bodies.borocode.iloc[i], -bodies.area.iloc[i]))
    for i in order:
        if ids[i] is None:
            ids[i] = nxt
            nxt += 1
    return ids


def _check_crs(*frames: gpd.GeoDataFrame) -> None:
    for f in frames:
        if f.crs is None or f.crs.to_epsg() != CRS_FT:
            raise ValueError(f"expected EPSG:{CRS_FT}, got {f.crs}")
