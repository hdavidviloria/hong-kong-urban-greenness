> Historical three-region documentation. The executed four-district redesign is now in [district_analysis](../district_analysis/README.md), with current verification in [DISTRICT_VERIFICATION.md](DISTRICT_VERIFICATION.md). The material below is preserved as a record of the prior workflow.

# Methods and limitations

## Inputs and units

- Sentinel-2 L2A harmonized surface reflectance: `COPERNICUS/S2_SR_HARMONIZED`, blue/green/red/NIR divided by 10,000, primary 10 m products.
- Landsat 8 Collection 2 Tier 1 Level 2: `LANDSAT/LC08/C02/T1_L2`, reflectance DN × 0.0000275 − 0.2, QA_PIXEL/QA_RADSAT masking.
- ESA WorldCover v200: `ESA/WorldCover/v200`, 2021 map. Tree cover=10, grassland=30, built-up=50, permanent water=80.
- Seasonal window: 1 October inclusive through 1 January exclusive for 2019–2025. Median masked reflectances are composited before deriving indices.
- NDVI=(NIR−red)/(NIR+red); SAVI=1.5×(NIR−red)/(NIR+red+0.5); EVI=2.5×(NIR−red)/(NIR+6×red−7.5×blue+1); GREEN_RED_RATIO=green/red. The last index is the proposal's explicit definition, not a substituted chlorophyll formula.

## Q1

Annual mean NDVI and same-pixel 2019/2025 endpoint differences answer different questions. The endpoint comparison uses cells valid at both endpoints. Fixed WorldCover water exclusion is not annually updated land-cover truth. Seven annual means support descriptive summaries, not strong trend inference. Weather, phenology, cloud screening and changing valid coverage can affect the series.

## Q2

500 m grid anchored at UTM (180000,2520000), EPSG:32650. Urban blocks have WorldCover built fraction ≥0.60; peri-urban blocks are 0.10–0.30 inclusive. Exclude water fraction >0.10 and district-clipped valid coverage <0.50. Values outside the selected built-fraction ranges are not represented. NDVI is finite, within [−1,1], water-excluded and requires ≥70% annual eligible-land coverage. Average blocks equally. Bootstrap 500 m blocks separately by class, 5,000 repetitions, seed 9083.

There are 301 selected blocks repeatedly observed over seven years. The 2021 built-fraction/NDVI correlations are exploratory and affected by the selected, discontinuous built-fraction ranges. They are not representative continuous district-wide estimates, causal effects or independent validation of the labels. Intervals are conditional on labels/design and do not include every source of spatial dependence or label error.

## Q3A

Use a common aligned 30 m EPSG:32650 grid and intersection of valid cells for both sensors/all four indices. Correlation, signed bias (S2−L8), MAE and RMSE measure agreement, not accuracy against ground truth. All 2,626,993 paired pixel-year observations enter the pooled calculation; the separate 105,000-row display sample does not define the headline metrics. Repeated neighboring pixels are not independent ecological replicates. Near-zero pooled bias can hide opposing regional offsets. Water/coastal cells can be included, unlike Q1's land-only mask. Seasonal composites are not same-date scenes.

## Q3B

WorldCover labels are satellite-derived candidate labels, not independent local ground truth. At most one homogeneous 3×3-neighborhood candidate per class per 500 m block. Hash-based 2 km groups assign training/test sets; thresholds use training data only. The original hash includes the region name, so simply renaming geography can change assignments. Groups do not create a distance buffer: checked train/test points can be 10 m apart.

Grassland versus built-up is the primary candidate scenario; tree-or-grass versus built-up is a different target definition. Higher AUC means better score ordering in the chosen sample, not a universal best vegetation index. In the primary experiment, SAVI−NDVI AUC=+0.00572 and the paired 95% interval is [−0.00681,+0.01669], so a clear SAVI advantage is not established.

The new paired bootstrap uses identical held-out 2 km group draws for all indices, 5,000 repetitions, seed 908310, percentile intervals, without multiplicity adjustment. The 100/500 m buffer sensitivity removes nearby held-out points while keeping training thresholds fixed. It describes a changed, smaller test set; it neither proves spatial independence nor validates semantics.

## Scope redesign still pending

Implemented: whole Hong Kong Island, Sha Tin and Yuen Long. Proposed: Central & Western, one of Yau Tsim Mong/Sham Shui Po, Sha Tin and Yuen Long with Tin Shui Wai explicitly nested. Exact scope choice and independent label review remain unfinished. Existing results must stay attached to the actual implemented polygons.
