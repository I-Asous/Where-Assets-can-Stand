"""API tests (FastAPI TestClient; the geocoder is stubbed, no network)."""
from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import main

client = TestClient(main.app)

CITY_ISLAND = {"lat": 40.8547, "lon": -73.7910}
TIMES_SQ = {"lat": 40.7549, "lon": -73.9840}


@pytest.fixture
def fake_geocoder(monkeypatch):
    places = {"120 broadway": (40.7085, -74.0108), "city island av": (40.8466, -73.7868)}

    async def fake(_client, q, size=5):
        for k, (lat, lon) in places.items():
            if k in q.lower():
                return [{"label": k.title(), "borough": "X", "lat": lat, "lon": lon}]
        return []

    monkeypatch.setattr(main, "_geocode", fake)


def test_health_and_meta():
    assert client.get("/api/health").json() == {"ok": True}
    m = client.get("/api/meta").json()
    assert m["d_bodies"] == 66 and "Not an official" in m["disclaimer"]
    assert m["wind_speeds_mph"]["II"] == 117


def test_assets_listed_with_placeholder_flag():
    a = client.get("/api/assets").json()
    keys = {x["key"] for x in a}
    assert {"bus_shelter", "bus_stop_pole_epaper"} <= keys
    pole = next(x for x in a if x["key"] == "bus_stop_pole_epaper")
    assert not pole["placeholder"] and "reinforcement" in pole["action_if_exceeds"].lower()


def test_exposure_point():
    r = client.get("/api/exposure", params=CITY_ISLAND).json()
    assert r["category"] == "D" and r["d_id"] == 40


def test_exposure_rejects_outside_nyc():
    assert client.get("/api/exposure", params={"lat": 42.36, "lon": -71.06}).status_code == 422


def test_check_single_and_list():
    r = client.post("/api/check", json={"asset_type": "bus_shelter", **CITY_ISLAND})
    assert r.status_code == 200 and r.json()["result"] in {"OK", "EXCEEDS", "VERIFY"}
    many = client.post("/api/check", json=[{"asset_type": "bus_stop_pole", **CITY_ISLAND, "id": "a"},
                                           {"asset_type": "nope", **TIMES_SQ, "id": "b"}]).json()
    assert [x["id"] for x in many] == ["a", "b"]
    assert many[0]["exposure"] == "D" and many[0]["result"] == "EXCEEDS"  # designed for C (drawing)
    assert "bumper pipe" in many[0]["action"]
    assert many[1]["result"] == "ERROR"


def test_check_single_unknown_asset_is_422():
    assert client.post("/api/check", json={"asset_type": "nope", **TIMES_SQ}).status_code == 422


def _csv(text: str):
    return {"file": ("assets.csv", io.BytesIO(text.encode()), "text/csv")}


def test_batch_csv_latlon_json():
    text = ("id,asset_type,lat,lon\n"
            "s1,bus_shelter,40.8547,-73.7910\n"
            "s2,bus_shelter,40.7549,-73.9840\n"
            "s3,bus_shelter,,\n")
    r = client.post("/api/check/batch", files=_csv(text)).json()
    assert [x["id"] for x in r["rows"]] == ["s1", "s2", "s3"]
    assert r["rows"][0]["exposure"] == "D" and r["rows"][1]["exposure"] in ("B", "C")
    assert r["rows"][2]["result"] == "ERROR"
    assert sum(r["summary"].values()) == 3


def test_batch_csv_with_addresses_returns_csv(fake_geocoder):
    text = "asset_type,address\nbus_shelter,120 Broadway\nbus_shelter,City Island Av\nkiosk,Nowhere\n"
    r = client.post("/api/check/batch", params={"format": "csv"}, files=_csv(text))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    df = pd.read_csv(io.StringIO(r.text))
    assert list(df.columns) == main.FLAT_COLUMNS
    assert df.loc[1, "exposure"] == "D" and df.loc[2, "result"] == "ERROR"


def test_batch_csv_validation():
    assert client.post("/api/check/batch", files=_csv("foo,bar\n1,2\n")).status_code == 422
    assert client.post("/api/check/batch", files=_csv("asset_type,foo\nx,1\n")).status_code == 422


def test_geocode_proxy(fake_geocoder):
    r = client.get("/api/geocode", params={"q": "120 Broadway"}).json()
    assert r[0]["lat"] == pytest.approx(40.7085)


def test_layers():
    z = client.get("/api/zones")
    assert z.headers["content-type"].startswith("application/geo+json")
    assert len(z.json()["features"]) == 66
    assert isinstance(z.json()["features"][0]["properties"]["d_id"], int)
    assert len(client.get("/api/dc-line").json()["features"]) > 0
    s = client.get("/api/stops", params=[("status", "edge"), ("borough", "Bronx")]).json()["features"]
    assert len(s) == 17 and all(f["properties"]["status"] == "edge" for f in s)
    assert len(client.get("/api/stops").json()["features"]) == 485
    a = client.get("/api/stops/all", headers={"Accept-Encoding": "gzip"})
    assert a.headers["content-type"].startswith("application/geo+json")
    assert a.headers["content-encoding"] == "gzip"
    feats = a.json()["features"]
    assert len(feats) == 13465
    assert {"stop_id", "stop_name", "routes"} <= set(feats[0]["properties"])


def test_stats():
    boro = client.get("/api/stats/borough").json()
    assert sum(b["stops_in_d"] for b in boro) == 254
    assert len(client.get("/api/stats/body").json()) == 66


def test_buildings_bbox_validation():
    r = client.get("/api/buildings", params={"bbox": "-74,40,-73,41"})
    assert r.status_code in (404, 422)  # 404 if not built, 422 if too large
    assert client.get("/api/buildings", params={"bbox": "nonsense"}).status_code == 422
