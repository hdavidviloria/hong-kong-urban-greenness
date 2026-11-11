# Hong Kong urban greenness: executed district redesign

The updated analysis is implemented and run for **Central & Western, Yau Tsim Mong, Sha Tin and Yuen Long**, using October–December 2019–2025 imagery. Yau Tsim Mong is a **provisional working choice**, not the group's final district decision. Tin Shui Wai is included within Yuen Long, not counted as a fifth district.

## Start with the revised work

1. [Implemented methods, data requirements and run commands](district_analysis/README.md).
2. [Exact design configuration](district_analysis/design.json) and [analysis source](district_analysis/run_analysis.py).
3. [Results and numerical support](district_analysis/results), including explicit unavailable/low-support comparison statuses.
4. [Question-by-question analysis](outputs/district_analysis_review/analysis_text.txt).
5. [Verification record](docs/DISTRICT_VERIFICATION.md) and independent checks.

This is a genuine computation: 15 new Yau Tsim Mong rasters were acquired through the official Earth Engine API. Existing raw Sentinel-2/Landsat/WorldCover exports for the other areas were hash-verified and analyzed again using the correct district masks. Central & Western results are not renamed whole-island numbers. A fresh isolated Python 3.12 environment completed the full four-district pipeline.

## Important findings and boundaries

- The run contains 28 district-year Q1 summaries, 1,367 audited Q2 blocks, 9,569 block-year rows, 112 Q3A sensor/index comparisons, and 2,176 newly selected Q3B candidate samples.
- Yau Tsim Mong has no primary 10–30% mixed-built blocks, so its within-district Q2 contrast is unavailable. Central & Western has only three 2 km clusters, so its contrast remains descriptive without a bootstrap interval.
- WorldCover-derived labels remain provisional. Computational consistency is not independent ground-truth validation or proof of plant health, annual urban expansion, causality or a universally best index.
- The 2025 YTM Landsat composite has only three filtered scenes. Sensor comparisons use aligned grids and matched seasons, not necessarily matched acquisition dates.

## Preserved historical work

The original three-region code, tables and checks remain under `scripts/`, `phase2_analysis/` and the earlier `outputs/` paths. They document the preceding Hong Kong Island / Sha Tin / Yuen Long design. Do not mix their tables with revised district outputs. Legacy documentation is marked as historical where applicable.

## Reproducibility and privacy

The code, configuration, derived tables, checksums and scene provenance are included. Raw satellite GeoTIFFs, downloaded district polygons, third-party reference imagery, credentials, cloud project identifiers, course documents and personal workstation paths are excluded. See the [data requirements](district_analysis/README.md#required-data-and-reproducibility-limits): a clone alone is not a complete raw-data package.

No blanket software/data license has been added. Third-party datasets retain their own terms and attribution requirements; see [data and licensing](docs/DATA_AND_LICENSING.md). Repository visibility has not been changed.
