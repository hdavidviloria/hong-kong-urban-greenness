> Historical three-region documentation. The executed four-district redesign is now in [district_analysis](../district_analysis/README.md), with current verification in [DISTRICT_VERIFICATION.md](DISTRICT_VERIFICATION.md). The material below is preserved as a record of the prior workflow.

# Usage guide

Run commands from the repository root. Commands below use a Unix/macOS shell; on Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\activate` instead of `source`.

## 1. Install a supported local environment

Python 3.11 or 3.12 is the intended baseline; Python 3.12 is the publication-check interpreter. A fresh installation of these proposed pins could not be completed because the package-index proxy timed out. The actual tests used existing local packages, whose versions are listed in VERIFICATION.md. Do not copy the old project virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
```

The earlier working environment mixed Python 3.9 and `affine==3.0.1`, which caused a `TypeError` in an affine/rasterio path. This snapshot pins `affine==2.4.0` and the direct analysis dependencies. These are direct-version pins, not a platform-independent transitive lock. Consult VERIFICATION.md for tested stages.

For acquisition or authenticated Drive work, additionally install:

```bash
python -m pip install -r requirements-earthengine.txt
```

A successful dependency installation is not evidence that satellite preprocessing or scientific labels have been validated.

## 2. Quick offline review, no Google account or raster downloads

```bash
python scripts/review_recorded_tables.py
python outputs/review_2026_11_10/buffer_sensitivity.py
```

The first command checks all 21 Q2 contrasts and every saved Q3B AUC/balanced-accuracy row, and prints a JSON report. It only reads the included CSVs. The second recomputes nearest-training distances and the exploratory 0/100/500 m restricted-test sensitivity from the included samples; it overwrites only the two matching CSVs in `outputs/review_2026_11_10/`. It does not retrain or change thresholds. Neither command rechecks satellite raster pixels or validates the land-cover labels.

Use `git diff` after running any script to see which derived files changed. For experiments, use a separate working copy or branch and preserve the recorded baseline tables.

## 3. Understand the included directories

- `scripts/`: acquisition, export verification, legacy package checks, and the new offline reviewer.
- `phase2_analysis/scripts/`: Q1, Q2, Q3B and input utilities.
- `phase2_analysis/rq3a/code/analysis_q3a.py`: full aligned-raster sensor comparison.
- `phase2_analysis/05_validation/independent_verify.py`: an earlier independent checker using staged rasters.
- `outputs/review_2026_11_10/`: the new recomputation, exploratory extensions and their recorded tables.
- `outputs/nov10_independent_audit/`: the independent 2021 raster/sample/block checker and its recorded result.
- `outputs/04_exports/`: sanitized provenance. File sizes and digests are retained; account identifiers and Drive destinations are removed.

Some legacy scripts execute immediately at module import. **Run them as scripts; do not import them to inspect functions** unless you have read their code and prepared inputs. `--help` is supported only on scripts that use argparse. Packaging scripts expect the full original working package and are not expected to pass on this intentionally slim snapshot.

## 4. Supply source rasters for an exact local check

Place the original, lawfully obtained source rasters in `phase2_analysis/work/rasters/`. Required filenames, sizes and checksums are in `outputs/04_exports/export_manifest.csv`:

- 21 `CCST9083_<region>_<year>_S2_10m.tif` stacks, 2019–2025.
- 21 `CCST9083_<region>_<year>_S2_L8_aligned_30m.tif` stacks.
- 3 `CCST9083_<region>_WorldCover_2021_10m.tif` rasters.

The three region IDs are `hong_kong_island`, `sha_tin_district`, and `yuen_long_district`. The pilot is a separate small raster. The checksum manifest does not grant access to missing data. Contact the project owner through your existing group channel for an authorized data copy, or regenerate inputs with your own Earth Engine project. Do not place access tokens in this repository.

For exact historical reproduction, use the precise original boundary version. Boundary files are not bundled because redistribution terms/version verification remain separate. The original source URL is:

https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json

Review the provider terms and version before downloading to `outputs/01_scope/source_hksar_18_district_boundary.json`. Then run `python scripts/build_candidate_areas.py` to generate `approved_or_provisional_areas.geojson`. The script contains the original area's component names and historical source-version metadata. A newly downloaded changed boundary is **not** an exact historical input; record any change rather than claiming an exact match.

The sanitized `full_export_tasks.json` retains enough filename/size/checksum fields for the original offline Q3A checker, but its placeholder IDs cannot support Drive downloads or live task verification. Those online tools require your own unsanitized, locally generated task manifest. Never commit it.

## 5. Run the existing analysis in dependency order

These commands write analysis outputs. Run them only after preparing the inputs above; preserve a baseline copy first.

### Q1: annual greenness and endpoint change

```bash
python phase2_analysis/scripts/rq1_analysis.py \
  --manifest outputs/04_exports/export_manifest.csv \
  --raster-dir phase2_analysis/work/rasters \
  --output-dir phase2_analysis/rq1 \
  --boundaries outputs/01_scope/approved_or_provisional_areas.geojson
python phase2_analysis/scripts/rq1_verify.py \
  --raster-dir phase2_analysis/work/rasters \
  --boundaries outputs/01_scope/approved_or_provisional_areas.geojson \
  --results-dir phase2_analysis/rq1
```

Q1 excludes water using a fixed 2021 reference and distinguishes annual valid-land means from the common-valid 2019/2025 endpoint comparison. No annual land-cover truth is assumed.

### Q2: provisional urban/peri-urban blocks

```bash
python phase2_analysis/scripts/rq2_define_zones.py
python phase2_analysis/scripts/rq2_analyze.py all
python phase2_analysis/scripts/rq2_self_validate.py
```

Zone definition must precede extraction. Defaults use fixed 500 m blocks, urban built-up fraction ≥60%, peri-urban 10–30%, water ≤10%, clipped coverage ≥50%, and annual valid NDVI coverage ≥70%. Blocks are equally weighted. Read METHODS_AND_LIMITATIONS.md before interpreting the resulting bootstrap intervals.

### Q3A: matched sensor agreement

```bash
python phase2_analysis/rq3a/code/analysis_q3a.py
```

This checks all 21 raster pairs, their masks, CRS/transform, band names, sizes and hashes. Its main metrics use all valid paired cells; a separate 105,000-row sample is only for plotting. Historical sanitized QA/manifest tables are included, but boundary polygons and rasters are not.

### Q3B: candidate-label index experiment

```bash
python phase2_analysis/scripts/rq3b_analysis.py
```

This uses 2021 data, sparse pure-neighborhood samples, deterministic 2 km group splits, and training-selected thresholds. It writes sample/metric tables and plots. It does not independently verify labels.

### Independent checks and 10 November extensions

```bash
python phase2_analysis/05_validation/independent_verify.py
python outputs/nov10_independent_audit/check_rasters.py
python outputs/review_2026_11_10/recompute_results.py
python outputs/review_2026_11_10/buffer_sensitivity.py
```

`check_rasters.py` rereads six 2021 rasters and checks all 2,719 saved Q3B samples and all 1,877 Q2 candidate blocks. `recompute_results.py` rereads all 21 aligned Q3A rasters, checks Q2/Q3B tables, and performs 5,000 paired group-bootstrap repetitions. These may take appreciably longer and require several GB of memory/disk for data. They are local checks of existing products, not new Earth Engine exports.

## 6. Regenerate satellite inputs with your own account

You need legitimate Earth Engine access and an enabled Google Cloud project. Use the official authentication flow. Do not paste credentials into chat, code, a notebook, or GitHub.

```bash
python scripts/gee_pilot_2023.py --project YOUR_PROJECT_ID --authenticate
python scripts/qa_pilot_2023.py --project YOUR_PROJECT_ID
python scripts/validate_pilot_raster.py
```

The pilot uses the proposal rectangle, 1 October 2023 inclusive to 1 January 2024 exclusive. It is a smoke test, not the final study boundary. It performs API requests and downloads a small raster/real previews; Drive batch export occurs only with `--submit-export`.

After the pilot and exact scope are approved, the original full runner is:

```bash
python scripts/gee_phase1_full.py --project YOUR_PROJECT_ID
```

Read `--help` before using `--submit-exports`. That flag creates Drive exports and consumes account quota/storage. The no-flag run still makes Earth Engine requests and writes local QA/previews. Verify completion and downloaded bytes before calling any export successful. New outputs may differ because upstream imagery/catalog metadata or software changed; never replace a recorded historical checksum merely to hide a mismatch.

## 7. Implementing the proposed district redesign

Do not change only plot labels. First freeze official disjoint boundaries and the Yau Tsim Mong versus Sham Shui Po choice. Central & Western needs its own clipping/recomputation; the Kowloon district needs new imagery preparation and QA. Do not count Tin Shui Wai and its containing Yuen Long district as independent non-overlapping areas. Rebuild Q2 blocks, masks, Q3B samples/splits, all pooled Q3A/Q3B analyses and any summaries for the new scope. Preserve the existing snapshot as an explicitly earlier design. A boundary-agnostic global group hash and explicit separation buffers are potential methodological changes, not features already implemented here.
