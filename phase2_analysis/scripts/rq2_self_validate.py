#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Check Q2 table consistency, zone counts, reported contrasts and expected output files.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Self-validation gate for Q2 artifacts; independent review is still required."""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from PIL import Image


def rows(path: Path) -> list[dict]:
    """Read a CSV table into records for consistency testing."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    """Run this script’s workflow: Check Q2 table consistency, zone counts, reported contrasts and expected output files."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--rq2-dir", type=Path, default=Path("phase2_analysis/rq2"))
    parser.add_argument(
        "--manifest", type=Path, default=Path("outputs/04_exports/export_manifest.csv")
    )
    args = parser.parse_args()
    checks = []

    def check(name: str, condition: bool, detail: str) -> None:
        """Record one explicit validation assertion and its observed outcome."""
        checks.append(
            {"check": name, "status": "PASS" if condition else "FAIL", "detail": detail}
        )

    block = rows(args.rq2_dir / "rq2_block_annual_stats.csv")
    stats = rows(args.rq2_dir / "rq2_zone_stats.csv")
    contrasts = rows(args.rq2_dir / "rq2_contrasts.csv")
    zones = json.loads(
        (args.rq2_dir / "rq2_zone_definitions.geojson").read_text(encoding="utf-8")
    )["features"]
    manifest = rows(args.manifest)

    check(
        "block_row_count",
        len(block) == 2107,
        f"observed={len(block)} expected=301 blocks x 7 years=2107",
    )
    cells = {(r["region"], int(r["year"])) for r in block}
    check(
        "region_year_completeness",
        len(cells) == 21,
        f"observed={len(cells)} expected=21",
    )
    check("zone_feature_count", len(zones) == 301, f"observed={len(zones)}")
    check(
        "unique_zone_blocks",
        len({f["properties"]["block_id"] for f in zones}) == len(zones),
        "all block IDs unique",
    )
    check(
        "all_block_years_included",
        all(r["included_in_zone_summary"].lower() == "true" for r in block),
        "no block-year failed 70% coverage",
    )
    coverages = [float(r["valid_coverage_fraction"]) for r in block]
    check("coverage_threshold", min(coverages) >= 0.70, f"minimum={min(coverages):.9f}")
    ndvi = [float(r["mean_ndvi"]) for r in block]
    check(
        "finite_ndvi_range",
        all(math.isfinite(v) and -1 <= v <= 1 for v in ndvi),
        f"range={min(ndvi):.6f} to {max(ndvi):.6f}",
    )

    thresholds_ok = True
    for feature in zones:
        p = feature["properties"]
        thresholds_ok &= (
            float(p["water_fraction"]) <= 0.10
            and float(p["district_coverage_fraction"]) >= 0.50
        )
        thresholds_ok &= (
            float(p["built_fraction"]) >= 0.60
            if p["zone"] == "urban"
            else 0.10 <= float(p["built_fraction"]) <= 0.30
        )
    check(
        "zone_threshold_invariants",
        thresholds_ok,
        "built, water, and edge rules hold for every included feature",
    )

    expected_md5 = {
        (r["region_id"], int(r["year"])): r["checksum"].split(":", 1)[-1]
        for r in manifest
        if r["product"] == "S2_NATIVE_10M"
    }
    provenance = {(r["region"], int(r["year"])): r["source_md5"] for r in block}
    check(
        "source_manifest_md5_links",
        len(provenance) == 21 and provenance == expected_md5,
        f"linked={len(provenance)} manifest={len(expected_md5)}",
    )

    grouped = defaultdict(list)
    for r in block:
        grouped[(r["region"], int(r["year"]), r["zone"])].append(float(r["mean_ndvi"]))
    stats_lookup = {(r["region"], int(r["year"]), r["zone"]): r for r in stats}
    group_errors = []
    for key, values in grouped.items():
        recomputed = sum(values) / len(values)
        error = abs(recomputed - float(stats_lookup[key]["mean_block_ndvi"]))
        group_errors.append(error)
    check(
        "independent_group_mean_recompute",
        len(group_errors) == 42 and max(group_errors) < 1e-12,
        f"groups={len(group_errors)} max_abs_error={max(group_errors):.3g}",
    )

    contrast_errors = []
    intervals_ok = True
    for r in contrasts:
        u = float(
            stats_lookup[(r["region"], int(r["year"]), "urban")]["mean_block_ndvi"]
        )
        p = float(
            stats_lookup[(r["region"], int(r["year"]), "peri_urban")]["mean_block_ndvi"]
        )
        observed = float(r["urban_minus_peri_urban_ndvi"])
        contrast_errors.append(abs((u - p) - observed))
        intervals_ok &= (
            float(r["bootstrap_ci95_lower"])
            <= observed
            <= float(r["bootstrap_ci95_upper"])
        )
    check(
        "independent_contrast_recompute",
        len(contrast_errors) == 21 and max(contrast_errors) < 1e-12,
        f"contrasts={len(contrast_errors)} max_abs_error={max(contrast_errors):.3g}",
    )
    check(
        "bootstrap_intervals_bracket_estimates",
        intervals_ok,
        "all 21 point estimates within reported intervals",
    )

    for name in ("rq2_zone_map.png", "rq2_comparison.png"):
        path = args.rq2_dir / name
        with Image.open(path) as image:
            width, height = image.size
            valid = image.format == "PNG" and width >= 2400 and height >= 1000
        check(
            f"figure_integrity_{name}",
            valid,
            f"PNG {width}x{height}, bytes={path.stat().st_size}",
        )

    status = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    report = {
        "status": status,
        "scope": "Q2 self-validation; does not replace independent reviewer",
        "checks": checks,
        "summary": {
            "zone_blocks": len(zones),
            "block_year_rows": len(block),
            "region_year_cells": len(cells),
            "group_rows": len(stats),
            "contrast_rows": len(contrasts),
            "minimum_valid_coverage": min(coverages),
            "maximum_valid_coverage": max(coverages),
        },
    }
    (args.rq2_dir / "rq2_self_validation.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    lines = [
        "# Q2 self-validation",
        "",
        f"**Status: {status}.**",
        "",
        "This is an internal reproducibility gate, not the required independent Phase 2 review.",
        "",
    ]
    lines += [f"- `{c['status']}` — **{c['check']}**: {c['detail']}" for c in checks]
    (args.rq2_dir / "rq2_self_validation.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    if status != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
