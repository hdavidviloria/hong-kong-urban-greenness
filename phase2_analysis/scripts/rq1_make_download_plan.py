#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Translate a verified export manifest into a local staging plan; this script does not perform the download.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Build the Q1-only low-disk download plan from the verified export manifest."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")


def main() -> None:
    """Run this script’s workflow: Translate a verified export manifest into a local staging plan; this script does not perform the download."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows = list(csv.DictReader(args.manifest.open(newline="", encoding="utf-8")))
    plan = []
    for region in REGIONS:
        wc = [
            r
            for r in rows
            if r["product"] == "WORLDCOVER_REFERENCE_2021" and r["region_id"] == region
        ]
        if len(wc) != 1:
            raise SystemExit(
                f"Expected one WorldCover row for {region}; found {len(wc)}"
            )
        annual = {
            int(r["year"]): r
            for r in rows
            if r["product"] == "S2_NATIVE_10M" and r["region_id"] == region
        }
        if set(annual) != set(range(2019, 2026)):
            raise SystemExit(
                f"Incomplete annual stack set for {region}: {sorted(annual)}"
            )
        order = [("fixed_water_mask", wc[0])] + [
            ("annual", annual[y]) for y in range(2019, 2026)
        ]
        for sequence, (role, row) in enumerate(order, 1):
            year = int(row["year"])
            if role == "fixed_water_mask":
                retention = "retain_until_all_years_for_region_are_summarized"
            elif year in (2019, 2025):
                retention = "retain_until_2019_2025_common_valid_change_is_verified"
            else:
                retention = (
                    "eligible_for_cache_release_after_annual_summary_is_verified"
                )
            plan.append(
                {
                    "region": region,
                    "sequence_within_region": sequence,
                    "role": role,
                    "year": year,
                    "filename": row["notes"],
                    "bytes": row["output_total_size_bytes"],
                    "checksum": row["checksum"],
                    "drive_folder": row["location"],
                    "drive_task_id": row["task_id"],
                    "retention": retention,
                }
            )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=plan[0].keys())
        writer.writeheader()
        writer.writerows(plan)


if __name__ == "__main__":
    main()
