# Data pipeline

Rebuilds the Exposure D deliverable (`exposure_d/data/`) and the app's derived layers (`data/derived/`) from source data, so they can be regenerated whenever a source changes.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pipeline zones           # traced shorelines -> D zones + D/C line
.venv/bin/python -m pipeline stops           # MTA GTFS -> all stops, stops overlay + counts
.venv/bin/python -m pipeline bc --publish    # Exposure B/C bands + shoreline (derived)
.venv/bin/python -m pipeline buildings       # building footprints -> B/C/D per building (needs bc)
.venv/bin/python -m pipeline all --refresh   # re-download everything
```

By default, results go to `pipeline/outputs/`, which is gitignored. Add `--publish` to copy them into the committed release. Review the diff before you commit it.

## Inputs

| Input | Where | Kind |
|---|---|---|
| D shorelines traced from Figures 1609.4.3(1)–(5) | `exposure_d/data/working_layers/d_shoreline.shp` | **Manual**: edit in QGIS (`shoreline_wip.qgz`) |
| Islands the figures mark as entirely D | `exposure_d/data/working_layers/exposure_d.shp` | **Manual** |
| Borough Boundaries, water excluded (`gthc-hcne`) | NYC Open Data, cached in `pipeline/cache/` | Downloaded |
| MTA bus GTFS: `gtfs_b`, `bx`, `m`, `q`, `si`, `busco` | `rrgtfsfeeds.s3.amazonaws.com`, cached | Downloaded |
| Building Footprints (`5zhs-2jue`) | NYC Open Data, cached | Downloaded (M5) |

## Method notes

- All geometry is processed in EPSG:2263, in US feet. GeoJSON outputs are EPSG:4326.
- Buffers use 8 segments per quarter circle. That matches the original QGIS run, and the committed `dist_to_d_edge_ft` values reproduce to within rounding.
- **The D/C line** is the 600 ft offset of the traced D shoreline. It is clipped to land, and whole-island D areas are removed with a 5 ft tolerance. Waterlines are never part of it.
- **`d_id` stays stable across rebuilds.** Each new body takes the id of the previous-release body it overlaps most.
- **Stop status:**

  | Status | Meaning |
  |---|---|
  | `in` | Inside D and more than 300 ft from its body's D/C line, or a whole-island body that has no line |
  | `edge` | Inside D and ≤ 300 ft from the D/C line |
  | `near` | Outside D and ≤ 300 ft from any D/C line |

## Exposure B/C (`bc`) and buildings (`buildings`)

B/C are **derived from distance to the shoreline**, not traced from the figures:

| Band | Distance to shoreline | Category |
|---|---|---|
| `C1500` | ≤ 1,500 ft | C |
| `C2600` | 1,500–2,600 ft | C if the structure is taller than 30 ft, otherwise B |
| `B` | > 2,600 ft | B, unless 20× height reaches the shore |

These bands follow §1609.4.3 and ASCE 7-16 §26.7.3. B needs B roughness upwind for max(2,600 ft, 20h), and for structures 30 ft or under that drops to 1,500 ft.

**Shoreline:** the land edge that faces water inside the city limits, from Borough Boundaries with water included (`wh2p-dxnf`). The land borders with Nassau and Westchester are excluded.

**Limitation:** distance is the only test. Large open land such as parks or airports can also make a site C, and that isn't modeled. Confirm C vs B against the code figure for design decisions.

`buildings` classifies all ~1.08M footprints. It downloads them in 50k-row pages, about 5 minutes in total. Results:
- **Full layer:** `pipeline/outputs/buildings/buildings_exposure.parquet`, about 160 MB and not committed. The API serves it by bounding box.
- **Summary:** `data/derived/buildings_summary.csv`, committed.

## Reproducibility status (Dec 3, 2026)

- **Zones:** 66 bodies, the same ids and boroughs as the release. Per-body area is within 0.2 acres, and the total difference is 2.9 acres. The gap comes from the current borough-boundary version.
- **Stops:** re-classifying the release's stop coordinates reproduces every status, body and distance (`tests/test_pipeline.py`). With today's GTFS feed, 3 stops have moved 80–350 ft, so a refresh would change 3 rows (485 → 483). The release was not re-published.
- **GTFS expiry:** the feed expires **Jan 2, 2027**. Before then, run `python -m pipeline stops --refresh --publish`.
