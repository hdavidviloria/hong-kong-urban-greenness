# Function and script map

[Back to README](../README.md) · [Research workflow](RESEARCH_WORKFLOW.md)

This is a reading guide to the executed implementation. Links point to source files and, for the core pipeline, function definitions. Inputs and returned values are summarized so a reviewer can follow how a reported number is produced.

## Core district pipeline

File: [`district_analysis/run_analysis.py`](../district_analysis/run_analysis.py)

| Function | Inputs → output and purpose |
|---|---|
| [`digest`](../district_analysis/run_analysis.py#L34) | File path and hash algorithm → digest of actual bytes; used to check provenance. |
| [`save_json`](../district_analysis/run_analysis.py#L43) | Output path and payload → formatted JSON, creating parent folders. |
| [`grid`](../district_analysis/run_analysis.py#L48) | Open raster → comparable CRS, shape and transform tuple. |
| [`read_raster`](../district_analysis/run_analysis.py#L53) | Raster path, district polygon and optional bands → masked floating array, inside mask, transform and grid signature. Checks CRS, rotation and expected band order; inclusion uses pixel centres. |
| [`coordinates`](../district_analysis/run_analysis.py#L83) | Array shape and affine transform → each pixel centre's projected x/y coordinates. |
| [`blocks`](../district_analysis/run_analysis.py#L88) | x/y coordinates and block size → globally anchored integer block coordinates. Default 500 m; also called for 2 km groups. |
| [`split`](../district_analysis/run_analysis.py#L94) | 2 km x/y group → deterministic train/test assignment using seed 9083 and a coordinate hash. |
| [`pixel_priority`](../district_analysis/run_analysis.py#L100) | Pixel-centre coordinates → reproducible unsigned hash priorities used to select candidate samples without district-name dependence. |
| [`auc`](../district_analysis/run_analysis.py#L115) | Binary labels and continuous scores → rank-based ROC AUC with average ranks for ties; returns NaN for a one-class set. |
| [`balanced_accuracy`](../district_analysis/run_analysis.py#L125) | Binary labels and predictions → mean of sensitivity and specificity; NaN when only one class is present. |
| [`threshold`](../district_analysis/run_analysis.py#L133) | Training labels and scores → tested threshold maximizing training balanced accuracy, plus that accuracy. Uses a deterministic actual candidate when maxima tie. |
| [`q2_zone`](../district_analysis/run_analysis.py#L146) | Built fraction, water fraction, boundary coverage and configuration → `dense_built`, `mixed_built` or `excluded`. |
| [`q2_contrast`](../district_analysis/run_analysis.py#L159) | Block-year frame, configuration and bootstrap count → group counts/means, mixed-minus-dense difference, interval and status. Joint cluster resampling retains covariance between categories. |
| [`scenario`](../district_analysis/run_analysis.py#L211) | Candidate table and scenario name → grass-versus-built or tree/grass-versus-built subset with binary labels. |
| [`q3b_metrics`](../district_analysis/run_analysis.py#L221) | Candidate table and replicate count → metrics, paired AUC differences and sensitivity tables. Fits thresholds only on training samples; uses common held-out groups for index comparisons. |
| [`validate_config`](../district_analysis/run_analysis.py#L370) | Configuration → exception if an unsupported grid, season, split or sampling setting would otherwise be silently ignored. |
| [`main`](../district_analysis/run_analysis.py#L396) | CLI arguments and verified local inputs → all Q1/Q2/Q3A/Q3B CSVs, coverage, geometry and run/input manifests. Orchestrates the workflow below. |
| `main.path` (nested helper) | Product/year within the current district → verified input path. Checks existence, hash, size/QA for new acquisitions, legacy MD5 and boundary identity; appends provenance. |

### Work performed inside `main`, not separate functions

1. Parse `--project-root`, `--config`, `--output`, `--districts` and `--bootstrap-replicates`; validate the design.
2. Read official district geometry and verified input manifests.
3. Reapply the district mask to WorldCover and native Sentinel-2. Construct fixed non-water land support, 500 m blocks and 2 km groups.
4. For each year, calculate Q1 annual-available values, Q2 block-year means and Q3A aligned sensor metrics. For 2021, construct candidate samples from homogeneous neighborhoods and common finite index values.
5. Calculate Q1 all-year-common support and endpoint-common differences.
6. Produce Q2 contrasts, declared threshold sensitivity and continuous 2021 association.
7. Deduplicate Q3B block/classes across districts; assign spatial splits; compute held-out metrics and sensitivities.
8. Save all tables and record the code hash, input hashes, configuration, environment and support assertions.

## Acquisition, plots and independent checks

| File / function | Role |
|---|---|
| [`acquire_yau_tsim_mong.py`](../district_analysis/acquire_yau_tsim_mong.py): `checksum` | SHA-256 of a local acquisition file. |
| Same file: `verify` | Runs local raster QA, applies the district mask and standard nodata/band descriptions, then verifies grid and finite valid pixels. This is not a read-only function: it standardizes downloaded raster metadata and masks. |
| Same file: `download` | Obtains an official Earth Engine download with bounded retries if absent, then calls `verify` and returns file/QA metadata. |
| Same file: `main` | Initializes the authorized Earth Engine project; processes 2023 first; obtains yearly native and aligned products plus WorldCover; writes scene/acquisition provenance. Reuses [`gee_phase1_full.py`](../scripts/gee_phase1_full.py) preprocessing. |
| [`make_figures.py`](../district_analysis/make_figures.py): `main` | Reads current outputs (and rasters for the map) and generates the four main figures. |
| [`verify_yau_tsim_mong_downloads.py`](../district_analysis/verify_yau_tsim_mong_downloads.py) | Top-level read/check script: checks raster hashes, band descriptions, index formulas, counts, aligned masks and WorldCover class values; writes the QA report. |
| [`verify_clean_environment.py`](../district_analysis/verify_clean_environment.py) | Top-level environment check: requires the documented Python 3.12 venv, verifies package locations/geometry operations, runs unit tests and `pip check`, then records results. |
| [`check_statistics.py`](../outputs/district_revision_audit/stats_checks/check_statistics.py): `ck` | Collects named checks against independently calculated expected values. |
| Same file: `ba`, `auc`, `opt` | Independent balanced-accuracy, Mann–Whitney-based AUC and threshold calculations; does not import the analysis implementation. |
| Same file: `q2` | Independently recomputes Q2 summaries and bootstrap via multinomial cluster weights. |
| Same file: `main` | Reads included CSVs, checks temporal/support arithmetic, Q2 statistics, Q3B sample/split/metric results and writes the statistical audit. |
| [`verify_q1_common_support.py`](../outputs/district_revision_audit/verify_q1_common_support.py): `path_for`, `check` | Locates source rasters and records comparisons of independently recomputed Q1 common-support results. |
| [`verify_q3a_aligned.py`](../outputs/district_revision_audit/verify_q3a_aligned.py): `locate` | Locates aligned inputs for an independent raster-based sensor audit. |
| [`verify_new_raster_outputs.py`](../outputs/district_revision_audit/verify_new_raster_outputs.py): `file_for` | Locates district/product rasters for selected independent output checks. |

The raster audit scripts contain top-level execution logic as well as these helpers. Run them only after supplying their required raster/boundary inputs; their filenames alone do not imply a CSV-only test.

## Supplementary monthly analysis

Files are under [`supplementary/monthly_sensitivity/`](../supplementary/monthly_sensitivity/).

| File / function | Role |
|---|---|
| `catalog.py`: `inventory` | Loads saved 2024/2025 inventories, or queries public STAC when needed, and supplies scene records for the district analyses. |
| `monthly_pilot.py`: `checksum`, `writecsv` | File hashing and consistent CSV writing. |
| `monthly_pilot.py`: `grid` | Builds a 10 m EPSG:32650 grid aligned to the project's origin and district pixel-centre mask. |
| `monthly_pilot.py`: `read_asset` | Reads a remote COG asset through a nearest-neighbor warped grid without using overviews. |
| `monthly_pilot.py`: `load_scene` | Reads/caches scene reflectance; checks Collection 1 scale/offset metadata; masks SCL and source nodata. |
| `monthly_pilot.py`: `composite` | Takes per-band median reflectance, applies range/denominator checks and computes NDVI. Uses row chunks to reduce temporary memory. |
| `monthly_pilot.py`: `datecounts` | Counts unique dates with valid observations per pixel; OR-combines overlapping same-date tiles. |
| `monthly_pilot.py`: `run` | Executes a district's monthly/seasonal, fixed-support, date-balanced and class-descriptive calculations; writes tables, arrays and manifest. |
| `leave_one_month_out.py` | Top-level diagnostic using regenerated arrays to recompute pooled per-band median composites after omitting each month, then compare NDVI on the retained common support. |
| `summarize.py` | Top-level consolidation of district tables, comparison with original annual-available means, and four-district monthly plot. |
| `storm_availability.py` | Top-level catalogue availability screen around the storm period; no damage attribution calculation. |
| `independent_audit/check.py`: `ck`, `median` | Records independent checks and reconstructs composites from cached selected arrays; requires regenerated pixel data. |
| `independent_audit/cog_check.py` | Fresh remote band-window checks against selected cached scenes. |
| `independent_audit/aggregate.py` | Recomputes class-descriptive checks from regenerated derived arrays and consolidates recorded summaries; requires pixel arrays, not just CSVs. |

## Terrain and rainfall context

- [`supplementary/terrain/audit_terrain.py`](../supplementary/terrain/audit_terrain.py) is a top-level script, not a library of named functions. It transforms exact Q2 block pixel centres to Hong Kong 1980 Grid, samples the official DTM archive, writes block percentiles/counts and prints the archive hash.
- [`supplementary/terrain/make_exact_block_map.py`](../supplementary/terrain/make_exact_block_map.py) generates the exact-block map and mapped-block audit from the included summaries and boundary.
- [`supplementary/terrain/plot_terrain.py`](../supplementary/terrain/plot_terrain.py) plots fully contained Central & Western dense/mixed blocks from the saved diagnostic table.
- [`supplementary/rainfall_context/`](../supplementary/rainfall_context/) records official rainfall source references, transcription decisions and arithmetic. Consult that package's own guide for its runnable entry point; it is separate from satellite preprocessing.

These supporting investigations retain their own methods and provenance. They help explain why a result merits a particular interpretation or further investigation without replacing the primary district pipeline.

### New offline supplement helpers

- `supplementary/verify_package.py`: `read_csv` loads records; `main` checks package hashes, canonical-table lineage, terrain inclusion and rainfall arithmetic without remote data.
- `supplementary/rainfall_context/calculate_context.py`: `load_rows` validates six source records; `summarize` calculates seasonal totals and numeric contrasts while preserving trace rainfall; `main` writes the descriptive JSON output.
