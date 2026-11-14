# Rainfall context: source-to-calculation trail

This small addition records how official weather evidence was gathered for interpreting the 2024–2025 greenness contrast. It is **contextual evidence**, separate from the satellite computation and not a rainfall–NDVI regression.

1. Read the six Hong Kong Observatory monthly summaries linked in [the source CSV](hko_monthly_rainfall.csv).
2. Transcribe the monthly total and corresponding normal from the opening summary / Table 2. These six pages were rechecked on 14 November 2026. This is a manually checked transcription, not an automated download pipeline.
3. Preserve December 2024 as `trace`, with its numerical field empty. Do not silently replace it with zero.
4. Run `python supplementary/rainfall_context/calculate_context.py` from the repository root. Python standard library only.
5. Inspect [the output](rainfall_context_summary.json): Q4 2025 totals 44.7 mm, compared with 188.4 mm normal, approximately 76.3% below normal. Year-on-year October increases by 19.9 mm; November decreases by 187.1 mm. December changes from trace to 6.5 mm, without pretending the trace has an exact numeric value.
6. Compare this seasonal timing with [the monthly satellite diagnostic](../monthly_sensitivity/RESULTS_SUMMARY.txt), not with a claim that every 2025 month was drier than its 2024 counterpart.

The Observatory totals are not measurements allocated to each study district. Regional weather, cloud-dependent observation availability, phenology and disturbance remain possible explanations. These data alone do not identify the cause of any NDVI change.

The separate storm availability screen in the monthly supplement reads public scene metadata. It does not establish storm damage. The official September 2025 context is [HKO's September summary](https://www.hko.gov.hk/en/wxinfo/pastwx/mws2025/mws202509.htm). No third-party article or reference-image files are redistributed here.
