"""Classify every NYC building footprint as Exposure B, C or D (README objective 3).

Rules (NYC BC §1609.4.3, ASCE 7-16 §26.7.3), with h = roof height in ft:
  D  footprint touches a D zone, or (h > 30) lies within 20h - 600 ft outside the inland D/C line
     (the D band is max(600 ft, 20h) from the D shoreline)
  C  touches the <=1,500 ft shoreline band; or h > 30 and touches the <=2,600 ft band; or
     20h reaches the shoreline
  B  everything else on land
Footprints off the mapped land (piers etc.) default to C.

Inputs: release D zones, data/derived/d_dc_line.geojson, and the full-resolution bands +
shoreline from `python -m pipeline bc` (pipeline/outputs/*.parquet).
Output: pipeline/outputs/buildings/buildings_exposure.parquet (EPSG:4326, ~1M rows, not
committed) and data/derived/buildings_summary.csv (committed).
"""
from __future__ import annotations

import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from core.geo import C_BAND_FT, CRS_FT, D_BAND_FT, HEIGHT_MULTIPLIER, LOW_RISE_FT
from pipeline import config, io, sources

log = logging.getLogger(__name__)

PAGE = 50_000
BORO = {"1": "Manhattan", "2": "Bronx", "3": "Brooklyn", "4": "Queens", "5": "Staten Island"}


def download_footprints(refresh: bool = False) -> gpd.GeoDataFrame:
    """All footprints (bin, height_roof, base_bbl) in EPSG:2263, cached as GeoParquet."""
    cache = config.CACHE / "building_footprints.parquet"
    if cache.exists() and not refresh:
        return gpd.read_parquet(cache)
    pages, offset = [], 0
    while True:
        path = config.CACHE / "buildings" / f"page_{offset // PAGE:03d}.geojson"
        sources.download(config.BUILDING_FOOTPRINTS_URL.replace(".json", ".geojson"), path, refresh=refresh,
                         params={"$select": "bin,height_roof,base_bbl,the_geom", "$order": ":id",
                                 "$limit": PAGE, "$offset": offset})
        g = pyogrio.read_dataframe(path)
        log.info("footprints page %d: %d rows", offset // PAGE, len(g))
        if len(g):
            pages.append(g)
        if len(g) < PAGE:
            break
        offset += PAGE
    gdf = pd.concat(pages, ignore_index=True)
    gdf = gpd.GeoDataFrame(gdf, geometry="geometry", crs=4326).to_crs(CRS_FT)
    gdf["height_roof"] = pd.to_numeric(gdf["height_roof"], errors="coerce")
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].reset_index(drop=True)
    gdf.to_parquet(cache)
    for p in (config.CACHE / "buildings").glob("page_*.geojson"):
        p.unlink()
    return gdf


def _touching(tree: shapely.STRtree, polys: gpd.GeoDataFrame | gpd.GeoSeries) -> np.ndarray:
    """Indices of tree geometries that intersect any of the polygons."""
    geoms = polys.geometry.explode(index_parts=False).values if hasattr(polys, "geometry") else polys
    _, hit = tree.query(geoms, predicate="intersects")
    return np.unique(hit)


def classify(b: gpd.GeoDataFrame, zones: gpd.GeoDataFrame, dc_line: gpd.GeoDataFrame,
             bands: gpd.GeoDataFrame, shore: shapely.Geometry) -> gpd.GeoDataFrame:
    b = b.reset_index(drop=True)
    h = b["height_roof"].fillna(0).to_numpy()
    n = len(b)
    cat = np.full(n, "", dtype=object)
    basis = np.full(n, "", dtype=object)
    tree = shapely.STRtree(b.geometry.values)

    # --- D
    d_idx = _touching(tree, zones)
    cat[d_idx], basis[d_idx] = "D", "D zone"
    extra = HEIGHT_MULTIPLIER * h - D_BAND_FT          # how far past the D/C line a tall building's D band reaches
    if (extra > 0).any() and len(dc_line):
        line = shapely.union_all(dc_line.geometry.values)
        cand = tree.query(line, predicate="dwithin", distance=float(extra.max()))
        cand = cand[(cat[cand] == "") & (extra[cand] > 0)]
        dist = shapely.distance(b.geometry.values[cand], line)
        hit = cand[dist <= extra[cand]]
        cat[hit], basis[hit] = "D", "20x height reaches D"
    log.info("D: %d", (cat == "D").sum())

    # --- C / B from bands
    by_band = {band: _touching(tree, bands[bands.band == band]) for band in ("C1500", "C2600", "B")}
    on_land = np.zeros(n, bool)
    for idx in by_band.values():
        on_land[idx] = True

    free = cat == ""
    in_b = np.zeros(n, bool); in_b[by_band["B"]] = True
    in_c2600 = np.zeros(n, bool); in_c2600[by_band["C2600"]] = True
    in_c1500 = np.zeros(n, bool); in_c1500[by_band["C1500"]] = True

    m = free & in_c1500
    cat[m], basis[m] = "C", "within 1,500 ft of shoreline"
    m = (cat == "") & in_c2600 & (h > LOW_RISE_FT)
    cat[m], basis[m] = "C", "within 2,600 ft of shoreline, > 30 ft tall"
    m = (cat == "") & in_c2600
    cat[m], basis[m] = "B", "1,500-2,600 ft from shoreline, <= 30 ft tall"

    tall = np.where((cat == "") & in_b & (HEIGHT_MULTIPLIER * h > C_BAND_FT))[0]
    if len(tall):
        dist = shapely.distance(b.geometry.values[tall], shore)
        reach = tall[dist <= HEIGHT_MULTIPLIER * h[tall]]
        cat[reach], basis[reach] = "C", "20x height reaches shoreline"
    m = (cat == "") & in_b
    cat[m], basis[m] = "B", "more than 2,600 ft (or 20x height) from shoreline"
    m = (cat == "") & ~on_land
    cat[m], basis[m] = "C", "off mapped land: C assumed"

    out = b[["bin", "height_roof", "base_bbl", "geometry"]].copy()
    out["category"], out["basis"] = cat, basis
    out["boroname"] = out["base_bbl"].astype(str).str[0].map(BORO)
    return out


def summary(classified: pd.DataFrame) -> pd.DataFrame:
    t = pd.crosstab(classified["boroname"].fillna("Unknown"), classified["category"]).reindex(columns=["B", "C", "D"], fill_value=0)
    t["total"] = t.sum(axis=1)
    t.loc["Total"] = t.sum()
    return t.reset_index().rename(columns={"boroname": "borough"})


def run(args) -> None:
    b = download_footprints(refresh=args.refresh)
    log.info("footprints: %d", len(b))
    bands_path = config.OUTPUTS / "bc_bands.parquet"
    if not bands_path.exists():
        raise SystemExit("run `python -m pipeline bc` first (needs pipeline/outputs/bc_bands.parquet)")
    bands = gpd.read_parquet(bands_path)
    shore = gpd.read_parquet(config.OUTPUTS / "shoreline.parquet").geometry.iloc[0]
    zones = gpd.read_file(config.RELEASE_ZONES)
    dc = gpd.read_file(config.DERIVED / "d_dc_line.geojson").to_crs(CRS_FT)

    res = classify(b, zones, dc, bands, shore)
    s = summary(res)
    log.info("buildings by category:\n%s", s.to_string(index=False))
    out = config.OUTPUTS / "buildings"
    out.mkdir(parents=True, exist_ok=True)
    res.to_crs(4326).to_parquet(out / "buildings_exposure.parquet")
    f = io.write_csv(s, out / "buildings_summary.csv")
    io.publish([f], out, config.DERIVED)  # small summary is always refreshed
