# Independent audit of the implemented district analysis

Audit date: 10 November 2026. Scope: the revised four-district outputs in `district_analysis/results`. This audit supersedes the numerical audit of the earlier whole-Hong Kong Island design. Historical Phase 1 and Phase 2 results have not been relabelled as district results.

## Overall finding

The revised calculations pass independent raster and statistical checks. A separate review of dated high-resolution imagery found several mixed or uncertain reference footprints. Numerical reproducibility is established for the available inputs; independent semantic accuracy of the WorldCover-derived classes is not established.

## Actual revised design

The four areas are Central and Western District, Yau Tsim Mong District, Sha Tin District, and Yuen Long District, including Tin Shui Wai. Yau Tsim Mong is the provisional configurable Kowloon choice, not a recorded final group decision. Sham Shui Po requires its own acquisition and analysis, not a name change.

Central and Western uses a fresh official-boundary pixel-centre mask of the existing Hong Kong Island rasters. Yau Tsim Mong has 15 genuinely new inputs: seven native 10 m Sentinel-2 stacks, seven aligned 30 m Sentinel-2/Landsat-8 stacks, and WorldCover 2021. Sha Tin and Yuen Long are also freshly masked to their official district polygons.

Q2 uses 500 m blocks with dense-built cover of at least 60% and mixed-built cover of 10–30%, inclusive. Blocks need at least 50% valid clipped district coverage and no more than 10% water. Annual NDVI means need at least 70% valid eligible-land coverage. The contrast is **mixed minus dense**, reversing the sign convention of the old urban-minus-peri-urban output. Its 2,000-replicate bootstrap jointly resamples 2 km clusters, retaining both zone types within each sampled cluster. Intervals require at least five blocks in each group and five clusters.

Q3B uses 2021 samples with all four indices finite, homogeneous 3 × 3 WorldCover neighbourhoods, and at most one sample per class per 500 m block globally. Pixel priorities and nominal 70/30 train/test assignments depend on global coordinates, not district names. The split groups are 2 km cells. Primary positives are WorldCover grassland; the sensitivity adds trees. Built-up is the negative class. Thresholds are actual training-optimal candidates. Paired AUC intervals use the same 2,000 held-out cluster draws across indices. The 0, 100, 500 and 1,000 m buffer sensitivities measure distance to retained training sample points, not to the full training-area boundary. The EVI sensitivity restricts values to **−1 through +1, inclusive**, and retrains its threshold using only restricted training samples.

## Independent computational evidence

None of the independent checkers imports the implementation being tested.

- **Source and native raster checks:** all source-file hashes match the input manifest; all four saved geometries match the named official source polygons; all 28 native grid and band-description comparisons pass. All 1,367 Q2 block class counts and zone assignments, all 9,569 block-year counts and NDVI means, and all 28 Q1 annual-available means and counts reproduce. All 2,176 Q3B sample coordinates, index values, WorldCover labels and neighbourhood-purity conditions reproduce. Candidate counts are 132 in Central and Western, 87 in Yau Tsim Mong, 577 in Sha Tin and 1,380 in Yuen Long. The four index formulas reproduce within expected float32 error, with the largest absolute discrepancy 3.75 × 10⁻⁶ for EVI.
- **Q1 common-support raster checks:** 76 checks pass, with zero failures. The checker independently intersects all seven annual valid-land masks, verifies 28 common-support counts and means, and recomputes both endpoint-only and all-year-common changes for all four districts. Maximum absolute discrepancy is 9.76 × 10⁻¹⁷.
- **Q3A aligned raster checks:** all 28 aligned rasters and 112 metric rows reproduce in 784 checks, with zero failures. The independent method rasterizes official boundaries and directly looks up the nearest WorldCover cell at each 30 m pixel centre. It applies nonwater and all-eight-band finite masks. Maximum absolute discrepancy is 2.44 × 10⁻¹⁵.
- **Statistical checks:** 1,314 checks pass, with zero failures. These cover Q2 contrasts, threshold sensitivity and rank correlations; Q3B AUC, optimal training thresholds, training and test balanced accuracy, paired cluster-bootstrap intervals, and buffer, district and EVI sensitivities; and 44 additional Q1 CSV checks. A deliberately injected failed check confirms that the checker exits with status 1, so CI cannot silently pass a reported failure.
- **Reproducibility and final integrity:** a fresh pinned Python 3.12 environment reproduced 13 CSVs and 13,438 rows, with identical labels and counts and a maximum numerical difference of 7.44 × 10⁻¹⁵. The subsequent configuration-guard rerun is byte-identical across all 13 CSVs. Independent SHA comparisons bind the audited outputs to that final run. The current implementation SHA matches its run manifest.

These checks validate calculations from the available raster products. They do not independently validate satellite atmospheric correction, cloud masking, all acquisition choices or real-world land-cover truth.

## Independent imagery spot-check

Sixteen new held-out cases were selected without inspecting index scores: two samples per district and original primary class, using seed 908310. Esri Wayback supplied independent Maxar imagery from its 14 December 2022 archive release. The actual acquisition dates, rather than the archive date, are **20 February, 22 July, 11 October and 5 December 2021**. Source native resolution is 0.46–0.50 m; stated positional accuracy is 5 m.

Two AI-assisted visual readings of the projected 10 m footprints recorded five predominantly impervious or built surfaces, five low-vegetation-like surfaces, and six mixed or uncertain footprints. These are visible-appearance categories, **not counts of correct and incorrect labels**. Dry grass versus bare soil, natural versus artificial turf, scrub versus herbaceous cover, and possible cultivation remain unresolved in several vegetation cases. Some mapped built-up footprints overlap canopy, shadow and roof edges. No sample labels were automatically changed and no accuracy percentage was calculated.

The 5 m positional uncertainty is substantial relative to a 10 m pixel. February and July imagery does not match the October–December composite season. The two Central and Western grassland cases are only 40 m apart and share a 2 km group. Sixteen diagnostic cases, some close together, cannot establish population accuracy, independent spatial validation or a definitive corrected label set. Independent imagery does not make AI-assisted interpretation equivalent to expert or field validation.

The case observations and source metadata are retained in the audit record. Raw Esri/Maxar tiles and contact sheets are local evidence and are excluded from repository redistribution.

## Necessary interpretation qualifications

1. **Yau Tsim Mong has 21 dense-built and zero mixed-built blocks.** Its within-district Q2 contrast is undefined, not zero. Retain its context and other questions; do not invent a contrast or change thresholds after viewing NDVI to force one.
2. **Central and Western has 10 dense-built and 12 mixed-built blocks but only three 2 km clusters.** Its contrast is descriptive; no cluster confidence interval should be presented. Clusters are grouping units, not proof of independent observations.
3. **Compact-district Q3B support is very small.** There are only two held-out grassland positives each in Central and Western and Yau Tsim Mong. Perfect district-level AUCs do not establish strong urban performance. Yuen Long and Sha Tin dominate the pooled candidate set.
4. **The new primary AUC order is NDVI 0.925451, SAVI 0.918532 and EVI 0.901471.** SAVI minus NDVI is −0.006919, with paired 95% interval [−0.016816, +0.000637]. Do not retain the old SAVI-leading headline or declare a definitive NDVI/SAVI winner. Paired comparisons are exploratory and have no multiple-comparison adjustment.
5. **Group separation is not a spatial exclusion buffer.** The observed minimum training/test point distance is 14.142 m despite disjoint 2 km groups. The 1 km buffer sensitivity retains only 56 grassland/built-up and 88 tree-plus-grassland/built-up test points, changing the evaluated population. Neither grouping nor this sensitivity eliminates all spatial dependence.
6. **WorldCover is a provisional satellite-derived label source**, partly dependent on Sentinel inputs. Grassland is not equivalent to small or sparse urban greenery. Homogeneous 3 × 3 map labels do not establish homogeneous real-world cover. The visual review reinforces this limitation rather than resolving it.
7. **Fixed 2021 land and reference masks are used for 2019–2025.** Results describe spectral greenness within that fixed population, not annual urban expansion, tree counts, plant health or causal effects of urbanization.

## Issues caught and resolved

- Direct downloads initially included bounding-box padding. Acquisition now applies official district pixel-centre masks and nodata before final hashing.
- Missing band descriptions were added and verified; index formulas were checked.
- Input-name mismatches were resolved through explicit product mapping. New-file hashes are enforced against the acquisition manifest.
- The EVI restricted sensitivity is correctly described as retraining on restricted training data, rather than using a frozen primary threshold.
- Configuration guards reject a requested district that differs from the acquired district, zero valid land, and unsupported changes to fixed grid, seed, purity and buffer settings. These guards prevent an alternative Kowloon district from silently reusing Yau Tsim Mong data.
- The statistical checker's failure exit was corrected and tested. Raster checkers also return a nonzero status for failed checks.

## Evidence files and next research step

Evidence is in this audit directory: `final_raster_checks.json`, `q1_common_support_summary.json`, `q3a_raster_summary.json`, `stats_checks/statistical_summary.json`, `stats_checks/failure_exit_test.json`, `final_integrity_check.json`, `new_reference_case_observations.csv` and `new_reference_review_summary.json`. Corresponding standalone Python checkers and detailed CSV check records are retained alongside them.

Current implementation SHA-256: `1b48fcfe62dcb7b3897a629321a79b873113e5785f130deeddbb0acf48ce8480`.

Final run-manifest SHA-256: `ac3c2069e2e904997dd79cfe1e669b9404cbaae30963b844923887a81e337669`.

Before claiming a best index for sparse urban greenery, define that target explicitly and build a sufficiently broad, dated, independently reviewed urban reference set, with mixed and uncertain cases retained transparently. The current reproducible comparisons remain useful exploratory evidence for the declared WorldCover-based task.
