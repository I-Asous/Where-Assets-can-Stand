"""Command-line entry point.

    python -m pipeline zones     [--publish]              rebuild D zones + D/C line from traced sources
    python -m pipeline stops     [--refresh] [--publish]  GTFS -> all stops, stops overlay + counts (uses release zones)
    python -m pipeline bc        [--publish]              derive Exposure B/C/D zones (M5)
    python -m pipeline buildings [--refresh]              classify building footprints B/C/D (M5)
    python -m pipeline all       [--refresh] [--publish]

Without --publish everything is written to pipeline/outputs/ only. --publish copies results
into the committed release (exposure_d/data/) and data/derived/, which is what the app serves.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

import geopandas as gpd

from pipeline import config, io, sources
from pipeline import stops as stops_mod
from pipeline import zones as zones_mod

log = logging.getLogger("pipeline")


def _sources():
    return (gpd.read_file(config.SOURCE_D_SHORELINE), gpd.read_file(config.SOURCE_WHOLE_ISLAND_D))


def _release_zones() -> gpd.GeoDataFrame:
    z = gpd.read_file(config.RELEASE_ZONES)
    z["d_id"] = z["d_id"].astype(int)
    return z


def run_zones(args) -> None:
    shore, islands = _sources()
    boro = sources.borough_boundaries(refresh=args.refresh)
    prev = _release_zones()
    zones = zones_mod.build_d_zones(shore, islands, boro, previous=prev)
    dc = zones_mod.build_dc_line(shore, islands, boro, zones)
    out = config.OUTPUTS
    files = io.write_layer(zones, out / "exposure_d", "exposure_d_final")
    dc_files = io.write_layer(dc, out / "derived", "d_dc_line", shapefile=False)
    log.info("zones: %d bodies (%.0f acres); release has %d (%.0f acres)",
             len(zones), zones.acres.sum(), len(prev), prev.acres.sum())
    if args.publish:
        io.publish(files, out, config.RELEASE, rename={"exposure_d_final": "exposure_d_final_v2"})
        io.publish(dc_files, out / "derived", config.DERIVED)
        log.info("published zones to %s", config.RELEASE)


def run_stops(args) -> None:
    zones = _release_zones()
    # D/C line for the release zones, built from the traced sources.
    shore, islands = _sources()
    dc = zones_mod.build_dc_line(shore, islands, sources.borough_boundaries(args.refresh), zones)
    dc_files = io.write_layer(dc, config.OUTPUTS / "derived", "d_dc_line", shapefile=False)
    zips = [sources.gtfs_zip(f, refresh=args.refresh) for f in config.GTFS_FEEDS]
    all_stops, validity = stops_mod.load_gtfs_stops(zips)
    res = stops_mod.classify_stops(all_stops, zones, dc)
    by_body = stops_mod.counts_by_body(zones, res)
    by_boro = stops_mod.counts_by_borough(by_body)

    out = config.OUTPUTS
    files = io.write_layer(res, out / "bus_stops", "stops_d_overlay", csv_cols=stops_mod.STOP_COLUMNS)
    files += [io.write_csv(by_body, out / "counts" / "d_counts_by_body.csv"),
              io.write_csv(by_boro, out / "counts" / "d_counts_by_borough.csv")]
    meta = {"gtfs_feeds": config.GTFS_FEEDS, "gtfs_total_stops": len(all_stops),
            "gtfs_valid_from": validity["start"], "gtfs_valid_to": validity["end"],
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    meta_file = io.write_json(meta, out / "derived" / "stops_meta.json")
    # Every GTFS stop, for the map's citywide background layer.
    all_files = io.write_layer(all_stops[stops_mod.ALL_STOP_COLUMNS + ["geometry"]], out / "derived",
                               "bus_stops_all", shapefile=False)
    log.info("stops: %d of %d GTFS stops in/near D: %s",
             len(res), len(all_stops), res.status.value_counts().to_dict())
    if args.publish:
        io.publish(files, out, config.RELEASE)
        io.publish([meta_file] + all_files + dc_files, out / "derived", config.DERIVED)
        log.info("published stops to %s", config.RELEASE)


def run_bc(args) -> None:
    from pipeline import exposure_bc
    exposure_bc.run(args)


def run_buildings(args) -> None:
    from pipeline import buildings
    buildings.run(args)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["zones", "stops", "bc", "buildings", "all"])
    p.add_argument("--refresh", action="store_true", help="re-download sources instead of using pipeline/cache")
    p.add_argument("--publish", action="store_true", help="copy outputs into the committed release")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")

    steps = {"zones": [run_zones], "stops": [run_stops], "bc": [run_bc], "buildings": [run_buildings],
             "all": [run_zones, run_stops, run_bc, run_buildings]}[args.step]
    for step in steps:
        t = time.time()
        step(args)
        log.info("%s done in %.1fs", step.__name__, time.time() - t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
