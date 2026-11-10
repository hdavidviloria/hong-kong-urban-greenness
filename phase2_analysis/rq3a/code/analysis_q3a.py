#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Verify all 21 common-grid sensor pairs and compute NDVI agreement on every valid paired pixel, with a separate display sample.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Reproducible Q3a Sentinel-2 versus Landsat 8 NDVI agreement analysis.

Inputs are the 21 Phase 1 S2_L8_ALIGNED_30M GeoTIFFs. The script verifies
each file against the Drive export manifest, checks grid/band/mask metadata,
computes all-pixel agreement metrics, writes a deterministic matched sample,
and creates a presentation-quality comparison figure.

Bias is always defined as Sentinel-2 NDVI minus Landsat 8 NDVI.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import scipy
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom


ROOT = Path(__file__).resolve().parents[3]
RQ_ROOT = ROOT / "phase2_analysis" / "rq3a"
RASTER_DIR = ROOT / "phase2_analysis" / "work" / "rasters"
MANIFEST_PATH = ROOT / "outputs" / "04_exports" / "full_export_tasks.json"
AREAS_PATH = ROOT / "outputs" / "01_scope" / "approved_or_provisional_areas.geojson"
QA_PATH = ROOT / "outputs" / "04_exports" / "qa_stats_by_year_region.csv"

DATA_DIR = RQ_ROOT / "data"
FIGURE_DIR = RQ_ROOT / "figures"
DOCS_DIR = RQ_ROOT / "docs"
VALIDATION_DIR = RQ_ROOT / "validation"

EXPECTED_BANDS = (
    "S2_NDVI",
    "S2_SAVI",
    "S2_EVI",
    "S2_GREEN_RED_RATIO",
    "L8_NDVI",
    "L8_SAVI",
    "L8_EVI",
    "L8_GREEN_RED_RATIO",
)
REGION_LABELS = {
    "hong_kong_island": "Hong Kong Island",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
REGION_ORDER = list(REGION_LABELS)
YEARS = list(range(2019, 2026))
BASE_X = 180000.0
BASE_Y = 2520000.0
PIXEL_SIZE = 30.0
NODATA = -9999.0
SAMPLE_PER_REGION_YEAR = 5000
RANDOM_SEED = 9083


def md5sum(path: Path) -> str:
    """Compute the recorded MD5 used to confirm the exact raster bytes."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_description(description: str) -> tuple[str, int]:
    """Extract the region and year from the expected aligned-export filename."""
    prefix = "CCST9083_"
    suffix = "_S2_L8_aligned_30m"
    if not description.startswith(prefix) or not description.endswith(suffix):
        raise ValueError(f"Unexpected description: {description}")
    body = description[len(prefix) : -len(suffix)]
    region, year_text = body.rsplit("_", 1)
    return region, int(year_text)


def close(a: float, b: float, atol: float = 1e-10) -> bool:
    """Compare numerical values with the stated absolute tolerance."""
    return bool(abs(a - b) <= atol)


def agreement_metrics(s2: np.ndarray, l8: np.ndarray) -> dict[str, float | int]:
    """Compute paired sensor count, means, bias, MAE, RMSE and correlation."""
    if s2.shape != l8.shape or s2.ndim != 1 or s2.size < 2:
        raise ValueError(
            "Expected paired one-dimensional arrays with at least two values"
        )
    difference = s2.astype(np.float64) - l8.astype(np.float64)
    return {
        "n": int(difference.size),
        "s2_mean": float(np.mean(s2, dtype=np.float64)),
        "l8_mean": float(np.mean(l8, dtype=np.float64)),
        "bias_s2_minus_l8": float(np.mean(difference, dtype=np.float64)),
        "mae": float(np.mean(np.abs(difference), dtype=np.float64)),
        "rmse": float(np.sqrt(np.mean(np.square(difference), dtype=np.float64))),
        "pearson_r": float(
            np.corrcoef(s2.astype(np.float64), l8.astype(np.float64))[0, 1]
        ),
        "difference_sd": float(np.std(difference, ddof=1)),
        "difference_p05": float(np.quantile(difference, 0.05)),
        "difference_median": float(np.median(difference)),
        "difference_p95": float(np.quantile(difference, 0.95)),
    }


def independent_metrics(s2: np.ndarray, l8: np.ndarray) -> dict[str, float | int]:
    """Independent scalar-loop implementation for formula verification."""
    n = int(s2.size)
    s2_values = [float(value) for value in s2]
    l8_values = [float(value) for value in l8]
    differences = [a - b for a, b in zip(s2_values, l8_values)]
    bias = math.fsum(differences) / n
    mae = math.fsum(abs(value) for value in differences) / n
    rmse = math.sqrt(math.fsum(value * value for value in differences) / n)
    s2_mean = math.fsum(s2_values) / n
    l8_mean = math.fsum(l8_values) / n
    numerator = math.fsum(
        (a - s2_mean) * (b - l8_mean) for a, b in zip(s2_values, l8_values)
    )
    denominator = math.sqrt(
        math.fsum((a - s2_mean) ** 2 for a in s2_values)
        * math.fsum((b - l8_mean) ** 2 for b in l8_values)
    )
    return {
        "n": n,
        "bias_s2_minus_l8": bias,
        "mae": mae,
        "rmse": rmse,
        "pearson_r": numerator / denominator,
    }


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    """Write a consistent header and records to a CSV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def format_metric(value: float) -> str:
    """Format a metric for human-readable reporting without changing the stored value."""
    return f"{value:.3f}"


def main() -> None:
    """Run this script’s workflow: Verify all 21 common-grid sensor pairs and compute NDVI agreement on every valid paired pixel, with a separate display sample."""
    for directory in (DATA_DIR, FIGURE_DIR, DOCS_DIR, VALIDATION_DIR):
        directory.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    tasks = [item for item in manifest if item.get("product") == "S2_L8_ALIGNED_30M"]
    if len(tasks) != 21:
        raise RuntimeError(f"Expected 21 aligned tasks; found {len(tasks)}")

    areas = json.loads(AREAS_PATH.read_text(encoding="utf-8"))
    area_by_region = {
        feature["properties"]["region_id"]: feature
        for feature in areas["features"]
        if feature["properties"]["region_id"] in REGION_LABELS
    }
    if set(area_by_region) != set(REGION_LABELS):
        raise RuntimeError(
            "Approved boundary GeoJSON does not contain all three regions"
        )

    qa = pd.read_csv(QA_PATH)
    qa_lookup = qa.set_index(["region_id", "year"])

    metadata_rows: list[dict] = []
    metric_rows: list[dict] = []
    sample_frames: list[pd.DataFrame] = []
    values_by_region: dict[str, dict[str, list[np.ndarray]]] = defaultdict(
        lambda: {"s2": [], "l8": []}
    )
    all_s2: list[np.ndarray] = []
    all_l8: list[np.ndarray] = []
    aggregate_denominators: dict[str, int] = defaultdict(int)
    aggregate_valid: dict[str, int] = defaultdict(int)
    validation_cases: list[dict] = []
    rng = np.random.default_rng(RANDOM_SEED)

    for task in sorted(tasks, key=lambda item: parse_description(item["description"])):
        description = task["description"]
        region, year = parse_description(description)
        if region not in REGION_LABELS or year not in YEARS:
            raise RuntimeError(f"Unexpected region/year in manifest: {region}, {year}")
        if task.get("task_state") != "COMPLETED" or not task.get("output_verified"):
            raise RuntimeError(f"Unverified Drive task: {description}")
        records = task.get("drive_files", [])
        if len(records) != 1:
            raise RuntimeError(f"Expected one Drive file for {description}")
        record = records[0]
        path = RASTER_DIR / record["name"]
        if not path.exists():
            raise FileNotFoundError(path)
        observed_size = path.stat().st_size
        observed_md5 = md5sum(path)
        checksum_ok = (
            observed_size == int(record["size"])
            and observed_md5 == record["md5Checksum"]
        )
        if not checksum_ok:
            raise RuntimeError(f"Size/MD5 verification failed: {path}")

        with rasterio.open(path) as dataset:
            descriptions = tuple(dataset.descriptions)
            crs_ok = dataset.crs is not None and dataset.crs.to_epsg() == 32650
            transform = dataset.transform
            pixel_size_ok = close(transform.a, PIXEL_SIZE) and close(
                transform.e, -PIXEL_SIZE
            )
            no_rotation_ok = close(transform.b, 0.0) and close(transform.d, 0.0)
            grid_origin_ok = close((transform.c - BASE_X) % PIXEL_SIZE, 0.0) and close(
                (BASE_Y - transform.f) % PIXEL_SIZE, 0.0
            )
            band_order_ok = descriptions == EXPECTED_BANDS
            type_ok = dataset.count == 8 and all(
                dtype == "float32" for dtype in dataset.dtypes
            )
            nodata_ok = dataset.nodata == NODATA
            if not all(
                (
                    crs_ok,
                    pixel_size_ok,
                    no_rotation_ok,
                    grid_origin_ok,
                    band_order_ok,
                    type_ok,
                    nodata_ok,
                )
            ):
                raise RuntimeError(f"GeoTIFF metadata verification failed: {path}")

            data = dataset.read()
            per_band_masks = data != NODATA
            per_band_masks &= np.isfinite(data)
            common_mask_ok = bool(np.all(per_band_masks == per_band_masks[0]))
            if not common_mask_ok:
                raise RuntimeError(f"Band masks differ in {path}")
            valid = per_band_masks[0]
            s2 = data[0][valid].astype(np.float64)
            l8 = data[4][valid].astype(np.float64)
            if s2.size == 0:
                raise RuntimeError(f"No matched NDVI pixels in {path}")
            ndvi_range_ok = bool(
                np.all((s2 >= -1.0001) & (s2 <= 1.0001))
                and np.all((l8 >= -1.0001) & (l8 <= 1.0001))
            )
            if not ndvi_range_ok:
                raise RuntimeError(f"NDVI outside physical range in {path}")

            projected_geometry = transform_geom(
                "EPSG:4326", dataset.crs, area_by_region[region]["geometry"]
            )
            inside_boundary = geometry_mask(
                [projected_geometry],
                out_shape=(dataset.height, dataset.width),
                transform=dataset.transform,
                invert=True,
                # Earth Engine's polygon export retains edge cells that touch
                # the region, so use the same conservative edge convention.
                all_touched=True,
            )
            boundary_grid_pixels = int(np.count_nonzero(inside_boundary))
            valid_pixels = int(np.count_nonzero(valid))
            outside_valid_pixels = int(np.count_nonzero(valid & ~inside_boundary))
            if outside_valid_pixels:
                raise RuntimeError(
                    f"Found valid pixels outside approved boundary in {path}"
                )
            valid_fraction = valid_pixels / boundary_grid_pixels

            metrics = agreement_metrics(s2, l8)
            row = {
                "aggregation_level": "region_year",
                "region_id": region,
                "region_name": REGION_LABELS[region],
                "year": year,
                "season": "Oct-Dec",
                **metrics,
                "boundary_grid_pixel_count": boundary_grid_pixels,
                "valid_fraction_of_boundary_grid": valid_fraction,
                "s2_valid_area_percent_phase1": float(
                    qa_lookup.loc[(region, year), "s2_valid_area_percent"]
                ),
                "l8_valid_area_percent_phase1": float(
                    qa_lookup.loc[(region, year), "l8_valid_area_percent"]
                ),
                "common_mask_scope": "intersection valid for all four indices for both sensors",
                "bias_definition": "S2_NDVI - L8_NDVI",
                "pixel_grid": "EPSG:32650, 30 m aligned",
                "source_file": path.name,
            }
            metric_rows.append(row)

            metadata_rows.append(
                {
                    "region_id": region,
                    "year": year,
                    "source_file": path.name,
                    "bytes": observed_size,
                    "manifest_md5": record["md5Checksum"],
                    "observed_md5": observed_md5,
                    "checksum_ok": checksum_ok,
                    "crs": dataset.crs.to_string(),
                    "transform_a": transform.a,
                    "transform_b": transform.b,
                    "transform_c": transform.c,
                    "transform_d": transform.d,
                    "transform_e": transform.e,
                    "transform_f": transform.f,
                    "width": dataset.width,
                    "height": dataset.height,
                    "band_count": dataset.count,
                    "band_descriptions": "|".join(descriptions),
                    "nodata": dataset.nodata,
                    "dtype": dataset.dtypes[0],
                    "metadata_checks_ok": all(
                        (
                            crs_ok,
                            pixel_size_ok,
                            no_rotation_ok,
                            grid_origin_ok,
                            band_order_ok,
                            type_ok,
                            nodata_ok,
                        )
                    ),
                    "common_band_mask_ok": common_mask_ok,
                    "ndvi_range_ok": ndvi_range_ok,
                    "valid_pixels": valid_pixels,
                    "boundary_grid_pixels": boundary_grid_pixels,
                    "valid_fraction_of_boundary_grid": valid_fraction,
                    "outside_boundary_valid_pixels": outside_valid_pixels,
                    "drive_file_id": record["id"],
                    "earth_engine_task_id": task["task_id"],
                }
            )

            flat_indices = np.flatnonzero(valid)
            sample_size = min(SAMPLE_PER_REGION_YEAR, valid_pixels)
            chosen = rng.choice(flat_indices, size=sample_size, replace=False)
            chosen.sort()
            rows, cols = np.unravel_index(chosen, valid.shape)
            # Pixel-centre coordinates from the affine transform. The explicit
            # formula avoids version-specific array handling in rasterio.xy.
            x_coords = (
                transform.c + (cols + 0.5) * transform.a + (rows + 0.5) * transform.b
            )
            y_coords = (
                transform.f + (cols + 0.5) * transform.d + (rows + 0.5) * transform.e
            )
            sampled_s2 = data[0].ravel()[chosen].astype(np.float64)
            sampled_l8 = data[4].ravel()[chosen].astype(np.float64)
            sample_frames.append(
                pd.DataFrame(
                    {
                        "region_id": region,
                        "region_name": REGION_LABELS[region],
                        "year": year,
                        "season": "Oct-Dec",
                        "row": rows,
                        "column": cols,
                        "x_epsg32650_m": np.asarray(x_coords),
                        "y_epsg32650_m": np.asarray(y_coords),
                        "s2_ndvi": sampled_s2,
                        "l8_ndvi": sampled_l8,
                        "difference_s2_minus_l8": sampled_s2 - sampled_l8,
                        "sample_stratum": f"{region}_{year}",
                        "sample_seed": RANDOM_SEED,
                        "source_file": path.name,
                    }
                )
            )

            values_by_region[region]["s2"].append(s2)
            values_by_region[region]["l8"].append(l8)
            all_s2.append(s2)
            all_l8.append(l8)
            aggregate_denominators[region] += boundary_grid_pixels
            aggregate_valid[region] += valid_pixels
            aggregate_denominators["all"] += boundary_grid_pixels
            aggregate_valid["all"] += valid_pixels

            if year in (2019, 2022, 2025):
                check = independent_metrics(s2, l8)
                comparison = {
                    key: abs(float(check[key]) - float(metrics[key]))
                    for key in ("bias_s2_minus_l8", "mae", "rmse", "pearson_r")
                }
                validation_cases.append(
                    {
                        "region_id": region,
                        "year": year,
                        "n": int(s2.size),
                        "maximum_absolute_formula_difference": max(comparison.values()),
                        "per_metric_absolute_difference": comparison,
                        "passed_tolerance_1e-12": max(comparison.values()) <= 1e-12,
                    }
                )

    if len(metadata_rows) != 21 or len(metric_rows) != 21:
        raise RuntimeError("Did not process all 21 region/year files")

    for region in REGION_ORDER:
        s2 = np.concatenate(values_by_region[region]["s2"])
        l8 = np.concatenate(values_by_region[region]["l8"])
        metric_rows.append(
            {
                "aggregation_level": "region_all_years",
                "region_id": region,
                "region_name": REGION_LABELS[region],
                "year": "2019-2025 pooled",
                "season": "Oct-Dec",
                **agreement_metrics(s2, l8),
                "boundary_grid_pixel_count": aggregate_denominators[region],
                "valid_fraction_of_boundary_grid": aggregate_valid[region]
                / aggregate_denominators[region],
                "s2_valid_area_percent_phase1": "",
                "l8_valid_area_percent_phase1": "",
                "common_mask_scope": "intersection valid for all four indices for both sensors",
                "bias_definition": "S2_NDVI - L8_NDVI",
                "pixel_grid": "EPSG:32650, 30 m aligned",
                "source_file": "21-file set; 7 files for this region",
            }
        )

    pooled_s2 = np.concatenate(all_s2)
    pooled_l8 = np.concatenate(all_l8)
    metric_rows.append(
        {
            "aggregation_level": "all_regions_years",
            "region_id": "all_regions",
            "region_name": "All three regions",
            "year": "2019-2025 pooled",
            "season": "Oct-Dec",
            **agreement_metrics(pooled_s2, pooled_l8),
            "boundary_grid_pixel_count": aggregate_denominators["all"],
            "valid_fraction_of_boundary_grid": aggregate_valid["all"]
            / aggregate_denominators["all"],
            "s2_valid_area_percent_phase1": "",
            "l8_valid_area_percent_phase1": "",
            "common_mask_scope": "intersection valid for all four indices for both sensors",
            "bias_definition": "S2_NDVI - L8_NDVI",
            "pixel_grid": "EPSG:32650, 30 m aligned",
            "source_file": "all 21 aligned GeoTIFFs",
        }
    )

    metrics_fields = [
        "aggregation_level",
        "region_id",
        "region_name",
        "year",
        "season",
        "n",
        "s2_mean",
        "l8_mean",
        "bias_s2_minus_l8",
        "mae",
        "rmse",
        "pearson_r",
        "difference_sd",
        "difference_p05",
        "difference_median",
        "difference_p95",
        "boundary_grid_pixel_count",
        "valid_fraction_of_boundary_grid",
        "s2_valid_area_percent_phase1",
        "l8_valid_area_percent_phase1",
        "common_mask_scope",
        "bias_definition",
        "pixel_grid",
        "source_file",
    ]
    metadata_fields = list(metadata_rows[0].keys())
    write_csv(DATA_DIR / "rq3a_metrics.csv", metric_rows, metrics_fields)
    write_csv(DATA_DIR / "rq3a_input_verification.csv", metadata_rows, metadata_fields)

    sample_df = pd.concat(sample_frames, ignore_index=True)
    sample_path = DATA_DIR / "rq3a_matched_sample.csv"
    sample_df.to_csv(sample_path, index=False, float_format="%.9f")

    metrics_df = pd.DataFrame(metric_rows)
    pooled_region = metrics_df[
        metrics_df["aggregation_level"] == "region_all_years"
    ].set_index("region_id")
    fig, axes = plt.subplots(
        1, 3, figsize=(14.4, 5.2), sharex=True, sharey=True, constrained_layout=False
    )
    last_hexbin = None
    for axis, region in zip(axes, REGION_ORDER):
        frame = sample_df[sample_df["region_id"] == region]
        last_hexbin = axis.hexbin(
            frame["l8_ndvi"],
            frame["s2_ndvi"],
            gridsize=52,
            extent=(-1, 1, -1, 1),
            mincnt=1,
            bins="log",
            cmap="viridis",
            linewidths=0,
        )
        axis.plot(
            [-1, 1],
            [-1, 1],
            color="#D1495B",
            linewidth=1.6,
            linestyle="--",
            label="1:1 agreement",
        )
        axis.axhline(0, color="#B8B8B8", linewidth=0.6)
        axis.axvline(0, color="#B8B8B8", linewidth=0.6)
        axis.set_xlim(-1, 1)
        axis.set_ylim(-1, 1)
        axis.set_aspect("equal", adjustable="box")
        axis.grid(False)
        stats = pooled_region.loc[region]
        annotation = (
            f"All-pixel metrics\n"
            f"Bias = {stats['bias_s2_minus_l8']:+.3f}\n"
            f"MAE = {stats['mae']:.3f}\n"
            f"RMSE = {stats['rmse']:.3f}\n"
            f"r = {stats['pearson_r']:.3f}\n"
            f"n = {int(stats['n']):,}"
        )
        axis.text(
            0.04,
            0.96,
            annotation,
            transform=axis.transAxes,
            ha="left",
            va="top",
            fontsize=9.2,
            color="#202124",
            bbox={
                "boxstyle": "round,pad=0.42",
                "facecolor": "white",
                "edgecolor": "#DADCE0",
                "alpha": 0.93,
            },
        )
        axis.set_title(
            REGION_LABELS[region], fontsize=13, fontweight="semibold", pad=10
        )
        axis.set_xlabel("Landsat 8 NDVI (30 m)", fontsize=10.5)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Sentinel-2 NDVI aggregated to 30 m", fontsize=10.5)
    axes[-1].legend(loc="lower right", frameon=False, fontsize=8.8)
    fig.suptitle(
        "Sentinel-2 and Landsat 8 track NDVI closely, but are not interchangeable",
        fontsize=17,
        fontweight="bold",
        x=0.47,
        y=0.99,
    )
    fig.text(
        0.47,
        0.905,
        "October–December composites, 2019–2025; aligned grid and common valid-pixel mask",
        ha="center",
        va="center",
        fontsize=10.5,
        color="#4A4A4A",
    )
    if last_hexbin is not None:
        colorbar_axis = fig.add_axes([0.925, 0.20, 0.014, 0.59])
        colorbar = fig.colorbar(last_hexbin, cax=colorbar_axis)
        colorbar.set_label("Sampled pixel density (log count)", fontsize=9)
        colorbar.ax.tick_params(labelsize=8)
    fig.text(
        0.08,
        0.035,
        f"Figure: fixed-seed sample of {SAMPLE_PER_REGION_YEAR:,} matched pixels per region-year (105,000 total). "
        "Annotations use all matched pixels. Correlation describes association, not agreement.",
        fontsize=8.7,
        color="#4A4A4A",
    )
    fig.subplots_adjust(left=0.08, right=0.91, bottom=0.15, top=0.83, wspace=0.20)
    figure_path = FIGURE_DIR / "rq3a_scatter.png"
    fig.savefig(figure_path, dpi=300, facecolor="white")
    plt.close(fig)

    vectorized_sample_check = agreement_metrics(
        sample_df["s2_ndvi"].to_numpy(dtype=np.float64),
        sample_df["l8_ndvi"].to_numpy(dtype=np.float64),
    )
    scalar_sample_check = independent_metrics(
        sample_df["s2_ndvi"].to_numpy(dtype=np.float64),
        sample_df["l8_ndvi"].to_numpy(dtype=np.float64),
    )
    sample_formula_differences = {
        key: abs(float(vectorized_sample_check[key]) - float(scalar_sample_check[key]))
        for key in ("bias_s2_minus_l8", "mae", "rmse", "pearson_r")
    }
    validation = {
        "status": "PASS",
        "input_file_count": len(metadata_rows),
        "all_manifest_size_md5_checks_pass": all(
            row["checksum_ok"] for row in metadata_rows
        ),
        "all_geotiff_metadata_checks_pass": all(
            row["metadata_checks_ok"] for row in metadata_rows
        ),
        "all_common_band_mask_checks_pass": all(
            row["common_band_mask_ok"] for row in metadata_rows
        ),
        "all_ndvi_range_checks_pass": all(
            row["ndvi_range_ok"] for row in metadata_rows
        ),
        "all_valid_pixels_inside_approved_boundaries": all(
            row["outside_boundary_valid_pixels"] == 0 for row in metadata_rows
        ),
        "formula_definitions": {
            "bias": "mean(S2_NDVI - L8_NDVI)",
            "mae": "mean(abs(S2_NDVI - L8_NDVI))",
            "rmse": "sqrt(mean((S2_NDVI - L8_NDVI)^2))",
            "pearson_r": "sum((S2-mean(S2))*(L8-mean(L8))) / sqrt(sum((S2-mean(S2))^2)*sum((L8-mean(L8))^2))",
        },
        "nine_full_raster_scalar_recomputations": validation_cases,
        "matched_sample_scalar_recomputation": {
            "n": len(sample_df),
            "maximum_absolute_formula_difference": max(
                sample_formula_differences.values()
            ),
            "per_metric_absolute_difference": sample_formula_differences,
            "passed_tolerance_1e-12": max(sample_formula_differences.values()) <= 1e-12,
        },
        "sample_protocol": {
            "strata": "region x year (21 strata)",
            "sample_per_stratum": SAMPLE_PER_REGION_YEAR,
            "seed": RANDOM_SEED,
            "selection": "simple random without replacement within each stratum",
            "sample_rows": len(sample_df),
            "sha256": hashlib.sha256(sample_path.read_bytes()).hexdigest(),
        },
        "figure": {
            "path": str(figure_path.relative_to(ROOT)),
            "bytes": figure_path.stat().st_size,
            "sha256": hashlib.sha256(figure_path.read_bytes()).hexdigest(),
        },
    }
    if not all(case["passed_tolerance_1e-12"] for case in validation_cases):
        validation["status"] = "FAIL"
    if not validation["matched_sample_scalar_recomputation"]["passed_tolerance_1e-12"]:
        validation["status"] = "FAIL"
    (VALIDATION_DIR / "rq3a_verification.json").write_text(
        json.dumps(validation, indent=2) + "\n", encoding="utf-8"
    )

    overall = metrics_df[metrics_df["aggregation_level"] == "all_regions_years"].iloc[0]
    annual = metrics_df[metrics_df["aggregation_level"] == "region_year"].copy()
    lowest_rmse = annual.loc[annual["rmse"].astype(float).idxmin()]
    highest_rmse = annual.loc[annual["rmse"].astype(float).idxmax()]
    lowest_bias = annual.loc[annual["bias_s2_minus_l8"].astype(float).idxmin()]
    highest_bias = annual.loc[annual["bias_s2_minus_l8"].astype(float).idxmax()]
    region_lines = []
    for region in REGION_ORDER:
        row = pooled_region.loc[region]
        region_lines.append(
            f"- **{REGION_LABELS[region]}:** bias {row['bias_s2_minus_l8']:+.3f}, "
            f"MAE {row['mae']:.3f}, RMSE {row['rmse']:.3f}, r {row['pearson_r']:.3f}, "
            f"n={int(row['n']):,}, common-valid boundary-grid fraction {row['valid_fraction_of_boundary_grid']:.1%}."
        )
    findings = f"""# Q3a — Sentinel-2 versus Landsat 8 NDVI

## Short answer

Across all {int(overall['n']):,} matched 30 m pixels, Sentinel-2 and Landsat 8 NDVI were strongly associated (Pearson r={overall['pearson_r']:.3f}) but not interchangeable. With bias defined as Sentinel-2 minus Landsat 8, the pooled bias was {overall['bias_s2_minus_l8']:+.3f} NDVI, MAE was {overall['mae']:.3f}, and RMSE was {overall['rmse']:.3f}. Correlation measures association; bias, MAE, and RMSE quantify disagreement.

## Region-level results

{chr(10).join(region_lines)}

Across the 21 region-years, RMSE ranged from {lowest_rmse['rmse']:.3f} ({lowest_rmse['region_name']}, {lowest_rmse['year']}) to {highest_rmse['rmse']:.3f} ({highest_rmse['region_name']}, {highest_rmse['year']}). Bias ranged from {lowest_bias['bias_s2_minus_l8']:+.3f} ({lowest_bias['region_name']}, {lowest_bias['year']}) to {highest_bias['bias_s2_minus_l8']:+.3f} ({highest_bias['region_name']}, {highest_bias['year']}). These are descriptive comparisons of seasonal composites, not a sensor ranking.

## Method

- Source products: 21 verified Phase 1 GeoTIFFs, covering three approved administrative boundaries and October–December 2019–2025.
- Shared grid: EPSG:32650 at 30 m, aligned to the Phase 1 affine grid. Sentinel-2 indices were mean-aggregated from 10 m; Landsat 8 indices were bilinearly resampled to the same grid.
- Mask: Phase 1 imposed one common mask across all four indices for both sensors. Q3a therefore uses the intersection valid for NDVI, SAVI, EVI, and green/red ratio—not an NDVI-only intersection. This is conservative and can reduce coverage.
- Metrics: all valid matched pixels were used. Bias = mean(Sentinel-2 NDVI − Landsat 8 NDVI), MAE = mean absolute difference, RMSE = root mean squared difference, and r = Pearson correlation.
- Coverage fraction: valid matched cells divided by cells touching the approved boundary for each exported extent. This differs slightly from continuous-area coverage computed in Earth Engine.
- Figure sample: 5,000 pixels were sampled without replacement from each of the 21 region-year strata using NumPy seed {RANDOM_SEED}. Figure annotations report all-pixel metrics, not sample estimates.

## Interpretation limits

The two seasonal composites are not date-matched acquisitions. Differences can reflect sensor bandpasses, spatial response, acquisition timing, cloud screening, atmospheric conditions, aggregation/resampling, and mixed 30 m pixels. The full administrative boundaries also include water/sea where valid optical observations vary. A high r must not be presented as proof of agreement, and these results do not establish that one sensor is universally better.

## Evidence

- `data/rq3a_metrics.csv`: 21 region-year rows plus three region-pooled and one overall row.
- `data/rq3a_matched_sample.csv`: deterministic 105,000-row figure sample with coordinates and differences.
- `data/rq3a_input_verification.csv`: MD5, CRS, affine transform, band order, mask, range, and boundary checks for all 21 inputs.
- `figures/rq3a_scatter.png`: three-region 30 m NDVI hexbin comparison with 1:1 line.
- `validation/rq3a_verification.json`: independent scalar-loop recalculations and artifact hashes.
- `code/analysis_q3a.py`: complete reproducible workflow.
"""
    (DOCS_DIR / "rq3a_findings.md").write_text(findings, encoding="utf-8")

    run_metadata = {
        "status": validation["status"],
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scipy": scipy.__version__,
        "matplotlib": matplotlib.__version__,
        "rasterio": rasterio.__version__,
        "random_seed": RANDOM_SEED,
        "sample_per_region_year": SAMPLE_PER_REGION_YEAR,
        "input_manifest": str(MANIFEST_PATH.relative_to(ROOT)),
        "approved_boundaries": str(AREAS_PATH.relative_to(ROOT)),
        "phase1_qa": str(QA_PATH.relative_to(ROOT)),
        "outputs": [
            "data/rq3a_metrics.csv",
            "data/rq3a_matched_sample.csv",
            "data/rq3a_input_verification.csv",
            "figures/rq3a_scatter.png",
            "docs/rq3a_findings.md",
            "validation/rq3a_verification.json",
        ],
    }
    (VALIDATION_DIR / "rq3a_run_metadata.json").write_text(
        json.dumps(run_metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(run_metadata, indent=2))


if __name__ == "__main__":
    main()
