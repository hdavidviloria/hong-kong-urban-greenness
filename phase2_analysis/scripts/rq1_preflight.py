#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Check recorded per-region/year QA before interpreting the time series.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Create a diagnostic-only Q1 audit from the Phase 1 QA table.

These values include all valid pixels inside the official administrative
boundaries and therefore are not the final Phase 2 land-only estimates.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
YEARS = tuple(range(2019, 2026))


def main() -> None:
    """Run this script’s workflow: Check recorded per-region/year QA before interpreting the time series."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--qa", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    qa = pd.read_csv(args.qa)
    expected = {(r, y) for r in REGIONS for y in YEARS}
    actual = set(zip(qa["region_id"], qa["year"].astype(int)))
    missing = sorted(expected - actual)
    duplicates = qa.duplicated(["region_id", "year"]).sum()
    if missing or duplicates:
        raise SystemExit(
            f"Invalid QA grid: missing={missing}; duplicate_rows={duplicates}"
        )

    q1 = qa.loc[
        qa["region_id"].isin(REGIONS) & qa["year"].isin(YEARS),
        [
            "region_id",
            "year",
            "start_inclusive",
            "end_exclusive",
            "s2_filtered_scenes",
            "s2_unique_dates",
            "s2_valid_area_percent",
            "S2_NDVI_mean",
            "S2_NDVI_stdDev",
            "S2_NDVI_min",
            "S2_NDVI_max",
            "S2_NDVI_count",
        ],
    ].copy()
    q1["status"] = "DIAGNOSTIC_ONLY_INCLUDES_WATER_NO_FIXED_WORLDCOVER_MASK"
    q1.sort_values(["region_id", "year"], inplace=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    q1.to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
