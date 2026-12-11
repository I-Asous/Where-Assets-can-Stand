# Where Assets Can Stand: A Wind Load Capacity Map of New York City

**NYC DOT Internship Project**

## Overview

NYC DOT installs street assets such as bus shelters, kiosks, and other street furniture across all five boroughs. Each one has to withstand the wind load at its location, and that load changes a lot depending on how close the site is to open water.

This project digitizes the wind exposure categories in the **NYC Building Code (§1609.4.3)** and maps them citywide. The result is a GIS layer that shows, for any location, which exposure category applies and how far it is from the shoreline. DOT can overlay it with asset data to decide where something can be safely placed.

**Core question:** Where is wind load greatest, and can a given asset be safely placed there?

## Application

The repo now contains a working screening tool on top of the GIS layers:

| Part          | Where                              | What                                                                                                                          |
| ------------- | ---------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Data pipeline | [`pipeline/`](pipeline/README.md) | Rebuilds the D zones, the bus stop overlay, the B/C bands and the building classification from source data                    |
| Domain core   | `core/`                          | Exposure lookup for any point, plus the ASCE 7 wind-pressure check against each asset's rated capacity (`core/assets.yaml`) |
| API           | `backend/`                       | FastAPI: point checks, batch CSV checks, map layers, stats and address search. Docs at `/docs`                              |
| Web app       | `frontend/`                      | React + MapLibre: **Map**, **Explore**, **Download** and **About** pages                              |
| Demo          | `demo/index.html`                | A single static page with the D zones and stops, no backend needed                                                            |

### Tech stack

| Layer               | Tools                                                                                             |
| ------------------- | ------------------------------------------------------------------------------------------------- |
| GIS / data pipeline | Python 3.11+, GeoPandas 1.2, Shapely 2.2 (STRtree), pyogrio, pyproj, pandas, PyArrow (GeoParquet) |
| Domain core         | Python, PyYAML (asset ratings), ASCE 7-16 velocity-pressure formulas                              |
| API                 | FastAPI 0.165, Uvicorn, Pydantic 2, python-multipart (CSV upload)                                 |
| Web app             | React 19, TypeScript 7, Vite 8, MapLibre GL JS 6                                                  |
| Basemap / geocoding | OpenFreeMap (Positron style), NYC GeoSearch (proxied by the API)                                  |
| Tests               | pytest (Python), Vitest (frontend)                                                                |
| Packaging           | Docker (multi-stage: Node 24 build → Python 3.13 runtime), Docker Compose                        |
| Desktop GIS         | QGIS (`shoreline_wip.qgz`, for hand-tracing shoreline sources)                                  |

Coordinates are stored in EPSG:4326 for the web and converted to EPSG:2263 (NY State Plane, feet) for every distance calculation.

### Run it locally

**Prerequisites:** Python 3.11 or newer, Node 20 or newer, and Git. Docker is optional.

**1. Get the code and install the Python packages**

```bash
git clone git@github.com:I-Asous/Where-Assets-can-Stand.git
cd Where-Assets-can-Stand
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**2. Start the API** (terminal 1, from the repo root)

```bash
.venv/bin/uvicorn backend.main:app --reload     # Windows: .venv\Scripts\uvicorn
```

Use the `uvicorn` inside `.venv`. A plain `uvicorn` may come from another Python install, such as Anaconda, that doesn't have FastAPI. If it does, the server crashes with `No module named 'fastapi'` but keeps port 8000 busy, and the web app shows "API unreachable: Bad Gateway".

- API docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/api/health](http://localhost:8000/api/health)

**3. Start the web app** (terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Then open [http://localhost:5173](http://localhost:5173). The dev server forwards `/api` requests to the API on port 8000.

If port 8000 is already taken, run the API on another port and point the web app at it:

```bash
.venv/bin/uvicorn backend.main:app --reload --port 8001
VITE_API_PROXY=http://localhost:8001 npm run dev
```

**Other ways to run it**

| Goal                                      | Command                                                                      | Open                                                      |
| ----------------------------------------- | ---------------------------------------------------------------------------- | --------------------------------------------------------- |
| One server, no Node needed at runtime     | `cd frontend && npm run build && cd ..`, then `uvicorn backend.main:app` | [http://localhost:8000](http://localhost:8000)             |
| Docker (API + built app in one container) | `docker compose up --build`                                                | [http://localhost:8000](http://localhost:8000)             |
| Static demo only (no API)                 | `python -m http.server 8765` from the repo root                            | [http://localhost:8765/demo/](http://localhost:8765/demo/) |

**Run the tests**

```bash
python -m pytest                   # from the repo root, with .venv active
cd frontend && npm test
```

**Rebuild the data (optional)**

The app runs from the committed layers in `exposure_d/data/` and `data/derived/`, so you don't need this step to use it. To rebuild them from source data:

```bash
python -m pipeline zones           # D zones + D/C line from the traced shoreline
python -m pipeline stops           # MTA GTFS → all bus stops, D overlay + counts
python -m pipeline bc              # B/C bands from borough boundaries
python -m pipeline buildings       # classify ~1.08M building footprints (slow, ~160 MB output)
```

Downloads are cached in `pipeline/cache/` and results go to `pipeline/outputs/`. Both folders are git-ignored. Add `--publish` to copy the results into the committed release, and `--refresh` to download the sources again. See [`pipeline/README.md`](pipeline/README.md) for details.

The "Buildings by exposure" map layer only appears after `pipeline bc` and `pipeline buildings` have been run once. It reads `pipeline/outputs/buildings/buildings_exposure.parquet`, loads it on the first request, and shows it only when the map is zoomed in.

**Configuration (environment variables, all optional)**

| Variable               | Default                                                | Purpose                                    |
| ---------------------- | ------------------------------------------------------ | ------------------------------------------ |
| `WACS_ZONES`         | `exposure_d/data/exposure_d/exposure_d_final_v2.shp` | Exposure D zones                           |
| `WACS_DC_LINE`       | `data/derived/d_dc_line.geojson`                     | Inland D/C boundary                        |
| `WACS_BC_ZONES`      | `data/derived/exposure_bc.geojson`                   | B/C bands                                  |
| `WACS_SHORELINE`     | `data/derived/shoreline.geojson`                     | Shoreline used for the B/C rules           |
| `WACS_CORS_ORIGINS`  | `http://localhost:5173`                              | Allowed browser origins, comma-separated   |
| `WACS_FRONTEND_DIST` | `frontend/dist`                                      | Built web app that the API serves at `/` |
| `VITE_API_PROXY`     | `http://localhost:8000`                              | Where the Vite dev server sends `/api`   |

> **Asset capacities in `core/assets.yaml` are placeholders.** Until DOT enters the real ratings, every result is flagged on screen.

## Background

### Basic Design Wind Speed (NYC Building Code §1609.3)

**Table 1609.3: Basic Design Wind Speed**

| Risk Category | Basic Design Wind Speed, mph (3-sec gust, 33 ft, Exposure C) | Mean Recurrence Interval, years | Probability of Exceedance in 50 years, % |
| ------------- | ------------------------------------------------------------ | ------------------------------- | ---------------------------------------- |
| I             | 110                                                          | 300                             | 15                                       |
| II            | 117                                                          | 700                             | 7                                        |
| III           | 127                                                          | 1,700                           | 3                                        |
| IV            | 132                                                          | 3,000                           | 1.6                                      |

**Why it matters for this project:**

- The wind speed sets the baseline load for a structure.
- The exposure category, mapped in this project, then adjusts that load up or down depending on location.

### Wind Exposure Categories (NYC Building Code §1609.4.3)

| Category    | Description                    | Code Criteria                                                                                                                                                      |
| ----------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **B** | Sheltered, dense urban surface | Structures 30 ft tall or less: 1,500 ft of built-up surface roughness upwind. Taller structures: 2,600 ft or 20× building height, whichever is greater.           |
| **C** | Default / near-shore           | Applies where shown in Figure 1609.4.3, or wherever B or D doesn't apply. On the figures, this covers buildings within 2,600 ft (or 20× height) of the shoreline. |
| **D** | Coastal, highest wind          | Open-water roughness for 5,000 ft (or 20× height) upwind, plus sites within 600 ft (or 20× height) of a D condition.                                             |

Figures 1609.4.3(1)–(5) map these exposures along each borough's shoreline:

1. Manhattan
2. Bronx
3. Brooklyn
4. Queens
5. Staten Island

Code reference: [https://codelibrary.amlegal.com/codes/newyorkcity/latest/NYCadmin/0-0-0-177667](https://codelibrary.amlegal.com/codes/newyorkcity/latest/NYCadmin/0-0-0-177667)

## Objectives

1. Digitize the NYC shoreline and assign exposure categories to each segment using the code figures.
2. Build exposure zones based on distance from the shoreline, measured in feet.
3. Classify every building footprint into Exposure B, C, or D.
4. Overlay existing and proposed street assets to flag high-exposure placements.
5. Produce decision-ready maps that DOT staff can layer with other datasets.

## Timeline (Oct 19 – Dec 10, 2026)

| Week | Dates                                    | Tasks                                                                                                                                                                                       | Milestone                                   |
| ---- | ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 1    | Oct 19 – Oct 23                         | Confirm scope with supervisor. Collect DCP borough boundaries, OTI planimetric building footprints, hydrography, and asset locations. Collect rated wind load capacity for each asset type. | Data inventory complete                     |
| 2    | Oct 26 – Oct 30                         | Georeference the Manhattan figure. Digitize the Manhattan shoreline and assign exposure values.                                                                                             | Manhattan shoreline layer                   |
| 3    | Nov 2 – Nov 6                           | Build Manhattan buffer zones (600 / 1,500 / 2,600 / 5,000 ft). Classify Manhattan buildings using the 20× height rule.                                                                     | **Status report #1:** Manhattan pilot |
| 4    | Nov 9 – Nov 13                          | Georeference, digitize, buffer, and classify the Bronx and Brooklyn.                                                                                                                        | Bronx + Brooklyn layers                     |
| 5    | Nov 16 – Nov 20                         | Georeference, digitize, buffer, and classify Queens and Staten Island.                                                                                                                      | All five boroughs mapped                    |
| 6    | Nov 23 – Nov 25 *(Thanksgiving week)* | Overlay bus shelters, kiosks, and street furniture. Flag assets in C and D zones and compare them against rated capacity.                                                                   | **Status report #2:** Asset overlay   |
| 7    | Nov 30 – Dec 4                          | Quality-check all layers against the code figures and fix any discrepancies. Make the final maps. Draft the methods memo.                                                                   | Draft deliverables to supervisor            |
| 8    | Dec 7 – Dec 10                          | Revise based on feedback. Finish the presentation and hand off the data.                                                                                                                    | **Final presentation:** Dec 10        |
