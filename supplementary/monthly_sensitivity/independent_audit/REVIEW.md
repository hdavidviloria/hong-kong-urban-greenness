# Independent monthly pilot review

Yau Tsim Mong: 158 independently implemented checks PASS, zero failures. Recomputed all six monthly and both seasonal NDVI composites from cached masked reflectance arrays, all unique-date pixel counts, common supports, monthly summary fields, date matching objective/uniqueness and balanced seasonal composites, and seven sensitivity comparison rows. Checks do not independently re-read source COG pixels or reconstruct SCL masking from source.

Live STAC limit=1 queries with the exact catalog bbox/time interval independently returned numberMatched=204 (2024) and 233 (2025), exactly matching cached inventories. Next links use GET and complete query URLs, so catalog.py follows this endpoint's pagination correctly. General POST/relative-link support is absent but not needed for these observed links. No proof that the provider catalog includes every original ESA/EE scene is implied.

All 69 selected YTM items advertise processing baseline 05.11; all 276 blue/green/red/nir assets specify scale=0.0001, offset=-0.1 and nodata=0. Asset hosts are e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com. The code applies the metadata offset after scaling and masks DN zero; cached provider documentation instructs that nonzero raster asset offsets must be applied. Source code SHA matches current run manifest; boundary file SHA also matches. Sentinel-2 SCL nearest-neighbour mask excludes 0,1,3,8,9,10,11. SCL7 is intentionally retained, a disclosed mask choice rather than a coding error.

YTM results on 68,177 common pixels: seasonal difference -0.01961461; equal-month difference -0.01930967; date-balanced difference -0.01882755. All three monthly differences are negative. Common minimum-three-dates support contains 21,510 pixels; seasonal/equal-month differences are -0.01713339/-0.01534524. Both Q4 composites are finite throughout six-month common support. The author subsequently added a general assertion to enforce that condition.

Important limits:
- Date counts OR-combine overlapping tiles, but composites retain tile items. Matching acquisition dates therefore does not equalize tile weights, per-pixel valid counts, or cloud conditions.
- Counts require SCL-unmasked nonnodata values in all four bands, not physical reflectance-range validity. Range validation happens after compositing. Calling these clear usable NDVI observations would overstate what is counted.
- Monthly composite medians are per-band; this is NDVI of median reflectances, not median scene NDVI. Equal-month NDVI is a separate explicit estimator.
- Source COG radiometry/mask implementation was reviewed, but independent numerical checks begin at cached reflectances.
- Scene caches are keyed by item ID only; changes to grid, masking or calibration need invalidation. The current bounded run uses consistent grid/settings.
- Search bbox is a discovery box, followed by actual district geometry intersection. Cached catalog lists lack a saved original search-request manifest; current live count verification mitigates, but does not remove, that provenance limitation.
- Fixed 2021 WorldCover is not 2024/2025 ground truth. Nearest-neighbour reprojection and provider processing differ from the original EE pipeline. Numerical similarity is not exact reproduction.
- Descriptive sensitivity only: no storm/drought causation or population-wide accuracy claim follows.

## Extended independent audit

The checker now accepts a district slug, writes separate per-district evidence, unpacks compressed scene caches into disposable disk-backed NumPy arrays, and recomputes medians in 32-row chunks. This bounds RAM while retaining full-pixel verification. Each district receives 158 main checks; aggregate.py additionally verifies fixed-2021-class summaries and that the audited manifest remains unchanged.

Fresh public COG spot verification passed 24 band-window checks: three 8×8 windows each in S2A_T50QKK_20241231T025456_L2A and S2C_T50QKK_20251229T030136_L2A, four optical bands per window, with SCL also freshly retrieved. All 1,536 finite band-pixels exactly matched cached reflectance values (maximum absolute difference zero) after applying advertised scale/offset. Windows were selected on cached clear land and therefore test clear-pixel radiometry rather than provide broad cloud-mask validation. HTTPS TLS verification remained enabled. Full raster downloads were not made. See cog_check.py and cog_checks.json.

Aggregate status is machine-readable in aggregate.json. These checks do not make satellite-derived WorldCover labels independent truth and do not support storm/drought attribution.

## Final four-district result

PASS: 996 numerical/manifest checks, zero failures, plus 24 fresh COG window checks, zero failures. YTM, Central & Western and Sha Tin each pass 158 main plus 81 additional fixed-class/manifest checks. Yuen Long passes 150 main plus 129 additional checks. See aggregate.json and each district's checks.csv, summary.json and extra.csv. All temporary disk-backed scene copies were removed after checks.

Yuen Long requires particular caution: six-month common support is only 532,735 of 1,371,859 fixed-land pixels (38.8%); balanced support is 532,611 pixels. No pixel meets the minimum-three-dates criterion in every month, so the corresponding means are undefined and sensitivity rows are absent, not zero. Verified differences are -0.01688789 seasonal, -0.05097390 equal-month and -0.00793073 date-balanced. This estimator/support sensitivity is material and should not be compressed into a general robustness claim. All remain descriptive provider-specific estimates, without storm/drought causation.

The separate leave-one-month-out diagnostic and consolidated parent summary/figure are outside this audit's counted checks.
