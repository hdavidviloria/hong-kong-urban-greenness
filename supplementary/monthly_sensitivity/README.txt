CCST9083: 2024/2025 MONTHLY AND OBSERVATION-COUNT SENSITIVITY
Private review package. Not published.

START HERE
1. RESULTS_SUMMARY.txt: results, limitations and interpretation.
2. monthly_ndvi_change_diagnostic.png: verified four-district figure.
3. district_summary.csv: concise summary; all_monthly_ndvi_and_clear_counts.csv
   and all_seasonal_sensitivities.csv contain the detailed results.
4. leave_one_month_out.csv: explicitly exploratory additional diagnostic.
5. independent_audit/aggregate.json and REVIEW.md: verification and its scope.

CONCLUSION
The descriptive 2025 decline persists under the tested processing variants,
but its magnitude depends materially on month selection and compositing.
November is especially influential. Yuen Long monthly common support covers
only 38.8% of fixed land. These results do not establish drought, Ragasa damage,
vegetation removal or causal attribution. Yau Tsim Mong remains the provisional
comparison district used by the current project.

WHAT IS INCLUDED
Plot, summary, all output tables, per-district selected-scene metadata and run
manifests, exact public STAC inventories, official district boundary, Python
scripts, dependency versions, audit evidence and checksums. Fixed 2021 class
summaries are descriptive, not evidence that 2024/2025 land cover is unchanged.

WHAT IS NOT INCLUDED
About 1.3 GB of regenerable source-scene caches and derived NumPy arrays, virtual
environment, temporary files and execution logs. Their omission keeps this
review package compact. No Earth Engine credentials, account details or
third-party reference imagery are included. Raw-source URLs in STAC metadata
are public unsigned dataset links.

REPRODUCING
Use Python 3.12. Work on a copy of this package: scripts regenerate output files
in place. Install requirements-executed.txt in a fresh virtual environment;
install requirements-plot.txt additionally for the chart. Network access is
required for public Sentinel-2/WorldCover reads. No Earth Engine login is used.
Run each district sequentially (approximately 10 GB available RAM recommended):
  python monthly_pilot.py --district "Yau Tsim Mong District"
  python monthly_pilot.py --district "Central and Western District"
  python monthly_pilot.py --district "Sha Tin District"
  python monthly_pilot.py --district "Yuen Long District"
Then:
  python leave_one_month_out.py
  python summarize.py
  python storm_availability.py
The included STAC inventories freeze scene discovery to the recorded catalogue
snapshot; remote pixel assets still require access. Source caches are keyed
only by item ID: do not reuse them after changing grid, masks or calibration.
Delete/rebuild caches in a working copy if changing those parameters.

After regenerating arrays/caches, the independent audit can run:
  python independent_audit/check.py yau_tsim_mong_district
  python independent_audit/check.py central_and_western_district
  python independent_audit/check.py sha_tin_district
  python independent_audit/check.py yuen_long_district
  python independent_audit/cog_check.py
  python independent_audit/aggregate.py
The archived audit reports 996 numerical/manifest checks plus 24 fresh COG
band-window checks, all passing. The leave-month-out diagnostic and consolidated
plot/summary are not included in those independent check counts.

PORTABILITY AND PROVENANCE
The numerical monthly_pilot.py is byte-identical to the executed and audited
source. Three support/checker scripts received path-only portability edits;
the COG checker also falls back to the normal trusted CA bundle when no custom
SSL_CERT_FILE is set. Details and before/after hashes: packaging_changes.json.
No TLS verification is disabled. The archived original execution manifest
records the original files, not this package's integrity; use
PACKAGE_SHA256.json for packaged-file verification. Full pixel reruns were
not repeated merely for packaging; script syntax and ZIP integrity were checked.

ATTRIBUTION AND ORIGINAL PROJECT
Contains modified Copernicus Sentinel data 2024/2025, accessed through
Element84 Earth Search and AWS Open Data; ESA WorldCover 2021 v200 (CC BY 4.0);
Hong Kong Home Affairs Department official district boundaries used by the
project. Retain relevant provider attribution and terms when reusing data.
https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md
https://esa-worldcover.org/en/data-access
https://github.com/hdavidviloria/hong-kong-urban-greenness
Original project commit: cb8f11fb1d0ca028dea088ec39d2b199d3c584c9
Storm context: https://www.hko.gov.hk/en/wxinfo/pastwx/mws2025/mws202509.htm
