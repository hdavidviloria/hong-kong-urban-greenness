# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Recheck recorded results and compute explicitly exploratory descriptive correlations, paired group-bootstrap AUC differences and regional diagnostics.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Read-only source review plus explicitly exploratory added analyses.

Never modifies original Phase 1/2 products. Usage: project venv Python script.
"""
from pathlib import Path
import json, hashlib, itertools
import numpy as np
import pandas as pd
import rasterio
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "phase2_analysis"
OUT = Path(__file__).resolve().parent
SEED = 908310
REPS = 5000
sources = []


def read_csv(rel):
    """Read a source table and retain its path for the input-hash manifest."""
    p = P / rel
    sources.append(p)
    return pd.read_csv(p)


def corr(x, y):
    """Calculate descriptive Pearson correlation; this does not supply a significance test."""
    return float(np.corrcoef(np.asarray(x, float), np.asarray(y, float))[0, 1])


def auc(y, score):
    """Compute AUC from average ranks, preserving tied-score treatment."""
    y = np.asarray(y, int)
    score = np.asarray(score, float)
    p = int(y.sum())
    n = len(y) - p
    if not p or not n:
        return np.nan
    return float((rankdata(score)[y == 1].sum() - p * (p + 1) / 2) / (p * n))


def ba(y, pred):
    """Average sensitivity and specificity at the supplied predictions."""
    y = np.asarray(y, int)
    pred = np.asarray(pred, int)
    return float(((pred[y == 1] == 1).mean() + (pred[y == 0] == 0).mean()) / 2)


def metrics(x, y):
    """Compute paired sensor agreement using numerical arrays."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    d = x - y
    return dict(
        n=len(x),
        s2_mean=float(x.mean()),
        l8_mean=float(y.mean()),
        bias_s2_minus_l8=float(d.mean()),
        mae=float(np.abs(d).mean()),
        rmse=float(np.sqrt(np.square(d).mean())),
        pearson_r=corr(x, y),
    )


# Seven annual means are the units of the optional temporal summaries.
q1 = read_csv("rq1/rq1_annual_summary.csv")
endpoints = read_csv("rq1/rq1_endpoint_common_valid.csv")
q1rows = []
for region, g in q1.groupby("region"):
    g = g.sort_values("year")
    x = g.year.to_numpy(float)
    y = g["mean"].to_numpy(float)
    b = np.sum((x - x.mean()) * (y - y.mean())) / np.sum((x - x.mean()) ** 2)
    q1rows.append(
        dict(
            region=region,
            n_years=len(g),
            pearson_year_mean_ndvi=corr(x, y),
            spearman_year_mean_ndvi=corr(rankdata(x), rankdata(y)),
            descriptive_ols_ndvi_per_year=float(b),
            mean_2019=float(y[0]),
            mean_2025=float(y[-1]),
            min_mean_year=int(g.iloc[np.argmin(y)].year),
            max_mean_year=int(g.iloc[np.argmax(y)].year),
        )
    )
pd.DataFrame(q1rows).to_csv(OUT / "q1_descriptive_temporal.csv", index=False)

# Reproduce all 21 Q2 equal-block-weighted contrasts, and a 2021-only ancillary association.
blocks = read_csv("rq2/rq2_block_annual_stats.csv")
audit = read_csv("rq2/rq2_zone_audit.csv")
contrasts = read_csv("rq2/rq2_contrasts.csv")
zone = read_csv("rq2/rq2_zone_stats.csv")
assert not blocks.duplicated(["region", "year", "block_id"]).any()
assert not audit.duplicated("block_id").any()
br = blocks.loc[blocks.included_in_zone_summary == True]
checks = []
for _, r in contrasts.iterrows():
    g = br.loc[(br.region == r.region) & (br.year == r.year)]
    u = g.loc[g.zone == "urban", "mean_ndvi"].to_numpy(float)
    p = g.loc[g.zone == "peri_urban", "mean_ndvi"].to_numpy(float)
    contrast = float(u.mean() - p.mean())
    checks.append(
        dict(
            region=r.region,
            year=int(r.year),
            urban_n=len(u),
            peri_n=len(p),
            recomputed_contrast=contrast,
            recorded_contrast=r.urban_minus_peri_urban_ndvi,
            absolute_error=abs(contrast - r.urban_minus_peri_urban_ndvi),
        )
    )
pd.DataFrame(checks).to_csv(OUT / "q2_contrast_recheck.csv", index=False)
matched = br.loc[br.year == 2021].merge(
    audit[["block_id", "built_fraction"]], on="block_id", validate="one_to_one"
)
crows = []
for region, g in matched.groupby("region"):
    crows.append(
        dict(
            region=region,
            year=2021,
            n_blocks=len(g),
            pearson_built_fraction_ndvi=corr(g.built_fraction, g.mean_ndvi),
            spearman_built_fraction_ndvi=corr(
                rankdata(g.built_fraction), rankdata(g.mean_ndvi)
            ),
            unit="one selected 500 m block",
            status="exploratory selected-block association; no p-value",
        )
    )
pd.DataFrame(crows).to_csv(OUT / "q2_2021_built_fraction_correlation.csv", index=False)

# Reproduce Q3A directly from every staged aligned raster; not a new Earth Engine export.
recorded = read_csv("rq3a/data/rq3a_metrics.csv")
q3a = []
allx = []
ally = []
byregion = {}
for _, r in recorded.loc[recorded.aggregation_level == "region_year"].iterrows():
    path = P / "work/rasters" / r.source_file
    sources.append(path)
    with rasterio.open(path) as src:
        a = src.read()
        ok = np.isfinite(a) & (a != src.nodata)
        assert np.all(ok == ok[0]), path.name
        assert (
            src.crs.to_epsg() == 32650
            and src.transform.a == 30
            and src.transform.e == -30
        )
        x = a[0, ok[0]].astype(np.float64)
        y = a[4, ok[0]].astype(np.float64)
    m = metrics(x, y)
    for k, v in m.items():
        assert abs(v - float(r[k])) < 1e-10, (path, k, v, r[k])
    q3a.append(
        dict(aggregation_level="region_year", region=r.region_id, year=r.year, **m)
    )
    allx.append(x)
    ally.append(y)
    byregion.setdefault(r.region_id, []).append((x, y))
for region, arr in byregion.items():
    m = metrics(
        np.concatenate([t[0] for t in arr]), np.concatenate([t[1] for t in arr])
    )
    r = recorded.loc[
        (recorded.aggregation_level == "region_all_years")
        & (recorded.region_id == region)
    ].iloc[0]
    for k, v in m.items():
        assert abs(v - float(r[k])) < 1e-10
    q3a.append(
        dict(aggregation_level="region_all_years", region=region, year="2019-2025", **m)
    )
m = metrics(np.concatenate(allx), np.concatenate(ally))
r = recorded.loc[recorded.aggregation_level == "all_regions_years"].iloc[0]
for k, v in m.items():
    assert abs(v - float(r[k])) < 1e-10
q3a.append(
    dict(
        aggregation_level="all_regions_years",
        region="all_regions",
        year="2019-2025",
        **m
    )
)
pd.DataFrame(q3a).to_csv(OUT / "q3a_full_raster_recheck.csv", index=False)

# Q3B direct point estimates and actual accuracy at the saved training-selected threshold.
samples = read_csv("rq3b/rq3b_samples.csv")
q3b_recorded = read_csv("rq3b/rq3b_metrics.csv")
assert not samples.duplicated("sample_id").any()
assert set(samples.loc[samples.split == "train", "superblock_2km"]).isdisjoint(
    set(samples.loc[samples.split == "test", "superblock_2km"])
)
metric_checks = []
paired = []
regional = []
indices = ["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]
for scenario in ["grassland_vs_built", "tree_or_grass_vs_built"]:
    s = (
        samples.loc[samples.worldcover_class.isin([30, 50])].copy()
        if scenario == "grassland_vs_built"
        else samples.copy()
    )
    s["label"] = (s.worldcover_class != 50).astype(int)
    for _, r in q3b_recorded.loc[q3b_recorded.scenario == scenario].iterrows():
        ss = (
            s if r.value_policy == "raw_common_samples" else s.loc[s.EVI.between(-1, 1)]
        )
        train = ss.loc[ss.split == "train"]
        test = ss.loc[ss.split == "test"]
        av = auc(test.label, test[r["index"]])
        bv = ba(test.label, test[r["index"]] >= r.training_selected_threshold)
        tb = ba(train.label, train[r["index"]] >= r.training_selected_threshold)
        assert (
            abs(av - r.test_auc) < 1e-12 and abs(bv - r.test_balanced_accuracy) < 1e-12
        )
        metric_checks.append(
            dict(
                scenario=scenario,
                index=r["index"],
                policy=r.value_policy,
                test_n=len(test),
                train_n=len(train),
                test_auc=av,
                test_balanced_accuracy=bv,
                training_accuracy_at_saved_threshold=tb,
                reported_training_max_ba=r.training_balanced_accuracy,
                training_accuracy_discrepancy=float(tb - r.training_balanced_accuracy),
            )
        )
    test = s.loc[s.split == "test"].copy()
    for region, g in test.groupby("region"):
        for index in indices:
            regional.append(
                dict(
                    scenario=scenario,
                    region=region,
                    index=index,
                    n=len(g),
                    positive_n=int(g.label.sum()),
                    negative_n=int((g.label == 0).sum()),
                    n_superblocks=g.superblock_2km.nunique(),
                    auc=auc(g.label, g[index]),
                )
            )
    # Paired resamples use identical held-out superblock draws for every index.
    group_ids = sorted(test.superblock_2km.unique())
    groups = [np.flatnonzero(test.superblock_2km.to_numpy() == g) for g in group_ids]
    y = test.label.to_numpy()
    scores = test[indices].to_numpy(float)
    observed = np.array([auc(y, scores[:, i]) for i in range(len(indices))])
    rng = np.random.default_rng(SEED)
    draws = []
    for rep in range(REPS):
        selected = rng.integers(0, len(groups), len(groups))
        take = np.concatenate([groups[i] for i in selected])
        aa = np.array([auc(y[take], scores[take, i]) for i in range(len(indices))])
        if np.all(np.isfinite(aa)):
            draws.append(aa)
    draws = np.asarray(draws)
    for i, j in itertools.combinations(range(len(indices)), 2):
        delta = draws[:, i] - draws[:, j]
        lo, hi = np.quantile(delta, [0.025, 0.975])
        paired.append(
            dict(
                scenario=scenario,
                index_a=indices[i],
                index_b=indices[j],
                auc_difference_a_minus_b=float(observed[i] - observed[j]),
                ci95_low=float(lo),
                ci95_high=float(hi),
                test_n=len(test),
                test_superblocks=len(groups),
                valid_replicates=len(draws),
                seed=SEED,
                bootstrap_repetitions=REPS,
                method="paired 2 km held-out superblock percentile bootstrap; exploratory, no multiplicity adjustment",
            )
        )
pd.DataFrame(metric_checks).to_csv(OUT / "q3b_metric_recheck.csv", index=False)
pd.DataFrame(paired).to_csv(OUT / "q3b_paired_auc_differences.csv", index=False)
pd.DataFrame(regional).to_csv(OUT / "q3b_region_diagnostics.csv", index=False)

manifest = []
for p in dict.fromkeys(sources):
    manifest.append(
        dict(
            path=str(p.relative_to(ROOT)),
            bytes=p.stat().st_size,
            sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
        )
    )
(OUT / "analysis_source_manifest.json").write_text(json.dumps(manifest, indent=2))
summary = dict(
    q1=q1rows,
    q2_2021_correlations=crows,
    q2_max_contrast_abs_error=max(x["absolute_error"] for x in checks),
    q3a_all_pixel_years=m,
    q3b_metric_checks=metric_checks,
    q3b_paired_auc_differences=paired,
    caveat="Existing geography only. No source products changed. No independent semantic labels validated.",
)
(OUT / "recomputed_summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
