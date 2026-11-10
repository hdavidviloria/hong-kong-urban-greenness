#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Classify fixed 500 m blocks using WorldCover built-up, water and clipped-coverage rules; labels remain provisional pending independent review.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Define provisional Q2 urban/peri-urban 500 m blocks from WorldCover 2021."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq2_common import (  # noqa: E402
    GRID_SIZE,
    REGIONS,
    WORLD_COVER_CLASSES,
    block_bounds,
    block_id,
    block_indices,
    block_polygon_lonlat,
    md5_file,
    pixel_centres,
    read_geotiff,
)


REGION_LABELS = {
    "hong_kong_island": "Hong Kong Island",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
ZONE_COLOURS = {"urban": "#d95f02", "peri_urban": "#1b9e77"}


def make_zone_map(features: list[dict], records: list[dict], output_path: Path) -> None:
    """Draw provisional 500 m class blocks against the study-area outline."""
    os.environ.setdefault("MPLCONFIGDIR", str(output_path.parent / ".matplotlib"))
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Rectangle

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.8))
    for ax, region in zip(axes, REGIONS):
        subset = [
            f["properties"] for f in features if f["properties"]["region"] == region
        ]
        background = [
            r
            for r in records
            if r["region"] == region
            and r["district_coverage_fraction"] >= 0.50
            and r["water_fraction"] <= 0.10
        ]
        for props in background:
            ax.add_patch(
                Rectangle(
                    (float(props["xmin_utm"]), float(props["ymin_utm"])),
                    500,
                    500,
                    facecolor="#e6e6e6",
                    edgecolor="white",
                    lw=0.15,
                )
            )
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
        if background:
            xmin = min(float(p["xmin_utm"]) for p in background)
            xmax = max(float(p["xmax_utm"]) for p in background)
            ymin = min(float(p["ymin_utm"]) for p in background)
            ymax = max(float(p["ymax_utm"]) for p in background)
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
            Patch(color="#e6e6e6", label="Other / excluded land"),
            Patch(color=ZONE_COLOURS["urban"], label="Urban"),
            Patch(color=ZONE_COLOURS["peri_urban"], label="Peri-urban"),
        ],
        frameon=False,
    )
    fig.suptitle(
        "Provisional Q2 subzones: 500 m WorldCover-based blocks\n"
        "Whole districts are not urbanity labels; human validation pending",
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def classify(
    built: float, water: float, coverage: float, minimum_coverage: float
) -> tuple[str, str]:
    """Apply the prespecified built-up, water and district-coverage thresholds."""
    if coverage < minimum_coverage:
        return "excluded", "district_coverage_below_threshold"
    if water > 0.10:
        return "excluded", "water_fraction_above_10_percent"
    if built >= 0.60:
        return "urban", "built_fraction_at_least_60_percent"
    if 0.10 <= built <= 0.30:
        return "peri_urban", "built_fraction_10_to_30_percent"
    if built < 0.10:
        return "excluded", "built_fraction_below_peri_urban_range"
    return "excluded", "ambiguous_mixed_built_fraction"


def region_blocks(
    region: str, path: Path, minimum_coverage: float, expected_md5: str
) -> tuple[list[dict], list[dict]]:
    """Construct and classify the 500 m windows for one region."""
    array, meta = read_geotiff(path)
    if array.shape[2] != 1:
        raise ValueError(f"Expected a one-band WorldCover raster: {path}")
    raw_values = array[:, :, 0]
    values = np.where(np.isfinite(raw_values), raw_values, -1).astype(np.int16)
    xs, ys = pixel_centres(meta)
    cols, rows = block_indices(xs, ys)
    expected_pixels = int(round((GRID_SIZE / meta["dx"]) * (GRID_SIZE / meta["dy"])))
    if expected_pixels <= 0:
        raise ValueError("Invalid WorldCover resolution")
    source_md5 = md5_file(path)
    if source_md5 != expected_md5:
        raise ValueError(f"MD5 mismatch for {path}: {source_md5} != {expected_md5}")
    records: list[dict] = []
    features: list[dict] = []
    for row in np.unique(rows):
        row_mask = rows == row
        for col in np.unique(cols):
            col_mask = cols == col
            block_values = values[np.ix_(row_mask, col_mask)].ravel()
            valid = np.isin(block_values, tuple(WORLD_COVER_CLASSES))
            valid_count = int(valid.sum())
            if valid_count == 0:
                continue
            valid_values = block_values[valid]
            built_count = int(np.count_nonzero(valid_values == 50))
            water_count = int(np.count_nonzero(valid_values == 80))
            built_fraction = built_count / valid_count
            water_fraction = water_count / valid_count
            coverage_fraction = min(1.0, valid_count / expected_pixels)
            zone, reason = classify(
                built_fraction, water_fraction, coverage_fraction, minimum_coverage
            )
            bid = block_id(region, int(col), int(row))
            xmin, ymin, xmax, ymax = block_bounds(int(col), int(row))
            record = {
                "block_id": bid,
                "region": region,
                "zone": zone,
                "classification_reason": reason,
                "grid_col": int(col),
                "grid_row": int(row),
                "xmin_utm": xmin,
                "ymin_utm": ymin,
                "xmax_utm": xmax,
                "ymax_utm": ymax,
                "worldcover_valid_pixels": valid_count,
                "worldcover_expected_pixels": expected_pixels,
                "district_coverage_fraction": coverage_fraction,
                "built_pixel_count": built_count,
                "built_fraction": built_fraction,
                "water_pixel_count": water_count,
                "water_fraction": water_fraction,
                "worldcover_source_file": path.name,
                "worldcover_source_md5": source_md5,
            }
            records.append(record)
            if zone != "excluded":
                properties = dict(record)
                properties.update(
                    {
                        "status": "PROVISIONAL_PENDING_HUMAN_VALIDATION",
                        "land_cover_source": "ESA/WorldCover/v200/2021",
                        "grid_crs": "EPSG:32650",
                        "grid_size_m": 500,
                    }
                )
                features.append(
                    {
                        "type": "Feature",
                        "properties": properties,
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": block_polygon_lonlat(int(col), int(row)),
                        },
                    }
                )
    return records, features


def main() -> None:
    """Run this script’s workflow: Classify fixed 500 m blocks using WorldCover built-up, water and clipped-coverage rules; labels remain provisional pending independent review."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--worldcover-dir", type=Path, default=Path("phase2_analysis/work/rasters")
    )
    parser.add_argument("--output-dir", type=Path, default=Path("phase2_analysis/rq2"))
    parser.add_argument(
        "--manifest", type=Path, default=Path("outputs/04_exports/export_manifest.csv")
    )
    parser.add_argument("--minimum-district-coverage", type=float, default=0.50)
    args = parser.parse_args()
    if not 0 <= args.minimum_district_coverage <= 1:
        raise SystemExit("--minimum-district-coverage must be between 0 and 1")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    all_records: list[dict] = []
    all_features: list[dict] = []
    expected_checksums = {}
    with args.manifest.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["product"] == "WORLDCOVER_REFERENCE_2021":
                expected_checksums[row["region_id"]] = row["checksum"].split(":", 1)[-1]
    for region in REGIONS:
        path = args.worldcover_dir / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        if not path.exists():
            raise SystemExit(f"Missing required WorldCover raster: {path}")
        if region not in expected_checksums:
            raise SystemExit(f"No WorldCover checksum in manifest for {region}")
        records, features = region_blocks(
            region, path, args.minimum_district_coverage, expected_checksums[region]
        )
        all_records.extend(records)
        all_features.extend(features)

    geojson = {
        "type": "FeatureCollection",
        "name": "Provisional 500 m urban and peri-urban blocks for CCST9083 Q2",
        "metadata": {
            "status": "PROVISIONAL_PENDING_HUMAN_VALIDATION",
            "geometry_crs": "OGC:CRS84 (WGS84 longitude/latitude)",
            "analysis_grid_crs": "EPSG:32650",
            "grid_anchor": [180000, 2520000],
            "grid_size_m": 500,
            "urban_rule": "WorldCover class 50 fraction >= 0.60",
            "peri_urban_rule": "WorldCover class 50 fraction from 0.10 to 0.30 inclusive",
            "water_exclusion": "WorldCover class 80 fraction > 0.10",
            "edge_exclusion": f"district coverage < {args.minimum_district_coverage:.2f}",
            "warning": "Whole administrative districts are never urbanity labels. These block labels require human visual validation.",
        },
        "features": all_features,
    }
    (args.output_dir / "rq2_zone_definitions.geojson").write_text(
        json.dumps(geojson, indent=2), encoding="utf-8"
    )
    make_zone_map(all_features, all_records, args.output_dir / "rq2_zone_map.png")
    fields = list(all_records[0])
    with (args.output_dir / "rq2_zone_audit.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_records)

    summary = Counter(
        (row["region"], row["zone"], row["classification_reason"])
        for row in all_records
    )
    print(
        json.dumps(
            {
                "status": "PROVISIONAL_PENDING_HUMAN_VALIDATION",
                "included_features": len(all_features),
                "classification_counts": {
                    "|".join(key): value for key, value in sorted(summary.items())
                },
                "geojson": str(args.output_dir / "rq2_zone_definitions.geojson"),
                "audit": str(args.output_dir / "rq2_zone_audit.csv"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
