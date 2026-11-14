# Supplementary research code and evidence

These follow-up investigations accompany, and do not replace, `district_analysis/results/`.

- [Monthly sensitivity](monthly_sensitivity/README.txt): full public-scene code, inventories, derived tables and archived audit reports. Large pixel caches are regenerated, not committed.
- [Terrain diagnostic](terrain/CW_TERRAIN_README.txt): exact Q2 blocks, independent historical DTM sampling, maps and source details. The original DTM archive must be obtained from the cited official source to resample heights.
- [Rainfall context](rainfall_context/README.md): manually verified HKO transcription, source URLs and a small reproducible arithmetic script.

Quick offline check (standard library only):

```sh
python supplementary/verify_package.py
```

This checks package hashes, canonical-table lineage, terrain inclusion counts and rainfall arithmetic. It is not a rerun of remote pixel processing or DTM sampling. See [the update verification record](../docs/SUPPLEMENT_UPDATE_VERIFICATION.md).

## Source attribution

Monthly data: modified Copernicus Sentinel data 2024/2025 through Element84 Earth Search and AWS Open Data; ESA WorldCover 2021 v200 (CC BY 4.0). Scene-level public unsigned URLs and calibration metadata are in the archived inventories.

District boundaries: Hong Kong Home Affairs Department, [official JSON](https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json). This update includes the exact public-source boundary snapshot within each self-contained supplement. Its SHA-256 is `ab2123b5a48c2e39e29ce594a0c51590cf6081922ab2c5c14ff78338b788f760`.

Terrain: Lands Department / HKSAR Government via DATA.GOV.HK, [5 m DTM](https://data.gov.hk/en-data/dataset/hk-landsd-openmap-5m-grid-dtm); retain [government data use conditions](https://data.gov.hk/en/terms-and-conditions). The large DTM source is linked, not redistributed.

Weather: Hong Kong Observatory, monthly summaries linked individually in the rainfall CSV. Only the small transcribed numerical dataset is included, not full source webpages or third-party imagery. The repository does not grant a blanket license over external data.
