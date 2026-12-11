"""Where Assets Can Stand API.

    uvicorn backend.main:app --reload        # http://localhost:8000/docs
"""
from __future__ import annotations

import io
import math
import os
from pathlib import Path
from typing import Annotated, Literal

import httpx
import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import data
from core import exposure
from core.exposure import OutsideNYC
from core.wind import BASIC_WIND_SPEED_MPH, load_assets

app = FastAPI(
    title="Where Assets Can Stand",
    version="0.1.0",
    description="NYC Building Code §1609.4.3 wind exposure lookup and street-asset wind-load screening. "
                + data.DISCLAIMER,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("WACS_CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
# The layer endpoints return multi-MB GeoJSON (all bus stops is ~2.6 MB, ~0.3 MB gzipped).
app.add_middleware(GZipMiddleware, minimum_size=1024)

GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/search"
USER_AGENT = "where-assets-can-stand/0.1"
MAX_BATCH_ROWS = 5000
MAX_GEOCODE_ROWS = 200

Lat = Annotated[float, Query(ge=-90, le=90, description="Latitude (WGS84)")]
Lon = Annotated[float, Query(ge=-180, le=180, description="Longitude (WGS84)")]


# ------------------------------------------------------------------ models
class CheckRequest(BaseModel):
    asset_type: str = Field(examples=["bus_shelter"])
    lat: float = Field(ge=-90, le=90, examples=[40.8547])
    lon: float = Field(ge=-180, le=180, examples=[-73.791])
    id: str | None = Field(default=None, description="Optional caller reference, echoed back")


# ------------------------------------------------------------------ meta
@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    idx = exposure.default_index()
    return {
        "disclaimer": data.DISCLAIMER,
        "bc_mapped": idx.bc_mapped,
        "buildings_available": data.BUILDINGS_PARQUET.exists(),
        "d_bodies": len(idx.zones),
        "stops": data.stops_meta(),
        "wind_speeds_mph": BASIC_WIND_SPEED_MPH,
        "code_reference": "NYC Building Code §1609.3, §1609.4.3; ASCE 7-16 Ch. 26 & 29",
    }


@app.get("/api/assets")
def assets():
    return [
        {"key": a.key, "name": a.name, "height_ft": a.height_ft, "risk_category": a.risk_category,
         "wind_speed_mph": BASIC_WIND_SPEED_MPH[a.risk_category], "kd": a.kd, "g": a.g, "cf": a.cf,
         "rating": a.rating, "rated_pressure_psf": round(a.rated_pressure_psf, 2),
         "placeholder": a.placeholder, "notes": a.notes, "source": a.source or None,
         "action_if_exceeds": a.action_if_exceeds or None}
        for a in load_assets().values()
    ]


# ------------------------------------------------------------------ lookup / check
@app.get("/api/exposure")
def get_exposure(lat: Lat, lon: Lon,
                 height_ft: Annotated[float | None, Query(ge=0, le=2000)] = None):
    try:
        return exposure.lookup(lon, lat, height_ft)
    except OutsideNYC as e:
        raise HTTPException(422, str(e))


def _check_one(asset_type: str, lat: float, lon: float, ref: str | None = None) -> dict:
    try:
        res = exposure.check(asset_type, lon, lat)
        return {"id": ref, "error": None, **res}
    except (OutsideNYC, KeyError) as e:
        return {"id": ref, "asset_type": asset_type, "lat": lat, "lon": lon, "result": "ERROR",
                "error": str(e).strip("'\"")}


@app.post("/api/check")
def post_check(req: CheckRequest | list[CheckRequest]):
    """Check one asset (object) or several (array)."""
    if isinstance(req, list):
        if len(req) > MAX_BATCH_ROWS:
            raise HTTPException(413, f"at most {MAX_BATCH_ROWS} rows")
        return [_check_one(r.asset_type, r.lat, r.lon, r.id) for r in req]
    out = _check_one(req.asset_type, req.lat, req.lon, req.id)
    if out["result"] == "ERROR":
        raise HTTPException(422, out["error"])
    return out


FLAT_COLUMNS = ["id", "asset_type", "lat", "lon", "address", "result", "exposure", "status", "d_id",
                "boroname", "dist_to_dc_line_ft", "pressure_psf", "capacity_psf", "ratio",
                "alternate_exposure", "alternate_ratio", "capacity_is_placeholder", "basis", "action", "error"]


def _flatten(r: dict) -> dict:
    loc = r.get("location") or {}
    alt = r.get("alternate") or {}
    return {
        "id": r.get("id"), "asset_type": r.get("asset_type"), "lat": r.get("lat"), "lon": r.get("lon"),
        "address": r.get("address"), "result": r.get("result"), "exposure": r.get("exposure"),
        "status": loc.get("status"), "d_id": loc.get("d_id"), "boroname": loc.get("boroname"),
        "dist_to_dc_line_ft": loc.get("dist_to_dc_line_ft"), "pressure_psf": r.get("pressure_psf"),
        "capacity_psf": r.get("capacity_psf"), "ratio": r.get("ratio"),
        "alternate_exposure": alt.get("exposure"), "alternate_ratio": alt.get("ratio"),
        "capacity_is_placeholder": r.get("capacity_is_placeholder"), "basis": loc.get("basis"),
        "action": r.get("action"), "error": r.get("error"),
    }


@app.post("/api/check/batch")
async def post_check_batch(
    file: Annotated[UploadFile, File(description="CSV with asset_type and either lat,lon or address; optional id")],
    format: Literal["json", "csv"] = "json",
):
    """Batch check from a CSV upload. Rows with only an address are geocoded (max 200)."""
    raw = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)
    except Exception as e:  # noqa: BLE001 - surface parser message to the user
        raise HTTPException(422, f"could not read CSV: {e}")
    df.columns = [c.strip().lower() for c in df.columns]
    if "asset_type" not in df.columns:
        raise HTTPException(422, "CSV needs an asset_type column")
    has_ll = {"lat", "lon"} <= set(df.columns)
    if not has_ll and "address" not in df.columns:
        raise HTTPException(422, "CSV needs lat,lon columns or an address column")
    if len(df) > MAX_BATCH_ROWS:
        raise HTTPException(413, f"at most {MAX_BATCH_ROWS} rows")

    rows, geocoded = [], 0
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": USER_AGENT}) as client:
        for i, r in df.iterrows():
            ref = r.get("id") or str(i + 1)
            addr = r.get("address", "").strip()
            lat = _num(r.get("lat")) if has_ll else None
            lon = _num(r.get("lon")) if has_ll else None
            if (lat is None or lon is None) and addr:
                if geocoded >= MAX_GEOCODE_ROWS:
                    rows.append({"id": ref, "asset_type": r.asset_type, "address": addr, "result": "ERROR",
                                 "error": f"geocoding limited to {MAX_GEOCODE_ROWS} rows; add lat,lon"})
                    continue
                geocoded += 1
                hit = await _geocode_one(client, addr)
                if hit is None:
                    rows.append({"id": ref, "asset_type": r.asset_type, "address": addr, "result": "ERROR",
                                 "error": "address not found"})
                    continue
                lat, lon = hit["lat"], hit["lon"]
            if lat is None or lon is None:
                rows.append({"id": ref, "asset_type": r.asset_type, "result": "ERROR",
                             "error": "missing or invalid lat/lon"})
                continue
            res = _check_one(r.asset_type.strip(), lat, lon, ref)
            if addr:
                res["address"] = addr
            rows.append(res)

    if format == "csv":
        out = pd.DataFrame([_flatten(r) for r in rows], columns=FLAT_COLUMNS)
        return Response(out.to_csv(index=False), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="asset_check_results.csv"'})
    summary = pd.Series([r["result"] for r in rows]).value_counts().to_dict() if rows else {}
    return {"summary": summary, "rows": rows}


def _num(v) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ geocoding
async def _geocode_one(client: httpx.AsyncClient, q: str) -> dict | None:
    hits = await _geocode(client, q, size=1)
    return hits[0] if hits else None


async def _geocode(client: httpx.AsyncClient, q: str, size: int = 5) -> list[dict]:
    try:
        r = await client.get(f"{GEOSEARCH_URL}", params={"text": q, "size": size})
        r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, "geocoder unavailable")
    out = []
    for f in r.json().get("features", []):
        lon, lat = f["geometry"]["coordinates"]
        p = f.get("properties", {})
        out.append({"label": p.get("label") or p.get("name"), "borough": p.get("borough"),
                    "lat": lat, "lon": lon})
    return out


@app.get("/api/geocode")
async def geocode(q: Annotated[str, Query(min_length=3, max_length=200)]):
    """NYC address search (proxied to NYC Planning Labs GeoSearch)."""
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": USER_AGENT}) as client:
        return await _geocode(client, q)


# ------------------------------------------------------------------ layers
GEOJSON = "application/geo+json"


@app.get("/api/zones")
def get_zones():
    return JSONResponse(data.zones(), media_type=GEOJSON)


@app.get("/api/dc-line")
def get_dc_line():
    return JSONResponse(data.dc_line(), media_type=GEOJSON)


@app.get("/api/bc-zones")
def get_bc_zones():
    fc = data.bc_zones()
    if fc is None:
        raise HTTPException(404, "B/C zones not built yet: run `python -m pipeline bc --publish`")
    return JSONResponse(fc, media_type=GEOJSON)


@app.get("/api/stops")
def get_stops(status: Annotated[list[Literal["in", "edge", "near"]] | None, Query()] = None,
              borough: str | None = None):
    fc = data.stops()
    feats = [f for f in fc["features"]
             if (not status or f["properties"]["status"] in status)
             and (not borough or f["properties"]["boroname"].lower() == borough.lower())]
    return JSONResponse({"type": "FeatureCollection", "features": feats}, media_type=GEOJSON)


@app.get("/api/stops/all")
def get_all_stops():
    """Every MTA bus stop in the GTFS feeds (stop_id, stop_name, routes), for the map background."""
    fc = data.all_stops()
    if fc is None:
        raise HTTPException(404, "All-stops layer not built yet: run `python -m pipeline stops --publish`")
    return JSONResponse(fc, media_type=GEOJSON)


@app.get("/api/stats/borough")
def stats_borough():
    return data.counts_by_borough()


@app.get("/api/stats/body")
def stats_body():
    return data.counts_by_body()


@app.get("/api/buildings")
def get_buildings(bbox: Annotated[str, Query(description="west,south,east,north in lon/lat")]):
    """Building footprints with exposure category inside a small bbox (zoom >= 15 views)."""
    from backend import buildings  # loads ~1M footprints on first use
    try:
        w, s, e, n = (float(x) for x in bbox.split(","))
    except ValueError:
        raise HTTPException(422, "bbox must be west,south,east,north")
    if not buildings.available():
        raise HTTPException(404, "building layer not built: run `python -m pipeline buildings`")
    try:
        return JSONResponse(buildings.in_bbox(w, s, e, n), media_type=GEOJSON)
    except ValueError as err:
        raise HTTPException(422, str(err))


# ------------------------------------------------------------------ frontend (production build)
DIST = Path(os.environ.get("WACS_FRONTEND_DIST", Path(__file__).resolve().parent.parent / "frontend" / "dist"))
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
