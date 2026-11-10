#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Independently check temporal summaries against staged rasters, keeping endpoint comparison and annual coverage distinct.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Independent recomputation and artifact checks for the Phase 2 Q1 bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom


REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
CHECK_CELLS = (
    ("hong_kong_island", 2024),
    ("sha_tin_district", 2020),
    ("yuen_long_district", 2025),
)


def sha256(path: Path) -> str:
    """Compute a SHA256 digest for reproducibility bookkeeping."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fixed_land(
    wc_path: Path, s2: rasterio.io.DatasetReader, geometry: dict
) -> np.ndarray:
    """Construct the fixed boundary and water-excluded mask used in verification."""
    with rasterio.open(wc_path) as wc:
        if (wc.width, wc.height, wc.crs) != (s2.width, s2.height, s2.crs):
            raise AssertionError(
                "WorldCover/Sentinel grid mismatch in independent verifier"
            )
        for name in ("a", "b", "c", "d", "e", "f"):
            if abs(getattr(wc.transform, name) - getattr(s2.transform, name)) > 1e-9:
                raise AssertionError("WorldCover/Sentinel affine mismatch")
        w = wc.read(1, masked=True)
    projected = transform_geom("EPSG:4326", s2.crs, geometry)
    inside = geometry_mask(
        [projected],
        out_shape=(s2.height, s2.width),
        transform=s2.transform,
        invert=True,
        all_touched=False,
    )
    return (
        inside
        & ~np.ma.getmaskarray(w)
        & np.isfinite(w.data)
        & (w.data != 0)
        & (w.data != 80)
    )


def ndvi(src: rasterio.io.DatasetReader) -> np.ma.MaskedArray:
    """Read the intended NDVI band for the independent check."""
    descriptions = list(src.descriptions)
    if descriptions.count("S2_NDVI") != 1:
        raise AssertionError(f"Unexpected band descriptions: {descriptions}")
    return src.read(descriptions.index("S2_NDVI") + 1, masked=True)


def main() -> None:
    """Run this script’s workflow: Independently check temporal summaries against staged rasters, keeping endpoint comparison and annual coverage distinct."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--raster-dir", type=Path, required=True)
    ap.add_argument("--boundaries", type=Path, required=True)
    ap.add_argument("--results-dir", type=Path, required=True)
    args = ap.parse_args()

    features = json.loads(args.boundaries.read_text())["features"]
    geometries = {f["properties"]["region_id"]: f["geometry"] for f in features}
    summary = pd.read_csv(args.results_dir / "rq1_annual_summary.csv")
    endpoint = pd.read_csv(args.results_dir / "rq1_endpoint_common_valid.csv")
    checks: list[dict] = []

    expected = {(r, y) for r in REGIONS for y in range(2019, 2026)}
    actual = set(zip(summary.region, summary.year.astype(int)))
    checks.append(
        {
            "check": "complete_3x7_grid",
            "pass": actual == expected and len(summary) == 21,
        }
    )

    for region, year in CHECK_CELLS:
        s2_path = args.raster_dir / f"CCST9083_{region}_{year}_S2_10m.tif"
        wc_path = args.raster_dir / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(s2_path) as src:
            land = fixed_land(wc_path, src, geometries[region])
            a = ndvi(src)
            raw = a.filled(np.nan)
            valid = land & ~np.ma.getmaskarray(a) & np.isfinite(raw)
            vals = raw[valid].astype(np.float64)
        recorded = summary[(summary.region == region) & (summary.year == year)].iloc[0]
        count_ok = int(valid.sum()) == int(recorded.valid_pixel_count)
        mean_delta = abs(float(vals.mean()) - float(recorded["mean"]))
        median_delta = abs(float(np.median(vals)) - float(recorded["median"]))
        checks.append(
            {
                "check": f"annual_recompute_{region}_{year}",
                "pass": count_ok and mean_delta < 1e-12 and median_delta < 1e-12,
                "recomputed_count": int(valid.sum()),
                "mean_absolute_difference": mean_delta,
                "median_absolute_difference": median_delta,
            }
        )

    for region in REGIONS:
        p19 = args.raster_dir / f"CCST9083_{region}_2019_S2_10m.tif"
        p25 = args.raster_dir / f"CCST9083_{region}_2025_S2_10m.tif"
        wc_path = args.raster_dir / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(p19) as a, rasterio.open(p25) as b:
            land = fixed_land(wc_path, a, geometries[region])
            x, y = ndvi(a), ndvi(b)
            xr, yr = x.filled(np.nan), y.filled(np.nan)
            common = (
                land
                & ~np.ma.getmaskarray(x)
                & ~np.ma.getmaskarray(y)
                & np.isfinite(xr)
                & np.isfinite(yr)
            )
            d = (yr[common] - xr[common]).astype(np.float64)
        recorded = endpoint[endpoint.region == region].iloc[0]
        change_path = args.results_dir / recorded.change_raster
        with rasterio.open(change_path) as change:
            z = change.read(1, masked=True)
            file_vals = z.compressed().astype(np.float64)
            artifact_ok = (
                change.crs.to_string() == "EPSG:32650"
                and change.count == 1
                and int(file_vals.size) == int(common.sum())
                and abs(float(file_vals.mean()) - float(d.mean())) < 1e-7
            )
        checks.append(
            {
                "check": f"endpoint_and_change_raster_{region}",
                "pass": (
                    int(common.sum()) == int(recorded.common_valid_pixel_count)
                    and abs(float(d.mean()) - float(recorded.mean_ndvi_change_common))
                    < 1e-12
                    and abs(
                        float(np.median(d)) - float(recorded.median_ndvi_change_common)
                    )
                    < 1e-12
                    and artifact_ok
                ),
                "recomputed_common_count": int(common.sum()),
                "mean_absolute_difference": abs(
                    float(d.mean()) - float(recorded.mean_ndvi_change_common)
                ),
                "change_artifact_sha256": sha256(change_path),
            }
        )

    for name in ("rq1_trends.png", "rq1_change_map.png", "rq1_findings.md"):
        path = args.results_dir / name
        checks.append(
            {
                "check": f"artifact_{name}",
                "pass": path.is_file() and path.stat().st_size > 1000,
                "bytes": path.stat().st_size if path.exists() else 0,
                "sha256": sha256(path) if path.exists() else None,
            }
        )

    report = {
        "status": "PASS" if all(c["pass"] for c in checks) else "FAIL",
        "independence": "Separate verifier implementation; does not import rq1_analysis.py",
        "checks": checks,
    }
    (args.results_dir / "rq1_validation.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    if report["status"] != "PASS":
        raise SystemExit("Q1 verification failed")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
