#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Extract NDVI for fixed 500 m blocks, average blocks equally within provisional classes, and bootstrap block-level contrasts.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Extract and summarize provisional Q2 block-level Sentinel-2 NDVI contrasts.

Designed for low disk space: run ``extract`` whenever one or more verified
native Sentinel-2 files are present, then delete those rasters if necessary.
Run ``summarize`` only after all 21 region-year cells have accumulated.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq2_common import (  # noqa: E402
    REGIONS,
    YEARS,
    WORLD_COVER_CLASSES,
    block_indices,
    md5_file,
    pixel_centres,
    read_geotiff,
    sample_raster_nearest,
)


REGION_LABELS = {
    "hong_kong_island": "Hong Kong Island",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
ZONE_LABELS = {"urban": "Urban", "peri_urban": "Peri-urban"}
ZONE_COLOURS = {"urban": "#d95f02", "peri_urban": "#1b9e77"}


def load_zones(
    path: Path,
) -> tuple[dict[tuple[str, int, int], dict], dict[str, list[dict]]]:
    """Read the saved provisional block definitions used by the Q2 extraction."""
    data = json.loads(path.read_text(encoding="utf-8"))
    lookup: dict[tuple[str, int, int], dict] = {}
    by_region: dict[str, list[dict]] = defaultdict(list)
    for feature in data["features"]:
        p = feature["properties"]
        key = (p["region"], int(p["grid_col"]), int(p["grid_row"]))
        if key in lookup:
            raise ValueError(f"Duplicate zone block {key}")
        lookup[key] = p
        by_region[p["region"]].append(p)
    return lookup, by_region


def expected_checksums(manifest: Path) -> dict[tuple[str, int], str]:
    """Build a lookup of expected raster digests from the export manifest."""
    output = {}
    with manifest.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["product"] == "S2_NATIVE_10M":
                value = row["checksum"]
                output[(row["region_id"], int(row["year"]))] = value.split(":", 1)[-1]
    return output


def write_rows(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    """Write the calculated records to CSV."""
    if not rows and not fields:
        raise ValueError(f"Cannot infer columns for empty table {path}")
    fields = fields or list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_rows(path: Path) -> list[dict]:
    """Load CSV records for downstream checks or aggregation."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def extract_one(
    region: str,
    year: int,
    s2_path: Path,
    wc_path: Path,
    zone_lookup: dict,
    expected_md5: str,
    minimum_ndvi_coverage: float,
) -> list[dict]:
    """Extract valid NDVI for each selected fixed block in one region/year."""
    observed_md5 = md5_file(s2_path)
    if observed_md5 != expected_md5:
        raise ValueError(
            f"MD5 mismatch for {s2_path}: {observed_md5} != {expected_md5}"
        )
    with rasterio.open(s2_path) as source:
        expected_bands = (
            "S2_BLUE",
            "S2_GREEN",
            "S2_RED",
            "S2_NIR",
            "S2_NDVI",
            "S2_SAVI",
            "S2_EVI",
            "S2_GREEN_RED_RATIO",
        )
        if source.descriptions != expected_bands:
            raise ValueError(
                f"Unexpected Sentinel-2 band order in {s2_path}: {source.descriptions}"
            )
    s2, s2_meta = read_geotiff(s2_path)
    if s2.shape[2] != 8:
        raise ValueError(
            f"Expected 8 Sentinel-2 bands in {s2_path}, found {s2.shape[2]}"
        )
    if not (9.5 <= s2_meta["dx"] <= 10.5 and 9.5 <= s2_meta["dy"] <= 10.5):
        raise ValueError(f"Expected a 10 m Sentinel-2 raster: {s2_meta}")
    ndvi = s2[:, :, 4].astype(np.float32)  # Phase 1 contract: fifth band is S2_NDVI.
    wc, wc_meta = read_geotiff(wc_path)
    xs, ys = pixel_centres(s2_meta)
    grid_cols, grid_rows = block_indices(xs, ys)
    output = []
    for (candidate_region, grid_col, grid_row), props in zone_lookup.items():
        if candidate_region != region:
            continue
        col_sel = grid_cols == grid_col
        row_sel = grid_rows == grid_row
        if not col_sel.any() or not row_sel.any():
            output.append(
                {
                    "region": region,
                    "year": year,
                    "zone": props["zone"],
                    "block_id": props["block_id"],
                    "grid_col": grid_col,
                    "grid_row": grid_row,
                    "mean_ndvi": "",
                    "median_ndvi": "",
                    "sd_ndvi": "",
                    "valid_pixel_count": 0,
                    "eligible_land_pixel_count": 0,
                    "valid_coverage_fraction": 0.0,
                    "included_in_zone_summary": False,
                    "exclusion_reason": "block_outside_s2_raster",
                    "source_file": s2_path.name,
                    "source_md5": observed_md5,
                }
            )
            continue
        block_ndvi = ndvi[np.ix_(row_sel, col_sel)]
        block_xs, block_ys = np.meshgrid(xs[col_sel], ys[row_sel])
        wc_values = sample_raster_nearest(wc, wc_meta, block_xs, block_ys)
        land = np.isin(wc_values, tuple(WORLD_COVER_CLASSES)) & (wc_values != 80)
        valid = (
            land & np.isfinite(block_ndvi) & (block_ndvi >= -1.0) & (block_ndvi <= 1.0)
        )
        if s2_meta["nodata"] is not None:
            valid &= block_ndvi != s2_meta["nodata"]
        eligible_count = int(land.sum())
        valid_count = int(valid.sum())
        coverage = valid_count / eligible_count if eligible_count else 0.0
        values = block_ndvi[valid].astype(np.float64)
        included = bool(valid_count > 0 and coverage >= minimum_ndvi_coverage)
        output.append(
            {
                "region": region,
                "year": year,
                "zone": props["zone"],
                "block_id": props["block_id"],
                "grid_col": grid_col,
                "grid_row": grid_row,
                "mean_ndvi": float(values.mean()) if valid_count else "",
                "median_ndvi": float(np.median(values)) if valid_count else "",
                "sd_ndvi": float(values.std(ddof=1)) if valid_count > 1 else "",
                "valid_pixel_count": valid_count,
                "eligible_land_pixel_count": eligible_count,
                "valid_coverage_fraction": coverage,
                "included_in_zone_summary": included,
                "exclusion_reason": (
                    "" if included else "annual_ndvi_coverage_below_threshold"
                ),
                "source_file": s2_path.name,
                "source_md5": observed_md5,
            }
        )
    return output


def bootstrap_mean_ci(
    values: np.ndarray, rng: np.random.Generator, repetitions: int
) -> tuple[float, float]:
    """Resample blocks to estimate a conditional mean interval, not label uncertainty."""
    if len(values) == 1:
        return float(values[0]), float(values[0])
    draws = rng.choice(values, size=(repetitions, len(values)), replace=True).mean(
        axis=1
    )
    return tuple(float(v) for v in np.quantile(draws, [0.025, 0.975]))


def summarize(
    block_rows: list[dict], repetitions: int, seed: int
) -> tuple[list[dict], list[dict]]:
    """Combine extracted block records into equal-weight zone means and contrasts."""
    grouped: dict[tuple[str, int, str], list[dict]] = defaultdict(list)
    for row in block_rows:
        if str(row["included_in_zone_summary"]).lower() == "true":
            grouped[(row["region"], int(row["year"]), row["zone"])].append(row)
    summaries = []
    for (region, year, zone), rows in sorted(grouped.items()):
        values = np.array([float(r["mean_ndvi"]) for r in rows], dtype=np.float64)
        rng = np.random.default_rng(
            seed
            + int(
                hashlib.sha256(f"{region}|{year}|{zone}".encode()).hexdigest()[:8], 16
            )
        )
        lower, upper = bootstrap_mean_ci(values, rng, repetitions)
        summaries.append(
            {
                "region": region,
                "year": year,
                "zone": zone,
                "n_blocks": len(values),
                "mean_block_ndvi": float(values.mean()),
                "median_block_ndvi": float(np.median(values)),
                "between_block_sd": (
                    float(values.std(ddof=1)) if len(values) > 1 else 0.0
                ),
                "bootstrap_ci95_lower": lower,
                "bootstrap_ci95_upper": upper,
                "total_valid_pixel_count": sum(
                    int(r["valid_pixel_count"]) for r in rows
                ),
                "mean_block_valid_coverage_fraction": float(
                    np.mean([float(r["valid_coverage_fraction"]) for r in rows])
                ),
                "uncertainty_unit": "500 m spatial block",
                "bootstrap_repetitions": repetitions,
                "sample_size_flag": "LOW_LT_5_BLOCKS" if len(values) < 5 else "OK",
            }
        )
    summary_lookup = {(r["region"], int(r["year"]), r["zone"]): r for r in summaries}
    contrasts = []
    raw_grouped = {
        (k[0], k[1], k[2]): np.array([float(r["mean_ndvi"]) for r in v], dtype=float)
        for k, v in grouped.items()
    }
    for region in REGIONS:
        for year in YEARS:
            urban = raw_grouped.get((region, year, "urban"), np.array([]))
            peri = raw_grouped.get((region, year, "peri_urban"), np.array([]))
            if not len(urban) or not len(peri):
                continue
            rng = np.random.default_rng(
                seed
                + int(
                    hashlib.sha256(f"contrast|{region}|{year}".encode()).hexdigest()[
                        :8
                    ],
                    16,
                )
            )
            urban_draw = rng.choice(
                urban, size=(repetitions, len(urban)), replace=True
            ).mean(axis=1)
            peri_draw = rng.choice(
                peri, size=(repetitions, len(peri)), replace=True
            ).mean(axis=1)
            diff_draw = urban_draw - peri_draw
            u = summary_lookup[(region, year, "urban")]
            p = summary_lookup[(region, year, "peri_urban")]
            contrasts.append(
                {
                    "region": region,
                    "year": year,
                    "urban_n_blocks": len(urban),
                    "peri_urban_n_blocks": len(peri),
                    "urban_mean_block_ndvi": u["mean_block_ndvi"],
                    "peri_urban_mean_block_ndvi": p["mean_block_ndvi"],
                    "urban_minus_peri_urban_ndvi": float(urban.mean() - peri.mean()),
                    "bootstrap_ci95_lower": float(np.quantile(diff_draw, 0.025)),
                    "bootstrap_ci95_upper": float(np.quantile(diff_draw, 0.975)),
                    "uncertainty_unit": "500 m spatial block",
                    "bootstrap_repetitions": repetitions,
                    "sample_size_flag": (
                        "LOW_LT_5_IN_ONE_OR_BOTH_ZONES"
                        if min(len(urban), len(peri)) < 5
                        else "OK"
                    ),
                }
            )
    return summaries, contrasts


def make_figures(zone_path: Path, summaries: list[dict], output_dir: Path) -> None:
    """Render Q2 figures from the recorded block summaries and zone definitions."""
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".matplotlib"))
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Rectangle

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.6), sharey=True)
    for ax, region in zip(axes, REGIONS):
        for zone in ("urban", "peri_urban"):
            rows = sorted(
                [r for r in summaries if r["region"] == region and r["zone"] == zone],
                key=lambda r: r["year"],
            )
            years = [int(r["year"]) for r in rows]
            values = [float(r["mean_block_ndvi"]) for r in rows]
            low = [float(r["bootstrap_ci95_lower"]) for r in rows]
            high = [float(r["bootstrap_ci95_upper"]) for r in rows]
            ax.plot(
                years,
                values,
                marker="o",
                lw=2,
                color=ZONE_COLOURS[zone],
                label=ZONE_LABELS[zone],
            )
            ax.fill_between(years, low, high, color=ZONE_COLOURS[zone], alpha=0.18)
        ax.set_title(REGION_LABELS[region])
        ax.set_xticks(list(YEARS))
        ax.tick_params(axis="x", rotation=45)
        ax.grid(alpha=0.25)
        ax.set_xlabel("Oct–Dec composite year")
    axes[0].set_ylabel("Mean Sentinel-2 NDVI across 500 m blocks")
    axes[-1].legend(frameon=False, loc="best")
    fig.suptitle(
        "Provisional urban vs peri-urban greenness comparison\nShading: 95% spatial-block bootstrap interval",
        fontweight="bold",
    )
    fig.text(
        0.5,
        0.01,
        "Labels: ESA WorldCover 2021 built-up fraction; water-masked; fixed zones for 2019–2025",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    fig.savefig(output_dir / "rq2_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    zones = json.loads(zone_path.read_text(encoding="utf-8"))["features"]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.8))
    for ax, region in zip(axes, REGIONS):
        subset = [f["properties"] for f in zones if f["properties"]["region"] == region]
        for props in subset:
            ax.add_patch(
                Rectangle(
                    (float(props["xmin_utm"]), float(props["ymin_utm"])),
                    500,
                    500,
                    facecolor=ZONE_COLOURS[props["zone"]],
                    edgecolor="white",
                    lw=0.25,
                )
            )
        if subset:
            xmin = min(float(p["xmin_utm"]) for p in subset)
            xmax = max(float(p["xmax_utm"]) for p in subset)
            ymin = min(float(p["ymin_utm"]) for p in subset)
            ymax = max(float(p["ymax_utm"]) for p in subset)
            ax.set_xlim(xmin - 500, xmax + 500)
            ax.set_ylim(ymin - 500, ymax + 500)
        ax.set_aspect("equal")
        ax.set_title(REGION_LABELS[region])
        ax.set_xlabel("UTM easting (m)")
        ax.ticklabel_format(style="plain", useOffset=False)
        ax.tick_params(axis="x", rotation=45, labelsize=7)
    axes[0].set_ylabel("UTM northing (m)")
    axes[-1].legend(
        handles=[
            Patch(color=ZONE_COLOURS[z], label=ZONE_LABELS[z])
            for z in ("urban", "peri_urban")
        ],
        frameon=False,
    )
    fig.suptitle(
        "Provisional Q2 subzones: 500 m WorldCover-based blocks\nWhole districts are not urbanity labels",
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(output_dir / "rq2_zone_map.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def write_findings(
    output_dir: Path, summaries: list[dict], contrasts: list[dict]
) -> None:
    """Write a readable account of the computed results, preserving method caveats."""
    lines = [
        "# Q2 findings — urban versus peri-urban vegetation greenness",
        "",
        "**Status: EXPLORATORY / PROVISIONAL PENDING HUMAN VALIDATION.**",
        "",
        "The mapped units are fixed 500 m blocks, not entire districts. Urban blocks have at least 60% ESA WorldCover 2021 built-up class; peri-urban blocks have 10–30%. Blocks with more than 10% water, less than 50% district coverage, or ambiguous built fractions are excluded. Sentinel-2 NDVI is summarized on a fixed WorldCover non-water mask, and uncertainty resamples spatial blocks rather than treating adjacent 10 m pixels as independent observations.",
        "",
        "## Measured contrasts",
        "",
    ]
    negative = [r for r in contrasts if float(r["urban_minus_peri_urban_ndvi"]) < 0]
    separated = [r for r in contrasts if float(r["bootstrap_ci95_upper"]) < 0]
    if contrasts:
        largest = min(contrasts, key=lambda r: float(r["urban_minus_peri_urban_ndvi"]))
        smallest = max(contrasts, key=lambda r: float(r["urban_minus_peri_urban_ndvi"]))
        lines += [
            f"Across **{len(negative)} of {len(contrasts)}** region-year comparisons, provisional urban blocks had lower mean NDVI than peri-urban blocks; all {len(separated)} block-bootstrap intervals were entirely below zero.",
            f"Observed gaps ranged from {float(largest['urban_minus_peri_urban_ndvi']):+.3f} ({REGION_LABELS[largest['region']]}, {largest['year']}) to {float(smallest['urban_minus_peri_urban_ndvi']):+.3f} ({REGION_LABELS[smallest['region']]}, {smallest['year']}). These are descriptive compositional contrasts, not causal urbanization effects.",
            "",
        ]
    for region in REGIONS:
        rows = [r for r in contrasts if r["region"] == region]
        latest = next((r for r in rows if int(r["year"]) == 2025), None)
        if latest:
            lines.append(
                f"- **{REGION_LABELS[region]} (2025):** urban mean block NDVI {float(latest['urban_mean_block_ndvi']):.3f}; "
                f"peri-urban {float(latest['peri_urban_mean_block_ndvi']):.3f}; urban minus peri-urban "
                f"{float(latest['urban_minus_peri_urban_ndvi']):+.3f} (95% block-bootstrap interval "
                f"{float(latest['bootstrap_ci95_lower']):+.3f} to {float(latest['bootstrap_ci95_upper']):+.3f}; "
                f"{latest['urban_n_blocks']} urban and {latest['peri_urban_n_blocks']} peri-urban blocks)."
            )
            if latest["sample_size_flag"] != "OK":
                lines.append(
                    "  **Low-sample warning:** one or both 2025 zone groups contain fewer than five spatial blocks; do not emphasize this contrast in the presentation without revising or validating the zone design."
                )
        if rows:
            differences = np.array(
                [float(r["urban_minus_peri_urban_ndvi"]) for r in rows]
            )
            lines.append(
                f"  Across the seven annual composites, the descriptive mean urban-minus-peri-urban contrast was {differences.mean():+.3f}; this is not a causal estimate or a trend test."
            )
    lines += [
        "",
        "## Interpretation limits",
        "",
        "- WorldCover is a single 2021 reference and is neither annual ground truth nor a validated local planning classification.",
        "- Human visual validation of every included block is still required before labels are described as confirmed urban/peri-urban zones.",
        "- NDVI measures composite greenness, not tree count, vegetation area, or plant health by itself.",
        "- Differences can reflect land-cover composition, terrain, shadows, remaining atmospheric effects, and the selected thresholds.",
        "- Annual intervals quantify between-block spatial variability; they do not model serial correlation or meteorological variation.",
        "",
        "## Reproducibility",
        "",
        "- Zone definitions: `rq2_zone_definitions.geojson` and `rq2_zone_audit.csv`.",
        "- Block calculations: `rq2_block_annual_stats.csv`.",
        "- Group summaries and contrasts: `rq2_zone_stats.csv` and `rq2_contrasts.csv`.",
        "- Code: `phase2_analysis/scripts/rq2_define_zones.py` and `rq2_analyze.py`.",
    ]
    (output_dir / "rq2_findings.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Run this script’s workflow: Extract NDVI for fixed 500 m blocks, average blocks equally within provisional classes, and bootstrap block-level contrasts."""
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("extract", "summarize", "all"))
    parser.add_argument(
        "--s2-dir", type=Path, default=Path("phase2_analysis/work/rasters")
    )
    parser.add_argument(
        "--worldcover-dir", type=Path, default=Path("phase2_analysis/work/rasters")
    )
    parser.add_argument(
        "--zones",
        type=Path,
        default=Path("phase2_analysis/rq2/rq2_zone_definitions.geojson"),
    )
    parser.add_argument(
        "--manifest", type=Path, default=Path("outputs/04_exports/export_manifest.csv")
    )
    parser.add_argument("--output-dir", type=Path, default=Path("phase2_analysis/rq2"))
    parser.add_argument("--minimum-ndvi-coverage", type=float, default=0.70)
    parser.add_argument("--bootstrap-repetitions", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=9083)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    block_path = args.output_dir / "rq2_block_annual_stats.csv"

    if args.mode in ("extract", "all"):
        zone_lookup, _ = load_zones(args.zones)
        checksums = expected_checksums(args.manifest)
        existing = read_rows(block_path)
        complete_cells = {(r["region"], int(r["year"])) for r in existing}
        new_rows = []
        for region in REGIONS:
            wc_path = args.worldcover_dir / f"CCST9083_{region}_WorldCover_2021_10m.tif"
            if not wc_path.exists():
                continue
            for year in YEARS:
                s2_path = args.s2_dir / f"CCST9083_{region}_{year}_S2_10m.tif"
                if not s2_path.exists() or (
                    (region, year) in complete_cells and not args.force
                ):
                    continue
                if args.force:
                    existing = [
                        r
                        for r in existing
                        if not (r["region"] == region and int(r["year"]) == year)
                    ]
                print(f"Extracting {region} {year} from {s2_path}", flush=True)
                new_rows.extend(
                    extract_one(
                        region,
                        year,
                        s2_path,
                        wc_path,
                        zone_lookup,
                        checksums[(region, year)],
                        args.minimum_ndvi_coverage,
                    )
                )
        combined = existing + new_rows
        if combined:
            combined.sort(
                key=lambda r: (r["region"], int(r["year"]), r["zone"], r["block_id"])
            )
            write_rows(block_path, combined)
        observed = {(r["region"], int(r["year"])) for r in combined}
        missing = [(r, y) for r in REGIONS for y in YEARS if (r, y) not in observed]
        print(
            json.dumps(
                {
                    "extracted_new_rows": len(new_rows),
                    "accumulated_cells": len(observed),
                    "missing_cells": missing,
                },
                indent=2,
            )
        )
        if args.mode == "extract":
            return

    rows = read_rows(block_path)
    observed = {(r["region"], int(r["year"])) for r in rows}
    missing = [(r, y) for r in REGIONS for y in YEARS if (r, y) not in observed]
    if missing:
        raise SystemExit(
            f"Cannot summarize: missing {len(missing)} region-year cells: {missing}"
        )
    summaries, contrasts = summarize(rows, args.bootstrap_repetitions, args.seed)
    write_rows(args.output_dir / "rq2_zone_stats.csv", summaries)
    write_rows(args.output_dir / "rq2_contrasts.csv", contrasts)
    make_figures(args.zones, summaries, args.output_dir)
    write_findings(args.output_dir, summaries, contrasts)
    run_record = {
        "status": "COMPLETED_PROVISIONAL_PENDING_HUMAN_ZONE_VALIDATION",
        "region_year_cells": len(observed),
        "block_rows": len(rows),
        "zone_summary_rows": len(summaries),
        "contrast_rows": len(contrasts),
        "random_seed": args.seed,
        "bootstrap_repetitions": args.bootstrap_repetitions,
        "minimum_ndvi_coverage": args.minimum_ndvi_coverage,
    }
    (args.output_dir / "rq2_run_record.json").write_text(
        json.dumps(run_record, indent=2), encoding="utf-8"
    )
    print(json.dumps(run_record, indent=2))


if __name__ == "__main__":
    main()
