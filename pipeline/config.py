"""Paths and source URLs for the data pipeline."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPELINE = ROOT / "pipeline"
CACHE = PIPELINE / "cache"          # downloads (gitignored)
OUTPUTS = PIPELINE / "outputs"      # build results (gitignored) until published

# Committed release (the deliverable the app serves). Only `--publish` writes here.
RELEASE = ROOT / "exposure_d" / "data"
RELEASE_ZONES = RELEASE / "exposure_d" / "exposure_d_final_v2.shp"
RELEASE_STOPS_DIR = RELEASE / "bus_stops"
RELEASE_COUNTS_DIR = RELEASE / "counts"

# Manual source layers: traced in QGIS from Figures 1609.4.3(1)-(5). Not generated.
SOURCE_D_SHORELINE = RELEASE / "working_layers" / "d_shoreline.shp"
SOURCE_WHOLE_ISLAND_D = RELEASE / "working_layers" / "exposure_d.shp"

# Derived layers the app needs that are small enough to commit.
DERIVED = ROOT / "data" / "derived"

# NYC Open Data: Borough Boundaries (water areas excluded)
BOROUGH_BOUNDARIES_URL = "https://data.cityofnewyork.us/resource/gthc-hcne.geojson"
# NYC Open Data: Building Footprints (has height_roof, ground_elevation)
BUILDING_FOOTPRINTS_URL = "https://data.cityofnewyork.us/resource/5zhs-2jue.json"

# MTA static GTFS feeds for bus (NYCT by borough + MTA Bus Company)
GTFS_FEEDS = ["gtfs_b", "gtfs_bx", "gtfs_m", "gtfs_q", "gtfs_si", "gtfs_busco"]
GTFS_URL = "https://rrgtfsfeeds.s3.amazonaws.com/{feed}.zip"

USER_AGENT = "where-assets-can-stand-pipeline/1.0"
