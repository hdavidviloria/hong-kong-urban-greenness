# District verification, 10 November 2026

## Executed, not merely proposed

The new four-district workflow ran twice end to end: first in the available analytical environment, then in a newly created isolated Python 3.12.5 virtual environment using `district_analysis/requirements.txt`. The clean run used no inherited PYTHONPATH or system-site-packages. All nine method tests, the affine/CRS smoke tests, pip dependency checks and the 15 new-raster integrity checks passed. Full direct/transitive version pins are in `requirements-lock.txt`.

The two full runs' 13 CSVs, containing 13,438 rows, matched in structure, strings and counts; the largest numerical difference was 7.44e-15. Canonical `district_analysis/results` now contains the clean-environment output, with its executed code hash and environment record. This verifies the archived local inputs, not the reproducibility of future changes to remote source catalogs.

## Input and numerical checks

- New YTM inputs: 15 real TIFFs, exact pixel-center district masks, explicit CRS/grid, correct band names, checksums and nonempty finite data. All 28 Sentinel-2 index bands were independently recomputed from exported reflectances within 2e-5 absolute tolerance.
- Original inputs: expected archived MD5s checked before use; all manifest SHA-256s independently verified.
- Revised four district polygons: exact matches to the preserved official source geometries.
- Independent raster audit: all 1,367 Q2 block counts/classes, all 9,569 block-year NDVI counts/means, all 28 Q1 district-year summaries and all 2,176 Q3B sample coordinates, labels, 3×3 purity and source values checked without importing the implementation. No mismatches.
- Independent statistical audit: 1,314 checks, zero failures, including Q2 contrasts/threshold sensitivities/correlations and Q3B held-out AUC, training threshold selection, balanced accuracy, paired cluster-bootstrap intervals and distance-based sensitivities. Repeated after canonical clean output was installed.
- Independent common-support Q1 audit: 76 checks reproduce all seven-year common masks/means and endpoint changes, with no failures and maximum error 9.76e-17.
- Independent Q3A audit: all 28 aligned rasters and 112 metric rows, 784 checks, zero failures and maximum error 2.44e-15.
- Final acquisition/configuration guards: an additional full run produced all 13 CSVs byte-for-byte identically; unsupported district substitutions and grid edits fail instead of silently reusing inputs.
- Figures: regenerated only from revised outputs and actual rasters, with plot-layout review. District map panels use different geographic scales.

The new workflow includes a GitHub Actions definition for offline unit and CSV checks. Its remote outcome must be checked for the final commit; the local passes above do not assert remote CI success. Raw-raster and live Earth Engine checks cannot run in that no-account CI job.

## Limits retained explicitly

These tests establish code/data consistency, not independent semantic label accuracy. WorldCover classes remain provisional; the independent dated-imagery benchmark for the new sample is incomplete. A completed 16-case diagnostic review of the new sample found five impervious/built-looking, five low-vegetation-like, and six mixed/uncertain footprints. These are appearance descriptions, not correctness labels. No sample labels were changed and no accuracy estimate was made. Historical illustrative checks of old sites are not validation of the new 2,176 sites.

YTM has zero primary mixed-built blocks; its Q2 contrast is unavailable. C&W has only three 2 km clusters; no unjustified CI is emitted. Buffer sensitivity is based on distance to retained same-scenario training sites, not distance to training-region boundaries, and does not guarantee independence. Some unbuffered sites remain 14.14 m apart. All intervals are exploratory and conditional on the design, not complete uncertainty budgets.

The original Phase 1/2 and prior publication-check records are historical, preserved separately. Their earlier lack of a fresh environment or district implementation does not describe the newly verified workflow.
