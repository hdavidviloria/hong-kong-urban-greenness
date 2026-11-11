# Yau Tsim Mong acquisition

Reproduce from the project root using `.venv/bin/python district_analysis/acquire_yau_tsim_mong.py --project YOUR_AUTHORIZED_PROJECT`. The Earth Engine project must be supplied explicitly with `--project`. Earth Engine authentication must already be available outside the repository. QA uses `phase2_analysis/.venv/bin/python` with rasterio and numpy.

The exact `Yau Tsim Mong District` polygon is selected from the preserved official-boundary source JSON. The district remains a provisional working comparison choice, not an independently validated urban label. All years use October 1 inclusive through January 1 of the following year exclusive.

The script imports original masking, scaling, compositing, index and aligned-comparison functions from `scripts/gee_phase1_full.py`. Primary Sentinel-2 products explicitly use the 10 m EPSG:32650 lattice `[10, 0, 180000, 0, -10, 2520000]`. The matched eight-index products reuse the original 30 m lattice. Actual cropped TIFF origins differ from the lattice origin by integer pixel offsets, as verified in the manifest. Original aligned-stack mean aggregation/bilinear resampling semantics are retained, not silently changed to index-from-aggregated-reflectance.

Direct API downloads can contain bounding-box zero padding outside the clipped geometry. Every new TIFF therefore receives a local pixel-center mask from the exact district geometry, setting exterior pixels to -9999 and recording nodata. This is not an arbitrary NDVI threshold. QA verifies band count, CRS, lattice membership, finite valid values and positive per-band pixel counts. The manifest records checksums after this mask. The original Phase 1 files are untouched.

The 2023 pilot was downloaded and checked before the remaining years. `acquisition_pilot.log` contains initial pre-boundary-mask diagnostics and is explicitly superseded by the corrected 2023 entry in `acquisition_full.log` and `acquisition_manifest.json`. Only corrected manifest counts are district counts.

WorldCover is the 2021 v200 Map band, projected on the same 10 m grid. It is ancillary candidate land-cover information, not independent ground truth or a time-varying classification. Images, scene counts, UTC acquisition timestamps, date windows, source datasets, mask definitions, band order, requested lattice, actual transform, valid counts, ranges and local checksums are recorded in `acquisition_manifest.json`.

No Drive export or asset-export task is submitted. All files use the official Earth Engine Python API `getDownloadURL`, followed by local raster verification. No credentials or signed download URLs are saved.
