# Data pipeline

Rebuilds the Exposure D deliverable (`exposure_d/data/`) and the app's derived layers (`data/derived/`) from source data, so they can be regenerated whenever a source changes.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pipeline zones           # traced shorelines -> D zones + D/C line
.venv/bin/python -m pipeline stops           # MTA GTFS -> stops overlay + counts
.venv/bin/python -m pipeline bc              # Exposure B/C/D zones (derived)
.venv/bin/python -m pipeline buildings       # building footprints -> B/C/D per building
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

## Reproducibility status (Dec 3, 2026)

- **Zones:** 66 bodies, the same ids and boroughs as the release. Per-body area is within 0.2 acres, and the total difference is 2.9 acres. The gap comes from the current borough-boundary version.
- **Stops:** re-classifying the release's stop coordinates reproduces every status, body and distance (`tests/test_pipeline.py`). With today's GTFS feed, 3 stops have moved 80–350 ft, so a refresh would change 3 rows (485 → 483). The release was not re-published.
- **GTFS expiry:** the feed expires **Jan 2, 2027**. Before then, run `python -m pipeline stops --refresh --publish`.
