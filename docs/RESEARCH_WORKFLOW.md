# Research workflow and evidence trail

[Back to README](../README.md) · [Function map](FUNCTION_MAP.md)

This guide connects the research questions to actual scripts, inputs and outputs. A process arrow describes a computation or comparison, not proof of a causal relationship.

## 1. Overall design

**Problem:** How does spectral greenness vary across contrasting Hong Kong built environments, and how consistently do different satellite/index measurements describe it?

```mermaid
flowchart TD
    A[Official district boundaries and design.json] --> B[Verified Sentinel-2, Landsat 8 and WorldCover inputs]
    B --> C[Apply exact district masks and check grids]
    C --> Q1[Q1: 2019–2025 temporal NDVI]
    C --> Q2[Q2: dense-built and mixed-built blocks]
    C --> Q3A[Q3A: aligned sensor/index agreement]
    C --> Q3B[Q3B: held-out candidate-class separation]
    Q1 --> T[CSV outputs and numerical support]
    Q2 --> T
    Q3A --> T
    Q3B --> T
    T --> V[Independent numerical checks]
    V --> F[Figures and question-by-question interpretation]
    Q1 --> M[Supplementary monthly/count sensitivity]
    Q1 --> R[Official rainfall context]
    Q2 --> H[Independent historical terrain diagnostic]
```

The [design configuration](../district_analysis/design.json) is the machine-readable specification. Central & Western is freshly clipped from Hong Kong Island source rasters; Yau Tsim Mong has its own newly acquired inputs. Sha Tin and Yuen Long use verified source rasters with district masks reapplied. Tin Shui Wai belongs to Yuen Long and is not counted twice.

## 2. Acquisition and preprocessing

```mermaid
flowchart LR
    A[Official HAD district geometry] --> B[Earth Engine seasonal collections]
    B --> C[Scene filter and pixel QA mask]
    C --> D[Scale to reflectance]
    D --> E[Per-band October–December median]
    E --> F[Calculate four indices]
    F --> G[Native 10 m Sentinel-2 product]
    F --> H[Shared 30 m sensor products]
    G --> I[Local grid, band and checksum checks]
    H --> I
    I --> J[Acquisition and input manifests]
```

- Earth Engine collections: `COPERNICUS/S2_SR_HARMONIZED`, `LANDSAT/LC08/C02/T1_L2`, `ESA/WorldCover/v200`.
- [Yau Tsim Mong acquisition](../district_analysis/acquire_yau_tsim_mong.py) calls the preserved [Phase 1 preprocessing](../scripts/gee_phase1_full.py), verifies 2023 first, and records scene identifiers, timing, masks, grid transforms and file hashes in the [acquisition manifest](../district_analysis/data/acquisition_manifest.json).
- The [local download verifier](../district_analysis/verify_yau_tsim_mong_downloads.py) checks actual raster bytes, band metadata, index formula agreement and common masks.
- The main analysis rechecks hashes, CRS, grid and band order before reading results. See [required source files](../district_analysis/README.md#required-data-and-reproducibility-limits). Acquisition needs authorized Earth Engine access; reading the included CSVs does not.

## 3. Question-to-output map

| Question | Calculation | Inspect these outputs |
|---|---|---|
| Q1: How does greenness change over time? | Fixed 2021 non-water land mask; annual-available NDVI; all-seven-year common-pixel means; endpoint-common change | [q1_annual.csv](../district_analysis/results/q1_annual.csv), [q1_endpoints.csv](../district_analysis/results/q1_endpoints.csv), [coverage.csv](../district_analysis/results/coverage.csv) |
| Q2: How do operational built-cover categories differ? | Globally anchored 500 m blocks; cover/coverage eligibility; equal-weight block means; mixed-minus-dense contrast; joint 2 km cluster bootstrap where supported | [block audit](../district_analysis/results/q2_block_audit.csv), [block-years](../district_analysis/results/q2_block_years.csv), [contrasts](../district_analysis/results/q2_contrasts.csv) |
| Q2 sensitivity | Repeat declared cover thresholds; descriptive built-fraction versus NDVI Spearman association in 2021 | [threshold sensitivity](../district_analysis/results/q2_threshold_sensitivity.csv), [continuous association](../district_analysis/results/q2_continuous_2021.csv) |
| Q3A: How closely do sensors agree? | Common-valid 30 m pixels; correlation, S2-minus-L8 bias, RMSE and MAE for four indices | [q3a_sensor_metrics.csv](../district_analysis/results/q3a_sensor_metrics.csv) |
| Q3B: How well do indices separate candidate classes? | Homogeneous 3×3 label patches; deterministic one-per-class/500 m sampling; whole-2 km-group split; train-only threshold; held-out AUC and balanced accuracy | [sample provenance](../district_analysis/results/q3b_samples.csv), [metrics](../district_analysis/results/q3b_metrics.csv) |
| Q3B comparisons and sensitivity | Same-site paired AUC bootstrap; distance buffers; district subsets; tree-inclusive and restricted-EVI variants | [paired AUC differences](../district_analysis/results/q3b_paired_auc.csv), [sensitivities](../district_analysis/results/q3b_sensitivity.csv) |

`status`, support counts and `reference_status` are part of the outputs, not cosmetic labels. Read them alongside estimates. The detailed [implemented methods](../district_analysis/README.md#methods-implemented) explain the interpretation of unavailable comparisons and reference labels.

## 4. Monthly and rainfall investigation

These are supplementary investigations motivated by the 2024–2025 annual comparison. They do not overwrite the main seven-year results.

```mermaid
flowchart TD
    A[Saved public Earth Search scene inventory] --> B[Read Sentinel-2 Collection 1 bands and SCL]
    B --> C[Metadata-based calibration and pixel masking]
    C --> D[Monthly and seasonal reflectance composites]
    D --> E[Same-six-month-valid land pixels]
    E --> F[Monthly NDVI changes and unique clear-date counts]
    E --> G[Equal-month and date-balanced sensitivities]
    E --> H[Leave-one-month-out diagnostic]
    F --> I[Consolidated tables and plot]
    G --> I
    H --> I
    J[Official HKO monthly rainfall records] --> K[Source-linked transcription and arithmetic]
    K --> L[Contextual comparison with NDVI timing]
    I --> L
```

The [monthly package](../supplementary/monthly_sensitivity/) preserves scene metadata, executed scripts, tabular results and archived audit reports. It uses public Earth Search `sentinel-2-c1-l2a` data rather than claiming an exact rerun of the original Earth Engine collection. The `original_annual_comparison.csv` explicitly checks numerical differences from the original annual-available means.

The [rainfall package](../supplementary/rainfall_context/) keeps official-source references and calculations separate from the satellite workflow. Rainfall is environmental context, not a fitted causal rainfall–NDVI model. Likewise, `storm_availability.py` records available imagery; it is not an analysis proving typhoon damage.

## 5. Central & Western terrain investigation

```mermaid
flowchart LR
    A[Existing 2021 Q2 block values] --> C[Exact block diagnostic]
    B[Official Lands Department 5 m DTM] --> C
    C --> D[Transform 10 m pixel centres to HK1980 Grid]
    D --> E[Sample containing DTM cells]
    E --> F[Block height summaries]
    F --> G[Fully contained dense/mixed comparison]
    G --> H[Exact-block maps and scatter diagnostic]
```

The [terrain package](../supplementary/terrain/) links the original Q2 blocks to an independently sourced historical DTM. It preserves per-block data, source and archive hash, sampling code and plotting code. It is a post hoc landscape-context check, not a new primary effect estimate, a modern ground-truth land-cover map or an elevation-controlled causal model.

## 6. What each verification layer establishes

| Layer | Evidence | Scope |
|---|---|---|
| Input identity and acquisition QA | [Acquisition manifest](../district_analysis/data/acquisition_manifest.json), [download integrity](../district_analysis/data/download_integrity_check.json) | File identity, grids, bands, valid counts and numerical formula checks |
| Unit tests | [test_methods.py](../district_analysis/tests/test_methods.py) | Small, controlled tests of implementation behavior |
| Independent CSV recomputation | [check_statistics.py](../outputs/district_revision_audit/stats_checks/check_statistics.py), [statistical summary](../outputs/district_revision_audit/stats_checks/statistical_summary.json) | Separately implemented recomputation of reported arithmetic/statistics |
| Raster audit | [audit report](../outputs/district_revision_audit/FINAL_AUDIT.md) and its source scripts | Selected raw-raster, common-support and sensor-alignment checks |
| Monthly audit | [monthly audit](../supplementary/monthly_sensitivity/independent_audit/REVIEW.md) | Archived numerical/manifest and fresh pixel-window checks with their stated coverage |
| Context sources | Terrain and rainfall source trails | Traceable supporting evidence, distinct from causal validation |

Archived reports describe their recorded runs. A fresh clone can rerun the CSV-level checks; full raster/remote-pixel checks require their documented source data and access. For the current update's checks, consult [its separate verification record](SUPPLEMENT_UPDATE_VERIFICATION.md) rather than treating all historical checks as newly rerun.
