# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Describe how held-out index scores change when nearby test points are excluded at 100 m and 500 m; retain the original training thresholds.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Exploratory test-buffer sensitivity; preserve original training thresholds."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import rankdata

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
s = pd.read_csv(ROOT / "phase2_analysis/rq3b/rq3b_samples.csv")
m = pd.read_csv(ROOT / "phase2_analysis/rq3b/rq3b_metrics.csv")
rows = []
distances = []
for scenario in ["grassland_vs_built", "tree_or_grass_vs_built"]:
    ss = (
        s.loc[s.worldcover_class.isin([30, 50])].copy()
        if scenario == "grassland_vs_built"
        else s.copy()
    )
    test = ss.loc[ss.split == "test"].copy()
    train = ss.loc[ss.split == "train"].copy()
    test["nearest_training_distance_m"] = np.nan
    for region, g in test.groupby("region"):
        tr = train.loc[train.region == region, ["utm_x", "utm_y"]].to_numpy(float)
        d, _ = cKDTree(tr).query(g[["utm_x", "utm_y"]].to_numpy(float), k=1)
        test.loc[g.index, "nearest_training_distance_m"] = d
    for _, r in test.iterrows():
        distances.append(
            dict(
                scenario=scenario,
                sample_id=r.sample_id,
                region=r.region,
                distance_m=r.nearest_training_distance_m,
            )
        )
    for buffer in [0, 100, 500]:
        keep = test.loc[test.nearest_training_distance_m >= buffer]
        y = (keep.worldcover_class != 50).to_numpy(int)
        p = y.sum()
        n = len(y) - p
        for index in ["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]:
            scores = keep[index].to_numpy(float)
            threshold = m.loc[
                (m.scenario == scenario)
                & (m["index"] == index)
                & (m.value_policy == "raw_common_samples"),
                "training_selected_threshold",
            ].iloc[0]
            av = (rankdata(scores)[y == 1].sum() - p * (p + 1) / 2) / (p * n)
            pred = scores >= threshold
            ba = ((pred[y == 1] == 1).mean() + (pred[y == 0] == 0).mean()) / 2
            rows.append(
                dict(
                    scenario=scenario,
                    minimum_distance_to_scenario_training_m=buffer,
                    index=index,
                    original_test_n=len(test),
                    retained_test_n=len(keep),
                    removed_test_n=len(test) - len(keep),
                    positive_n=int(p),
                    negative_n=int(n),
                    retained_test_superblocks=keep.superblock_2km.nunique(),
                    auc=float(av),
                    balanced_accuracy=float(ba),
                    original_training_threshold=float(threshold),
                    status="exploratory restricted-test sensitivity; thresholds unchanged; no inference",
                )
            )
pd.DataFrame(rows).to_csv(OUT / "q3b_test_buffer_sensitivity.csv", index=False)
pd.DataFrame(distances).to_csv(OUT / "q3b_nearest_training_distances.csv", index=False)
print(pd.DataFrame(rows).to_csv(index=False))
