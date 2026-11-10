#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Recompute selected/all Phase 2 claims from staged rasters without importing the original analyst implementations.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Independent Phase 2 verification from original staged GeoTIFFs.

This script deliberately does not import the four analyst modules.  It reads
their outputs only as claims to test, then recomputes selected/all metrics
from the manifest-verified raster inputs using separate implementations.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "phase2_analysis"
RASTERS = P2 / "work" / "rasters"
OUT = P2 / "05_validation"
REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
YEARS = tuple(range(2019, 2026))
GRID_X0, GRID_Y0, BLOCK = 180000.0, 2520000.0, 500.0
TOL = 2e-7


def md5(path: Path) -> str:
    """Compute MD5 for comparison with recorded Drive file checksums, not for security."""
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def add(
    rows: list[dict],
    bundle: str,
    check: str,
    status: str,
    observed,
    expected,
    tolerance="",
    evidence="",
):
    """Append an independently observed check with expected value, tolerance and evidence."""
    rows.append(
        {
            "bundle": bundle,
            "check": check,
            "status": status,
            "observed": observed,
            "expected": expected,
            "tolerance": tolerance,
            "evidence": evidence,
        }
    )


def close(a, b, tol=TOL):
    """Compare numerical values with the stated absolute tolerance."""
    return bool(abs(float(a) - float(b)) <= tol)


def band(src, name):
    """Resolve the required named raster band."""
    ds = [str(x or "") for x in src.descriptions]
    return ds.index(name) + 1


def boundaries():
    """Read study geometries and select the implemented region identifiers."""
    data = json.loads(
        (ROOT / "outputs/01_scope/approved_or_provisional_areas.geojson").read_text()
    )
    return {
        f["properties"]["region_id"]: f["geometry"]
        for f in data["features"]
        if f["properties"].get("region_id") in REGIONS
    }


def input_integrity(rows):
    """Confirm existence, file size and checksum for the required staged rasters."""
    manifest = pd.read_csv(ROOT / "outputs/04_exports/export_manifest.csv")
    phase = manifest[
        manifest["product"].isin(
            ["S2_NATIVE_10M", "S2_L8_ALIGNED_30M", "WORLDCOVER_REFERENCE_2021"]
        )
    ]
    for rec in phase.itertuples(index=False):
        path = RASTERS / rec.notes
        exists = path.is_file()
        observed_size = path.stat().st_size if exists else -1
        observed_md5 = md5(path) if exists else "MISSING"
        expected_md5 = str(rec.checksum).split(":", 1)[-1]
        passed = (
            exists
            and observed_size == int(rec.output_total_size_bytes)
            and observed_md5 == expected_md5
        )
        add(
            rows,
            "INPUT",
            f"manifest size+MD5 {rec.notes}",
            "PASS" if passed else "FAIL",
            f"exists={exists}; bytes={observed_size}; md5={observed_md5}",
            f"bytes={int(rec.output_total_size_bytes)}; md5={expected_md5}",
            "exact",
            "export_manifest.csv",
        )


def q1(rows):
    """Independently check the recorded annual and endpoint NDVI claims."""
    claims = pd.read_csv(P2 / "rq1/rq1_annual_summary.csv").set_index(
        ["region", "year"]
    )
    eps = pd.read_csv(P2 / "rq1/rq1_endpoint_common_valid.csv").set_index("region")
    geoms = boundaries()
    # Multiple independently chosen annual cells, including all regions and endpoints.
    cases = [
        ("hong_kong_island", 2019),
        ("hong_kong_island", 2024),
        ("sha_tin_district", 2022),
        ("sha_tin_district", 2025),
        ("yuen_long_district", 2020),
        ("yuen_long_district", 2025),
    ]
    for region, year in cases:
        sp = RASTERS / f"CCST9083_{region}_{year}_S2_10m.tif"
        wp = RASTERS / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(sp) as s, rasterio.open(wp) as w:
            nd = s.read(band(s, "S2_NDVI"), masked=True).filled(np.nan)
            wc = w.read(1, masked=True).filled(0)
            geom = transform_geom("EPSG:4326", s.crs, geoms[region])
            inside = geometry_mask(
                [geom],
                out_shape=nd.shape,
                transform=s.transform,
                invert=True,
                all_touched=False,
            )
            valid = inside & (wc != 0) & (wc != 80) & np.isfinite(nd)
            vals = nd[valid].astype(np.float64)
        claim = claims.loc[(region, year)]
        for metric, observed in (
            ("mean", vals.mean()),
            ("median", np.median(vals)),
            ("valid_pixel_count", vals.size),
        ):
            expected = claim[metric]
            tol = 0 if metric == "valid_pixel_count" else TOL
            add(
                rows,
                "Q1",
                f"direct raster {region} {year} {metric}",
                "PASS" if abs(float(observed) - float(expected)) <= tol else "FAIL",
                observed,
                expected,
                tol,
                sp.name,
            )
    for region in REGIONS:
        a_path = RASTERS / f"CCST9083_{region}_2019_S2_10m.tif"
        b_path = RASTERS / f"CCST9083_{region}_2025_S2_10m.tif"
        w_path = RASTERS / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(a_path) as a, rasterio.open(b_path) as b, rasterio.open(
            w_path
        ) as w:
            av = a.read(band(a, "S2_NDVI"), masked=True).filled(np.nan)
            bv = b.read(band(b, "S2_NDVI"), masked=True).filled(np.nan)
            wc = w.read(1, masked=True).filled(0)
            geom = transform_geom("EPSG:4326", a.crs, geoms[region])
            inside = geometry_mask(
                [geom],
                out_shape=av.shape,
                transform=a.transform,
                invert=True,
                all_touched=False,
            )
            valid = inside & (wc != 0) & (wc != 80) & np.isfinite(av) & np.isfinite(bv)
            diff = bv[valid].astype(np.float64) - av[valid].astype(np.float64)
        claim = eps.loc[region]
        tests = {
            "common_valid_pixel_count": diff.size,
            "mean_ndvi_change_common": diff.mean(),
            "median_ndvi_change_common": np.median(diff),
            "fraction_increase": np.mean(diff > 0),
        }
        for metric, observed in tests.items():
            tol = 0 if metric == "common_valid_pixel_count" else TOL
            add(
                rows,
                "Q1",
                f"endpoint raster {region} {metric}",
                (
                    "PASS"
                    if abs(float(observed) - float(claim[metric])) <= tol
                    else "FAIL"
                ),
                observed,
                claim[metric],
                tol,
                f"{a_path.name}; {b_path.name}",
            )


def q2(rows):
    """Independently check the recorded provisional-block contrasts."""
    blocks = pd.read_csv(P2 / "rq2/rq2_block_annual_stats.csv")
    stats = pd.read_csv(P2 / "rq2/rq2_zone_stats.csv")
    contrasts = pd.read_csv(P2 / "rq2/rq2_contrasts.csv")
    # Rebuild all published means and contrasts from the block table.
    inc = blocks[blocks["included_in_zone_summary"] == True].copy()  # noqa: E712
    grp = inc.groupby(["region", "year", "zone"])["mean_ndvi"].agg(
        ["count", "mean", "median"]
    )
    for claim in stats.itertuples(index=False):
        got = grp.loc[(claim.region, claim.year, claim.zone)]
        checks = (
            ("n_blocks", got["count"], claim.n_blocks, 0),
            ("mean_block_ndvi", got["mean"], claim.mean_block_ndvi, 1e-12),
            ("median_block_ndvi", got["median"], claim.median_block_ndvi, 1e-12),
        )
        for metric, observed, expected, tol in checks:
            add(
                rows,
                "Q2",
                f"block-table aggregation {claim.region} {claim.year} {claim.zone} {metric}",
                "PASS" if abs(float(observed) - float(expected)) <= tol else "FAIL",
                observed,
                expected,
                tol,
                "rq2_block_annual_stats.csv",
            )
    for claim in contrasts.itertuples(index=False):
        u = grp.loc[(claim.region, claim.year, "urban"), "mean"]
        p = grp.loc[(claim.region, claim.year, "peri_urban"), "mean"]
        got = u - p
        add(
            rows,
            "Q2",
            f"contrast recomputation {claim.region} {claim.year}",
            "PASS" if close(got, claim.urban_minus_peri_urban_ndvi, 1e-12) else "FAIL",
            got,
            claim.urban_minus_peri_urban_ndvi,
            1e-12,
            "rq2_block_annual_stats.csv",
        )
    # Directly re-extract six spatial blocks from the original rasters.
    cases = [
        ("hong_kong_island", 2019, "urban"),
        ("hong_kong_island", 2025, "peri_urban"),
        ("sha_tin_district", 2021, "peri_urban"),
        ("sha_tin_district", 2024, "urban"),
        ("yuen_long_district", 2020, "urban"),
        ("yuen_long_district", 2025, "peri_urban"),
    ]
    for region, year, zone in cases:
        claim = inc[
            (inc.region == region) & (inc.year == year) & (inc.zone == zone)
        ].iloc[
            len(inc[(inc.region == region) & (inc.year == year) & (inc.zone == zone)])
            // 2
        ]
        sp = RASTERS / claim.source_file
        wp = RASTERS / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(sp) as s, rasterio.open(wp) as w:
            nd = s.read(band(s, "S2_NDVI"), masked=True).filled(np.nan)
            wc = w.read(1, masked=True).filled(0)
            xs = s.transform.c + (np.arange(s.width) + 0.5) * s.transform.a
            ys = s.transform.f + (np.arange(s.height) + 0.5) * s.transform.e
            bx = np.floor((xs - GRID_X0) / BLOCK).astype(int)
            by = np.floor((GRID_Y0 - ys) / BLOCK).astype(int)
            rr = by == int(claim.grid_row)
            cc = bx == int(claim.grid_col)
            block_nd = nd[np.ix_(rr, cc)]
            block_wc = wc[np.ix_(rr, cc)]
            land = np.isin(block_wc, [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]) & (
                block_wc != 80
            )
            valid = land & np.isfinite(block_nd) & (block_nd >= -1) & (block_nd <= 1)
            got = float(block_nd[valid].astype(np.float64).mean())
        add(
            rows,
            "Q2",
            f"direct block raster {claim.block_id} {year} mean_ndvi",
            "PASS" if close(got, claim.mean_ndvi, 1e-12) else "FAIL",
            got,
            claim.mean_ndvi,
            1e-12,
            sp.name,
        )
    add(
        rows,
        "Q2",
        "independent semantic zone validation",
        "QUALIFIED",
        False,
        True,
        "human/independent imagery needed",
        "WorldCover built-up fractions define provisional blocks; no confirmed planning/field labels",
    )


def metrics(a, b):
    """Compute paired sensor agreement using numerical arrays."""
    d = a.astype(np.float64) - b.astype(np.float64)
    am, bm = math.fsum(map(float, a)) / len(a), math.fsum(map(float, b)) / len(b)
    cov = math.fsum((float(x) - am) * (float(y) - bm) for x, y in zip(a, b))
    den = math.sqrt(
        math.fsum((float(x) - am) ** 2 for x in a)
        * math.fsum((float(y) - bm) ** 2 for y in b)
    )
    return {
        "n": len(d),
        "bias_s2_minus_l8": math.fsum(map(float, d)) / len(d),
        "mae": math.fsum(abs(float(x)) for x in d) / len(d),
        "rmse": math.sqrt(math.fsum(float(x) * float(x) for x in d) / len(d)),
        "pearson_r": cov / den,
    }


def q3a(rows):
    """Independently check common-grid Sentinel-2 and Landsat agreement."""
    table = pd.read_csv(P2 / "rq3a/data/rq3a_metrics.csv")
    annual = table[table.aggregation_level == "region_year"].copy()
    annual["year"] = annual["year"].astype(int)
    claims = annual.set_index(["region_id", "year"])
    arrays = {r: [[], []] for r in REGIONS}
    all_a = []
    all_b = []
    for region in REGIONS:
        for year in YEARS:
            path = RASTERS / f"CCST9083_{region}_{year}_S2_L8_aligned_30m.tif"
            with rasterio.open(path) as s:
                t = s.transform
                meta_ok = (
                    s.crs.to_epsg() == 32650
                    and s.count == 8
                    and tuple(s.descriptions)
                    == (
                        "S2_NDVI",
                        "S2_SAVI",
                        "S2_EVI",
                        "S2_GREEN_RED_RATIO",
                        "L8_NDVI",
                        "L8_SAVI",
                        "L8_EVI",
                        "L8_GREEN_RED_RATIO",
                    )
                    and abs(t.a - 30) < 1e-12
                    and abs(t.e + 30) < 1e-12
                    and t.b == 0
                    and t.d == 0
                    and abs((t.c - GRID_X0) % 30) < 1e-9
                    and abs((GRID_Y0 - t.f) % 30) < 1e-9
                )
                data = s.read()
                valid_bands = np.isfinite(data) & (data != s.nodata)
                mask_equal = bool(np.all(valid_bands == valid_bands[0]))
                valid = valid_bands[0]
                a = data[0][valid].astype(np.float64)
                b = data[4][valid].astype(np.float64)
            add(
                rows,
                "Q3A",
                f"grid/band/common-mask {region} {year}",
                "PASS" if meta_ok and mask_equal else "FAIL",
                f"metadata={meta_ok}; masks={mask_equal}",
                "EPSG:32650; aligned 30m; 8 expected bands; identical masks",
                "exact",
                path.name,
            )
            got = metrics(a, b)
            claim = claims.loc[(region, year)]
            for m in ("n", "bias_s2_minus_l8", "mae", "rmse", "pearson_r"):
                tol = 0 if m == "n" else 2e-12
                add(
                    rows,
                    "Q3A",
                    f"raw aligned raster {region} {year} {m}",
                    "PASS" if abs(float(got[m]) - float(claim[m])) <= tol else "FAIL",
                    got[m],
                    claim[m],
                    tol,
                    path.name,
                )
            arrays[region][0].append(a)
            arrays[region][1].append(b)
            all_a.append(a)
            all_b.append(b)
    for region in REGIONS:
        got = metrics(
            np.concatenate(arrays[region][0]), np.concatenate(arrays[region][1])
        )
        claim = table[
            (table.aggregation_level == "region_all_years")
            & (table.region_id == region)
        ].iloc[0]
        for m in ("n", "bias_s2_minus_l8", "mae", "rmse", "pearson_r"):
            tol = 0 if m == "n" else 2e-12
            add(
                rows,
                "Q3A",
                f"pooled {region} {m}",
                "PASS" if abs(float(got[m]) - float(claim[m])) <= tol else "FAIL",
                got[m],
                claim[m],
                tol,
                "21 aligned rasters",
            )
    got = metrics(np.concatenate(all_a), np.concatenate(all_b))
    claim = table[table.aggregation_level == "all_regions_years"].iloc[0]
    for m in ("n", "bias_s2_minus_l8", "mae", "rmse", "pearson_r"):
        tol = 0 if m == "n" else 2e-12
        add(
            rows,
            "Q3A",
            f"overall pooled {m}",
            "PASS" if abs(float(got[m]) - float(claim[m])) <= tol else "FAIL",
            got[m],
            claim[m],
            tol,
            "21 aligned rasters",
        )


def auc(labels, scores):
    """Compute AUC from average ranks, preserving tied-score treatment."""
    labels = np.asarray(labels, dtype=int)
    scores = np.asarray(scores, dtype=float)
    n1 = int(labels.sum())
    n0 = len(labels) - n1
    ranks = rankdata(scores, method="average")
    return float((ranks[labels == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def bal_acc(labels, pred):
    """Compute balanced accuracy from class-specific recalls."""
    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    return float(
        ((pred[labels == 1] == 1).mean() + (pred[labels == 0] == 0).mean()) / 2
    )


def q3b(rows):
    """Independently check the saved candidate-label discrimination results."""
    s = pd.read_csv(P2 / "rq3b/rq3b_samples.csv")
    m = pd.read_csv(P2 / "rq3b/rq3b_metrics.csv")
    add(
        rows,
        "Q3B",
        "unique sample IDs",
        "PASS" if not s.sample_id.duplicated().any() else "FAIL",
        s.sample_id.nunique(),
        len(s),
        0,
        "rq3b_samples.csv",
    )
    splitmax = s.groupby("superblock_2km").split.nunique().max()
    add(
        rows,
        "Q3B",
        "no 2km-superblock train/test leakage",
        "PASS" if splitmax == 1 else "FAIL",
        splitmax,
        1,
        0,
        "rq3b_samples.csv",
    )
    common = np.isfinite(s[["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]].to_numpy()).all()
    add(
        rows,
        "Q3B",
        "all indices share common finite samples",
        "PASS" if common else "FAIL",
        common,
        True,
        "exact",
        "rq3b_samples.csv",
    )
    # Verify every sample value and candidate label directly at raster coordinates.
    max_err = {k: 0.0 for k in ("NDVI", "SAVI", "EVI", "GREEN_RED_RATIO")}
    label_errors = 0
    purity_errors = 0
    formula_errors = {k: 0.0 for k in max_err}
    for region in REGIONS:
        part = s[s.region == region]
        sp = RASTERS / f"CCST9083_{region}_2021_S2_10m.tif"
        wp = RASTERS / f"CCST9083_{region}_WorldCover_2021_10m.tif"
        with rasterio.open(sp) as sr, rasterio.open(wp) as wr:
            dat = sr.read()
            wc = wr.read(1)
            desc = list(sr.descriptions)
            for rec in part.itertuples(index=False):
                r, c = int(rec.raster_row), int(rec.raster_col)
                for name in max_err:
                    direct = float(dat[desc.index("S2_" + name), r, c])
                    max_err[name] = max(
                        max_err[name], abs(direct - float(getattr(rec, name)))
                    )
                if int(wc[r, c]) != int(rec.worldcover_class):
                    label_errors += 1
                if not np.all(wc[r - 1 : r + 2, c - 1 : c + 2] == wc[r, c]):
                    purity_errors += 1
                blue, green, red, nir = map(
                    float,
                    (
                        dat[desc.index("S2_BLUE"), r, c],
                        dat[desc.index("S2_GREEN"), r, c],
                        dat[desc.index("S2_RED"), r, c],
                        dat[desc.index("S2_NIR"), r, c],
                    ),
                )
                formulas = {
                    "NDVI": (nir - red) / (nir + red),
                    "SAVI": 1.5 * (nir - red) / (nir + red + 0.5),
                    "EVI": 2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1),
                    "GREEN_RED_RATIO": green / red,
                }
                for name, val in formulas.items():
                    formula_errors[name] = max(
                        formula_errors[name], abs(val - float(getattr(rec, name)))
                    )
    for name in max_err:
        add(
            rows,
            "Q3B",
            f"sample values direct from raster {name}",
            "PASS" if max_err[name] < 1e-12 else "FAIL",
            max_err[name],
            0,
            1e-12,
            "all 2719 sample locations",
        )
        add(
            rows,
            "Q3B",
            f"index formula from reflectance {name}",
            "PASS" if formula_errors[name] < 2e-6 else "FAIL",
            formula_errors[name],
            0,
            2e-6,
            "all 2719 sample locations",
        )
    add(
        rows,
        "Q3B",
        "WorldCover candidate labels direct",
        "PASS" if label_errors == 0 else "FAIL",
        label_errors,
        0,
        0,
        "all sample locations",
    )
    add(
        rows,
        "Q3B",
        "3x3 WorldCover purity direct",
        "PASS" if purity_errors == 0 else "FAIL",
        purity_errors,
        0,
        0,
        "all sample locations",
    )
    # Independently recompute primary held-out AUC and balanced accuracy using stored training threshold.
    base = s[s.worldcover_class.isin([30, 50])].copy()
    base["label"] = (base.worldcover_class == 30).astype(int)
    test = base[base.split == "test"]
    for name in ("NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"):
        claim = m[
            (m.scenario == "grassland_vs_built")
            & (m["index"] == name)
            & (m.value_policy == "raw_common_samples")
        ].iloc[0]
        got_auc = auc(test.label, test[name])
        got_ba = bal_acc(
            test.label, (test[name] >= claim.training_selected_threshold).astype(int)
        )
        add(
            rows,
            "Q3B",
            f"held-out AUC {name}",
            "PASS" if close(got_auc, claim.test_auc, 1e-12) else "FAIL",
            got_auc,
            claim.test_auc,
            1e-12,
            "rq3b_samples.csv",
        )
        add(
            rows,
            "Q3B",
            f"held-out balanced accuracy {name}",
            "PASS" if close(got_ba, claim.test_balanced_accuracy, 1e-12) else "FAIL",
            got_ba,
            claim.test_balanced_accuracy,
            1e-12,
            "training threshold applied to test only",
        )
    # Candidate labels are not independently validated: qualification is mandatory.
    add(
        rows,
        "Q3B",
        "independent semantic label validation",
        "QUALIFIED",
        False,
        True,
        "human/independent imagery needed",
        "WorldCover is satellite-derived candidate reference",
    )


def main():
    """Run this script’s workflow: Recompute selected/all Phase 2 claims from staged rasters without importing the original analyst implementations."""
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    input_integrity(rows)
    q1(rows)
    q2(rows)
    q3a(rows)
    q3b(rows)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "verification_checks.csv", index=False)
    summary = {
        "total_checks": len(df),
        "pass": int((df.status == "PASS").sum()),
        "fail": int((df.status == "FAIL").sum()),
        "qualified": int((df.status == "QUALIFIED").sum()),
        "by_bundle": df.groupby(["bundle", "status"])
        .size()
        .unstack(fill_value=0)
        .to_dict(orient="index"),
    }
    (OUT / "verification_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if summary["fail"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
