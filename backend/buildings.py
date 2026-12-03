"""Building footprints with exposure category, served by bbox (M5).

Built by `python -m pipeline buildings` into pipeline/outputs/buildings/buildings_exposure.parquet.
"""
from __future__ import annotations

import json
from functools import lru_cache

import geopandas as gpd
import shapely

from backend.data import BUILDINGS_PARQUET

MAX_BBOX_DEG = 0.02       # ~1.4 x 2.2 km: keeps responses small (zoom >= 15)
MAX_FEATURES = 5000


def available() -> bool:
    return BUILDINGS_PARQUET.exists()


@lru_cache(maxsize=1)
def _load():
    gdf = gpd.read_parquet(BUILDINGS_PARQUET).to_crs(4326)
    return gdf, shapely.STRtree(gdf.geometry.values)


def in_bbox(w: float, s: float, e: float, n: float) -> dict:
    if not (w < e and s < n):
        raise ValueError("bbox must be west,south,east,north with west<east, south<north")
    if (e - w) > MAX_BBOX_DEG or (n - s) > MAX_BBOX_DEG:
        raise ValueError(f"bbox too large (max {MAX_BBOX_DEG} degrees per side); zoom in")
    gdf, tree = _load()
    idx = tree.query(shapely.box(w, s, e, n))[:MAX_FEATURES]
    sub = gdf.iloc[sorted(idx)]
    return json.loads(sub.to_json(drop_id=True))
