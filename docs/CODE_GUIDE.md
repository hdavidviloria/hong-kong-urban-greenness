> Historical three-region documentation. The executed four-district redesign is now in [district_analysis](../district_analysis/README.md), with current verification in [DISTRICT_VERIFICATION.md](DISTRICT_VERIFICATION.md). The material below is preserved as a record of the prior workflow.

# Code guide

Every Python module has a purpose comment; functions have inline documentation. The detailed usage order is in [USAGE.md](USAGE.md).

- `outputs/nov10_independent_audit/check_rasters.py`: Independently verify 2021 raster formulas, every saved Q3B sample and Q2 block counts/means. This verifies arithmetic and provenance, not land-cover truth.
- `outputs/review_2026_11_10/buffer_sensitivity.py`: Describe how held-out index scores change when nearby test points are excluded at 100 m and 500 m; retain the original training thresholds.
- `outputs/review_2026_11_10/recompute_results.py`: Recheck recorded results and compute explicitly exploratory descriptive correlations, paired group-bootstrap AUC differences and regional diagnostics.
- `phase2_analysis/05_validation/independent_verify.py`: Recompute selected/all Phase 2 claims from staged rasters without importing the original analyst implementations.
- `phase2_analysis/rq3a/code/analysis_q3a.py`: Verify all 21 common-grid sensor pairs and compute NDVI agreement on every valid paired pixel, with a separate display sample.
- `phase2_analysis/scripts/build_input_audit.py`: Inventory Phase 1 inputs and readiness for Phase 2 without replacing missing source data.
- `phase2_analysis/scripts/download_verified_drive_export.py`: Download a single described export through the authenticated Drive API and check it against saved metadata.
- `phase2_analysis/scripts/download_verified_product_set.py`: Download one requested product family from your own verified Drive task manifest and check its file hashes.
- `phase2_analysis/scripts/finalize_phase2_package.py`: Inventory a completed Phase 2 working package and record the environment; do not interpret the public snapshot as a complete raw-data package.
- `phase2_analysis/scripts/rq1_analysis.py`: Measure annual and same-pixel endpoint NDVI on a fixed land mask, then generate descriptive tables and figures.
- `phase2_analysis/scripts/rq1_make_download_plan.py`: Translate a verified export manifest into a local staging plan; this script does not perform the download.
- `phase2_analysis/scripts/rq1_preflight.py`: Check recorded per-region/year QA before interpreting the time series.
- `phase2_analysis/scripts/rq1_verify.py`: Independently check temporal summaries against staged rasters, keeping endpoint comparison and annual coverage distinct.
- `phase2_analysis/scripts/rq2_analyze.py`: Extract NDVI for fixed 500 m blocks, average blocks equally within provisional classes, and bootstrap block-level contrasts.
- `phase2_analysis/scripts/rq2_common.py`: Provide shared raster reading, projected-grid, coordinate and block geometry helpers for Q2.
- `phase2_analysis/scripts/rq2_define_zones.py`: Classify fixed 500 m blocks using WorldCover built-up, water and clipped-coverage rules; labels remain provisional pending independent review.
- `phase2_analysis/scripts/rq2_self_validate.py`: Check Q2 table consistency, zone counts, reported contrasts and expected output files.
- `phase2_analysis/scripts/rq3b_analysis.py`: Sample homogeneous 2021 WorldCover candidate classes, split 2 km groups, select training thresholds and evaluate held-out index discrimination.
- `scripts/build_candidate_areas.py`: Construct the original three study areas from the official HAD boundary file. The code does not implement the proposed four-district design.
- `scripts/finalize_phase1_manifests.py`: Package an already completed Phase 1 run into inventories and evidence manifests. This does not acquire data or prove new scientific findings.
- `scripts/gee_phase1_full.py`: Prepare October–December 2019–2025 Sentinel-2, Landsat 8 and WorldCover products for the original three regions. Batch export is opt-in.
- `scripts/gee_pilot_2023.py`: Authenticate when explicitly requested, build the 2023 pilot composite, and save real previews, statistics and a small raster. Drive export is opt-in.
- `scripts/qa_pilot_2023.py`: Compare pilot masking choices, especially Sentinel-2 SCL class 7. This performs authenticated Earth Engine requests.
- `scripts/update_coverage_plan.py`: Update the coverage ledger from recorded Phase 1 QA. Run only in a complete working data package.
- `scripts/validate_phase1_package.py`: Check the expected Phase 1 package and report missing or inconsistent files. The slim public snapshot intentionally lacks raw inputs.
- `scripts/validate_pilot_raster.py`: Independently inspect the small pilot raster, compare it with saved Earth Engine statistics, and fail when checks disagree.
- `scripts/verify_full_exports.py`: Read completed Earth Engine task and Drive metadata and record verified export details. It needs your own authenticated account and task manifest.

- `scripts/review_recorded_tables.py`: Read-only no-account check of included Q2 contrasts and Q3B AUC/balanced accuracy.
- `tests/test_review_methods.py`: Synthetic metric tests, included-table regression check and affine/rasterio compatibility smoke test.
