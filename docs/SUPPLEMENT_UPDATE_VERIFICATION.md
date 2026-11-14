# Supplement update verification — 14 November 2026

This update adds documentation and supporting investigations to the existing four-district analysis at `cb8f11fb1d0ca028dea088ec39d2b199d3c584c9`. It does not change the primary numerical implementation or primary result tables.

## Checks rerun for this update

- **9 district unit tests passed.**
- **1,314 independent CSV statistical checks passed**, zero failures, and the checked primary source matched the original run manifest. This is table-level verification, not a new complete raster rerun.
- All **68 files** covered by the monthly package's original SHA-256 manifest matched the archived package exactly.
- All supplementary Python files compiled successfully.
- Monthly `summarize.py` was run in a separate working copy: four consolidated output tables matched the archived tables to `rtol=atol=1e-12`.
- Terrain `make_exact_block_map.py` and `plot_terrain.py` ran successfully in a separate working copy; the mapped-block CSV matched the original table to `rtol=atol=1e-12`.
- All **68 terrain input rows** matched the canonical Q2 block class, built fraction and 2021 NDVI source values. The retained C&W counts are 10 dense and 9 fully contained mixed blocks, with 2,500 valid DTM samples per retained block.
- The archived monthly original-Q1 snapshot equals the canonical Q1 table.
- HKO source pages for October–December 2024 and 2025 were re-read. Rainfall arithmetic and trace handling passed the offline checker.
- The function map's core definitions were matched to the actual Python source. Source-link and Markdown checks were performed.

Run the quick supplement integrity/source check with `python supplementary/verify_package.py`. The primary tests and CSV checker commands are in the root README. Plot/consolidation tests used Python 3.12, NumPy 2.5.4, pandas 3.1.1, SciPy 1.18.1 and Matplotlib 3.10.8 in the existing satellite environment, not a fresh reinstall of the primary pinned environment.

## Archived versus newly run evidence

The monthly archive records 996 numerical/manifest checks plus 24 fresh COG band-window checks from the original investigation. Those counts are **historical audit results**, not rerun for this packaging update. Repeating those checks requires regenerating the excluded source-scene caches and derived arrays. Leave-one-month-out and consolidated plotting are not included in the 996/24 counts.

The complete primary raster pipeline, new remote COG reads, and historical DTM sampling were not rerun in this update. No independent land-cover-label validation is claimed by these computational checks. Original source scripts and audit records are preserved; the new rainfall calculator explicitly identifies its manually transcribed inputs.
