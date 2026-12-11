"""Read-only data the API serves, loaded once per process."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from core.exposure import ROOT

RELEASE = ROOT / "exposure_d" / "data"
DERIVED = ROOT / "data" / "derived"

ZONES_GEOJSON = RELEASE / "exposure_d" / "exposure_d_final_v2.geojson"
STOPS_GEOJSON = RELEASE / "bus_stops" / "stops_d_overlay.geojson"
COUNTS_BODY = RELEASE / "counts" / "d_counts_by_body.csv"
COUNTS_BORO = RELEASE / "counts" / "d_counts_by_borough.csv"
DC_LINE_GEOJSON = DERIVED / "d_dc_line.geojson"
BC_GEOJSON = DERIVED / "exposure_bc.geojson"
STOPS_META = DERIVED / "stops_meta.json"
ALL_STOPS_GEOJSON = DERIVED / "bus_stops_all.geojson"
BUILDINGS_PARQUET = ROOT / "pipeline" / "outputs" / "buildings" / "buildings_exposure.parquet"

DISCLAIMER = (
    "Screening tool only. Not an official DOB exposure determination. Zones were traced from "
    "georeferenced code figures (error up to a few hundred feet): treat edge/near results as "
    "borderline and verify in the field. Asset capacities marked as placeholders are not ratings."
)


def _int_props(fc: dict, *keys: str) -> dict:
    for f in fc["features"]:
        for k in keys:
            v = f["properties"].get(k)
            if isinstance(v, float) and v.is_integer():
                f["properties"][k] = int(v)
    return fc


@lru_cache(maxsize=1)
def zones() -> dict:
    return _int_props(json.loads(ZONES_GEOJSON.read_text()), "d_id", "borocode")


@lru_cache(maxsize=1)
def stops() -> dict:
    return _int_props(json.loads(STOPS_GEOJSON.read_text()), "d_id", "stop_id")


@lru_cache(maxsize=1)
def all_stops() -> dict | None:
    if not ALL_STOPS_GEOJSON.exists():
        return None
    fc = _int_props(json.loads(ALL_STOPS_GEOJSON.read_text()), "stop_id")
    fc.pop("name", None)
    fc.pop("xy_coordinate_resolution", None)
    return fc


@lru_cache(maxsize=1)
def dc_line() -> dict:
    return _int_props(json.loads(DC_LINE_GEOJSON.read_text()), "d_id")


@lru_cache(maxsize=1)
def bc_zones() -> dict | None:
    return json.loads(BC_GEOJSON.read_text()) if BC_GEOJSON.exists() else None


@lru_cache(maxsize=1)
def counts_by_body() -> list[dict]:
    df = pd.read_csv(COUNTS_BODY, dtype={"routes_in_d": str}).fillna({"routes_in_d": ""})
    return df.to_dict(orient="records")


@lru_cache(maxsize=1)
def counts_by_borough() -> list[dict]:
    return pd.read_csv(COUNTS_BORO).to_dict(orient="records")


@lru_cache(maxsize=1)
def stops_meta() -> dict:
    return json.loads(STOPS_META.read_text()) if STOPS_META.exists() else {}


def path_exists(p: Path) -> bool:
    return p.exists()
