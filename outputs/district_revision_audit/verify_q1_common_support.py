"""Independent Q1 raster intersection audit; no pipeline imports or output edits."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
DATA = ROOT / "district_analysis/results"
design = json.loads((ROOT / "district_analysis/design.json").read_text())
source = json.loads((ROOT / "outputs/01_scope/source_hksar_18_district_boundary.json").read_text())
geometries = {f["properties"]["District"]: f["geometry"] for f in source["features"]}
manifest = json.loads((DATA / "input_manifest.json").read_text())
annual = pd.read_csv(DATA / "q1_annual.csv")
endpoints = pd.read_csv(DATA / "q1_endpoints.csv")
checks = []


def path_for(district, suffix):
    variants = [suffix, suffix.replace("WorldCover_2021", "WorldCover2021").replace("S2_10m", "S2_native10m")]
    matches = [r for r in manifest if r["district"] == district and any(r["file"].endswith(v) for v in variants)]
    assert len(matches) == 1
    r = matches[0]
    folder = "district_analysis/data" if r["source"] == "new_earth_engine_download" else "phase2_analysis/work/rasters"
    return ROOT / folder / r["file"]


def check(name, reported, independent):
    checks.append({"check": name, "reported": reported, "independent": independent,
                   "pass_check": bool(np.isclose(reported, independent, rtol=1e-12, atol=1e-12))})


for district in design["districts"]:
    rows = annual[annual.district == district].sort_values("year")
    if rows.empty:
        continue
    with rasterio.open(path_for(district, "WorldCover_2021_10m.tif")) as src:
        wc = src.read(1)
        geometry = geometries[design["districts"][district]["official_name"]]
        inside = rasterize([(transform_geom("EPSG:4326", src.crs, geometry), 1)],
                           out_shape=src.shape, transform=src.transform, fill=0).astype(bool)
        land = inside & np.isin(wc, [10, 20, 30, 40, 50, 60, 70, 90, 95, 100])
    common = land.copy()
    endpoint_values = {}
    for year in rows.year:
        with rasterio.open(path_for(district, f"{year}_S2_10m.tif")) as src:
            value = src.read(5, masked=True).filled(np.nan).astype(float)
        valid = land & np.isfinite(value) & (value >= -1) & (value <= 1)
        common &= valid
        if year in [rows.year.min(), rows.year.max()]:
            endpoint_values[int(year)] = (value, valid)
    for row in rows.itertuples():
        with rasterio.open(path_for(district, f"{row.year}_S2_10m.tif")) as src:
            value = src.read(5, masked=True).filled(np.nan).astype(float)
        check(f"{district}/{row.year}/all_year_common_land_pixels", row.all_year_common_land_pixels, int(common.sum()))
        check(f"{district}/{row.year}/ndvi_mean_all_year_common", row.ndvi_mean_all_year_common, float(value[common].mean()))
    first, last = int(rows.year.min()), int(rows.year.max())
    before, valid_before = endpoint_values[first]
    after, valid_after = endpoint_values[last]
    paired = valid_before & valid_after
    row = endpoints[endpoints.district == district].iloc[0]
    check(f"{district}/first_year", row.first_year, first)
    check(f"{district}/last_year", row.last_year, last)
    check(f"{district}/common_endpoint_land_pixels", row.common_endpoint_land_pixels, int(paired.sum()))
    check(f"{district}/mean_ndvi_change", row.mean_ndvi_change, float((after[paired] - before[paired]).mean()))
    check(f"{district}/mean_change_all_year_common", row.mean_change_all_year_common, float((after[common] - before[common]).mean()))

frame = pd.DataFrame(checks)
frame.to_csv(OUT / "q1_common_support_checks.csv", index=False)
summary = {"status": "PASS" if frame.pass_check.all() else "FAIL", "checks": len(frame),
           "failed": int((~frame.pass_check).sum()), "annual_rows": len(annual), "endpoint_rows": len(endpoints),
           "maximum_absolute_error": float(abs(frame.reported - frame.independent).max()),
           "source_manifest_sha256": hashlib.sha256((DATA / "run_manifest.json").read_bytes()).hexdigest(),
           "scope": "Official district pixel-centre masks; fixed 2021 WorldCover nonwater land; finite NDVI in [-1,1]; independent seven-year and endpoint-only raster intersections."}
(OUT / "q1_common_support_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary, indent=2))
raise SystemExit(0 if summary["failed"] == 0 else 1)
