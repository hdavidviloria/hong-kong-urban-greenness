# CCST9083: Hong Kong satellite vegetation analysis

Public-review source snapshot, 10 November 2026. This repository explains the existing analysis and its latest numerical checks so teammates can inspect the methods and code.

**This is not a new satellite download or a completed rerun for the proposed district design.** The implemented geography is Hong Kong Island (four administrative districts combined), Sha Tin District and Yuen Long District. The proposed replacement is Central & Western, either Yau Tsim Mong or Sham Shui Po, Sha Tin and Yuen Long, with Tin Shui Wai explicitly handled inside Yuen Long. That replacement is **not implemented** here. Do not rename whole-island figures as Central & Western results.

## Start here

1. Read [methods and limitations](docs/METHODS_AND_LIMITATIONS.md).
2. Use the [step-by-step usage guide](docs/USAGE.md), including a no-account, CSV-only review.
3. Follow the [code guide](docs/CODE_GUIDE.md) to the script for each research question. Purpose comments and function explanations are in the source.
4. Check [verification](docs/VERIFICATION.md) for exactly what was run, and [data and licensing](docs/DATA_AND_LICENSING.md) before reusing or redistributing anything.

## What is included

- Phase 1 Earth Engine acquisition, pilot, QA and export-verification scripts.
- Phase 2 Q1 temporal NDVI, Q2 provisional urban/peri-urban blocks, Q3A sensor agreement, and Q3B candidate-label index comparisons.
- The 10 November numerical recheck, paired spatial-bootstrap comparisons, buffer sensitivity and independent raster checker.
- Small derived tables, sanitized input checksums and recorded numerical-check outputs, for review. Recorded outputs are evidence from the original working package; they are not evidence that a fresh public clone has all data.
- A lightweight offline checker for the included CSVs and synthetic method tests.

## What is deliberately excluded

Raw GeoTIFFs, third-party imagery tiles, downloaded boundary polygons, course/proposal documents, presentation files, credentials, account/project identifiers, private Drive links/IDs, logs containing local paths, virtual environments and unfinished imagery-acquisition helpers. A public clone can inspect code and repeat CSV-level checks; raster-level and Earth Engine reproduction require the additional inputs and account setup in the runbook.

## Main interpretation safeguards

- NDVI is spectral greenness, not measured vegetation cover, tree count, biodiversity or plant health.
- WorldCover-derived urban/peri-urban and vegetation labels remain provisional; independent visual/field label validation is unfinished.
- Q2's 2,107 annual rows are repeated observations of 301 spatial blocks, not 2,107 independent sites.
- Q3A uses a common 30 m grid and valid-mask intersection, but seasonal sensor composites are not same-date acquisitions. Correlation is not interchangeability.
- Q3B uses held-out 2 km groups, yet some train/test points are only 10 m apart. Grouping reduces direct leakage; it does not guarantee spatial independence.
- AUC rankings depend on the class definition. The new paired interval does not establish a clear SAVI advantage over NDVI in the grassland-versus-built scenario.

The new correlations, paired AUC comparisons and restricted-test buffer analysis are exploratory. No causal conclusion, universal best index, or fully validated local classification accuracy is claimed.

## License status

No blanket open-source license has been selected. Public availability alone is not a blanket permission to reuse all material. Original code ownership and permission should be confirmed by the project contributors before adopting a software license. Third-party data retain their source terms and attribution requirements. See [data and licensing](docs/DATA_AND_LICENSING.md).
