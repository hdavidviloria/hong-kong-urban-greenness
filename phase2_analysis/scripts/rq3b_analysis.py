#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Sample homogeneous 2021 WorldCover candidate classes, split 2 km groups, select training thresholds and evaluate held-out index discrimination.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""RQ3b: exploratory separation of WorldCover candidate classes by S2 indices.

The analysis uses the October--December 2021 Sentinel-2 native stack and the
2021 ESA WorldCover reference for each approved region.  Candidate labels are
satellite-derived and provisional; they are not independent ground truth.

Sampling is deliberately sparse and spatially blocked.  At most one pure
(3x3 homogeneous WorldCover neighbourhood) pixel is retained per class in
each 500 m block.  A deterministic hash of 2 km superblocks assigns complete
spatial groups to training or test data.  Thresholds are selected only from
training blocks and evaluated on held-out test blocks.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform as transform_coords
from scipy.ndimage import maximum_filter, minimum_filter
from scipy.stats import rankdata


ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "phase2_analysis" / "work" / "rasters"
OUT = ROOT / "phase2_analysis" / "rq3b"
MANIFEST = ROOT / "outputs" / "04_exports" / "export_manifest.csv"
BOUNDARIES = ROOT / "outputs" / "01_scope" / "approved_or_provisional_areas.geojson"

REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
REGION_LABELS = {
    "hong_kong_island": "Hong Kong Island",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
INDEX_BANDS = {
    "NDVI": ("S2_NDVI", 5),
    "SAVI": ("S2_SAVI", 6),
    "EVI": ("S2_EVI", 7),
    "GREEN_RED_RATIO": ("S2_GREEN_RED_RATIO", 8),
}
CLASS_NAMES = {
    10: "tree_cover_candidate",
    30: "grassland_candidate",
    50: "built_up_candidate",
}
CLASS_SHORT = {10: "Tree cover", 30: "Grassland", 50: "Built-up"}
SEED = 9083
BLOCK_M = 500.0
SUPERBLOCK_M = 2000.0
GRID_X0 = 180000.0
GRID_Y0 = 2520000.0
BOOTSTRAP_REPS = 2000


def md5_file(path: Path) -> str:
    """Compute the file digest expected by the export manifest."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_lookup() -> dict[str, dict[str, str]]:
    """Index known raster filenames by their provenance records."""
    with MANIFEST.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {row["notes"]: row for row in rows if row.get("notes", "").endswith(".tif")}


def verify_input(path: Path, records: dict[str, dict[str, str]]) -> None:
    """Reject a raster whose size or checksum differs from the manifest."""
    if path.name not in records:
        raise ValueError(f"No authoritative manifest row for {path.name}")
    row = records[path.name]
    expected_size = int(row["output_total_size_bytes"])
    expected_md5 = row["checksum"].split(":", 1)[-1]
    if path.stat().st_size != expected_size:
        raise ValueError(
            f"Size mismatch for {path}: {path.stat().st_size} != {expected_size}"
        )
    observed_md5 = md5_file(path)
    if observed_md5 != expected_md5:
        raise ValueError(f"MD5 mismatch for {path}: {observed_md5} != {expected_md5}")


def find_band(src: rasterio.io.DatasetReader, wanted: str, fallback: int) -> int:
    """Find a named band and use the documented fallback only when necessary."""
    descriptions = [str(value or "").upper() for value in src.descriptions]
    if wanted.upper() in descriptions:
        return descriptions.index(wanted.upper()) + 1
    if src.count < fallback:
        raise ValueError(f"Cannot locate {wanted} in {src.name}; bands={src.count}")
    return fallback


def stable_split(region: str, sx: int, sy: int) -> str:
    """Hash the original region and 2 km group into a reproducible train/test assignment; this is not a distance buffer."""
    token = f"{SEED}|{region}|{sx}|{sy}".encode("utf-8")
    bucket = int(hashlib.sha256(token).hexdigest()[:8], 16) % 10
    return "test" if bucket < 3 else "train"


def deterministic_choice(indices: np.ndarray, token: str) -> int:
    """Choose a reproducible candidate using the fixed seed and sampling token."""
    digest = int(hashlib.sha256(f"{SEED}|{token}".encode("utf-8")).hexdigest()[:16], 16)
    return int(indices[digest % len(indices)])


def sample_region(
    region: str, s2_path: Path, wc_path: Path, records: dict[str, dict[str, str]]
) -> pd.DataFrame:
    """Retain sparse class candidates with homogeneous 3×3 WorldCover neighborhoods."""
    verify_input(s2_path, records)
    verify_input(wc_path, records)
    with rasterio.open(s2_path) as s2, rasterio.open(wc_path) as wc:
        if s2.crs is None or s2.crs.to_epsg() != 32650:
            raise ValueError(f"Expected S2 EPSG:32650: {s2_path}")
        values: dict[str, np.ndarray] = {}
        common = np.ones((s2.height, s2.width), dtype=bool)
        for index, (wanted, fallback) in INDEX_BANDS.items():
            band = find_band(s2, wanted, fallback)
            array = s2.read(band, masked=True).astype(np.float64)
            dense = np.asarray(array.filled(np.nan), dtype=np.float64)
            values[index] = dense
            common &= np.isfinite(dense)
        common &= (values["NDVI"] >= -1.0) & (values["NDVI"] <= 1.0)

        if (
            wc.crs != s2.crs
            or wc.transform != s2.transform
            or wc.width != s2.width
            or wc.height != s2.height
        ):
            raise ValueError(
                f"WorldCover and Sentinel-2 are not on the same native grid for {region}: "
                f"WC={(wc.crs, wc.transform, wc.width, wc.height)}; "
                f"S2={(s2.crs, s2.transform, s2.width, s2.height)}"
            )
        wc_raw = np.asarray(wc.read(1), dtype=float)
        worldcover = np.where(
            np.isfinite(wc_raw) & (wc_raw >= 0) & (wc_raw <= 255), wc_raw, 0
        ).astype(np.uint8)
        wc_min = minimum_filter(worldcover, size=3, mode="constant", cval=0)
        wc_max = maximum_filter(worldcover, size=3, mode="constant", cval=0)
        pure = (wc_min == worldcover) & (wc_max == worldcover)
        candidates = common & pure & np.isin(worldcover, list(CLASS_NAMES))
        rr, cc = np.nonzero(candidates)
        if not (s2.transform.b == 0 and s2.transform.d == 0):
            raise ValueError(f"Expected north-up raster transform: {s2.transform}")
        xs = s2.transform.c + (cc.astype(float) + 0.5) * s2.transform.a
        ys = s2.transform.f + (rr.astype(float) + 0.5) * s2.transform.e
        block_x = np.floor((xs - GRID_X0) / BLOCK_M).astype(int)
        block_y = np.floor((GRID_Y0 - ys) / BLOCK_M).astype(int)
        super_x = np.floor((xs - GRID_X0) / SUPERBLOCK_M).astype(int)
        super_y = np.floor((GRID_Y0 - ys) / SUPERBLOCK_M).astype(int)
        classes = worldcover[rr, cc].astype(int)

        groups: dict[tuple[int, int, int], list[int]] = {}
        for pos, key in enumerate(zip(block_x, block_y, classes)):
            groups.setdefault(tuple(int(v) for v in key), []).append(pos)

        rows: list[dict] = []
        for (bx, by, class_code), positions in sorted(groups.items()):
            chosen = deterministic_choice(
                np.asarray(positions), f"{region}|{bx}|{by}|{class_code}"
            )
            raster_row, raster_col = int(rr[chosen]), int(cc[chosen])
            sx, sy = int(super_x[chosen]), int(super_y[chosen])
            record = {
                "sample_id": f"{region}_{bx}_{by}_{class_code}",
                "region": region,
                "year": 2021,
                "season": "2021-10-01_to_2022-01-01",
                "utm_x": float(xs[chosen]),
                "utm_y": float(ys[chosen]),
                "raster_row": raster_row,
                "raster_col": raster_col,
                "block_500m": f"{region}_{bx}_{by}",
                "superblock_2km": f"{region}_{sx}_{sy}",
                "split": stable_split(region, sx, sy),
                "worldcover_class": class_code,
                "candidate_label": CLASS_NAMES[class_code],
                "label_source": "ESA_WorldCover_v200_2021_satellite_derived_provisional",
                "purity_rule": "3x3_homogeneous_WorldCover_pixels",
                "source_s2": s2_path.name,
                "source_worldcover": wc_path.name,
            }
            for index in INDEX_BANDS:
                record[index] = float(values[index][raster_row, raster_col])
            rows.append(record)
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise ValueError(f"No candidate samples for {region}")
    lon, lat = transform_coords(
        "EPSG:32650", "EPSG:4326", frame["utm_x"].tolist(), frame["utm_y"].tolist()
    )
    frame["longitude"] = lon
    frame["latitude"] = lat
    return frame


def auc_score(labels: np.ndarray, scores: np.ndarray) -> float:
    """Compute rank-based AUC, giving tied scores their average ranks."""
    labels = labels.astype(int)
    n_pos = int(labels.sum())
    n_neg = int(len(labels) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return math.nan
    ranks = rankdata(scores, method="average")
    return float((ranks[labels == 1].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def balanced_accuracy(labels: np.ndarray, predictions: np.ndarray) -> float:
    """Average positive- and negative-class recall so class counts do not dominate the score."""
    positive = labels == 1
    negative = ~positive
    if not positive.any() or not negative.any():
        return math.nan
    sensitivity = np.mean(predictions[positive] == 1)
    specificity = np.mean(predictions[negative] == 0)
    return float((sensitivity + specificity) / 2)


def training_threshold(labels: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    """Select a decision threshold using training data only, never the test labels."""
    unique = np.unique(scores)
    if unique.size > 1000:
        candidates = np.unique(np.quantile(scores, np.linspace(0, 1, 1001)))
    else:
        candidates = unique
    epsilon = np.finfo(float).eps * max(1.0, np.nanmax(np.abs(scores)))
    candidates = np.r_[candidates[0] - epsilon, candidates, candidates[-1] + epsilon]
    bas = np.array(
        [
            balanced_accuracy(labels, (scores >= threshold).astype(int))
            for threshold in candidates
        ]
    )
    best = np.nanmax(bas)
    tied = candidates[np.isclose(bas, best, rtol=0, atol=1e-12)]
    return float(np.median(tied)), float(best)


def overlap_coefficient(a: np.ndarray, b: np.ndarray) -> float:
    """Summarize the overlap of the two empirical score distributions."""
    pooled = np.r_[a, b]
    edges = np.histogram_bin_edges(pooled, bins="fd")
    if len(edges) > 201:
        edges = np.linspace(float(np.min(pooled)), float(np.max(pooled)), 201)
    if len(edges) < 3:
        edges = np.linspace(
            float(np.min(pooled)) - 1e-9, float(np.max(pooled)) + 1e-9, 3
        )
    ha, _ = np.histogram(a, bins=edges)
    hb, _ = np.histogram(b, bins=edges)
    return float(np.minimum(ha / ha.sum(), hb / hb.sum()).sum())


def bootstrap_auc(
    test: pd.DataFrame, score_col: str, rng: np.random.Generator
) -> tuple[float, float, int]:
    """Resample spatial groups for a conditional AUC interval."""
    blocks = test["superblock_2km"].unique()
    block_arrays = {
        block: (
            test.loc[test["superblock_2km"] == block, "label"].to_numpy(dtype=int),
            test.loc[test["superblock_2km"] == block, score_col].to_numpy(dtype=float),
        )
        for block in blocks
    }
    estimates = []
    for _ in range(BOOTSTRAP_REPS):
        selected = rng.choice(blocks, size=len(blocks), replace=True)
        boot_labels = np.concatenate([block_arrays[block][0] for block in selected])
        boot_scores = np.concatenate([block_arrays[block][1] for block in selected])
        value = auc_score(boot_labels, boot_scores)
        if np.isfinite(value):
            estimates.append(value)
    if len(estimates) < BOOTSTRAP_REPS * 0.8:
        return math.nan, math.nan, len(estimates)
    low, high = np.quantile(estimates, [0.025, 0.975])
    return float(low), float(high), len(estimates)


def scenario_frame(samples: pd.DataFrame, scenario: str) -> pd.DataFrame:
    """Select the candidate-class scenario and documented value-filter policy."""
    if scenario == "grassland_vs_built":
        frame = samples.loc[samples["worldcover_class"].isin([30, 50])].copy()
        frame["label"] = (frame["worldcover_class"] == 30).astype(int)
    elif scenario == "tree_or_grass_vs_built":
        frame = samples.copy()
        frame["label"] = frame["worldcover_class"].isin([10, 30]).astype(int)
    else:
        raise ValueError(scenario)
    return frame


def calculate_metrics(samples: pd.DataFrame) -> pd.DataFrame:
    """Evaluate saved score distributions, training-selected thresholds and test metrics."""
    rows = []
    rng = np.random.default_rng(SEED)
    for scenario in ("grassland_vs_built", "tree_or_grass_vs_built"):
        base = scenario_frame(samples, scenario)
        policies = [(index, "raw_common_samples", base) for index in INDEX_BANDS]
        policies.append(
            (
                "EVI",
                "exclude_EVI_outside_-1_1_sensitivity",
                base.loc[base["EVI"].between(-1, 1)].copy(),
            )
        )
        for index, policy, frame in policies:
            train = frame.loc[frame["split"] == "train"]
            test = frame.loc[frame["split"] == "test"]
            if train["label"].nunique() < 2 or test["label"].nunique() < 2:
                raise ValueError(
                    f"Insufficient classes for {scenario}/{index}/{policy}"
                )
            threshold, train_ba = training_threshold(
                train["label"].to_numpy(), train[index].to_numpy()
            )
            auc = auc_score(test["label"].to_numpy(), test[index].to_numpy())
            test_ba = balanced_accuracy(
                test["label"].to_numpy(),
                (test[index].to_numpy() >= threshold).astype(int),
            )
            low, high, n_boot = bootstrap_auc(
                test.rename(columns={index: "_score"}), "_score", rng
            )
            negative = test.loc[test["label"] == 0, index].to_numpy()
            positive = test.loc[test["label"] == 1, index].to_numpy()
            raw_base_n = len(base)
            rows.append(
                {
                    "scenario": scenario,
                    "index": index,
                    "value_policy": policy,
                    "positive_class": (
                        "grassland_candidate"
                        if scenario == "grassland_vs_built"
                        else "tree_or_grass_candidate"
                    ),
                    "negative_class": "built_up_candidate",
                    "train_n": len(train),
                    "test_n": len(test),
                    "train_superblocks": train["superblock_2km"].nunique(),
                    "test_superblocks": test["superblock_2km"].nunique(),
                    "test_positive_n": int(test["label"].sum()),
                    "test_negative_n": int((test["label"] == 0).sum()),
                    "test_auc": auc,
                    "auc_ci95_low_spatial_block_bootstrap": low,
                    "auc_ci95_high_spatial_block_bootstrap": high,
                    "bootstrap_valid_replicates": n_boot,
                    "training_selected_threshold": threshold,
                    "training_balanced_accuracy": train_ba,
                    "test_balanced_accuracy": test_ba,
                    "test_distribution_overlap": overlap_coefficient(
                        negative, positive
                    ),
                    "test_negative_median": float(np.median(negative)),
                    "test_positive_median": float(np.median(positive)),
                    "test_negative_iqr": float(
                        np.subtract(*np.percentile(negative, [75, 25]))
                    ),
                    "test_positive_iqr": float(
                        np.subtract(*np.percentile(positive, [75, 25]))
                    ),
                    "excluded_from_scenario_n": raw_base_n - len(frame),
                    "candidate_labels_independently_validated": False,
                }
            )
    return pd.DataFrame(rows)


def write_geojson(samples: pd.DataFrame, path: Path) -> None:
    """Export derived sample locations with their analysis attributes."""
    features = []
    for row in samples.to_dict(orient="records"):
        lon = float(row.pop("longitude"))
        lat = float(row.pop("latitude"))
        properties = {
            key: (value.item() if isinstance(value, np.generic) else value)
            for key, value in row.items()
        }
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": properties,
            }
        )
    payload = {
        "type": "FeatureCollection",
        "name": "RQ3b provisional spatially blocked WorldCover candidate samples",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
        },
        "features": features,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def plot_distributions(
    samples: pd.DataFrame, metrics: pd.DataFrame, path: Path
) -> None:
    """Plot class score distributions without presenting proxy labels as ground truth."""
    test = scenario_frame(samples, "grassland_vs_built")
    test = test.loc[test["split"] == "test"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    colors = {0: "#6b7280", 1: "#4d9f38"}
    labels = {0: "Built-up candidate", 1: "Grassland candidate"}
    for ax, index in zip(axes.flat, INDEX_BANDS):
        series = test[index].to_numpy()
        low, high = np.quantile(series, [0.005, 0.995])
        display = test.loc[test[index].between(low, high)]
        bins = np.linspace(low, high, 40)
        for label in (0, 1):
            values = display.loc[display["label"] == label, index]
            ax.hist(
                values,
                bins=bins,
                density=True,
                histtype="step",
                linewidth=2.0,
                color=colors[label],
                label=f"{labels[label]} (n={int((test['label'] == label).sum())})",
            )
            ax.axvline(
                test.loc[test["label"] == label, index].median(),
                color=colors[label],
                alpha=0.8,
                linestyle="--",
            )
        metric = metrics.loc[
            (metrics["scenario"] == "grassland_vs_built")
            & (metrics["index"] == index)
            & (metrics["value_policy"] == "raw_common_samples")
        ].iloc[0]
        ax.text(
            0.02,
            0.98,
            f"Held-out AUC {metric.test_auc:.3f}\nBalanced accuracy {metric.test_balanced_accuracy:.3f}",
            transform=ax.transAxes,
            va="top",
            fontsize=9,
            bbox={"facecolor": "white", "edgecolor": "#dddddd", "alpha": 0.9},
        )
        ax.set_title(index.replace("_", " "))
        ax.set_xlabel(
            "Index value (display trimmed to 0.5–99.5%; metrics use raw finite values)"
        )
        ax.set_ylabel("Density")
        ax.grid(alpha=0.2)
    axes.flat[0].legend(frameon=False, fontsize=9)
    fig.suptitle(
        "Index separation for provisional 2021 WorldCover candidates\nHeld-out 2 km spatial blocks; labels are satellite-derived, not independent ground truth",
        fontsize=14,
    )
    fig.savefig(path, dpi=240, bbox_inches="tight")
    plt.close(fig)


def polygon_rings(geometry: dict):
    """Extract polygon rings for drawing the study boundary."""
    if geometry["type"] == "Polygon":
        yield geometry["coordinates"][0]
    elif geometry["type"] == "MultiPolygon":
        for polygon in geometry["coordinates"]:
            yield polygon[0]


def plot_sample_map(samples: pd.DataFrame, path: Path) -> None:
    """Draw the sampled locations and their train/test assignments."""
    boundaries = json.loads(BOUNDARIES.read_text(encoding="utf-8"))
    by_region = {
        f["properties"]["region_id"]: f["geometry"] for f in boundaries["features"]
    }
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
    colors = {10: "#176b35", 30: "#8fbd45", 50: "#d4583c"}
    for ax, region in zip(axes, REGIONS):
        for ring in polygon_rings(by_region[region]):
            xy = np.asarray(ring)
            ax.plot(xy[:, 0], xy[:, 1], color="#202020", linewidth=0.7, zorder=1)
        subset = samples.loc[samples["region"] == region]
        for class_code in (50, 30, 10):
            part = subset.loc[subset["worldcover_class"] == class_code]
            ax.scatter(
                part["longitude"],
                part["latitude"],
                s=8,
                alpha=0.75,
                c=colors[class_code],
                label=CLASS_SHORT[class_code],
                linewidths=0,
                zorder=2,
            )
        test = subset.loc[subset["split"] == "test"]
        ax.scatter(
            test["longitude"],
            test["latitude"],
            s=20,
            facecolors="none",
            edgecolors="#111111",
            linewidths=0.45,
            label="Held-out test" if region == REGIONS[0] else None,
            zorder=3,
        )
        ax.set_title(
            f"{REGION_LABELS[region]}\nn={len(subset):,}; test n={len(test):,}"
        )
        ax.set_aspect("equal", adjustable="datalim")
        ax.set_xlabel("Longitude")
        ax.xaxis.set_major_locator(MaxNLocator(5))
        ax.yaxis.set_major_locator(MaxNLocator(6))
        ax.grid(alpha=0.15)
    axes[0].set_ylabel("Latitude")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.015),
        ncol=4,
        frameon=False,
    )
    fig.suptitle(
        "RQ3b candidate sample locations: one pure pixel per class per 500 m block",
        fontsize=14,
    )
    fig.tight_layout(rect=(0, 0.09, 1, 0.93))
    fig.savefig(path, dpi=240, bbox_inches="tight")
    plt.close(fig)


def write_findings(samples: pd.DataFrame, metrics: pd.DataFrame, path: Path) -> None:
    """Write a readable account of the computed results, preserving method caveats."""
    primary = metrics.loc[
        (metrics["scenario"] == "grassland_vs_built")
        & (metrics["value_policy"] == "raw_common_samples")
    ].sort_values("test_auc", ascending=False)
    evi_raw = primary.loc[primary["index"] == "EVI"].iloc[0]
    evi_sens = metrics.loc[
        (metrics["scenario"] == "grassland_vs_built")
        & (metrics["index"] == "EVI")
        & (metrics["value_policy"] == "exclude_EVI_outside_-1_1_sensitivity")
    ].iloc[0]
    counts = samples.groupby(["candidate_label", "split"]).size().unstack(fill_value=0)
    count_lines = ["| Candidate label | Train | Test | Total |", "|---|---:|---:|---:|"]
    for label, row in counts.iterrows():
        train_n = int(row.get("train", 0))
        test_n = int(row.get("test", 0))
        count_lines.append(f"| {label} | {train_n} | {test_n} | {train_n + test_n} |")
    lines = [
        "# RQ3b findings — vegetation-index comparison",
        "",
        "**Status: exploratory / qualified. No index is declared a proven best index.**",
        "",
        "## What was measured",
        "",
        "The four Phase 1 Sentinel-2 indices were compared at common October–December 2021 sample locations. "
        "Primary candidate classes are ESA WorldCover class 30 (grassland) and class 50 (built-up). "
        "A sensitivity scenario combines class 10 tree cover with grassland. WorldCover is itself satellite-derived "
        "and has not been checked against independent imagery or field labels, so the exercise measures agreement "
        "with provisional land-cover candidates—not validated real-world classification performance.",
        "",
        "Sampling retained at most one pixel with a homogeneous 3×3 WorldCover neighbourhood per class per 500 m "
        "block. Complete 2 km superblocks were assigned deterministically to training (70%) or held-out testing "
        "(30%). Thresholds were chosen only on training blocks. AUC confidence intervals resample held-out 2 km "
        f"blocks ({BOOTSTRAP_REPS:,} fixed-seed replicates).",
        "",
        "## Provisional quantitative results",
        "",
        "| Index | Held-out AUC | Spatial-block 95% interval | Held-out balanced accuracy | Distribution overlap |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in primary.itertuples():
        lines.append(
            f"| {row.index.replace('_', ' ')} | {row.test_auc:.3f} | "
            f"{row.auc_ci95_low_spatial_block_bootstrap:.3f}–{row.auc_ci95_high_spatial_block_bootstrap:.3f} | "
            f"{row.test_balanced_accuracy:.3f} | {row.test_distribution_overlap:.3f} |"
        )
    best = primary.iloc[0]
    lines += [
        "",
        f"Within these provisional labels, **{best['index'].replace('_', ' ')} had the highest held-out AUC "
        f"({best['test_auc']:.3f}, spatial-block 95% interval {best['auc_ci95_low_spatial_block_bootstrap']:.3f}–"
        f"{best['auc_ci95_high_spatial_block_bootstrap']:.3f})**. This is a candidate pattern, not proof of universal "
        "index superiority; the label source is not independent of satellite reflectance and the target is a narrow "
        "2021 grassland-versus-built-up contrast.",
        "",
        f"EVI sensitivity: raw held-out AUC was {evi_raw.test_auc:.3f}; after excluding EVI outside [-1,1], "
        f"it was {evi_sens.test_auc:.3f}. The sensitivity excluded {int(evi_sens.excluded_from_scenario_n)} "
        "candidate samples before splitting. Raw EVI values were never silently clipped.",
        "",
        "## Sample counts",
        "",
        *count_lines,
        "",
        "## Interpretation limits and human-review decision",
        "",
        "- WorldCover v200 is a 2021 satellite-derived candidate reference, not ground truth and not an annual label.",
        "- WorldCover class 30 means grassland, not necessarily small urban greenery; class 10 tree cover is reported as a sensitivity only.",
        "- Sentinel-2 contributes to both the tested indices and the WorldCover mapping ecosystem, creating possible circularity/data leakage.",
        "- The class-purity and spatial-block rules reduce boundary mixing and spatial leakage but do not validate semantic labels.",
        "- A human or independent-imagery validation sample is required before a presentation claims one index is best for sparse urban greenery.",
        "",
        "## Reproducibility",
        "",
        "Script: `phase2_analysis/scripts/rq3b_analysis.py`; random seed 9083. Inputs are MD5-verified against "
        "the Phase 1 export manifest. Numerical results: `rq3b_metrics.csv`; common locations: "
        "`rq3b_samples.csv` and `rq3b_samples.geojson`.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_input_provenance(
    paths: list[tuple[str, str, Path]], records: dict[str, dict[str, str]], path: Path
) -> None:
    """Record the exact source rasters and checks used for the analysis."""
    rows = []
    for region, role, source in paths:
        with rasterio.open(source) as dataset:
            rows.append(
                {
                    "region": region,
                    "role": role,
                    "filename": source.name,
                    "bytes": source.stat().st_size,
                    "md5_observed": md5_file(source),
                    "md5_manifest": records[source.name]["checksum"].split(":", 1)[-1],
                    "drive_task_id": records[source.name]["task_id"],
                    "dataset_id": records[source.name]["dataset_id"],
                    "crs": str(dataset.crs),
                    "transform": "|".join(
                        f"{value:.12g}"
                        for value in (
                            dataset.transform.a,
                            dataset.transform.b,
                            dataset.transform.c,
                            dataset.transform.d,
                            dataset.transform.e,
                            dataset.transform.f,
                        )
                    ),
                    "width": dataset.width,
                    "height": dataset.height,
                    "bands": dataset.count,
                    "band_descriptions": "|".join(
                        str(value or "") for value in dataset.descriptions
                    ),
                }
            )
    pd.DataFrame(rows).to_csv(path, index=False)


def main() -> None:
    """Run this script’s workflow: Sample homogeneous 2021 WorldCover candidate classes, split 2 km groups, select training thresholds and evaluate held-out index discrimination."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=WORK)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = manifest_lookup()
    frames = []
    input_paths: list[tuple[str, str, Path]] = []
    for region in REGIONS:
        s2 = args.input_dir / f"CCST9083_{region}_2021_S2_10m.tif"
        wc = args.input_dir / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        missing = [str(path) for path in (s2, wc) if not path.exists()]
        if missing:
            raise SystemExit("Missing verified Q3b inputs: " + ", ".join(missing))
        frames.append(sample_region(region, s2, wc, records))
        input_paths.extend(
            [
                (region, "Sentinel-2 native indices", s2),
                (region, "WorldCover candidate labels", wc),
            ]
        )
    samples = pd.concat(frames, ignore_index=True).sort_values(
        ["region", "block_500m", "worldcover_class"]
    )
    if samples["sample_id"].duplicated().any():
        raise ValueError("Duplicate sample IDs")
    metrics = calculate_metrics(samples)
    samples.to_csv(args.output_dir / "rq3b_samples.csv", index=False)
    write_geojson(samples, args.output_dir / "rq3b_samples.geojson")
    metrics.to_csv(args.output_dir / "rq3b_metrics.csv", index=False)
    write_input_provenance(
        input_paths, records, args.output_dir / "rq3b_input_provenance.csv"
    )
    plot_distributions(
        samples, metrics, args.output_dir / "rq3b_index_distributions.png"
    )
    plot_sample_map(samples, args.output_dir / "rq3b_sample_map.png")
    write_findings(samples, metrics, args.output_dir / "rq3b_findings.md")
    validation = {
        "status": "PASS_INTERNAL_CHECKS_AWAITING_INDEPENDENT_REVIEW",
        "sample_rows": len(samples),
        "unique_sample_ids": int(samples["sample_id"].nunique()),
        "duplicate_block_class_rows": int(
            samples.duplicated(["block_500m", "worldcover_class"]).sum()
        ),
        "maximum_splits_per_2km_superblock": int(
            samples.groupby("superblock_2km")["split"].nunique().max()
        ),
        "all_four_indices_finite": bool(
            np.isfinite(samples[list(INDEX_BANDS)].to_numpy()).all()
        ),
        "metric_rows": len(metrics),
        "all_metrics_finite": bool(
            np.isfinite(metrics.select_dtypes(include=[np.number]).to_numpy()).all()
        ),
        "note": "These are same-pipeline integrity checks, not the required independent Phase 2 review.",
    }
    (args.output_dir / "rq3b_internal_validation.json").write_text(
        json.dumps(validation, indent=2), encoding="utf-8"
    )
    summary = {
        "status": "COMPLETED_EXPLORATORY_PROVISIONAL_LABELS",
        "samples": len(samples),
        "metrics_rows": len(metrics),
        "regions": list(REGIONS),
        "year": 2021,
        "seed": SEED,
        "bootstrap_replicates": BOOTSTRAP_REPS,
        "independent_label_validation": False,
        "outputs": sorted(
            path.name for path in args.output_dir.iterdir() if path.is_file()
        ),
    }
    (args.output_dir / "rq3b_run_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
