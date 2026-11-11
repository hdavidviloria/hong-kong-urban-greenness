> Historical three-region documentation. The executed four-district redesign is now in [district_analysis](../district_analysis/README.md), with current verification in [DISTRICT_VERIFICATION.md](DISTRICT_VERIFICATION.md). The material below is preserved as a record of the prior workflow.

# Verification record, 10 November 2026

## Publication snapshot checks

- 27 copied project Python modules were compared by abstract syntax tree against their source, ignoring comments/docstrings and the two documented sanitizations below. No scientific-code changes were found.
- All public Python files parse successfully. They were formatted with Black 24.8.0. Function explanations were added, including the numerical methods, I/O helpers and main entry points.
- Six offline unit/regression tests passed on Python 3.12.5: AUC perfect/reversed rankings, tie treatment, class-balanced accuracy, undefined one-class rejection, all included Q2/Q3B tables, and the affine/rasterio transform smoke test.
- The CSV reviewer rechecked all 21 Q2 contrasts (maximum absolute discrepancy 1.67e-16), all 10 Q3B metric rows (maximum discrepancy 1.11e-16), all 2,719 saved sample IDs and the disjoint training/test group IDs.
- The public buffer-sensitivity script was rerun on the included samples and its two output tables compared with the original reviewed tables using tolerance 1e-12.
- A whitelist and static scan excluded raw imagery, credentials, private account/project identifiers, Drive destinations/IDs, workstation paths, caches, virtual environments and course documents. A scan cannot prove the absence of every possible sensitive value; review future additions separately.

The copied code only changes account-specific download defaults to require `--project`, and changes historical boundary-approval strings to `IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE`. Comments, docstrings and formatting do not change numerical operations. A new read-only CSV checker and its tests were added separately.

## Actual test environment and installation limit

Actual test interpreter: Python 3.12.5. Existing packages supplied NumPy 2.5.4, pandas 2.2.2, SciPy 1.16.2, rasterio 1.4.3, affine 3.0.1 and matplotlib 3.9.2. This was **not** a clean installation of the proposed requirements file. The clean installation attempt could not complete because the package-index proxy timed out. No fresh-install pass is claimed.

`requirements.txt` provides proposed conservative direct pins for a supported Python 3.11/3.12 environment, including affine 2.4.0. Their complete installation and end-to-end execution remain to be checked in a clean environment. The Earth Engine dependency set and live authentication/export workflow were not rerun for publication. This repository is inspectable and the included offline checks were tested, but full clean-environment/raster reproduction is not yet certified.

The old Python 3.9 working environment with affine 3.0.1 exhibited a `TypeError` in an affine/rasterio transform operation. The same smoke test passed under the available Python 3.12 setup. Do not copy the old environment or assume its full dependency set is compatible.

## Earlier scientific checks whose recorded outputs are included

The 10 November independent analysis reread all 21 staged aligned Q3A rasters and reproduced all 25 metric rows within 1e-10. It rechecked Q2 contrasts and Q3B metrics and ran the paired 2 km bootstrap and buffer sensitivity. This was a local check of existing products, not a new Earth Engine run.

The independent raster audit reread six 2021 S2/WorldCover rasters, confirmed recorded hashes and alignment, checked all 2,719 saved Q3B sample coordinates/classes/neighborhood purity/index values, and all 1,877 Q2 blocks' counts plus all 301 selected blocks' 2021 means/counts. No mismatches were reported. The four index formulas agreed within float32 rounding. It did not inspect every year of Q2 native data or independently validate land-cover semantics.

These prior checks used source rasters in the original working package. They are not repeated merely by cloning the public repository, where those rasters are absent. The distinction between historical recorded checks, current CSV checks and missing clean end-to-end validation is intentional.

## Not completed

- New district-design implementation or Earth Engine processing.
- Independent local semantic label validation using historical imagery/field observations.
- Fresh-install proof for the pinned dependency sets.
- Full new execution of every legacy acquisition, analysis, packaging and rendering script.
- Licensing decision for contributor-owned code or blanket redistribution review for third-party data.

No repository CI is configured or claimed. Use the commands in USAGE.md to reproduce the available checks and record additional passes/failures explicitly.
