"""Point -> wind exposure category lookup.

Layers (all loaded once, queried in EPSG:2263 feet):
  - Exposure D bodies        exposure_d/data/exposure_d/exposure_d_final_v2.shp   (release)
  - Inland D/C line          data/derived/d_dc_line.geojson
  - B/C bands (optional, M5) data/derived/exposure_bc.geojson  bands C1500 / C2600 / B
  - Shoreline (optional, M5) data/derived/shoreline.geojson    for the 20x height rule in band B
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point

from core.geo import CRS_FT, D_BAND_FT, EDGE_FT, HEIGHT_MULTIPLIER, bc_category, in_nyc_bbox, to_ft

ROOT = Path(__file__).resolve().parent.parent


def _path(env: str, default: Path) -> Path:
    return Path(os.environ.get(env, default))


ZONES_PATH = _path("WACS_ZONES", ROOT / "exposure_d/data/exposure_d/exposure_d_final_v2.shp")
DC_LINE_PATH = _path("WACS_DC_LINE", ROOT / "data/derived/d_dc_line.geojson")
BC_PATH = _path("WACS_BC_ZONES", ROOT / "data/derived/exposure_bc.geojson")
SHORE_PATH = _path("WACS_SHORELINE", ROOT / "data/derived/shoreline.geojson")

DEFAULT_CATEGORY = "C"  # §1609.4.3: C applies wherever B or D does not


class OutsideNYC(ValueError):
    pass


@dataclass
class ExposureIndex:
    zones: gpd.GeoDataFrame
    dc_line: gpd.GeoDataFrame
    bc: gpd.GeoDataFrame | None = None
    shoreline: gpd.GeoDataFrame | None = None

    def __post_init__(self):
        self.zones = self.zones.to_crs(CRS_FT).reset_index(drop=True)
        self.zones["d_id"] = self.zones["d_id"].astype(int)
        self.dc_line = self.dc_line.to_crs(CRS_FT).reset_index(drop=True)
        self.dc_line["d_id"] = self.dc_line["d_id"].astype(int)
        self._zone_tree = shapely.STRtree(self.zones.geometry.values)
        self._line_tree = shapely.STRtree(self.dc_line.geometry.values)
        self._line_by_body = dict(zip(self.dc_line.d_id, self.dc_line.geometry))
        if self.bc is not None:
            # Three huge multipolygons -> many small parts, so point queries stay fast.
            self.bc = self.bc.to_crs(CRS_FT).explode(index_parts=False).reset_index(drop=True)
            shapely.prepare(self.bc.geometry.values)
            self._bc_tree = shapely.STRtree(self.bc.geometry.values)
        self._shore = (shapely.union_all(self.shoreline.to_crs(CRS_FT).geometry.values)
                       if self.shoreline is not None else None)

    @property
    def bc_mapped(self) -> bool:
        return self.bc is not None

    # -------------------------------------------------------------- lookup
    def lookup(self, lon: float, lat: float, height_ft: float | None = None) -> dict:
        """Exposure at a point.

        Returns category (B/C/D), how it was decided (basis), the D body, the distance to the
        inland D/C line, and status:
          in      inside D, > 300 ft from the D/C line (or whole-island D)
          edge    inside D, <= 300 ft from the D/C line          -> borderline, alternate C
          near    outside D, <= 300 ft from the D/C line          -> borderline, alternate D
          outside more than 300 ft outside D
        """
        if not in_nyc_bbox(lon, lat):
            raise OutsideNYC(f"({lat}, {lon}) is outside New York City")
        pt = Point(*to_ft(lon, lat))
        d_band = max(D_BAND_FT, HEIGHT_MULTIPLIER * (height_ft or 0))

        hits = self._zone_tree.query(pt, predicate="intersects")
        if len(hits):
            z = self.zones.iloc[int(hits[0])]
            line = self._line_by_body.get(int(z.d_id))
            dist = float(pt.distance(line)) if line is not None else None
            status = "edge" if dist is not None and dist <= EDGE_FT else "in"
            return self._result("D", "D zone (600 ft from D shoreline)" if line is not None
                                else "Whole-island D (code figure)", z, dist, status,
                                alternate="C" if status == "edge" else None)

        # Outside the mapped D bodies
        dist, z = self._nearest_line(pt)
        extra = d_band - D_BAND_FT  # 20x height rule extends D further inland for tall assets
        if z is not None and extra > 0 and dist <= extra:
            return self._result("D", f"20× height rule ({d_band:.0f} ft band)", z, dist, "in", alternate=None)

        status = "near" if z is not None and dist <= EDGE_FT else "outside"
        cat, basis = self._bc_category(pt, height_ft)
        return self._result(cat, basis, z if status == "near" else None, dist if z is not None else None,
                            status, alternate="D" if status == "near" else None)

    def _nearest_line(self, pt: Point):
        if not len(self.dc_line):
            return np.inf, None
        j = int(self._line_tree.nearest(pt))
        line = self.dc_line.iloc[j]
        z = self.zones[self.zones.d_id == line.d_id].iloc[0]
        return float(pt.distance(line.geometry)), z

    def _bc_category(self, pt: Point, height_ft: float | None) -> tuple[str, str]:
        if self.bc is None:
            return DEFAULT_CATEGORY, "B/C not mapped yet: C assumed (code default, conservative vs B)"
        hits = self._bc_tree.query(pt, predicate="intersects")
        if not len(hits):
            return DEFAULT_CATEGORY, "Outside mapped land: C assumed (code default)"
        row = self.bc.iloc[int(hits[0])]
        dist = None
        if row.band == "B" and self._shore is not None and HEIGHT_MULTIPLIER * (height_ft or 0) > 2600:
            dist = float(pt.distance(self._shore))
        cat = bc_category(row.band, height_ft, dist)
        h = f"{height_ft:g} ft" if height_ft else "low-rise"
        return cat, f"{row.basis} → {cat} for {h} structure"

    @staticmethod
    def _result(category, basis, zone, dist, status, alternate):
        return {
            "category": category,
            "basis": basis,
            "status": status,
            "d_id": int(zone.d_id) if zone is not None else None,
            "boroname": zone.boroname if zone is not None else None,
            "dist_to_dc_line_ft": None if dist is None or not np.isfinite(dist) else round(dist),
            "borderline": status in ("edge", "near"),
            "alternate_category": alternate,
        }


@lru_cache(maxsize=1)
def default_index() -> ExposureIndex:
    zones = gpd.read_file(ZONES_PATH)
    dc = gpd.read_file(DC_LINE_PATH)
    bc = gpd.read_file(BC_PATH) if BC_PATH.exists() else None
    shore = gpd.read_file(SHORE_PATH) if SHORE_PATH.exists() else None
    return ExposureIndex(zones, dc, bc, shore)


def lookup(lon: float, lat: float, height_ft: float | None = None) -> dict:
    return default_index().lookup(lon, lat, height_ft)


def check(asset_type: str, lon: float, lat: float) -> dict:
    """Exposure lookup + wind check for one asset at one point."""
    from core.wind import check as wind_check, load_assets

    assets = load_assets()
    if asset_type not in assets:
        raise KeyError(f"unknown asset_type {asset_type!r}; choose from {sorted(assets)}")
    asset = assets[asset_type]
    exp = lookup(lon, lat, asset.height_ft)
    res = wind_check(asset, exp["category"], alternate_exposure=exp["alternate_category"])
    return {"lat": lat, "lon": lon, "location": exp, **res}
