"""MTA GTFS bus stops -> Exposure D overlay and counts.

Codifies exposure_d/README.md, "Method" step 4.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from core.geo import CRS_FT, CRS_WGS84, EDGE_FT

STOP_COLUMNS = ["stop_id", "stop_name", "stop_lat", "stop_lon", "routes", "status", "d_id",
                "boroname", "dist_to_d_edge_ft"]
ALL_STOP_COLUMNS = ["stop_id", "stop_name", "routes"]


def route_sort_key(route: str):
    """Natural sort: B3 < B13 < B100, SIM9 < SIM10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", route)]


def join_routes(routes) -> str:
    return " ".join(sorted(set(routes), key=route_sort_key))


def _read(z: zipfile.ZipFile, name: str, usecols: list[str]) -> pd.DataFrame:
    with z.open(name) as f:
        return pd.read_csv(io.TextIOWrapper(f, encoding="utf-8-sig"), usecols=usecols, dtype=str,
                           skipinitialspace=True)


def load_gtfs_stops(zips: list[Path]) -> tuple[gpd.GeoDataFrame, dict]:
    """All bus stops across feeds with a space-joined, sorted route list.

    Returns (stops in EPSG:2263, feed validity {start, end}).
    """
    stops, links, starts, ends = [], [], [], []
    for path in zips:
        with zipfile.ZipFile(path) as z:
            s = _read(z, "stops.txt", ["stop_id", "stop_name", "stop_lat", "stop_lon"])
            routes = _read(z, "routes.txt", ["route_id", "route_short_name"])
            trips = _read(z, "trips.txt", ["route_id", "trip_id"])
            st = _read(z, "stop_times.txt", ["trip_id", "stop_id"]).drop_duplicates()
            if "feed_info.txt" in z.namelist():
                fi = _read(z, "feed_info.txt", ["feed_start_date", "feed_end_date"])
                starts += fi.feed_start_date.tolist()
                ends += fi.feed_end_date.tolist()
        trip_route = trips.merge(routes, on="route_id")[["trip_id", "route_short_name"]]
        links.append(st.merge(trip_route, on="trip_id")[["stop_id", "route_short_name"]].drop_duplicates())
        stops.append(s)

    s = pd.concat(stops).drop_duplicates("stop_id")
    lk = pd.concat(links).drop_duplicates()
    routes = lk.groupby("stop_id")["route_short_name"].agg(join_routes)
    s = s.merge(routes.rename("routes"), left_on="stop_id", right_index=True, how="left")
    s["routes"] = s["routes"].fillna("")
    s["stop_lat"] = s.stop_lat.astype(float)
    s["stop_lon"] = s.stop_lon.astype(float)
    gdf = gpd.GeoDataFrame(
        s, geometry=gpd.points_from_xy(s.stop_lon, s.stop_lat), crs=CRS_WGS84
    ).to_crs(CRS_FT)
    validity = {"start": max(starts) if starts else None, "end": min(ends) if ends else None}
    return gdf.reset_index(drop=True), validity


def classify_stops(stops: gpd.GeoDataFrame, zones: gpd.GeoDataFrame,
                   dc_line: gpd.GeoDataFrame, edge_ft: float = EDGE_FT) -> gpd.GeoDataFrame:
    """Keep stops in D or within edge_ft of the D/C line and tag status.

    status: in   = inside D, > edge_ft from the D/C line (or whole-island D, no line)
            edge = inside D, <= edge_ft from the D/C line
            near = outside D, <= edge_ft from the D/C line
    dist_to_d_edge_ft: distance to the inland D/C line of the stop's body, rounded to 1 ft;
    blank for whole-island D.
    """
    stops = stops.to_crs(CRS_FT)
    zones = zones.to_crs(CRS_FT)[["d_id", "boroname", "geometry"]].copy()
    zones["d_id"] = zones["d_id"].astype(int)
    lines = dc_line.to_crs(CRS_FT).copy()
    lines["d_id"] = lines["d_id"].astype(int)
    line_by_body = dict(zip(lines.d_id, lines.geometry))
    all_lines = shapely.union_all(lines.geometry.values) if len(lines) else shapely.MultiLineString()

    hit = gpd.sjoin(stops, zones, how="left", predicate="intersects").drop(columns="index_right")
    hit = hit[~hit.index.duplicated(keep="first")]
    inside = hit["d_id"].notna()

    out = []
    for idx, row in hit[inside].iterrows():
        d_id = int(row.d_id)
        line = line_by_body.get(d_id)
        dist = row.geometry.distance(line) if line is not None else np.nan
        status = "edge" if (not np.isnan(dist) and dist <= edge_ft) else "in"
        out.append((idx, status, d_id, row.boroname, dist))

    outside = hit[~inside]
    if len(lines) and len(outside):
        near = outside[outside.geometry.distance(all_lines) <= edge_ft]
        tree = shapely.STRtree(lines.geometry.values)
        for idx, row in near.iterrows():
            j = int(tree.nearest(row.geometry))
            d_id = int(lines.d_id.iloc[j])
            boro = zones.loc[zones.d_id == d_id, "boroname"].iloc[0]
            out.append((idx, "near", d_id, boro, row.geometry.distance(lines.geometry.iloc[j])))

    res = pd.DataFrame(out, columns=["idx", "status", "d_id", "boroname", "dist_to_d_edge_ft"]).set_index("idx")
    keep = stops.loc[res.index, ["stop_id", "stop_name", "stop_lat", "stop_lon", "routes", "geometry"]]
    keep = keep.join(res)
    keep["dist_to_d_edge_ft"] = keep["dist_to_d_edge_ft"].round(0)
    keep["d_id"] = keep["d_id"].astype(int)
    keep = keep.sort_values(["d_id", "status", "stop_id"]).reset_index(drop=True)
    return gpd.GeoDataFrame(keep[STOP_COLUMNS + ["geometry"]], crs=CRS_FT)


def counts_by_body(zones: gpd.GeoDataFrame, stops: pd.DataFrame) -> pd.DataFrame:
    z = zones[["d_id", "boroname", "acres"]].copy()
    z["d_id"] = z["d_id"].astype(int)
    in_d = stops[stops.status.isin(["in", "edge"])]
    g = pd.DataFrame({
        "stops_in_d": in_d.groupby("d_id").size(),
        "of_which_within_300ft_of_DC_line": stops[stops.status == "edge"].groupby("d_id").size(),
        "stops_outside_within_300ft": stops[stops.status == "near"].groupby("d_id").size(),
        "routes_in_d": in_d.groupby("d_id")["routes"].agg(
            lambda r: join_routes(x for s in r for x in s.split())),
    })
    out = z.merge(g, left_on="d_id", right_index=True, how="left").sort_values("d_id")
    for c in ["stops_in_d", "of_which_within_300ft_of_DC_line", "stops_outside_within_300ft"]:
        out[c] = out[c].fillna(0).astype(int)
    out["routes_in_d"] = out["routes_in_d"].fillna("")
    return out.reset_index(drop=True)


def counts_by_borough(by_body: pd.DataFrame) -> pd.DataFrame:
    g = by_body.groupby("boroname")
    out = pd.DataFrame({
        "d_bodies": g.size(),
        "bodies_with_stops": g["stops_in_d"].agg(lambda s: int((s > 0).sum())),
        "stops_in_d": g["stops_in_d"].sum(),
        "of_which_within_300ft_of_DC_line": g["of_which_within_300ft_of_DC_line"].sum(),
        "stops_outside_within_300ft": g["stops_outside_within_300ft"].sum(),
    })
    return out.reset_index().sort_values("boroname").reset_index(drop=True)
