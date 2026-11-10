#!/usr/bin/env python3
"""Repeat lightweight numerical checks without satellite rasters or accounts.

Run from any directory with `python scripts/review_recorded_tables.py`.
This reads the included historical CSVs and prints JSON. It does not change
source data, regenerate imagery, validate semantic labels, or refit thresholds.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]


def auc(labels, scores):
    """Compute rank-based binary AUC, treating tied scores with average ranks."""
    y = np.asarray(labels, dtype=int)
    values = np.asarray(scores, dtype=float)
    positive = int(y.sum())
    negative = len(y) - positive
    if not positive or not negative:
        raise ValueError("AUC requires both positive and negative classes")
    return float(
        (rankdata(values)[y == 1].sum() - positive * (positive + 1) / 2)
        / (positive * negative)
    )


def balanced_accuracy(labels, predictions):
    """Average the two class recalls; refuse an undefined one-class result."""
    y = np.asarray(labels, dtype=int)
    predicted = np.asarray(predictions, dtype=int)
    if set(y) != {0, 1}:
        raise ValueError("Balanced accuracy requires both classes")
    return float(
        ((predicted[y == 1] == 1).mean() + (predicted[y == 0] == 0).mean()) / 2
    )


def verify_tables():
    """Check every saved Q2 contrast and Q3B metric using their included rows."""
    phase = ROOT / "phase2_analysis"
    blocks = pd.read_csv(phase / "rq2/rq2_block_annual_stats.csv")
    contrasts = pd.read_csv(phase / "rq2/rq2_contrasts.csv")
    included = blocks.loc[blocks.included_in_zone_summary == True]
    if blocks.duplicated(["region", "year", "block_id"]).any():
        raise AssertionError("Duplicate Q2 block/year records")
    q2_errors = []
    for row in contrasts.itertuples():
        group = included.loc[
            (included.region == row.region) & (included.year == row.year)
        ]
        urban = group.loc[group.zone == "urban", "mean_ndvi"].mean()
        peri_urban = group.loc[group.zone == "peri_urban", "mean_ndvi"].mean()
        q2_errors.append(
            abs(float(urban - peri_urban) - row.urban_minus_peri_urban_ndvi)
        )
    if len(q2_errors) != 21 or max(q2_errors) >= 1e-12:
        raise AssertionError("Recorded Q2 contrast differs from its block means")

    samples = pd.read_csv(phase / "rq3b/rq3b_samples.csv")
    metrics = pd.read_csv(phase / "rq3b/rq3b_metrics.csv")
    # Disjoint group IDs prevent sharing a group, but do not imply a distance buffer.
    train_groups = set(samples.loc[samples.split == "train", "superblock_2km"])
    test_groups = set(samples.loc[samples.split == "test", "superblock_2km"])
    if train_groups & test_groups or samples.sample_id.duplicated().any():
        raise AssertionError("Duplicated sample or shared train/test group")
    errors = []
    for _, row in metrics.iterrows():
        scenario = (
            samples.loc[samples.worldcover_class.isin([30, 50])]
            if row.scenario == "grassland_vs_built"
            else samples
        )
        # The alternative EVI policy filters the same common sample for all indices.
        if row.value_policy != "raw_common_samples":
            scenario = scenario.loc[scenario.EVI.between(-1, 1)]
        test = scenario.loc[scenario.split == "test"]
        y = (test.worldcover_class != 50).astype(int)
        scores = test[row["index"]]
        observed_auc = auc(y, scores)
        observed_ba = balanced_accuracy(y, scores >= row.training_selected_threshold)
        errors.extend(
            [
                abs(observed_auc - row.test_auc),
                abs(observed_ba - row.test_balanced_accuracy),
            ]
        )
    if max(errors) >= 1e-12:
        raise AssertionError("Recorded Q3B metric differs from its saved samples")
    return {
        "status": "PASS",
        "scope": "included historical CSV arithmetic only; not raster or label validation",
        "q2_contrasts_checked": len(q2_errors),
        "q2_max_absolute_error": max(q2_errors),
        "q3b_metric_rows_checked": len(metrics),
        "q3b_samples": len(samples),
        "q3b_max_absolute_error": max(errors),
        "train_test_group_ids_disjoint": True,
        "new_district_design_implemented": False,
    }


if __name__ == "__main__":
    print(json.dumps(verify_tables(), indent=2))
