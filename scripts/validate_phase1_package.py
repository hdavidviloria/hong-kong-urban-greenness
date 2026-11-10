#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Check the expected Phase 1 package and report missing or inconsistent files. The slim public snapshot intentionally lacks raw inputs.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Fail unless the Phase 1 handoff package is structurally complete and verified."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGIONS = {"hong_kong_island", "sha_tin_district", "yuen_long_district"}
YEARS = set(range(2019, 2026))


def main() -> int:
    """Run this script’s workflow: Check the expected Phase 1 package and report missing or inconsistent files. The slim public snapshot intentionally lacks raw inputs."""
    errors: list[str] = []

    qa = list(
        csv.DictReader((ROOT / "outputs/04_exports/qa_stats_by_year_region.csv").open())
    )
    actual_cells = {(row["region_id"], int(row["year"])) for row in qa}
    expected_cells = {(region, year) for region in REGIONS for year in YEARS}
    if actual_cells != expected_cells or len(qa) != 21:
        errors.append("QA region/year matrix is not exactly 3 x 7")

    for row in qa:
        for field in ("s2_filtered_scenes", "l8_filtered_scenes"):
            if int(row[field]) <= 0:
                errors.append(
                    f"No filtered scenes: {row['region_id']} {row['year']} {field}"
                )
        for field in ("s2_valid_area_percent", "l8_valid_area_percent"):
            value = float(row[field])
            if not (0 < value <= 100):
                errors.append(
                    f"Invalid coverage: {row['region_id']} {row['year']} {field}={value}"
                )

    areas = json.loads(
        (ROOT / "outputs/01_scope/approved_or_provisional_areas.geojson").read_text()
    )
    full_features = [
        item
        for item in areas["features"]
        if item["properties"].get("region_id") in REGIONS
    ]
    if {item["properties"].get("region_id") for item in full_features} != REGIONS:
        errors.append("Approved boundary file does not contain all three regions")
    if any(
        item["properties"].get("approval_status")
        != "IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE"
        for item in full_features
    ):
        errors.append("One or more full-run regions are not marked approved")

    tasks = json.loads((ROOT / "outputs/04_exports/full_export_tasks.json").read_text())
    if len(tasks) != 45:
        errors.append(f"Expected 45 export tasks, found {len(tasks)}")
    if any(task.get("task_state") != "COMPLETED" for task in tasks):
        errors.append("Not all export tasks are COMPLETED")
    if any(
        not task.get("output_verified") or not task.get("drive_files") for task in tasks
    ):
        errors.append("Not all export tasks have verified Drive files")

    verification = json.loads(
        (ROOT / "outputs/05_qa/full_export_verification.json").read_text()
    )
    if not verification.get("all_tasks_completed") or not verification.get(
        "all_outputs_verified"
    ):
        errors.append("Final export verifier has not passed")

    previews = list(
        csv.DictReader((ROOT / "outputs/03_evidence/full_preview_manifest.csv").open())
    )
    if len(previews) != 87:
        errors.append(f"Expected 87 preview images, found {len(previews)}")
    for row in previews:
        path = ROOT / row["file_path"]
        if not path.is_file() or path.stat().st_size != int(row["size_bytes"]):
            errors.append(f"Preview missing or size mismatch: {row['file_path']}")

    pilot = json.loads(
        (ROOT / "outputs/05_qa/pilot_raster_validation.json").read_text()
    )
    if pilot.get("status") != "PASS":
        errors.append("Pilot raster validation did not pass")

    result = {
        "status": "PASS" if not errors else "FAIL",
        "qa_cells": len(actual_cells),
        "export_tasks": len(tasks),
        "preview_images": len(previews),
        "errors": errors,
    }
    (ROOT / "outputs/05_qa/package_validation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
