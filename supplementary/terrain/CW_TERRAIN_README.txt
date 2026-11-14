CENTRAL & WESTERN: EXACT-BLOCK TERRAIN DIAGNOSTIC
Prepared 13 November 2026. Exploratory supplement, not a change to primary results.

RESULT
All 10 dense-built primary blocks have median sampled DTM heights 5–103 m (group median 21 m). Nine fully contained mixed-built blocks have median heights 165–411 m (group median 360 m). Three partial mixed blocks are excluded from this terrain comparison. Thus the observed dense/mixed NDVI contrast also compares markedly different landscape settings. This evidence does not isolate a causal effect of terrain, building density or planning.

FILES
cw_exact_block_map.png / .pdf: three-panel exact-block map.
cw_terrain_diagnostic.png: scatter diagnostic.
cw_terrain_map_audit.csv: every mapped block, its inclusion flag and values.
make_exact_block_map.py: map generation and assertions.
audit_terrain.py: DTM sampling implementation.
plot_terrain.py: scatter generation.

METHOD
Project 500 m grid is globally anchored at UTM easting 180000, northing 2520000, EPSG:32650. Each block's 2,500 10 m pixel centres were transformed to EPSG:2326 (Hong Kong 1980 Grid) and sampled from the containing 5 m DTM cell. All sampled values were valid. Full-grid diagnostic comparisons use only original WorldCover district coverage = 1; no out-of-district samples are included in reported class summaries. The original Q2 water/coverage eligibility remains unchanged. Other eligible blocks excluded by dense/mixed cutoffs are grey. Hatched partial mixed blocks retain their original class but are excluded in terrain and corresponding NDVI map panels. This is not a terrain-raster background or aerial image: colors are exact block summary values.

EXAMPLES
D1 = central_western_district|49|105; 85.44% built; NDVI 0.149053; DTM median 14 m.
D2 = central_western_district|50|105; 90.60% built; NDVI 0.116756; DTM median 28 m.
M = central_western_district|53|110; 15.96% built; NDVI 0.719926; DTM median 360 m.
D1/D2 tie as nearest to dense median21m. M equals mixed median360m. They are chosen by proximity to median terrain height, not maximum greenness difference; all retained blocks are displayed.

PROVENANCE
Lands Department / HKSAR Government, via DATA.GOV.HK: 5m DTM, derived from aerial photographs Jan/Feb2014 and Jan2015, publication2017, revision2019. Accuracy stated ±5m at90% confidence. It can include vegetation and elevated infrastructure; do not call it exact bare-earth elevation or 2021 vegetation truth.
https://www.landsd.gov.hk/en/spatial-data/open-data/kf_dtm.html
https://data.gov.hk/en-data/dataset/hk-landsd-openmap-5m-grid-dtm
Download: https://www.landsd.gov.hk/landsd_psi_data/SMO/data/Whole_HK_DTM_5m.zip
Archive SHA256: 785718f462ae6de3c9e1fed2bf9fe5affe1c1d739c0a969fd62cf3680b4b33ab
Use conditions and attribution: https://data.gov.hk/en/terms-and-conditions

Boundary: Home Affairs Department official district boundary, independently downloaded and verified IDENTICAL to project input.
https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json
SHA256: ab2123b5a48c2e39e29ce594a0c51590cf6081922ab2c5c14ff78338b788f760

NDVI and classification inputs: district_analysis/results/q2_block_audit.csv and q2_block_years.csv in hdavidviloria/hong-kong-urban-greenness. Values are for 2021. Independent terrain data do not independently validate WorldCover labels. No source imagery relabeling, new causal claim, or main repository edit performed.

LIMITATIONS
Historical terrain/context rather than contemporaneous landcover evidence; not all mixed blocks included; no elevation/slope controlled model; no new confidence interval; spatial clustering remains. Map shows land-focused extent and crops northern district waters. Group medians are medians of block medians, not pixel-weighted district elevations. This diagnostic is post hoc and should be identified as exploratory.

REPRODUCTION
Install Python dependencies numpy, pandas, matplotlib, pyproj. Unzip the bundle. Run python make_exact_block_map.py to regenerate maps from included block summaries and boundary. To repeat the independent terrain sampling, download Whole_HK_DTM_5m.zip from the cited official URL into the extracted folder, verify the stated SHA256, then run python audit_terrain.py and python make_exact_block_map.py. The large original DTM archive is not included. Figure plotting scripts do not modify the main project repository.
