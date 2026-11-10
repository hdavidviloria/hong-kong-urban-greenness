#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Update the coverage ledger from recorded Phase 1 QA. Run only in a complete working data package.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Regenerate the coverage plan from actual Phase 1 QA rows."""
import csv
import json
from pathlib import Path

INPUT = Path("outputs/04_exports/qa_stats_by_year_region.csv")
OUTPUT = Path("outputs/01_scope/coverage_plan.csv")
BOUNDARY_SOURCE = (
    "Home Affairs Department 2023 District Council boundary; "
    "DATA.GOV.HK resource updated 2026-09-12; retrieved 2026-10-29"
)
REGION_NAMES = {
    "hong_kong_island": "Hong Kong Island (4-district union)",
    "sha_tin_district": "Sha Tin District",
    "yuen_long_district": "Yuen Long District",
}

fields = [
    "region_id",
    "region_name",
    "boundary_source",
    "boundary_status",
    "year",
    "season_start",
    "season_end_exclusive",
    "dataset_id",
    "native_resolution_m",
    "analysis_grid_resolution_m",
    "status",
    "raw_scenes",
    "filtered_scenes",
    "unique_dates",
    "valid_area_percent",
    "notes",
]

rows = list(csv.DictReader(INPUT.open(encoding="utf-8")))
verification = json.loads(
    Path("outputs/05_qa/full_export_verification.json").read_text(encoding="utf-8")
)
full_status = (
    "COMPLETED_VERIFIED"
    if verification.get("all_tasks_completed")
    and verification.get("all_outputs_verified")
    else "COMPLETED_EXPORT_SUBMITTED"
)
with OUTPUT.open("w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=fields)
    writer.writeheader()
    writer.writerow(
        {
            "region_id": "pilot_hk_island_example_roi",
            "region_name": "Proposal example rectangle",
            "boundary_source": "Proposal explicit example",
            "boundary_status": "PILOT_ONLY",
            "year": 2023,
            "season_start": "2023-10-01",
            "season_end_exclusive": "2024-01-01",
            "dataset_id": "COPERNICUS/S2_SR_HARMONIZED",
            "native_resolution_m": 10,
            "analysis_grid_resolution_m": 10,
            "status": "COMPLETED_VERIFIED",
            "raw_scenes": 70,
            "filtered_scenes": 28,
            "unique_dates": 14,
            "valid_area_percent": 100,
            "notes": "Smoke-test rectangle only; not a district boundary",
        }
    )
    for row in rows:
        common = {
            "region_id": row["region_id"],
            "region_name": REGION_NAMES[row["region_id"]],
            "boundary_source": BOUNDARY_SOURCE,
            "boundary_status": "IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE",
            "year": row["year"],
            "season_start": row["start_inclusive"],
            "season_end_exclusive": row["end_exclusive"],
            "status": full_status,
        }
        writer.writerow(
            {
                **common,
                "dataset_id": "COPERNICUS/S2_SR_HARMONIZED",
                "native_resolution_m": 10,
                "analysis_grid_resolution_m": "10 primary; 30 comparison",
                "raw_scenes": row["s2_raw_scenes"],
                "filtered_scenes": row["s2_filtered_scenes"],
                "unique_dates": row["s2_unique_dates"],
                "valid_area_percent": row["s2_valid_area_percent"],
                "notes": "Native stack plus mean-aggregated aligned index stack",
            }
        )
        writer.writerow(
            {
                **common,
                "dataset_id": "LANDSAT/LC08/C02/T1_L2",
                "native_resolution_m": 30,
                "analysis_grid_resolution_m": 30,
                "raw_scenes": row["l8_raw_scenes"],
                "filtered_scenes": row["l8_filtered_scenes"],
                "unique_dates": row["l8_unique_dates"],
                "valid_area_percent": row["l8_valid_area_percent"],
                "notes": "Bilinear alignment to fixed 30 m grid; physical reflectance mask affects water/dark pixels",
            }
        )
print(f"Wrote {OUTPUT} with {1 + 2 * len(rows)} data rows")
