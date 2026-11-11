#!/usr/bin/env python3
"""Rebuild four-district Q1/Q2/Q3A/Q3B from verified native/aligned rasters.

No network, credentials, or implicit downloads. Old products are read-only.
A different Kowloon district requires its own acquired data, never a rename.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import (
    transform_geom,
    reproject,
    Resampling,
    transform as transform_coords,
)
from scipy.ndimage import maximum_filter, minimum_filter
from scipy.spatial import cKDTree
from scipy.stats import rankdata, spearmanr

INDICES = ["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]
WC_CLASSES = [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]
SEED = 9083


def digest(path, algorithm="sha256"):
    """Hash actual bytes, not filenames or pre-existing success flags."""
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n")


def grid(src):
    t = src.transform
    return (str(src.crs), src.width, src.height, t.a, t.b, t.c, t.d, t.e, t.f)


def read_raster(path, geom, bands=None):
    """Pixel-centre boundary inclusion, with explicit nodata/finite masks."""
    with rasterio.open(path) as src:
        if src.crs.to_epsg() != 32650:
            raise ValueError(f"Wrong CRS {path}")
        if src.transform.b or src.transform.d:
            raise ValueError("Rotated grid unsupported")
        polygon = transform_geom("EPSG:4326", src.crs, geom)
        inside = geometry_mask(
            [polygon],
            out_shape=(src.height, src.width),
            transform=src.transform,
            invert=True,
            all_touched=False,
        )
        if bands is None:
            expected = (
                [f"S2_{v}" for v in ["BLUE", "GREEN", "RED", "NIR"] + INDICES]
                if "S2_10m" in path.name or "S2_native10m" in path.name
                else [f"{sensor}_{v}" for sensor in ["S2", "L8"] for v in INDICES]
            )
            if tuple(src.descriptions) != tuple(expected):
                raise ValueError(
                    f"Band order/descriptions mismatch: {path.name} {src.descriptions}"
                )
        a = src.read(indexes=bands, masked=True).astype("float64").filled(np.nan)
        a[..., ~inside] = np.nan
        return a, inside, src.transform, grid(src)


def coordinates(shape, t):
    rr, cc = np.indices(shape)
    return t.c + (cc + 0.5) * t.a, t.f + (rr + 0.5) * t.e


def blocks(x, y, size=500):
    return np.floor((x - 180000) / size).astype("int64"), np.floor(
        (2520000 - y) / size
    ).astype("int64")


def split(sx, sy):
    """Global coordinates only. Administrative labels cannot change the split."""
    n = int(hashlib.sha256(f"{SEED}|{sx}|{sy}".encode()).hexdigest()[:8], 16) % 10
    return "test" if n < 3 else "train"


def pixel_priority(x, y):
    """Fixed coordinate hash for reproducible, district-independent sampling."""
    # UTM pixel centres are exact 5 m offsets; uint64 mixing intentionally wraps.
    a = (
        (np.rint(x).astype("uint64") * np.uint64(0x9E3779B185EBCA87))
        ^ (np.rint(y).astype("uint64") * np.uint64(0xC2B2AE3D27D4EB4F))
        ^ np.uint64(SEED)
    )
    a ^= a >> np.uint64(30)
    a *= np.uint64(0xBF58476D1CE4E5B9)
    a ^= a >> np.uint64(27)
    a *= np.uint64(0x94D049BB133111EB)
    return a ^ (a >> np.uint64(31))


def auc(y, s):
    y = np.asarray(y).astype(int)
    s = np.asarray(s, float)
    n = int(y.sum())
    m = len(y) - n
    if not n or not m:
        return np.nan
    return float((rankdata(s)[y == 1].sum() - n * (n + 1) / 2) / (n * m))


def balanced_accuracy(y, p):
    y = np.asarray(y).astype(int)
    p = np.asarray(p).astype(int)
    if len(np.unique(y)) < 2:
        return np.nan
    return float(((p[y == 1] == 1).mean() + (p[y == 0] == 0).mean()) / 2)


def threshold(y, s):
    """Choose an actual maximizing threshold, never an untested tied midpoint."""
    s = np.asarray(s, float)
    u = np.unique(s)
    if len(u) == 0 or len(np.unique(y)) < 2:
        return np.nan, np.nan
    c = np.r_[np.nextafter(u[0], -np.inf), u, np.nextafter(u[-1], np.inf)]
    values = np.array([balanced_accuracy(y, s >= v) for v in c])
    best = np.flatnonzero(np.isclose(values, values.max(), atol=1e-12, rtol=0))
    j = best[(len(best) - 1) // 2]
    return float(c[j]), float(values[j])


def q2_zone(built, water, coverage, cfg):
    if (
        coverage < cfg["valid_boundary_fraction_min"]
        or water > cfg["water_fraction_max"]
    ):
        return "excluded"
    if built >= cfg["dense_built_min"]:
        return "dense_built"
    if cfg["mixed_built_min"] <= built <= cfg["mixed_built_max"]:
        return "mixed_built"
    return "excluded"


def q2_contrast(frame, cfg, reps=2000):
    """Resample global 2 km clusters jointly, preserving cross-zone covariance."""
    f = frame[
        frame.zone.isin(["dense_built", "mixed_built"]) & frame.ndvi_mean.notna()
    ].copy()
    a = f[f.zone == "dense_built"]
    b = f[f.zone == "mixed_built"]
    row = {
        "dense_n": len(a),
        "mixed_n": len(b),
        "cluster_n": f.cluster_2km.nunique(),
        "dense_mean": a.ndvi_mean.mean(),
        "mixed_mean": b.ndvi_mean.mean(),
        "mixed_minus_dense": b.ndvi_mean.mean() - a.ndvi_mean.mean(),
        "ci_low": np.nan,
        "ci_high": np.nan,
        "bootstrap_valid_replicates": 0,
        "status": "INSUFFICIENT_GROUP_BLOCKS",
    }
    if min(len(a), len(b)) < cfg["min_blocks_per_group"]:
        return row
    if f.cluster_2km.nunique() < cfg["min_clusters_for_interval"]:
        row["status"] = "DESCRIPTIVE_TOO_FEW_CLUSTERS"
        return row
    agg = f.pivot_table(
        index="cluster_2km",
        columns="zone",
        values="ndvi_mean",
        aggfunc=["sum", "count"],
        fill_value=0,
    )
    sums = np.stack([agg[("sum", "dense_built")], agg[("sum", "mixed_built")]], axis=1)
    nums = np.stack(
        [agg[("count", "dense_built")], agg[("count", "mixed_built")]], axis=1
    )
    rng = np.random.default_rng(SEED)
    estimates = []
    for _ in range(reps):
        ix = rng.integers(len(sums), size=len(sums))
        n = nums[ix].sum(axis=0)
        if n.min() > 0:
            means = sums[ix].sum(axis=0) / n
            estimates.append(means[1] - means[0])
    row["bootstrap_valid_replicates"] = len(estimates)
    if len(estimates) >= 0.8 * reps:
        row["ci_low"], row["ci_high"] = np.quantile(estimates, [0.025, 0.975])
        row["status"] = "EXPLORATORY_CLUSTER_INTERVAL"
    else:
        row["status"] = "INSUFFICIENT_BOOTSTRAP_REPLICATES"
    return row


def scenario(samples, name):
    f = samples[
        samples.worldcover_class.isin(
            [30, 50] if name == "grassland_vs_built" else [10, 30, 50]
        )
    ].copy()
    f["label"] = (f.worldcover_class != 50).astype(int)
    return f


def q3b_metrics(samples, reps):
    """Train-only thresholds; common-site paired bootstrap and distance sensitivity."""
    metric_rows = []
    paired = []
    sensitivities = []
    for name in ["grassland_vs_built", "tree_or_grass_vs_built"]:
        f = scenario(samples, name)
        train = f[f.split == "train"]
        test = f[f.split == "test"].copy()
        if min(train.label.nunique(), test.label.nunique()) < 2:
            raise ValueError(f"One-class scenario {name}")
        # One common same-scenario distance definition for every index.
        test["nearest_training_m"] = cKDTree(train[["utm_x", "utm_y"]]).query(
            test[["utm_x", "utm_y"]], k=1
        )[0]
        clusters = list(test.superblock_2km.unique())
        group_ix = [
            np.flatnonzero(test.superblock_2km.to_numpy() == v) for v in clusters
        ]
        ys = test.label.to_numpy()
        scores = test[INDICES].to_numpy()
        rng = np.random.default_rng(SEED)
        boots = []
        for _ in range(reps):
            ix = np.concatenate(
                [group_ix[k] for k in rng.integers(len(clusters), size=len(clusters))]
            )
            if len(np.unique(ys[ix])) == 2:
                boots.append([auc(ys[ix], scores[ix, j]) for j in range(4)])
        boot = np.asarray(boots)
        for j, index in enumerate(INDICES):
            cut, train_ba = threshold(train.label, train[index])
            lo, hi = (
                np.quantile(boot[:, j], [0.025, 0.975])
                if len(boot) >= 0.8 * reps
                else [np.nan, np.nan]
            )
            metric_rows.append(
                {
                    "scenario": name,
                    "index": index,
                    "train_n": len(train),
                    "test_n": len(test),
                    "train_clusters": train.superblock_2km.nunique(),
                    "test_clusters": len(clusters),
                    "train_positive_n": int(train.label.sum()),
                    "test_positive_n": int(test.label.sum()),
                    "test_auc": auc(ys, scores[:, j]),
                    "auc_ci_low": lo,
                    "auc_ci_high": hi,
                    "bootstrap_valid_replicates": len(boot),
                    "threshold": cut,
                    "train_balanced_accuracy": train_ba,
                    "test_balanced_accuracy": balanced_accuracy(
                        ys, scores[:, j] >= cut
                    ),
                    "reference_status": "PROVISIONAL_NOT_INDEPENDENT",
                }
            )
            for buffer in [0, 100, 500, 1000]:
                part = test[test.nearest_training_m >= buffer]
                sensitivities.append(
                    {
                        "scenario": name,
                        "index": index,
                        "buffer_m": buffer,
                        "test_n": len(part),
                        "positive_n": int(part.label.sum()),
                        "negative_n": int((part.label == 0).sum()),
                        "test_clusters": part.superblock_2km.nunique(),
                        "test_auc": auc(part.label, part[index]),
                        "test_balanced_accuracy": balanced_accuracy(
                            part.label, part[index] >= cut
                        ),
                        "threshold_used": cut,
                        "threshold_training_policy": "original_unbuffered_training_samples",
                        "status": (
                            "DEFINED"
                            if part.label.nunique() == 2
                            else "ONE_CLASS_OR_EMPTY"
                        ),
                    }
                )
            for k in range(j):
                low, high = (
                    np.quantile(boot[:, j] - boot[:, k], [0.025, 0.975])
                    if len(boot) >= 0.8 * reps
                    else [np.nan, np.nan]
                )
                paired.append(
                    {
                        "scenario": name,
                        "index_a": index,
                        "index_b": INDICES[k],
                        "auc_a_minus_b": auc(ys, scores[:, j]) - auc(ys, scores[:, k]),
                        "ci_low": low,
                        "ci_high": high,
                        "valid_replicates": len(boot),
                    }
                )
        for district, p in test.groupby("district"):
            for index in INDICES:
                cut, _ = threshold(train.label, train[index])
                sensitivities.append(
                    {
                        "scenario": name,
                        "index": index,
                        "buffer_m": "district_only",
                        "district": district,
                        "test_n": len(p),
                        "positive_n": int(p.label.sum()),
                        "negative_n": int((p.label == 0).sum()),
                        "test_clusters": p.superblock_2km.nunique(),
                        "test_auc": auc(p.label, p[index]),
                        "test_balanced_accuracy": balanced_accuracy(
                            p.label, p[index] >= cut
                        ),
                        "threshold_used": cut,
                        "threshold_training_policy": "original_unbuffered_training_samples",
                        "status": (
                            "DEFINED"
                            if p.label.nunique() == 2
                            else "ONE_CLASS_OR_EMPTY"
                        ),
                    }
                )
        # EVI policy sensitivity is explicit, not a change to common raw samples.
        raw = f[f.EVI.between(-1, 1)]
        tr = raw[raw.split == "train"]
        te = raw[raw.split == "test"]
        cut, _ = threshold(tr.label, tr.EVI)
        sensitivities.append(
            {
                "scenario": name,
                "index": "EVI",
                "buffer_m": "EVI_minus1_to1",
                "test_n": len(te),
                "positive_n": int(te.label.sum()),
                "negative_n": int((te.label == 0).sum()),
                "test_auc": auc(te.label, te.EVI),
                "test_balanced_accuracy": balanced_accuracy(te.label, te.EVI >= cut),
                "threshold_used": cut,
                "threshold_training_policy": "EVI_restricted_training_samples",
                "status": "RETRAINED_ON_RESTRICTED_TRAIN_ONLY",
            }
        )
    return pd.DataFrame(metric_rows), pd.DataFrame(paired), pd.DataFrame(sensitivities)


def validate_config(cfg):
    """Reject unsupported method edits rather than silently ignoring config values."""
    expected = {
        ("q2", "block_m"): 500,
        ("q2", "cluster_m"): 2000,
        ("q3b", "sample_block_m"): 500,
        ("q3b", "split_block_m"): 2000,
        ("q3b", "seed"): SEED,
        ("q3b", "test_hash_buckets"): 3,
        ("q3b", "purity_neighborhood_pixels"): 3,
        ("q3b", "buffer_sensitivity_m"): [0, 100, 500, 1000],
    }
    for (section, name), value in expected.items():
        if cfg[section][name] != value:
            raise ValueError(
                f"Unsupported method setting {section}.{name}; expected {value}"
            )
    if cfg["crs"] != "EPSG:32650" or cfg["grid_origin"] != [180000, 2520000]:
        raise ValueError("This implementation requires its documented fixed UTM grid")
    if (
        cfg["season_start"] != "10-01"
        or cfg["season_end_exclusive"] != "01-01_NEXT_YEAR"
    ):
        raise ValueError("Input acquisition is defined for October–December only")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--project-root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    p.add_argument("--config", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--districts", default="")
    p.add_argument("--bootstrap-replicates", type=int, default=2000)
    args = p.parse_args()
    root = args.project_root.resolve()
    base = Path(__file__).resolve().parent
    cfg = json.loads((args.config or base / "design.json").read_text())
    validate_config(cfg)
    out = args.output or base / "results"
    out.mkdir(parents=True, exist_ok=True)
    wanted = args.districts.split(",") if args.districts else list(cfg["districts"])
    boundary_path = root / "outputs/01_scope/source_hksar_18_district_boundary.json"
    source = json.loads(boundary_path.read_text())
    by_name = {f["properties"]["District"]: f["geometry"] for f in source["features"]}
    old = root / "phase2_analysis/work/rasters"
    new = base / "data"
    legacy = pd.read_csv(root / "outputs/04_exports/export_manifest.csv")
    records = {
        str(r["notes"]): r
        for _, r in legacy.iterrows()
        if str(r["notes"]).endswith(".tif")
    }
    manifest = []
    geometries = []
    annual = []
    endpoints = []
    audit = []
    blockyears = []
    q3a = []
    samples = []
    coverage = []
    for district in wanted:
        meta = cfg["districts"][district]
        geom = by_name[meta["official_name"]]
        source_region = meta["source_region"]
        geometries.append(
            {
                "type": "Feature",
                "geometry": geom,
                "properties": {
                    "district": district,
                    **meta,
                    "scope_status": cfg["scope_status"],
                },
            }
        )

        def path(product, year=None):
            label = f"{year}_{product}" if year is not None else product
            name = f"CCST9083_{source_region}_{label}.tif"
            acquisition = None
            if source_region == cfg["kowloon_district"]:
                acq = json.loads((new / "acquisition_manifest.json").read_text())
                if acq["district"] != meta["official_name"]:
                    raise ValueError(
                        "Acquired district differs from the requested district; acquire the new district rather than relabeling"
                    )
                acquisition = (
                    acq["worldcover_2021"]
                    if year is None
                    else acq["years"][str(year)][
                        {"S2_10m": "s2_native10", "S2_L8_aligned_30m": "aligned30"}[
                            product
                        ]
                    ]
                )
                candidate = root / acquisition["path"]
                name = candidate.name
                if acq["boundary_sha256"] != digest(boundary_path):
                    raise ValueError("Acquisition boundary source differs")
            else:
                candidate = old / name
            if not candidate.exists():
                raise FileNotFoundError(f"Required input missing: {candidate}")
            sha = digest(candidate)
            if acquisition is not None and (
                sha != acquisition["sha256"]
                or candidate.stat().st_size != acquisition["bytes"]
                or acquisition["qa"]["status"] != "VERIFIED"
            ):
                raise ValueError(f"New input verification failed {name}")
            if source_region != cfg["kowloon_district"]:
                rec = records.get(name)
                if (
                    rec is None
                    or digest(candidate, "md5") != rec["checksum"].split(":")[-1]
                ):
                    raise ValueError(f"Legacy checksum mismatch {name}")
            manifest.append(
                {
                    "district": district,
                    "file": name,
                    "sha256": sha,
                    "bytes": candidate.stat().st_size,
                    "source": (
                        "new_earth_engine_download"
                        if source_region == cfg["kowloon_district"]
                        else "verified_existing_export_with_fresh_district_mask"
                    ),
                }
            )
            return candidate

        wc_path = path("WorldCover_2021_10m")
        wca, inside, t, g = read_raster(wc_path, geom, [1])
        wc = wca[0]
        wcgood = np.isin(wc, WC_CLASSES)
        land = wcgood & (wc != 80)
        if not land.any():
            raise ValueError(f"No fixed valid land in acquired raster for {district}")
        x, y = coordinates(wc.shape, t)
        bx, by = blocks(x, y)
        sx, sy = blocks(x, y, 2000)
        if t.a != 10 or t.e != -10:
            raise ValueError("Expected native 10m grid")
        keys = sorted(set(zip(bx[wcgood].tolist(), by[wcgood].tolist())))
        block_masks = {}
        district_audit = []
        for xx, yy in keys:
            m = (bx == xx) & (by == yy) & wcgood
            n = int(m.sum())
            built = float((wc[m] == 50).mean())
            water = float((wc[m] == 80).mean())
            fraction = n / 2500
            zone = q2_zone(built, water, fraction, cfg["q2"])
            bid = f"{district}|{xx}|{yy}"
            cluster = f"{xx//4}|{yy//4}"
            row = {
                "district": district,
                "block_id": bid,
                "block_x": xx,
                "block_y": yy,
                "cluster_2km": cluster,
                "valid_wc_pixels": n,
                "land_pixels": int((m & land).sum()),
                "built_pixels": int((wc[m] == 50).sum()),
                "water_pixels": int((wc[m] == 80).sum()),
                "boundary_coverage_fraction": fraction,
                "built_fraction": built,
                "water_fraction": water,
                "zone": zone,
            }
            audit.append(row)
            district_audit.append(row)
            block_masks[bid] = np.flatnonzero(m & land)
        years_data = {}
        for year in cfg["years"]:
            print(f"Analyzing {district} {year}", flush=True)
            s2path = path("S2_10m", year)
            a, sinside, st, sg = read_raster(s2path, geom)
            if sg != g:
                raise ValueError(f"Native S2/WC grid mismatch {district}/{year}")
            if a.shape[0] != 8:
                raise ValueError("Expected eight native bands")
            ndvi = a[4]
            valid = land & np.isfinite(ndvi) & (ndvi >= -1) & (ndvi <= 1)
            years_data[year] = np.where(valid, ndvi, np.nan)
            annual.append(
                {
                    "district": district,
                    "year": year,
                    "fixed_2021_land_pixels": int(land.sum()),
                    "valid_land_pixels": int(valid.sum()),
                    "land_coverage_fraction": float(valid.sum() / land.sum()),
                    "ndvi_mean": float(ndvi[valid].mean()),
                    "ndvi_median": float(np.median(ndvi[valid])),
                }
            )
            for row in district_audit:
                ix = block_masks[row["block_id"]]
                den = len(ix)
                values = ndvi.ravel()[ix]
                ok = np.isfinite(values) & (values >= -1) & (values <= 1)
                n = int(ok.sum())
                cov = n / den if den else 0
                blockyears.append(
                    {
                        "district": district,
                        "year": year,
                        "block_id": row["block_id"],
                        "cluster_2km": row["cluster_2km"],
                        "zone": row["zone"],
                        "eligible_land_pixels": den,
                        "valid_pixels": n,
                        "valid_land_fraction": cov,
                        "ndvi_mean": (
                            float(values[ok].mean())
                            if n and cov >= cfg["q2"]["annual_land_coverage_min"]
                            else np.nan
                        ),
                    }
                )
            if year == 2021:
                safe = np.where(wcgood, wc, 0).astype("uint8")
                pure = (
                    minimum_filter(safe, size=3, mode="constant", cval=0) == safe
                ) & (maximum_filter(safe, size=3, mode="constant", cval=0) == safe)
                valid4 = np.isfinite(a[4:8]).all(axis=0) & valid
                rr, cc = np.nonzero(pure & valid4 & np.isin(wc, [10, 30, 50]))
                pri = pixel_priority(x[rr, cc], y[rr, cc])
                temp = pd.DataFrame(
                    {
                        "district": district,
                        "raster_row": rr,
                        "raster_col": cc,
                        "utm_x": x[rr, cc],
                        "utm_y": y[rr, cc],
                        "bx": bx[rr, cc],
                        "by": by[rr, cc],
                        "sx": sx[rr, cc],
                        "sy": sy[rr, cc],
                        "worldcover_class": wc[rr, cc].astype(int),
                        "priority": pri,
                    }
                )
                for j, index in enumerate(INDICES):
                    temp[index] = a[4 + j, rr, cc]
                temp = temp.sort_values(["priority", "utm_x", "utm_y"]).drop_duplicates(
                    ["bx", "by", "worldcover_class"]
                )
                samples.append(temp)
            aligned = path("S2_L8_aligned_30m", year)
            pair, pinside, pt, pg = read_raster(aligned, geom)
            if (
                pair.shape[0] != 8
                or pt.a != 30
                or pt.e != -30
                or (pt.c - 180000) % 30
                or (2520000 - pt.f) % 30
            ):
                raise ValueError("Aligned30m grid incorrect")
            w30 = np.zeros(pair.shape[1:], dtype="uint8")
            reproject(
                np.where(wcgood, wc, 0).astype("uint8"),
                w30,
                src_transform=t,
                src_crs="EPSG:32650",
                dst_transform=pt,
                dst_crs="EPSG:32650",
                resampling=Resampling.nearest,
            )
            common = (
                pinside
                & np.isin(w30, [v for v in WC_CLASSES if v != 80])
                & np.isfinite(pair).all(axis=0)
            )
            for j, index in enumerate(INDICES):
                u = pair[j][common]
                v = pair[j + 4][common]
                delta = u - v
                q3a.append(
                    {
                        "district": district,
                        "year": year,
                        "index": index,
                        "paired_pixels": len(u),
                        "correlation": float(np.corrcoef(u, v)[0, 1]),
                        "mean_S2": float(u.mean()),
                        "mean_L8": float(v.mean()),
                        "bias_S2_minus_L8": float(delta.mean()),
                        "rmse": float(np.sqrt(np.mean(delta**2))),
                        "mae": float(np.abs(delta).mean()),
                    }
                )
            coverage.append(
                {
                    "district": district,
                    "year": year,
                    "boundary_10m_pixels": int(inside.sum()),
                    "wc_valid_pixels": int(wcgood.sum()),
                    "fixed_land_pixels": int(land.sum()),
                    "native_ndvi_valid_land_pixels": int(valid.sum()),
                    "aligned_all_indices_valid_land_pixels": int(common.sum()),
                    "new_geometry_applied": True,
                }
            )
        shared = land.copy()
        for ndvi in years_data.values():
            shared &= np.isfinite(ndvi)
        for row in annual:
            if row["district"] == district:
                row["all_year_common_land_pixels"] = int(shared.sum())
                row["ndvi_mean_all_year_common"] = float(
                    years_data[row["year"]][shared].mean()
                )
        first, last = cfg["years"][0], cfg["years"][-1]
        m = np.isfinite(years_data[first]) & np.isfinite(years_data[last])
        change = years_data[last][m] - years_data[first][m]
        endpoints.append(
            {
                "district": district,
                "first_year": first,
                "last_year": last,
                "common_endpoint_land_pixels": int(m.sum()),
                "mean_ndvi_change": float(change.mean()),
                "mean_change_all_year_common": float(
                    (years_data[last][shared] - years_data[first][shared]).mean()
                ),
                "interpretation": "descriptive_spectral_greenness_not_causal_or_annual_landcover_change",
            }
        )
    save_json(
        out / "district_boundaries.geojson",
        {"type": "FeatureCollection", "features": geometries},
    )
    save_json(out / "input_manifest.json", manifest)
    annual = pd.DataFrame(annual)
    annual.to_csv(out / "q1_annual.csv", index=False)
    pd.DataFrame(endpoints).to_csv(out / "q1_endpoints.csv", index=False)
    pd.DataFrame(coverage).to_csv(out / "coverage.csv", index=False)
    pd.DataFrame(q3a).to_csv(out / "q3a_sensor_metrics.csv", index=False)
    audit = pd.DataFrame(audit)
    audit.to_csv(out / "q2_block_audit.csv", index=False)
    byear = pd.DataFrame(blockyears)
    byear.to_csv(out / "q2_block_years.csv", index=False)
    contrasts = []
    for (district, year), part in byear.groupby(["district", "year"]):
        contrasts.append(
            {
                "district": district,
                "year": int(year),
                **q2_contrast(part, cfg["q2"], args.bootstrap_replicates),
            }
        )
    pd.DataFrame(contrasts).to_csv(out / "q2_contrasts.csv", index=False)
    sensitivity = []
    continuous = []
    for district, part in audit.groupby("district"):
        frame = part.merge(
            byear[(byear.district == district) & (byear.year == 2021)][
                ["block_id", "ndvi_mean"]
            ],
            on="block_id",
        )
        eligible = frame[
            (
                frame.boundary_coverage_fraction
                >= cfg["q2"]["valid_boundary_fraction_min"]
            )
            & (frame.water_fraction <= cfg["q2"]["water_fraction_max"])
            & frame.ndvi_mean.notna()
        ]
        r, pvalue = spearmanr(eligible.built_fraction, eligible.ndvi_mean)
        continuous.append(
            {
                "district": district,
                "year": 2021,
                "n_blocks": len(eligible),
                "spearman_built_ndvi": r,
                "iid_p_value_not_used_for_inference": pvalue,
            }
        )
        for dense in [0.5, 0.6, 0.7]:
            for low, high in [(0.05, 0.25), (0.1, 0.3), (0.15, 0.35)]:
                c = {
                    **cfg["q2"],
                    "dense_built_min": dense,
                    "mixed_built_min": low,
                    "mixed_built_max": high,
                }
                v = frame.copy()
                v["zone"] = [
                    q2_zone(
                        r.built_fraction,
                        r.water_fraction,
                        r.boundary_coverage_fraction,
                        c,
                    )
                    for r in v.itertuples()
                ]
                sensitivity.append(
                    {
                        "district": district,
                        "year": 2021,
                        "dense_cutoff": dense,
                        "mixed_low": low,
                        "mixed_high": high,
                        **q2_contrast(v, c, args.bootstrap_replicates),
                    }
                )
    pd.DataFrame(sensitivity).to_csv(out / "q2_threshold_sensitivity.csv", index=False)
    pd.DataFrame(continuous).to_csv(out / "q2_continuous_2021.csv", index=False)
    sample = (
        pd.concat(samples, ignore_index=True)
        .sort_values(["priority", "utm_x", "utm_y"])
        .drop_duplicates(["bx", "by", "worldcover_class"])
        .copy()
    )
    sample["superblock_2km"] = [f"{sx}|{sy}" for sx, sy in zip(sample.sx, sample.sy)]
    sample["block_500m"] = [f"{bx}|{by}" for bx, by in zip(sample.bx, sample.by)]
    sample["split"] = [split(int(sx), int(sy)) for sx, sy in zip(sample.sx, sample.sy)]
    sample["sample_id"] = [
        f"{int(x)}_{int(y)}_{c}"
        for x, y, c in zip(sample.utm_x, sample.utm_y, sample.worldcover_class)
    ]
    sample["longitude"], sample["latitude"] = transform_coords(
        "EPSG:32650", "EPSG:4326", sample.utm_x.tolist(), sample.utm_y.tolist()
    )
    sample["reference_status"] = "PROVISIONAL_WORLDCOVER_2021_NOT_INDEPENDENT"
    sample.to_csv(out / "q3b_samples.csv", index=False)
    metrics, paired, sens = q3b_metrics(sample, args.bootstrap_replicates)
    metrics.to_csv(out / "q3b_metrics.csv", index=False)
    paired.to_csv(out / "q3b_paired_auc.csv", index=False)
    sens.to_csv(out / "q3b_sensitivity.csv", index=False)
    train = set(sample.loc[sample.split == "train", "superblock_2km"])
    test = set(sample.loc[sample.split == "test", "superblock_2km"])
    assert not train & test
    assert not sample.duplicated(["block_500m", "worldcover_class"]).any()
    assert len(annual) == len(wanted) * len(cfg["years"])
    save_json(
        out / "run_manifest.json",
        {
            "status": "COMPUTATION_COMPLETED_INDEPENDENT_REVIEW_REQUIRED",
            "design": cfg,
            "districts_run": wanted,
            "python": sys.version,
            "platform": platform.platform(),
            "versions": {
                "numpy": np.__version__,
                "pandas": pd.__version__,
                "rasterio": rasterio.__version__,
            },
            "code_sha256": digest(Path(__file__)),
            "boundary_sha256": digest(boundary_path),
            "bootstrap_replicates": args.bootstrap_replicates,
            "q3b_samples": len(sample),
            "q3b_train_test_group_overlap": len(train & test),
            "raw_inputs_unchanged": True,
            "label_validation": "PENDING_INDEPENDENT_BENCHMARK",
            "source_note": "C&W freshly masked from legacy HKI raw rasters; Sha Tin/Yuen Long verified reused; Kowloon newly acquired, never relabeled",
        },
    )
    print(
        f"Completed {len(wanted)} districts; {len(sample)} Q3B candidates. Independent review still required.",
        flush=True,
    )


if __name__ == "__main__":
    main()
