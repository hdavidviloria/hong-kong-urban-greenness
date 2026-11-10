#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Independently inspect the small pilot raster, compare it with saved Earth Engine statistics, and fail when checks disagree.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Validate the downloaded pilot GeoTIFF independently of Earth Engine calls."""
import hashlib
import json
from pathlib import Path

import numpy as np
import tifffile

RASTER = Path(
    "outputs/04_exports/satellite_rasters_or_verified_asset_refs/CCST9083_pilot_NDVI_2023.tif"
)
QA = Path("outputs/04_exports/pilot_qa_stats.json")
OUTPUT = Path("outputs/05_qa/pilot_raster_validation.json")
EXPECTED_CRS_CODE = 32650
EXPECTED_TRANSFORM = [
    10.0,
    0.0,
    0.0,
    205240.0,
    0.0,
    -10.0,
    0.0,
    2468830.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    1.0,
]


with tifffile.TiffFile(RASTER) as tif:
    page = tif.pages[0]
    array = page.asarray().astype(np.float64)
    transform = [float(value) for value in page.tags[34264].value]
    nodata = str(page.tags[42113].value)
    geokeys = tuple(page.tags[34735].value)
    width, height = page.imagewidth, page.imagelength

finite = array[np.isfinite(array)]
qa = json.loads(QA.read_text(encoding="utf-8"))["summary"]
sha256 = hashlib.sha256(RASTER.read_bytes()).hexdigest()

# GeoKey directory entries are groups of four after an eight-value header.
projected_cs = None
for offset in range(4, len(geokeys), 4):
    key_id, location, count, value = geokeys[offset : offset + 4]
    if key_id == 3072 and location == 0 and count == 1:
        projected_cs = value

observed = {
    "width": width,
    "height": height,
    "band_count": 1 if array.ndim == 2 else array.shape[-1],
    "finite_pixel_count": int(finite.size),
    "nodata_pixel_count": int(array.size - finite.size),
    "minimum": float(finite.min()),
    "maximum": float(finite.max()),
    "mean": float(finite.mean()),
    "stddev_population": float(finite.std(ddof=0)),
    "model_transform": transform,
    "projected_crs_epsg": projected_cs,
    "gdal_nodata_tag": nodata,
    "size_bytes": RASTER.stat().st_size,
    "sha256": sha256,
}

checks = {
    "crs_epsg_32650": projected_cs == EXPECTED_CRS_CODE,
    "transform_exact": transform == EXPECTED_TRANSFORM,
    "dimensions_628_by_456": (width, height) == (628, 456),
    "finite_count_matches_ee": int(finite.size) == int(qa["NDVI_count"]),
    "min_matches_ee_1e-6": abs(observed["minimum"] - qa["NDVI_min"]) <= 1e-6,
    "max_matches_ee_1e-6": abs(observed["maximum"] - qa["NDVI_max"]) <= 1e-6,
    # The local raster mean weights every finite boundary pixel equally, while
    # reduceRegion area-weights pixels intersecting the polygon boundary.
    "mean_matches_ee_with_boundary_tolerance_1e-3": abs(
        observed["mean"] - qa["NDVI_mean"]
    )
    <= 1e-3,
    "stddev_matches_ee_1e-6": abs(observed["stddev_population"] - qa["NDVI_stdDev"])
    <= 1e-6,
    "nodata_is_negative_infinity": nodata.lower() in {"-inf", "-infinity"},
}

result = {
    "status": "PASS" if all(checks.values()) else "FAIL",
    "raster": str(RASTER),
    "observed": observed,
    "earth_engine_qa_reference": qa,
    "checks": checks,
    "mean_comparison": {
        "absolute_difference": abs(observed["mean"] - qa["NDVI_mean"]),
        "relative_difference_percent": 100
        * abs(observed["mean"] - qa["NDVI_mean"])
        / abs(qa["NDVI_mean"]),
        "explanation": "Local finite-pixel mean is unweighted; Earth Engine reduceRegion area-weights boundary intersections.",
    },
}
OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["status"] == "PASS" else 1)
