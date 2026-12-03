"""Download-and-cache helpers for external source data."""
from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import requests
import shapely

from core.geo import CRS_FT
from pipeline import config

log = logging.getLogger(__name__)


def download(url: str, dest: Path, *, refresh: bool = False, params: dict | None = None) -> Path:
    """Stream url to dest unless it is already cached."""
    if dest.exists() and not refresh:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    log.info("downloading %s", url)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, params=params, stream=True, timeout=600,
                      headers={"User-Agent": config.USER_AGENT}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def borough_boundaries(refresh: bool = False) -> gpd.GeoDataFrame:
    """Borough polygons (water excluded) in EPSG:2263 with int borocode."""
    path = download(config.BOROUGH_BOUNDARIES_URL, config.CACHE / "borough_boundaries.geojson",
                    refresh=refresh)
    boro = gpd.read_file(path).to_crs(CRS_FT)
    boro["borocode"] = boro["borocode"].astype(int)
    boro["geometry"] = boro.geometry.make_valid()
    return boro[["borocode", "boroname", "geometry"]].sort_values("borocode").reset_index(drop=True)


def land(boro: gpd.GeoDataFrame) -> shapely.Geometry:
    return shapely.union_all(boro.geometry.values)


def gtfs_zip(feed: str, refresh: bool = False) -> Path:
    return download(config.GTFS_URL.format(feed=feed), config.CACHE / "gtfs" / f"{feed}.zip",
                    refresh=refresh)
