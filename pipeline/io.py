"""Write pipeline outputs in the release formats (shapefile + zip in EPSG:2263, GeoJSON in 4326, CSV)."""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

from core.geo import CRS_FT, CRS_WGS84

SHP_PARTS = (".shp", ".shx", ".dbf", ".prj", ".cpg")


def write_layer(gdf: gpd.GeoDataFrame, folder: Path, name: str, *, shapefile: bool = True,
                csv_cols: list[str] | None = None) -> list[Path]:
    """Write <name>.geojson (4326) and optionally <name>.shp + <name>_shp.zip (2263) and <name>.csv."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    gj = folder / f"{name}.geojson"
    gj.unlink(missing_ok=True)
    gdf.to_crs(CRS_WGS84).to_file(gj, driver="GeoJSON", engine="pyogrio",
                                  layer_options={"COORDINATE_PRECISION": 7, "RFC7946": "YES"})
    written.append(gj)
    if shapefile:
        shp = folder / f"{name}.shp"
        gdf.to_crs(CRS_FT).to_file(shp, engine="pyogrio")
        parts = [folder / f"{name}{ext}" for ext in SHP_PARTS if (folder / f"{name}{ext}").exists()]
        z = folder / f"{name}_shp.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in parts:
                zf.write(p, p.name)
        written += parts + [z]
    if csv_cols:
        c = folder / f"{name}.csv"
        pd.DataFrame(gdf[csv_cols]).to_csv(c, index=False)
        written.append(c)
    return written


def write_csv(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return path


def write_json(obj: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")
    return path


def publish(files: list[Path], src_root: Path, dst_root: Path, rename: dict[str, str] | None = None) -> list[Path]:
    """Copy files under src_root to the same relative path under dst_root (optionally renaming stems)."""
    out = []
    for f in files:
        rel = f.relative_to(src_root)
        name = rel.name
        for old, new in (rename or {}).items():
            if name.startswith(old):
                name = new + name[len(old):]
        dst = dst_root / rel.parent / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        out.append(dst)
    return out
