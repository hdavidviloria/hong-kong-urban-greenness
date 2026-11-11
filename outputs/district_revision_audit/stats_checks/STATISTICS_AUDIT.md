# Independent statistical audit

Status: **PASS**. All **1,314** checks passed with zero failures on the final canonical four-district outputs.

The checker imports no implementation code. It independently recomputes all 28 annual Q2 contrasts, 36 threshold sensitivities and four 2021 continuous rank correlations. Q2 confidence intervals use a separate cluster-multiplicity formulation that jointly resamples dense and mixed blocks.

Q3B AUC is checked using Mann–Whitney U. The checker verifies training-only maximizing thresholds, training and held-out balanced accuracy, all 2,000-replicate marginal and paired 2 km bootstrap intervals, and every buffer/district/EVI sensitivity. Nearest-training distances use a complete Euclidean distance matrix instead of the implementation's KD-tree. Global split hashes, coordinate blocks, sample uniqueness and zero train/test group overlap are also checked.

An additional 44 Q1 checks cover common-support endpoint arithmetic, common-pixel-count invariance, intersection-count bounds and annual coverage fractions. The separate raster intersection checker verifies the actual all-seven-year and endpoint-only masks, which cannot be recovered from CSV arithmetic alone.

## Final provenance and execution

Run `district_analysis/.venv/bin/python outputs/district_revision_audit/stats_checks/check_statistics.py` from the project root. The final checker was run again after the guarded clean-environment results became canonical. Exact input CSV hashes and the final run-manifest hash are in `statistical_summary.json`. `final_source_check.json` also records byte identity across the audited, clean and guarded runs.

Final implementation SHA-256: `1b48fcfe62dcb7b3897a629321a79b873113e5785f130deeddbb0acf48ce8480`.

Final run-manifest SHA-256: `ac3c2069e2e904997dd79cfe1e669b9404cbaae30963b844923887a81e337669`.

The checker exits 0 on PASS and 1 on failed checks. A deliberate failing assertion, isolated from canonical inputs and output files, produced exit code 1. This tests the CI failure signal, not a failure of the study outputs.

## Interpretation limits

- Yau Tsim Mong has no primary mixed-built blocks: its Q2 contrast is undefined, not zero.
- Central and Western has only three 2 km clusters. Its Q2 difference is descriptive, without a reported confidence interval.
- Cluster intervals remain exploratory and conditional on WorldCover labels and the sampling design. They do not establish independent truth or causality.
- C&W and YTM each have only two held-out grassland positives. Perfect district AUCs from those tiny subsets are not persuasive independent validation.
- The 1,000 m sensitivity retains only 56 grassland/built and 88 tree-or-grass/built test sites. It changes test composition and uncertainty.
- This checker validates statistical aggregation, not reference-label semantics. The separate 16-case imagery review is diagnostic and does not supply a population accuracy estimate.
