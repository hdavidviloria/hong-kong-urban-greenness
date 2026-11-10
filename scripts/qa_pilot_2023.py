#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Compare pilot masking choices, especially Sentinel-2 SCL class 7. This performs authenticated Earth Engine requests.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Focused reproducibility and SCL-7 sensitivity check for the 2023 pilot."""
import argparse
import json
import pathlib

import ee

ROI_BBOX = [114.14, 22.26, 114.20, 22.30]
DATASET = "COPERNICUS/S2_SR_HARMONIZED"


def mask_scale(image, exclude_scl7):
    """Apply the chosen pilot SCL exclusions and convert reflectance units."""
    scl = image.select("SCL")
    excluded = [0, 1, 3, 8, 9, 10, 11] + ([7] if exclude_scl7 else [])
    good = ee.Image.constant(1)
    for value in excluded:
        good = good.And(scl.neq(value))
    return image.select(["B2", "B3", "B4", "B8"]).multiply(0.0001).updateMask(good)


def ndvi_stats(collection, roi, exclude_scl7):
    """Calculate masked pilot NDVI statistics for a specified masking policy."""
    composite = (
        collection.map(lambda image: mask_scale(image, exclude_scl7)).median().clip(roi)
    )
    denominator = composite.select("B8").add(composite.select("B4"))
    ndvi = (
        composite.select("B8")
        .subtract(composite.select("B4"))
        .divide(denominator)
        .updateMask(denominator.abs().gt(1e-6))
        .rename("NDVI")
    )
    return ndvi.reduceRegion(
        ee.Reducer.mean().combine(ee.Reducer.stdDev(), sharedInputs=True),
        roi,
        10,
        crs="EPSG:32650",
        maxPixels=100000000,
    ).getInfo()


def main():
    """Run this script’s workflow: Compare pilot masking choices, especially Sentinel-2 SCL class 7. This performs authenticated Earth Engine requests."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", default="outputs/05_qa/pilot_scl7_sensitivity.json")
    args = parser.parse_args()
    ee.Initialize(project=args.project)
    roi = ee.Geometry.Rectangle(ROI_BBOX)
    raw = (
        ee.ImageCollection(DATASET)
        .filterBounds(roi)
        .filterDate("2023-10-01", "2024-01-01")
    )
    filtered = raw.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30))
    times = filtered.aggregate_array("system:time_start").getInfo()
    indexes = filtered.aggregate_array("system:index").getInfo()
    retained = ndvi_stats(filtered, roi, False)
    excluded = ndvi_stats(filtered, roi, True)
    result = {
        "dataset_id": DATASET,
        "raw_tile_scenes": raw.size().getInfo(),
        "filtered_tile_scenes": filtered.size().getInfo(),
        "unique_filtered_acquisition_times": len(set(times)),
        "unique_filtered_acquisition_dates_from_index": len(
            {index[:8] for index in indexes}
        ),
        "scl7_retained": retained,
        "scl7_excluded": excluded,
        "mean_absolute_difference": abs(retained["NDVI_mean"] - excluded["NDVI_mean"]),
        "relative_mean_difference_percent": 100
        * abs(retained["NDVI_mean"] - excluded["NDVI_mean"])
        / abs(retained["NDVI_mean"]),
        "interpretation_rule": "Report sensitivity only; do not choose a mask solely from this scalar comparison. Visual QA is also required.",
    }
    path = pathlib.Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
