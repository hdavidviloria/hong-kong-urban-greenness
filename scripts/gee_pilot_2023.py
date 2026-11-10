#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Authenticate when explicitly requested, build the 2023 pilot composite, and save real previews, statistics and a small raster. Drive export is opt-in.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""CCST9083 Sentinel-2 2023 pilot via the official Earth Engine Python API.

This is a reproducible starter, not evidence that the pilot has run. It does
not submit a Drive export unless --submit-export is explicitly provided.
Requires legitimate Earth Engine access, authorized Google credentials and an
EE-enabled Cloud project. Run: python gee_pilot_2023.py --help
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import pathlib
import platform
import sys
import urllib.request

try:
    import ee
except ImportError:
    sys.exit("Install the Python Earth Engine API: pip install earthengine-api")

ROI_BBOX = [114.14, 22.26, 114.20, 22.30]  # proposal's EXAMPLE rectangle
START = "2023-10-01"
END_EXCLUSIVE = "2024-01-01"
DATASET = "COPERNICUS/S2_SR_HARMONIZED"


def write_json(path, obj):
    """Write structured provenance or results as readable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")


def mask_scale_s2(image):
    """Mask unusable Sentinel-2 SCL classes and convert digital numbers to reflectance."""
    scl = image.select("SCL")
    good = (
        scl.neq(0)
        .And(scl.neq(1))
        .And(scl.neq(3))
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )
    return (
        image.select(["B2", "B3", "B4", "B8"])
        .multiply(0.0001)
        .updateMask(good)
        .copyProperties(image, ["system:time_start", "CLOUDY_PIXEL_PERCENTAGE"])
    )


def sha256_file(path):
    """Compute a SHA256 digest to identify the exact input or output bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_thumbnail(image, region, output_path):
    """Download an *actual Earth Engine-generated* PNG, not a mock screenshot."""
    url = image.getThumbURL({"region": region, "dimensions": 900, "format": "png"})
    urllib.request.urlretrieve(url, str(output_path))
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Thumbnail was not saved: {output_path}")


def save_geotiff(image, region, output_path):
    """Download the small pilot raster directly from EE and verify it is TIFF."""
    url = image.getDownloadURL(
        {
            "region": region,
            "scale": 10,
            "crs": "EPSG:32650",
            "format": "GEO_TIFF",
        }
    )
    urllib.request.urlretrieve(url, str(output_path))
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"GeoTIFF was not saved: {output_path}")
    if output_path.read_bytes()[:4] not in (b"II*\x00", b"MM\x00*"):
        raise RuntimeError(
            f"Downloaded file does not have a TIFF header: {output_path}"
        )


def main():
    """Run this script’s workflow: Authenticate when explicitly requested, build the 2023 pilot composite, and save real previews, statistics and a small raster. Drive export is opt-in."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", required=True, help="Authorized Earth Engine Cloud project ID"
    )
    parser.add_argument("--output-root", default="outputs", help="Output directory")
    parser.add_argument(
        "--authenticate",
        action="store_true",
        help="Start interactive approved EE login",
    )
    parser.add_argument(
        "--skip-local-geotiff",
        action="store_true",
        help="Skip the default small direct GeoTIFF download",
    )
    parser.add_argument(
        "--submit-export", action="store_true", help="Submit Drive GeoTIFF NDVI export"
    )
    parser.add_argument(
        "--drive-folder", default="CCST9083", help="Authorized Drive export folder"
    )
    args = parser.parse_args()

    root = pathlib.Path(args.output_root)
    evidence = root / "03_evidence"
    exports = root / "04_exports"
    evidence.mkdir(parents=True, exist_ok=True)
    exports.mkdir(parents=True, exist_ok=True)

    if args.authenticate:
        ee.Authenticate()
    try:
        ee.Initialize(project=args.project)
        assert ee.Number(1).getInfo() == 1
    except Exception as exc:
        sys.exit(
            f"Earth Engine auth/project error: {exc}\nTry --authenticate and verify the enabled Cloud project."
        )

    region = ee.Geometry.Rectangle(ROI_BBOX)
    raw = (
        ee.ImageCollection(DATASET)
        .filterBounds(region)
        .filterDate(START, END_EXCLUSIVE)
    )
    filtered = raw.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30))
    counts = {
        "raw_scenes": raw.size().getInfo(),
        "cloud_filtered_scenes": filtered.size().getInfo(),
    }
    if counts["cloud_filtered_scenes"] == 0:
        sys.exit(f"No suitable scenes: {counts}. Do not fabricate a composite.")

    composite = filtered.map(mask_scale_s2).median().clip(region)
    denominator = composite.select("B8").add(composite.select("B4"))
    ndvi = (
        composite.select("B8")
        .subtract(composite.select("B4"))
        .divide(denominator)
        .updateMask(denominator.abs().gt(1e-6))
        .rename("NDVI")
    )
    qa = ndvi.reduceRegion(
        reducer=(
            ee.Reducer.mean()
            .combine(reducer2=ee.Reducer.minMax(), sharedInputs=True)
            .combine(reducer2=ee.Reducer.stdDev(), sharedInputs=True)
            .combine(reducer2=ee.Reducer.count(), sharedInputs=True)
        ),
        geometry=region,
        scale=10,
        crs="EPSG:32650",
        maxPixels=100000000,
        bestEffort=False,
    ).getInfo()
    if not qa or not qa.get("NDVI_count"):
        sys.exit(f"No valid pixels after masking: {qa}. Mark pilot BLOCKED/PARTIAL.")
    # Derive binary valid and total bands from the same image and reduce them
    # together. This avoids boundary-weighting/grid differences between two
    # separate count reducers.
    valid = ndvi.mask().unmask(0, sameFootprint=False).gt(0).rename("valid")
    coverage = valid.addBands(valid.multiply(0).add(1).rename("total"))
    coverage_stats = coverage.reduceRegion(
        ee.Reducer.sum(), region, 10, crs="EPSG:32650", maxPixels=100000000
    ).getInfo()
    qa["NDVI_valid_pixel_equivalents"] = coverage_stats["valid"]
    qa["ROI_nominal_10m_pixel_equivalents"] = coverage_stats["total"]
    qa["valid_pixel_percent"] = (
        100.0 * coverage_stats["valid"] / coverage_stats["total"]
    )
    scene_inventory = filtered.aggregate_array("system:index").getInfo()

    # These are authentic visualizations generated by EE from its imagery.
    renderings = {
        "pilot_true_color.png": composite.visualize(
            bands=["B4", "B3", "B2"], min=0.0, max=0.3
        ),
        "pilot_false_color.png": composite.visualize(
            bands=["B8", "B4", "B3"], min=0.0, max=0.4
        ),
        "pilot_ndvi.png": ndvi.visualize(
            min=-0.2, max=0.85, palette=["704214", "f2de61", "75bd64", "146b32"]
        ),
    }
    generated = []
    for filename, vis in renderings.items():
        dest = evidence / filename
        save_thumbnail(vis, region, dest)
        generated.append(str(dest))

    now_utc = dt.datetime.now(dt.timezone.utc).isoformat()
    stats = {
        "status": "PILOT_QUERIED_AND_PREVIEWS_SAVED",
        "timestamp_utc": now_utc,
        "project_id": args.project,
        "dataset_id": DATASET,
        "roi_bbox_lon_lat": ROI_BBOX,
        "roi_role": "TEST_RECTANGLE_NOT_APPROVED_DISTRICT_BOUNDARY",
        "start_inclusive": START,
        "end_exclusive": END_EXCLUSIVE,
        "scene_cloud_threshold_percent_lt": 30,
        "scl_classes_masked": [0, 1, 3, 8, 9, 10, 11],
        "scl_class_7": "retained; requires visual QA",
        "reflectance_scaling": "DN * 0.0001",
        "composite_method": "median of masked, scaled reflectances",
        "ndvi_method": "(median_B8 - median_B4) / (median_B8 + median_B4)",
        "qa_scale_m": 10,
        "scene_counts": counts,
        "summary": qa,
        "png_evidence": generated,
        "caveat": "QA stats and thumbnails are not a validated final study; reviewer check still required",
    }
    write_json(exports / "pilot_qa_stats.json", stats)
    with (exports / "pilot_qa_stats.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "dataset",
                "year",
                "region_id",
                "scenes_raw",
                "scenes_filtered",
                "ndvi_mean",
                "valid_pixel_count",
            ]
        )
        writer.writerow(
            [
                DATASET,
                2023,
                "pilot_hk_island_example_roi",
                counts["raw_scenes"],
                counts["cloud_filtered_scenes"],
                qa.get("NDVI_mean"),
                qa.get("NDVI_count"),
            ]
        )
    write_json(
        evidence / "pilot_roi.geojson",
        {
            "type": "Feature",
            "properties": {
                "region_id": "pilot_hk_island_example_roi",
                "approval_status": "PILOT_ONLY",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [ROI_BBOX[0], ROI_BBOX[1]],
                        [ROI_BBOX[2], ROI_BBOX[1]],
                        [ROI_BBOX[2], ROI_BBOX[3]],
                        [ROI_BBOX[0], ROI_BBOX[3]],
                        [ROI_BBOX[0], ROI_BBOX[1]],
                    ]
                ],
            },
        },
    )

    # A location-neutral overview of the exact rectangle; it contains no
    # invented basemap and is paired with the authoritative GeoJSON above.
    roi_preview = (
        ee.Image()
        .byte()
        .paint(region, 1, 3)
        .visualize(min=0, max=1, palette=["ffffff", "d7191c"])
    )
    save_thumbnail(
        roi_preview, region.buffer(1500).bounds(), evidence / "pilot_roi.png"
    )

    local_export = None
    if not args.skip_local_geotiff:
        geotiff = (
            exports
            / "satellite_rasters_or_verified_asset_refs"
            / "CCST9083_pilot_NDVI_2023.tif"
        )
        geotiff.parent.mkdir(parents=True, exist_ok=True)
        save_geotiff(ndvi.toFloat(), region, geotiff)
        local_export = {
            "path": str(geotiff),
            "size_bytes": geotiff.stat().st_size,
            "sha256": sha256_file(geotiff),
            "crs": "EPSG:32650",
            "scale_m": 10,
            "verified_tiff_header": True,
        }

    if args.submit_export:
        task = ee.batch.Export.image.toDrive(
            image=ndvi.toFloat(),
            description="CCST9083_pilot_NDVI_2023",
            folder=args.drive_folder,
            fileNamePrefix="CCST9083_pilot_NDVI_2023",
            region=region,
            scale=10,
            maxPixels=1e9,
            fileFormat="GeoTIFF",
        )
        task.start()
        write_json(
            exports / "pilot_export_task.json",
            {
                "status_when_saved": task.status(),
                "task_id": task.id,
                "destination": f"Google Drive folder: {args.drive_folder}",
                "verified_file_exists": False,
                "IMPORTANT": "A started/completed EE task does not alone verify that the output file is accessible. Check Drive and update status.",
            },
        )
        print(
            f"Submitted Drive task: {task.id}. Verify completion and file separately."
        )
    else:
        write_json(
            exports / "pilot_export_task.json",
            {
                "state": "DRIVE_NOT_SUBMITTED",
                "reason": "Drive batch export requires explicit --submit-export flag",
                "local_direct_export": local_export,
                "verified_file_exists": bool(local_export),
            },
        )
        print(
            "No Drive batch export submitted. The default local GeoTIFF was handled separately."
        )

    execution_log = {
        "status": "COMPLETED" if local_export else "PARTIAL_NO_RASTER",
        "timestamp_utc": now_utc,
        "python": sys.version,
        "platform": platform.platform(),
        "earthengine_api_version": ee.__version__,
        "project_id": args.project,
        "dataset_id": DATASET,
        "date_window": {"start_inclusive": START, "end_exclusive": END_EXCLUSIVE},
        "roi_bbox_lon_lat": ROI_BBOX,
        "scene_counts": counts,
        "filtered_scene_ids": scene_inventory,
        "mask": {"SCL_excluded": [0, 1, 3, 8, 9, 10, 11], "SCL_7": "retained"},
        "local_geotiff": local_export,
    }
    write_json(evidence / "pilot_execution_log.json", execution_log)

    print("Pilot API queries and visualization downloads completed.")
    print("Valid-pixel QA:", qa)
    print("Outputs:", str(root))


if __name__ == "__main__":
    main()
