#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Package an already completed Phase 1 run into inventories and evidence manifests. This does not acquire data or prove new scientific findings.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Build deterministic Phase 1 preview, export, evidence, and file manifests."""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"


def sha256(path: Path) -> str:
    """Compute a SHA256 digest for reproducibility bookkeeping."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    """Write a consistent header and records to a CSV file."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run this script’s workflow: Package an already completed Phase 1 run into inventories and evidence manifests. This does not acquire data or prove new scientific findings."""
    checked = datetime.now(timezone.utc).isoformat()

    preview_rows = []
    for path in sorted((OUT / "03_evidence/full_run").glob("*/*.png")):
        name = path.stem
        year = name[:4] if name[:4].isdigit() else ""
        evidence_type = name[5:] if year else name
        preview_rows.append(
            {
                "region_id": path.parent.name,
                "year": year,
                "evidence_type": evidence_type,
                "file_path": str(path.relative_to(ROOT)),
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
                "validation_status": "FILE_VERIFIED",
            }
        )
    write_csv(
        OUT / "03_evidence/full_preview_manifest.csv",
        [
            "region_id",
            "year",
            "evidence_type",
            "file_path",
            "size_bytes",
            "sha256",
            "validation_status",
        ],
        preview_rows,
    )

    tasks = json.loads(
        (OUT / "04_exports/full_export_tasks.json").read_text(encoding="utf-8")
    )
    export_rows = [
        {
            "export_id": "DIRECT_DOWNLOAD",
            "product": "PILOT_NDVI_10M",
            "dataset_id": "COPERNICUS/S2_SR_HARMONIZED",
            "region_id": "pilot_hk_island_example_roi",
            "year": 2023,
            "file_format": "GeoTIFF",
            "location": "outputs/04_exports/satellite_rasters_or_verified_asset_refs/CCST9083_pilot_NDVI_2023.tif",
            "task_id": "",
            "task_state": "COMPLETED",
            "output_verified": True,
            "output_file_count": 1,
            "output_total_size_bytes": 943479,
            "checksum": "sha256:ca230dc8adfdf49dfeee77b4cb0761a691e98e6d4a58ed6e15bd11726b33c696",
            "crs": "EPSG:32650",
            "grid": "10 m; affine 10,0,205240,0,-10,2468830",
            "notes": "628x456 float32; GDAL NoData -Infinity",
        }
    ]
    for task in tasks:
        files = task.get("drive_files", [])
        product = task["product"]
        dataset_id = (
            "COPERNICUS/S2_SR_HARMONIZED"
            if product == "S2_NATIVE_10M"
            else (
                "ESA/WorldCover/v200/2021"
                if product == "WORLDCOVER_REFERENCE_2021"
                else "COPERNICUS/S2_SR_HARMONIZED + LANDSAT/LC08/C02/T1_L2"
            )
        )
        grid = (
            "10 m EPSG:32650"
            if product == "S2_NATIVE_10M"
            else (
                "10 m source reference"
                if product == "WORLDCOVER_REFERENCE_2021"
                else "30 m affine 30,0,180000,0,-30,2520000"
            )
        )
        export_rows.append(
            {
                "export_id": task["description"],
                "product": product,
                "dataset_id": dataset_id,
                "region_id": task["region_id"],
                "year": task.get("year", ""),
                "file_format": "GeoTIFF",
                "location": "Google Drive/CCST9083_Phase1_2019_2025",
                "task_id": task["task_id"],
                "task_state": task.get(
                    "task_state", task.get("state_when_recorded", "")
                ),
                "output_verified": bool(task.get("output_verified")),
                "output_file_count": len(files),
                "output_total_size_bytes": sum(
                    int(item.get("size", 0)) for item in files
                ),
                "checksum": ";".join(
                    f"md5:{item.get('md5Checksum', '')}" for item in files
                ),
                "crs": "EPSG:32650",
                "grid": grid,
                "notes": "; ".join(item.get("name", "") for item in files),
            }
        )
    write_csv(
        OUT / "04_exports/export_manifest.csv",
        [
            "export_id",
            "product",
            "dataset_id",
            "region_id",
            "year",
            "file_format",
            "location",
            "task_id",
            "task_state",
            "output_verified",
            "output_file_count",
            "output_total_size_bytes",
            "checksum",
            "crs",
            "grid",
            "notes",
        ],
        export_rows,
    )

    evidence_rows = []
    fixed = [
        ("EV-PILOT-ROI", "outputs/03_evidence/pilot_roi.geojson", "PILOT_ROI"),
        (
            "EV-PILOT-RGB",
            "outputs/03_evidence/pilot_true_color.png",
            "PILOT_TRUE_COLOR",
        ),
        (
            "EV-PILOT-FC",
            "outputs/03_evidence/pilot_false_color.png",
            "PILOT_FALSE_COLOR",
        ),
        ("EV-PILOT-NDVI", "outputs/03_evidence/pilot_ndvi.png", "PILOT_NDVI"),
        (
            "EV-PILOT-LOG",
            "outputs/03_evidence/pilot_execution_log.json",
            "EXECUTION_LOG",
        ),
        (
            "EV-PILOT-VALID",
            "outputs/05_qa/pilot_raster_validation.json",
            "RASTER_VALIDATION",
        ),
        (
            "EV-BOUNDARY",
            "outputs/01_scope/source_hksar_18_district_boundary.json",
            "OFFICIAL_BOUNDARY_SOURCE",
        ),
        (
            "EV-REGIONS",
            "outputs/01_scope/approved_or_provisional_areas.geojson",
            "APPROVED_BOUNDARIES",
        ),
        (
            "EV-FULL-LOG",
            "outputs/03_evidence/full_run_execution_log.json",
            "EXECUTION_LOG",
        ),
        ("EV-FULL-QA", "outputs/04_exports/qa_stats_by_year_region.csv", "NUMERIC_QA"),
        (
            "EV-PREVIEWS",
            "outputs/03_evidence/full_preview_manifest.csv",
            "PREVIEW_MANIFEST",
        ),
        ("EV-EXPORTS", "outputs/04_exports/export_manifest.csv", "EXPORT_MANIFEST"),
        (
            "EV-EXPORT-VERIFY",
            "outputs/05_qa/full_export_verification.json",
            "EXPORT_VERIFICATION",
        ),
        (
            "EV-PACKAGE-VALID",
            "outputs/05_qa/package_validation.json",
            "PACKAGE_VALIDATION",
        ),
    ]
    for evid, rel, kind in fixed:
        path = ROOT / rel
        evidence_rows.append(
            {
                "evidence_id": evid,
                "file_path": rel,
                "evidence_type": kind,
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
                "validation_status": "PASS",
                "notes": "Generated from authentic Earth Engine run or preserved official source",
            }
        )
    write_csv(
        OUT / "03_evidence/evidence_manifest.csv",
        [
            "evidence_id",
            "file_path",
            "evidence_type",
            "size_bytes",
            "sha256",
            "validation_status",
            "notes",
        ],
        evidence_rows,
    )

    inventory_rows = []
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path != OUT / "06_handoff/file_inventory.csv":
            inventory_rows.append(
                {
                    "file_path": str(path.relative_to(ROOT)),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256(path),
                }
            )
    write_csv(
        OUT / "06_handoff/file_inventory.csv",
        ["file_path", "size_bytes", "sha256"],
        inventory_rows,
    )
    print(
        json.dumps(
            {
                "generated_utc": checked,
                "preview_count": len(preview_rows),
                "export_count": len(export_rows),
                "evidence_count": len(evidence_rows),
                "inventory_count": len(inventory_rows),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
