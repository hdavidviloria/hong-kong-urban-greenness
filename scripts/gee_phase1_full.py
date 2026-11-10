#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Prepare October–December 2019–2025 Sentinel-2, Landsat 8 and WorldCover products for the original three regions. Batch export is opt-in.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Run CCST9083 Phase 1 for approved regions and 2019-2025 Oct-Dec seasons.

The script queries statistics and previews through the official Earth Engine
Python API. Batch exports are submitted only with --submit-exports.
"""
import argparse
import csv
import datetime as dt
import json
import pathlib
import time
import urllib.request
import urllib.error

import ee

S2_DATASET = "COPERNICUS/S2_SR_HARMONIZED"
L8_DATASET = "LANDSAT/LC08/C02/T1_L2"
WORLDCOVER_DATASET = "ESA/WorldCover/v200"
YEARS = range(2019, 2026)
REGION_IDS = ["hong_kong_island", "sha_tin_district", "yuen_long_district"]
TARGET_CRS = "EPSG:32650"
# Shared 30 m grid for all quantitative Sentinel-2/Landsat comparisons.
GRID_30M_TRANSFORM = [30, 0, 180000, 0, -30, 2520000]
S2_MASKED_SCL = [0, 1, 3, 8, 9, 10, 11]


def write_json(path, value):
    """Write structured provenance or results as readable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def safe_divide(numerator, denominator, name, minimum_denominator):
    """Mask near-zero denominators so invalid spectral ratios are not treated as observations."""
    return (
        numerator.divide(denominator)
        .updateMask(denominator.gt(minimum_denominator))
        .rename(name)
    )


def add_indices(reflectance, prefix):
    """Calculate NDVI, SAVI (L=0.5), EVI and the explicitly defined green/red ratio from reflectance."""
    physical = reflectance.gte(0).And(reflectance.lte(1)).reduce(ee.Reducer.min())
    reflectance = reflectance.updateMask(physical)
    blue = reflectance.select(f"{prefix}_BLUE")
    green = reflectance.select(f"{prefix}_GREEN")
    red = reflectance.select(f"{prefix}_RED")
    nir = reflectance.select(f"{prefix}_NIR")
    ndvi = safe_divide(nir.subtract(red), nir.add(red), f"{prefix}_NDVI", 0.02)
    savi = safe_divide(
        nir.subtract(red).multiply(1.5), nir.add(red).add(0.5), f"{prefix}_SAVI", 0.5
    )
    evi = safe_divide(
        nir.subtract(red).multiply(2.5),
        nir.add(red.multiply(6)).subtract(blue.multiply(7.5)).add(1),
        f"{prefix}_EVI",
        0.1,
    )
    green_red = safe_divide(green, red, f"{prefix}_GREEN_RED_RATIO", 0.01)
    return reflectance.addBands([ndvi, savi, evi, green_red])


def mask_scale_s2(image):
    """Mask unusable Sentinel-2 SCL classes and convert digital numbers to reflectance."""
    scl = image.select("SCL")
    good = ee.Image.constant(1)
    for value in S2_MASKED_SCL:
        good = good.And(scl.neq(value))
    return (
        image.select(
            ["B2", "B3", "B4", "B8"], ["S2_BLUE", "S2_GREEN", "S2_RED", "S2_NIR"]
        )
        .multiply(0.0001)
        .updateMask(good)
    )


def mask_scale_l8(image):
    """Apply Landsat cloud/saturation quality masks and Collection 2 scale and offset."""
    qa = image.select("QA_PIXEL")
    good = ee.Image.constant(1)
    for bit in [0, 1, 2, 3, 4, 5]:
        good = good.And(qa.bitwiseAnd(1 << bit).eq(0))
    good = good.And(image.select("QA_RADSAT").eq(0))
    return (
        image.select(
            ["SR_B2", "SR_B3", "SR_B4", "SR_B5"],
            ["L8_BLUE", "L8_GREEN", "L8_RED", "L8_NIR"],
        )
        .multiply(0.0000275)
        .add(-0.2)
        .updateMask(good)
    )


def collections_and_stacks(region, year):
    """Build the seasonal sensor collections and derived reflectance/index stacks."""
    start = f"{year}-10-01"
    end = f"{year + 1}-01-01"
    s2_raw = ee.ImageCollection(S2_DATASET).filterBounds(region).filterDate(start, end)
    s2_filtered = s2_raw.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30))
    l8_raw = ee.ImageCollection(L8_DATASET).filterBounds(region).filterDate(start, end)
    l8_filtered = l8_raw.filter(ee.Filter.lt("CLOUD_COVER", 30))
    s2_stack = add_indices(s2_filtered.map(mask_scale_s2).median().clip(region), "S2")
    l8_stack = add_indices(l8_filtered.map(mask_scale_l8).median().clip(region), "L8")
    return start, end, s2_raw, s2_filtered, l8_raw, l8_filtered, s2_stack, l8_stack


def reduce_stats(image, prefix, region, scale):
    """Summarize the requested image over the region using the documented resolution."""
    bands = [
        f"{prefix}_NDVI",
        f"{prefix}_SAVI",
        f"{prefix}_EVI",
        f"{prefix}_GREEN_RED_RATIO",
    ]
    reducer = (
        ee.Reducer.mean()
        .combine(ee.Reducer.stdDev(), sharedInputs=True)
        .combine(ee.Reducer.minMax(), sharedInputs=True)
        .combine(ee.Reducer.count(), sharedInputs=True)
    )
    return (
        image.select(bands)
        .reduceRegion(
            reducer,
            region,
            scale,
            crs=TARGET_CRS,
            maxPixels=1_000_000_000,
            tileScale=4,
        )
        .getInfo()
    )


def valid_area_percent(image, band, region, scale):
    """Measure valid-data area relative to the study area; coverage is not accuracy."""
    valid_area = (
        ee.Image.pixelArea()
        .updateMask(image.select(band).mask())
        .reduceRegion(
            ee.Reducer.sum(),
            region,
            scale,
            crs=TARGET_CRS,
            maxPixels=1_000_000_000,
            tileScale=4,
        )
        .get("area")
        .getInfo()
    )
    return 100.0 * valid_area / region.area(maxError=1).getInfo()


def aligned_stack(s2_stack, l8_stack):
    """Put both sensor products on the same explicit 30 m grid with common valid pixels."""
    s2_indices = s2_stack.select(
        ["S2_NDVI", "S2_SAVI", "S2_EVI", "S2_GREEN_RED_RATIO"]
    ).setDefaultProjection(crs=TARGET_CRS, scale=10)
    l8_indices = l8_stack.select(
        ["L8_NDVI", "L8_SAVI", "L8_EVI", "L8_GREEN_RED_RATIO"]
    ).setDefaultProjection(crs=TARGET_CRS, scale=30)
    s2_30 = s2_indices.reduceResolution(ee.Reducer.mean(), maxPixels=1024).reproject(
        crs=TARGET_CRS, crsTransform=GRID_30M_TRANSFORM
    )
    l8_30 = l8_indices.resample("bilinear").reproject(
        crs=TARGET_CRS, crsTransform=GRID_30M_TRANSFORM
    )
    common = (
        s2_30.mask().reduce(ee.Reducer.min()).And(l8_30.mask().reduce(ee.Reducer.min()))
    )
    return s2_30.addBands(l8_30).updateMask(common)


def save_thumb(image, region, path):
    """Save an authentic preview image, keeping preview failure separate from export state."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return
    last_error = None
    for attempt in range(5):
        try:
            url = image.getThumbURL(
                {"region": region, "dimensions": 1000, "format": "png"}
            )
            urllib.request.urlretrieve(url, str(path))
            if path.stat().st_size == 0:
                raise RuntimeError(f"Empty thumbnail: {path}")
            return
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            last_error = exc
            if path.exists():
                path.unlink()
            if attempt < 4:
                time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"Thumbnail failed after 5 attempts: {path}: {last_error}")


def submit_export(image, region, description, folder, scale=None, transform=None):
    """Create and start an Earth Engine Drive export after the caller opts in."""
    kwargs = {
        "image": image.toFloat().unmask(-9999),
        "description": description,
        "folder": folder,
        "fileNamePrefix": description,
        "region": region,
        "crs": TARGET_CRS,
        "maxPixels": 10_000_000_000_000,
        "fileFormat": "GeoTIFF",
        "formatOptions": {"cloudOptimized": True, "noData": -9999},
    }
    if transform:
        kwargs["crsTransform"] = transform
    else:
        kwargs["scale"] = scale
    task = ee.batch.Export.image.toDrive(**kwargs)
    task.start()
    return task


def append_csv(path, row, fieldnames):
    """Append one record while preserving the expected CSV field order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def remove_csv_pair(path, region_id, year):
    """Remove the prior region/year record before replacing a resumed result."""
    if not path.exists():
        return
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames
        rows = [
            row
            for row in reader
            if not (row.get("region_id") == region_id and row.get("year") == str(year))
        ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    """Run this script’s workflow: Prepare October–December 2019–2025 Sentinel-2, Landsat 8 and WorldCover products for the original three regions. Batch export is opt-in."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument(
        "--areas", default="outputs/01_scope/approved_or_provisional_areas.geojson"
    )
    parser.add_argument("--output-root", default="outputs")
    parser.add_argument("--submit-exports", action="store_true")
    parser.add_argument("--drive-folder", default="CCST9083_Phase1_2019_2025")
    parser.add_argument("--skip-previews", action="store_true")
    parser.add_argument("--years", default="2019,2020,2021,2022,2023,2024,2025")
    parser.add_argument("--regions", default=",".join(REGION_IDS))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    ee.Initialize(project=args.project)
    assert ee.Number(1).getInfo() == 1
    selected_years = [int(value) for value in args.years.split(",") if value]
    selected_regions = [value for value in args.regions.split(",") if value]
    if not set(selected_years).issubset(set(YEARS)):
        raise SystemExit(f"Years outside approved range: {selected_years}")
    if not set(selected_regions).issubset(set(REGION_IDS)):
        raise SystemExit(f"Unknown region: {selected_regions}")
    root = pathlib.Path(args.output_root)
    areas = json.loads(pathlib.Path(args.areas).read_text(encoding="utf-8"))
    area_features = {f["properties"]["region_id"]: f for f in areas["features"]}
    missing = set(selected_regions) - set(area_features)
    if missing:
        raise SystemExit(f"Missing approved regions: {sorted(missing)}")

    stats_path = root / "04_exports" / "qa_stats_by_year_region.csv"
    tasks_path = root / "04_exports" / "full_export_tasks.json"
    run_log_path = root / "03_evidence" / "full_run_execution_log.json"
    if not args.resume:
        for path in [stats_path, tasks_path, run_log_path]:
            if path.exists():
                path.unlink()

    fieldnames = [
        "region_id",
        "year",
        "start_inclusive",
        "end_exclusive",
        "s2_raw_scenes",
        "s2_filtered_scenes",
        "s2_unique_dates",
        "l8_raw_scenes",
        "l8_filtered_scenes",
        "l8_unique_dates",
        "s2_valid_area_percent",
        "l8_valid_area_percent",
        "aligned_ndvi_correlation",
    ]
    for prefix in ["S2", "L8"]:
        for index in ["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]:
            for metric in ["mean", "stdDev", "min", "max", "count"]:
                fieldnames.append(f"{prefix}_{index}_{metric}")

    new_run_log = {
        "status": "RUNNING",
        "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "project_id": args.project,
        "years": selected_years,
        "regions": selected_regions,
        "datasets": [S2_DATASET, L8_DATASET, WORLDCOVER_DATASET],
        "common_30m_grid": {"crs": TARGET_CRS, "transform": GRID_30M_TRANSFORM},
        "s2_masked_scl": S2_MASKED_SCL,
        "l8_qa_pixel_masked_bits": [0, 1, 2, 3, 4, 5],
        "l8_qarsat_requirement": 0,
        "reflectance_valid_range_inclusive": [0, 1],
        "index_denominator_thresholds": {
            "NDVI_NIR_plus_RED_gt": 0.02,
            "SAVI_NIR_plus_RED_plus_0_5_gt": 0.5,
            "EVI_denominator_gt": 0.1,
            "GREEN_RED_RATIO_RED_gt": 0.01,
        },
        "items": [],
    }
    if args.resume and run_log_path.exists():
        run_log = json.loads(run_log_path.read_text(encoding="utf-8"))
        run_log["status"] = "RUNNING_RESUMED"
        run_log["resumed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    else:
        run_log = new_run_log
    export_tasks = (
        json.loads(tasks_path.read_text(encoding="utf-8"))
        if args.resume and tasks_path.exists()
        else []
    )
    completed_pairs = {
        (item["region_id"], int(item["year"]))
        for item in run_log.get("items", [])
        if item.get("status", "").startswith("QUERIED_PREVIEWED")
    }
    write_json(run_log_path, run_log)

    for region_id in selected_regions:
        feature = area_features[region_id]
        if not str(feature["properties"].get("approval_status", "")).startswith(
            "APPROVED"
        ):
            raise SystemExit(f"Region is not approved: {region_id}")
        region = ee.Geometry(feature["geometry"], proj="EPSG:4326", geodesic=False)
        for year in selected_years:
            if (region_id, year) in completed_pairs:
                print(f"SKIP completed {region_id} {year}", flush=True)
                continue
            print(f"START {region_id} {year}", flush=True)
            if args.resume:
                remove_csv_pair(stats_path, region_id, year)
            (
                start,
                end,
                s2_raw,
                s2_filtered,
                l8_raw,
                l8_filtered,
                s2_stack,
                l8_stack,
            ) = collections_and_stacks(region, year)
            counts = {
                "s2_raw_scenes": s2_raw.size().getInfo(),
                "s2_filtered_scenes": s2_filtered.size().getInfo(),
                "l8_raw_scenes": l8_raw.size().getInfo(),
                "l8_filtered_scenes": l8_filtered.size().getInfo(),
            }
            if counts["s2_filtered_scenes"] == 0 or counts["l8_filtered_scenes"] == 0:
                raise RuntimeError(
                    f"No filtered imagery for {region_id} {year}: {counts}"
                )
            s2_times = s2_filtered.aggregate_array("system:time_start").getInfo()
            l8_times = l8_filtered.aggregate_array("system:time_start").getInfo()
            unique_dates = lambda values: len(
                {
                    dt.datetime.fromtimestamp(value / 1000, tz=dt.timezone.utc)
                    .date()
                    .isoformat()
                    for value in values
                }
            )
            row = {
                "region_id": region_id,
                "year": year,
                "start_inclusive": start,
                "end_exclusive": end,
                **counts,
                "s2_unique_dates": unique_dates(s2_times),
                "l8_unique_dates": unique_dates(l8_times),
                "s2_valid_area_percent": valid_area_percent(
                    s2_stack, "S2_NDVI", region, 10
                ),
                "l8_valid_area_percent": valid_area_percent(
                    l8_stack, "L8_NDVI", region, 30
                ),
            }
            row.update(reduce_stats(s2_stack, "S2", region, 10))
            row.update(reduce_stats(l8_stack, "L8", region, 30))
            aligned = aligned_stack(s2_stack, l8_stack)
            correlation = (
                aligned.select(["S2_NDVI", "L8_NDVI"])
                .reduceRegion(
                    ee.Reducer.pearsonsCorrelation(),
                    region,
                    crs=TARGET_CRS,
                    crsTransform=GRID_30M_TRANSFORM,
                    maxPixels=1_000_000_000,
                    tileScale=4,
                )
                .getInfo()
            )
            row["aligned_ndvi_correlation"] = correlation.get("correlation")
            append_csv(stats_path, row, fieldnames)

            preview_paths = []
            if not args.skip_previews:
                preview_dir = root / "03_evidence" / "full_run" / region_id
                previews = {
                    f"{year}_s2_true_color.png": s2_stack.visualize(
                        bands=["S2_RED", "S2_GREEN", "S2_BLUE"], min=0, max=0.3
                    ),
                    f"{year}_s2_false_color.png": s2_stack.visualize(
                        bands=["S2_NIR", "S2_RED", "S2_GREEN"], min=0, max=0.4
                    ),
                    f"{year}_s2_ndvi.png": s2_stack.select("S2_NDVI").visualize(
                        min=-0.2,
                        max=0.85,
                        palette=["704214", "f2de61", "75bd64", "146b32"],
                    ),
                    f"{year}_l8_false_color.png": l8_stack.visualize(
                        bands=["L8_NIR", "L8_RED", "L8_GREEN"], min=0, max=0.4
                    ),
                }
                for filename, image in previews.items():
                    path = preview_dir / filename
                    save_thumb(image, region, path)
                    preview_paths.append(str(path))

            submitted = []
            if args.submit_exports:
                s2_description = f"CCST9083_{region_id}_{year}_S2_10m"
                aligned_description = f"CCST9083_{region_id}_{year}_S2_L8_aligned_30m"
                s2_task = submit_export(
                    s2_stack.clip(region),
                    region,
                    s2_description,
                    args.drive_folder,
                    scale=10,
                )
                aligned_task = submit_export(
                    aligned.clip(region),
                    region,
                    aligned_description,
                    args.drive_folder,
                    transform=GRID_30M_TRANSFORM,
                )
                for product, description, task in [
                    ("S2_NATIVE_10M", s2_description, s2_task),
                    ("S2_L8_ALIGNED_30M", aligned_description, aligned_task),
                ]:
                    record = {
                        "product": product,
                        "region_id": region_id,
                        "year": year,
                        "description": description,
                        "task_id": task.id,
                        "state_when_recorded": task.status().get("state"),
                        "drive_folder": args.drive_folder,
                        "output_verified": False,
                    }
                    export_tasks.append(record)
                    submitted.append(record)
                write_json(tasks_path, export_tasks)

            run_log["items"].append(
                {
                    "region_id": region_id,
                    "year": year,
                    "counts": counts,
                    "previews": preview_paths,
                    "exports": submitted,
                    "status": (
                        "QUERIED_PREVIEWED_EXPORTS_SUBMITTED"
                        if args.submit_exports
                        else "QUERIED_PREVIEWED"
                    ),
                }
            )
            write_json(run_log_path, run_log)
            print(f"DONE {region_id} {year}", flush=True)
            time.sleep(0.2)

        # One WorldCover reference preview/export per approved region.
        worldcover = (
            ee.ImageCollection(WORLDCOVER_DATASET).first().select("Map").clip(region)
        )
        if not args.skip_previews:
            wc_path = (
                root
                / "03_evidence"
                / "full_run"
                / region_id
                / "worldcover_2021_reference.png"
            )
            save_thumb(worldcover.visualize(min=10, max=100), region, wc_path)
        worldcover_already_submitted = any(
            task.get("product") == "WORLDCOVER_REFERENCE_2021"
            and task.get("region_id") == region_id
            for task in export_tasks
        )
        if args.submit_exports and not worldcover_already_submitted:
            description = f"CCST9083_{region_id}_WorldCover_2021_10m"
            task = submit_export(
                worldcover, region, description, args.drive_folder, scale=10
            )
            export_tasks.append(
                {
                    "product": "WORLDCOVER_REFERENCE_2021",
                    "region_id": region_id,
                    "year": 2021,
                    "description": description,
                    "task_id": task.id,
                    "state_when_recorded": task.status().get("state"),
                    "drive_folder": args.drive_folder,
                    "output_verified": False,
                }
            )
            write_json(tasks_path, export_tasks)

    run_log["status"] = (
        "COMPLETED_EXPORTS_SUBMITTED"
        if args.submit_exports
        else "COMPLETED_NO_EXPORT_SUBMISSION"
    )
    run_log["completed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    write_json(run_log_path, run_log)
    print(
        f"FULL RUN COMPLETE: {len(run_log['items'])} region-year items; {len(export_tasks)} tasks",
        flush=True,
    )


if __name__ == "__main__":
    main()
