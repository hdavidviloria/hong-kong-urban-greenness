#!/usr/bin/env python3
"""Render figures only from saved district results and verified source rasters."""
from pathlib import Path
import json
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import run_analysis as analysis

BASE = Path(__file__).resolve().parent
OUT = BASE / "results"
FIG = OUT / "figures"
NAMES = {
    "central_western_district": "Central & Western",
    "yau_tsim_mong_district": "Yau Tsim Mong*",
    "sha_tin_district": "Sha Tin",
    "yuen_long_district": "Yuen Long",
}
COLORS = ["#19657D", "#C06C40", "#53934C", "#805C9D"]


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    annual = pd.read_csv(OUT / "q1_annual.csv")
    fig, ax = plt.subplots(figsize=(10, 5.8), layout="constrained")
    for (district, label), color in zip(NAMES.items(), COLORS):
        f = annual[annual.district == district]
        ax.plot(
            f.year, f.ndvi_mean_all_year_common, "o-", color=color, label=label, lw=2
        )
    ax.set(
        xlabel="Year (October–December composite)",
        ylabel="Mean NDVI on all-year common valid land",
        title="District spectral greenness, 2019–2025",
    )
    ax.legend(ncol=2, frameon=False)
    ax.grid(alpha=0.18)
    ax.set_xticks(range(2019, 2026))
    fig.text(
        0.5,
        -0.025,
        "Sentinel-2 10 m; fixed WorldCover 2021 non-water mask. *Kowloon choice provisional. Descriptive, not causal.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(FIG / "q1_district_trends.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    contrast = pd.read_csv(OUT / "q2_contrasts.csv")
    f = contrast[contrast.year == 2021].set_index("district").loc[list(NAMES)]
    fig, ax = plt.subplots(figsize=(10, 5.8), layout="constrained")
    x = np.arange(4)
    ax.bar(
        x - 0.18,
        f.dense_mean,
        width=0.34,
        color="#626E78",
        label="Dense-built (≥60% built)",
    )
    ax.bar(
        x + 0.18,
        f.mixed_mean,
        width=0.34,
        color="#729D53",
        label="Mixed-built (10–30% built)",
    )
    for k, row in enumerate(f.itertuples()):
        ax.text(k, 0.76, f"n={row.dense_n} / {row.mixed_n}", ha="center", fontsize=10)
        if row.mixed_n == 0:
            ax.text(
                k + 0.16, 0.04, "No eligible\nmixed blocks", ha="center", fontsize=9
            )
    ax.set(
        xticks=x,
        xticklabels=list(NAMES.values()),
        ylim=(0, 0.88),
        ylabel="Equal-weight mean of eligible 500 m block NDVI",
        title="2021 operational built-cover comparison",
    )
    ax.legend(frameon=False, loc="upper center", ncol=2, fontsize=10)
    ax.grid(axis="y", alpha=0.18)
    fig.text(
        0.5,
        -0.025,
        "WorldCover classes and *YTM choice are provisional. C&W has only 3 clusters; YTM has no mixed-built comparison.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(FIG / "q2_district_comparison.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    m = pd.read_csv(OUT / "q3b_metrics.csv")
    m = m[m.scenario == "grassland_vs_built"].set_index("index").loc[analysis.INDICES]
    fig, ax = plt.subplots(figsize=(9, 5.8), layout="constrained")
    x = np.arange(4)
    ax.errorbar(
        x,
        m.test_auc,
        yerr=[m.test_auc - m.auc_ci_low, m.auc_ci_high - m.test_auc],
        fmt="o",
        color="#19657D",
        capsize=6,
        markersize=8,
    )
    ax.axhline(0.5, color="gray", ls="--", lw=1)
    ax.set(
        xticks=x,
        xticklabels=["NDVI", "SAVI", "EVI", "Green / red"],
        ylim=(0.45, 1.01),
        ylabel="Held-out AUC (95% 2 km cluster-bootstrap interval)",
        title="Index separation of grassland vs built-up candidates",
    )
    ax.grid(axis="y", alpha=0.18)
    fig.text(
        0.5,
        -0.025,
        "2021 Sentinel-2; common candidate sites; global 2 km split. WorldCover is not independent ground truth.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(FIG / "q3b_candidate_auc.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    # Authentic geospatial image, no illustrative or generated map pixels.
    geometry = json.loads((OUT / "district_boundaries.geojson").read_text())["features"]
    manifest = json.loads((OUT / "input_manifest.json").read_text())
    fig, axes = plt.subplots(1, 4, figsize=(15, 5), layout="constrained")
    for ax, f in zip(axes, geometry):
        district = f["properties"]["district"]
        record = next(
            r
            for r in manifest
            if r["district"] == district
            and "2021_S2_" in r["file"]
            and "aligned" not in r["file"]
        )
        directory = (
            BASE / "data"
            if record["source"] == "new_earth_engine_download"
            else BASE.parent / "phase2_analysis/work/rasters"
        )
        a, inside, t, g = analysis.read_raster(
            directory / record["file"], f["geometry"], [5]
        )
        v = a[0]
        rr, cc = np.nonzero(np.isfinite(v))
        r0, r1 = rr.min(), rr.max() + 1
        c0, c1 = cc.min(), cc.max() + 1
        im = ax.imshow(
            v[r0:r1, c0:c1], vmin=-0.2, vmax=0.9, cmap="YlGn", interpolation="nearest"
        )
        ax.set_title(NAMES[district])
        ax.set_xticks([])
        ax.set_yticks([])
    fig.colorbar(im, ax=list(axes), shrink=0.7, label="NDVI")
    fig.suptitle(
        "2021 October–December Sentinel-2 NDVI, exact district masks\nIndependent panel scales; water retained here for context; 10 m source pixels"
    )
    fig.savefig(FIG / "district_ndvi_2021.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    print("Wrote four data-derived figures.")


if __name__ == "__main__":
    main()
