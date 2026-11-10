#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Measure annual and same-pixel endpoint NDVI on a fixed land mask, then generate descriptive tables and figures.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Reproducible Phase 2 analysis for RQ1: annual Sentinel-2 greenness.

The primary estimates use the native 10 m Sentinel-2 annual stacks, fixed
official region boundaries, and a fixed ESA WorldCover 2021 water exclusion.
The script also makes a pairwise-common-valid 2019/2025 sensitivity estimate
and a pixel change map. It deliberately describes spectral greenness, not
tree counts, vegetation cover, or plant health.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Iterable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.warp import reproject, transform_geom


REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
REGION_LABELS = {
    "hong_kong_island": "Hong Kong Island",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
YEARS = tuple(range(2019, 2026))
NDVI_FALLBACK_BAND = 5  # Phase 1 order: BLUE, GREEN, RED, NIR, NDVI, ...
WC_WATER_CLASS = 80
NODATA_OUT = -9999.0


def md5(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    """Compute MD5 for comparison with recorded Drive file checksums, not for security."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_band(src: rasterio.io.DatasetReader, wanted: str, fallback: int) -> int:
    """Find a named band and use the documented fallback only when necessary."""
    normalized = [str(x or "").upper() for x in src.descriptions]
    if wanted.upper() in normalized:
        return normalized.index(wanted.upper()) + 1
    if src.count < fallback:
        raise ValueError(
            f"{src.name}: cannot find {wanted!r}; descriptions={src.descriptions}, "
            f"and fallback band {fallback} exceeds count={src.count}"
        )
    return fallback


def same_grid(a: rasterio.io.DatasetReader, b: rasterio.io.DatasetReader) -> bool:
    """Check CRS, transform and dimensions before comparing rasters cell by cell."""
    ta = a.transform
    tb = b.transform
    transform_equal = all(
        abs(x - y) < 1e-9
        for x, y in zip(
            (ta.a, ta.b, ta.c, ta.d, ta.e, ta.f),
            (tb.a, tb.b, tb.c, tb.d, tb.e, tb.f),
        )
    )
    return (
        a.crs == b.crs
        and transform_equal
        and a.width == b.width
        and a.height == b.height
    )


def water_excluded_land_mask(
    wc: rasterio.io.DatasetReader,
    target: rasterio.io.DatasetReader,
    boundary_wgs84: dict,
) -> np.ndarray:
    """Return official-boundary land mask with fixed WorldCover water removal."""
    if same_grid(wc, target):
        values = wc.read(1, masked=True)
        data = values.filled(0)
        valid = ~np.ma.getmaskarray(values)
    else:
        data = np.zeros((target.height, target.width), dtype=np.uint8)
        reproject(
            source=rasterio.band(wc, 1),
            destination=data,
            src_transform=wc.transform,
            src_crs=wc.crs,
            src_nodata=wc.nodata,
            dst_transform=target.transform,
            dst_crs=target.crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
        valid = data != 0
    projected_boundary = transform_geom("EPSG:4326", target.crs, boundary_wgs84)
    inside_official_boundary = geometry_mask(
        [projected_boundary],
        out_shape=(target.height, target.width),
        transform=target.transform,
        invert=True,
        all_touched=False,
    )
    # Class 0 is NoData, not a land class. The boundary intersection is
    # essential because Earth Engine export regions use rectangular bounds.
    return inside_official_boundary & valid & (data != 0) & (data != WC_WATER_CLASS)


def finite_values(
    arr: np.ma.MaskedArray, extra_mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Select finite valid values before computing numerical summaries."""
    raw = np.asarray(arr.filled(np.nan), dtype=np.float32)
    valid = extra_mask & ~np.ma.getmaskarray(arr) & np.isfinite(raw)
    return raw, valid


def verify_manifest_record(path: Path, row: pd.Series) -> dict:
    """Check the local raster against its expected size and recorded checksum."""
    expected_size = int(row["output_total_size_bytes"])
    expected_md5 = str(row["checksum"]).replace("md5:", "")
    actual_size = path.stat().st_size
    actual_md5 = md5(path)
    if actual_size != expected_size or actual_md5 != expected_md5:
        raise ValueError(
            f"Manifest mismatch for {path.name}: size {actual_size}/{expected_size}, "
            f"md5 {actual_md5}/{expected_md5}"
        )
    return {"path": str(path), "bytes": actual_size, "md5": actual_md5}


def raster_paths(
    manifest: pd.DataFrame, raster_dir: Path, region: str
) -> tuple[dict[int, Path], Path]:
    """Resolve the required per-year raster paths from the supplied manifest."""
    annual: dict[int, Path] = {}
    for year in YEARS:
        name = f"CCST9083_{region}_{year}_S2_10m.tif"
        path = raster_dir / name
        if not path.is_file():
            raise FileNotFoundError(path)
        rows = manifest[
            (manifest["product"] == "S2_NATIVE_10M")
            & (manifest["region_id"] == region)
            & (manifest["year"] == year)
        ]
        if len(rows) != 1:
            raise ValueError(
                f"Expected one manifest record for {region} {year}, found {len(rows)}"
            )
        verify_manifest_record(path, rows.iloc[0])
        annual[year] = path

    wc_name = f"CCST9083_{region}_WorldCover_2021_10m.tif"
    wc_path = raster_dir / wc_name
    if not wc_path.is_file():
        raise FileNotFoundError(wc_path)
    rows = manifest[
        (manifest["product"] == "WORLDCOVER_REFERENCE_2021")
        & (manifest["region_id"] == region)
    ]
    if len(rows) != 1:
        raise ValueError(
            f"Expected one WorldCover record for {region}, found {len(rows)}"
        )
    verify_manifest_record(wc_path, rows.iloc[0])
    return annual, wc_path


def summarize_region(
    region: str, annual: dict[int, Path], wc_path: Path, boundary_wgs84: dict
) -> list[dict]:
    """Calculate annual regional NDVI statistics on the specified valid land pixels."""
    records: list[dict] = []
    with rasterio.open(wc_path) as wc:
        for year in YEARS:
            with rasterio.open(annual[year]) as src:
                if src.crs.to_string() != "EPSG:32650":
                    raise ValueError(f"Unexpected CRS for {src.name}: {src.crs}")
                # Access affine coefficients directly. Some older Python 3.9
                # environments combine rasterio/affine versions whose cached
                # ``DatasetReader.res`` property is incompatible.
                xres, yres = abs(src.transform.a), abs(src.transform.e)
                if not (
                    math.isclose(abs(xres), 10.0) and math.isclose(abs(yres), 10.0)
                ):
                    raise ValueError(
                        f"Unexpected resolution for {src.name}: {(xres, yres)}"
                    )
                band = find_band(src, "S2_NDVI", NDVI_FALLBACK_BAND)
                land = water_excluded_land_mask(wc, src, boundary_wgs84)
                raw, valid = finite_values(src.read(band, masked=True), land)
                values = raw[valid].astype(np.float64)
                if not len(values):
                    raise ValueError(f"No valid land NDVI pixels: {src.name}")
                if values.min() < -1.0001 or values.max() > 1.0001:
                    raise ValueError(f"NDVI outside [-1,1] in {src.name}")
                q25, median, q75 = np.quantile(values, [0.25, 0.5, 0.75])
                land_count = int(land.sum())
                records.append(
                    {
                        "region": region,
                        "year": year,
                        "sensor": "Sentinel-2 SR Harmonized",
                        "season": f"{year}-10-01/{year + 1}-01-01",
                        "index": "NDVI",
                        "resolution_m": 10,
                        "crs": src.crs.to_string(),
                        "mean": float(values.mean()),
                        "median": float(median),
                        "std": float(values.std(ddof=0)),
                        "q25": float(q25),
                        "q75": float(q75),
                        "min": float(values.min()),
                        "max": float(values.max()),
                        "valid_pixel_count": int(values.size),
                        "fixed_land_pixel_count": land_count,
                        "valid_fraction_of_fixed_land": float(values.size / land_count),
                        "valid_area_km2": float(values.size * 100 / 1_000_000),
                        "mask": "Official boundary rasterized at pixel centers; WorldCover 2021 class 80 water and NoData excluded; annual S2 validity retained",
                        "input_file": annual[year].name,
                    }
                )
    return records


def endpoint_change(
    region: str,
    annual: dict[int, Path],
    wc_path: Path,
    boundary_wgs84: dict,
    output_dir: Path,
) -> tuple[dict, np.ndarray, rasterio.Affine]:
    """Compare 2019 and 2025 only where both endpoint rasters are valid."""
    with rasterio.open(wc_path) as wc, rasterio.open(annual[2019]) as a, rasterio.open(
        annual[2025]
    ) as b:
        if not same_grid(a, b):
            raise ValueError(f"2019/2025 grids differ for {region}")
        land = water_excluded_land_mask(wc, a, boundary_wgs84)
        band_a = find_band(a, "S2_NDVI", NDVI_FALLBACK_BAND)
        band_b = find_band(b, "S2_NDVI", NDVI_FALLBACK_BAND)
        raw_a, valid_a = finite_values(a.read(band_a, masked=True), land)
        raw_b, valid_b = finite_values(b.read(band_b, masked=True), land)
        common = valid_a & valid_b
        diff = np.full(raw_a.shape, np.nan, dtype=np.float32)
        diff[common] = raw_b[common] - raw_a[common]
        if not common.any():
            raise ValueError(f"No common-valid endpoint pixels for {region}")

        profile = a.profile.copy()
        profile.update(
            count=1,
            dtype="float32",
            nodata=NODATA_OUT,
            compress="DEFLATE",
            predictor=3,
            tiled=True,
        )
        change_path = output_dir / f"{region}_ndvi_change_2025_minus_2019_10m.tif"
        with rasterio.open(change_path, "w", **profile) as dst:
            dst.write(np.where(common, diff, NODATA_OUT).astype(np.float32), 1)
            dst.set_band_description(1, "S2_NDVI_2025_MINUS_2019_COMMON_VALID")
            dst.update_tags(
                season="October-December",
                mask="WorldCover 2021 water excluded; common-valid 2019/2025 Sentinel-2 pixels",
                interpretation="spectral greenness change, not vegetation cover change",
            )

        va = raw_a[common].astype(np.float64)
        vb = raw_b[common].astype(np.float64)
        vd = diff[common].astype(np.float64)
        result = {
            "region": region,
            "comparison": "2025_minus_2019",
            "common_valid_pixel_count": int(common.sum()),
            "common_valid_area_km2": float(common.sum() * 100 / 1_000_000),
            "mean_ndvi_2019_common": float(va.mean()),
            "mean_ndvi_2025_common": float(vb.mean()),
            "mean_ndvi_change_common": float(vd.mean()),
            "median_ndvi_change_common": float(np.median(vd)),
            "q25_ndvi_change_common": float(np.quantile(vd, 0.25)),
            "q75_ndvi_change_common": float(np.quantile(vd, 0.75)),
            "fraction_increase": float((vd > 0).mean()),
            "fraction_decrease": float((vd < 0).mean()),
            "change_raster": change_path.name,
        }
        return result, diff, a.transform


def plot_trends(summary: pd.DataFrame, output: Path) -> None:
    """Draw annual descriptive NDVI curves without claiming causal or inferential trends."""
    colors = {
        "hong_kong_island": "#0072B2",
        "sha_tin_district": "#009E73",
        "yuen_long_district": "#D55E00",
    }
    fig, (ax, cov) = plt.subplots(
        2, 1, figsize=(10.5, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]}
    )
    for region in REGIONS:
        g = summary[summary.region == region].sort_values("year")
        c = colors[region]
        ax.plot(
            g.year,
            g["mean"],
            marker="o",
            linewidth=2.3,
            color=c,
            label=REGION_LABELS[region],
        )
        ax.fill_between(g.year, g.q25, g.q75, color=c, alpha=0.13)
        cov.plot(
            g.year,
            100 * g.valid_fraction_of_fixed_land,
            marker="o",
            color=c,
            linewidth=1.8,
        )
    ax.set_ylabel("Sentinel-2 NDVI")
    ax.set_title("October–December land-pixel greenness, 2019–2025")
    ax.text(
        0.01,
        0.02,
        "Lines: annual mean; shading: spatial interquartile range",
        transform=ax.transAxes,
        fontsize=9,
    )
    ax.legend(frameon=False, ncol=3, loc="upper center")
    ax.grid(alpha=0.25)
    cov.set_ylabel("Valid land\ncoverage (%)")
    cov.set_xlabel("Year")
    cov.set_xticks(YEARS)
    minimum_coverage = float(100 * summary.valid_fraction_of_fixed_land.min())
    lower = max(99.9, math.floor((minimum_coverage - 0.005) * 100) / 100)
    cov.set_ylim(lower, 100.005)
    cov.ticklabel_format(style="plain", axis="y", useOffset=False)
    cov.grid(alpha=0.25)
    fig.text(
        0.01,
        0.005,
        "Fixed reference mask excludes ESA WorldCover 2021 water (class 80). Greenness is not tree cover or plant health.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.025, 1, 1))
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_changes(changes: dict[str, np.ndarray], output: Path) -> None:
    """Map the same-pixel endpoint NDVI differences with a consistent legend."""
    pooled = np.concatenate([x[np.isfinite(x)] for x in changes.values()])
    bound = float(np.quantile(np.abs(pooled), 0.98))
    bound = max(bound, 0.05)
    fig, axes = plt.subplots(1, 3, figsize=(14, 5.3))
    image = None
    for ax, region in zip(axes, REGIONS):
        arr = changes[region]
        image = ax.imshow(arr, cmap="RdYlGn", vmin=-bound, vmax=bound)
        ax.set_title(REGION_LABELS[region])
        ax.set_axis_off()
    cbar = fig.colorbar(
        image, ax=axes, orientation="horizontal", fraction=0.055, pad=0.04
    )
    cbar.set_label("NDVI change (2025 minus 2019)")
    fig.suptitle("Sentinel-2 greenness change on common-valid land pixels", fontsize=15)
    fig.text(
        0.5,
        0.015,
        "October–December composites; 10 m; WorldCover 2021 water excluded; grey/blank pixels lacked a valid endpoint.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)


def write_findings(summary: pd.DataFrame, endpoint: pd.DataFrame, output: Path) -> None:
    """Write a readable account of the computed results, preserving method caveats."""
    lines = [
        "# RQ1 findings — temporal change in spectral greenness",
        "",
        "## Method",
        "",
        "Annual Sentinel-2 SR Harmonized October–December median composites were analysed at 10 m inside fixed official boundaries. A fixed ESA WorldCover 2021 mask excluded water class 80 and WorldCover NoData in every year. Annual means and spatial quartiles are descriptive summaries. The 2019–2025 sensitivity calculation uses only pixels valid in both endpoint composites.",
        "",
        "These measurements describe **spectral greenness (NDVI)**. They do not directly establish changes in tree numbers, vegetation-cover area, biodiversity, or plant health.",
        "",
        "## Results",
        "",
    ]
    for region in REGIONS:
        g = summary[summary.region == region].sort_values("year")
        first, last = g.iloc[0], g.iloc[-1]
        peak = g.loc[g["mean"].idxmax()]
        ep = endpoint[endpoint.region == region].iloc[0]
        slope = np.polyfit(
            g.year.to_numpy(dtype=float), g["mean"].to_numpy(dtype=float), 1
        )[0]
        lines.extend(
            [
                f"### {REGION_LABELS[region]}",
                "",
                f"- Land-masked annual mean NDVI was {first['mean']:.4f} in 2019 and {last['mean']:.4f} in 2025 (unpaired annual difference {last['mean'] - first['mean']:+.4f}).",
                f"- On {int(ep.common_valid_pixel_count):,} common-valid 10 m pixels, mean endpoint change was {ep.mean_ndvi_change_common:+.4f}; the spatial median change was {ep.median_ndvi_change_common:+.4f}.",
                f"- {100*ep.fraction_increase:.1f}% of common-valid pixels increased and {100*ep.fraction_decrease:.1f}% decreased; these are spatial descriptions, not independent observations.",
                f"- The highest annual mean was {peak['mean']:.4f} in {int(peak['year'])}; the sequence was not monotonic.",
                f"- The descriptive seven-point linear slope was {slope:+.4f} NDVI/year. No inferential trend test is claimed from seven annual seasonal composites.",
                f"- Annual valid coverage of the fixed land mask ranged from {100*g.valid_fraction_of_fixed_land.min():.2f}% to {100*g.valid_fraction_of_fixed_land.max():.2f}%.",
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation limits",
            "",
            "- WorldCover is a static 2021 reference and may misclassify shoreline or changed land; it is used only to apply a consistent water exclusion.",
            "- Each annual value represents one October–December seasonal composite, so weather, phenology, acquisition timing, and remaining observation gaps may contribute to differences.",
            "- Spatial quartiles show within-region pixel heterogeneity; they are not confidence intervals for the annual mean.",
            "- Pixel changes are spatially autocorrelated and are not treated as independent subjects for p-values.",
            "",
            "## Reproducibility",
            "",
            "Generated by `phase2_analysis/scripts/rq1_analysis.py` from manifest-verified Phase 1 GeoTIFFs. See `rq1_run_metadata.json`, `rq1_annual_summary.csv`, and `rq1_endpoint_common_valid.csv`.",
        ]
    )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run this script’s workflow: Measure annual and same-pixel endpoint NDVI on a fixed land mask, then generate descriptive tables and figures."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--raster-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--boundaries", type=Path, required=True)
    parser.add_argument(
        "--regions",
        nargs="+",
        choices=REGIONS,
        default=list(REGIONS),
        help="Process one or more regions; small derived files are consolidated once all three exist.",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    manifest = pd.read_csv(args.manifest)
    manifest["year"] = pd.to_numeric(manifest["year"], errors="coerce").astype("Int64")
    boundary_collection = json.loads(args.boundaries.read_text(encoding="utf-8"))
    boundaries = {
        feature["properties"]["region_id"]: feature["geometry"]
        for feature in boundary_collection["features"]
        if feature["properties"].get("region_id") in REGIONS
    }
    if set(boundaries) != set(REGIONS):
        raise ValueError(
            f"Approved boundary file lacks required regions: {set(REGIONS) - set(boundaries)}"
        )
    all_records: list[dict] = []
    endpoint_records: list[dict] = []
    changes: dict[str, np.ndarray] = {}
    verified_inputs: list[dict] = []
    for region in args.regions:
        annual, wc_path = raster_paths(manifest, args.raster_dir, region)
        verified_inputs.extend(
            {"region": region, "year": y, "path": str(p)} for y, p in annual.items()
        )
        verified_inputs.append(
            {
                "region": region,
                "year": 2021,
                "path": str(wc_path),
                "role": "fixed_water_mask",
            }
        )
        region_records = summarize_region(region, annual, wc_path, boundaries[region])
        all_records.extend(region_records)
        pd.DataFrame(region_records).to_csv(
            args.output_dir / f"rq1_annual_summary_{region}.csv", index=False
        )
        endpoint, diff, _ = endpoint_change(
            region, annual, wc_path, boundaries[region], args.output_dir
        )
        endpoint_records.append(endpoint)
        pd.DataFrame([endpoint]).to_csv(
            args.output_dir / f"rq1_endpoint_common_valid_{region}.csv", index=False
        )
        changes[region] = diff

    # Consolidate from small derived files, allowing the large source rasters
    # to be downloaded, processed, and released one region at a time.
    summary_paths = [args.output_dir / f"rq1_annual_summary_{r}.csv" for r in REGIONS]
    endpoint_paths = [
        args.output_dir / f"rq1_endpoint_common_valid_{r}.csv" for r in REGIONS
    ]
    change_paths = [
        args.output_dir / f"{r}_ndvi_change_2025_minus_2019_10m.tif" for r in REGIONS
    ]
    if all(p.is_file() for p in summary_paths + endpoint_paths + change_paths):
        summary = pd.concat(
            [pd.read_csv(p) for p in summary_paths], ignore_index=True
        ).sort_values(["region", "year"])
        endpoint = pd.concat(
            [pd.read_csv(p) for p in endpoint_paths], ignore_index=True
        ).sort_values("region")
        summary.to_csv(args.output_dir / "rq1_annual_summary.csv", index=False)
        endpoint.to_csv(args.output_dir / "rq1_endpoint_common_valid.csv", index=False)
        plot_trends(summary, args.output_dir / "rq1_trends.png")
        consolidated_changes: dict[str, np.ndarray] = {}
        for region, path in zip(REGIONS, change_paths):
            with rasterio.open(path) as src:
                consolidated_changes[region] = src.read(1, masked=True).filled(np.nan)
        plot_changes(consolidated_changes, args.output_dir / "rq1_change_map.png")
        write_findings(summary, endpoint, args.output_dir / "rq1_findings.md")
    metadata = {
        "script": str(Path(__file__).resolve()),
        "manifest": str(args.manifest.resolve()),
        "approved_boundaries": str(args.boundaries.resolve()),
        "regions_processed_this_run": args.regions,
        "inputs": verified_inputs,
        "years": list(YEARS),
        "season": "October 1 inclusive through January 1 exclusive",
        "primary_sensor": "COPERNICUS/S2_SR_HARMONIZED",
        "fixed_mask": "ESA/WorldCover/v200/2021 class 80 excluded",
        "endpoint_sensitivity": "pairwise common-valid 2019 and 2025 pixels",
        "random_seed": None,
        "interpretation": "spectral greenness only",
        "versions": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "rasterio": rasterio.__version__,
        },
    }
    suffix = "_".join(args.regions)
    (args.output_dir / f"rq1_run_metadata_{suffix}.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    if set(args.regions) == set(REGIONS):
        (args.output_dir / "rq1_run_metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
