# Data, attribution, privacy and licensing

## Source documentation

- Sentinel-2 harmonized surface reflectance: https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED
- Landsat 8 C2 T1 L2: https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2
- ESA WorldCover 2021 v200: https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200
- ESA WorldCover product documentation and validation: https://esa-worldcover.org/en/data-access
- Hong Kong Home Affairs Department district boundaries: https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json
- Earth Engine authentication: https://developers.google.com/earth-engine/guides/auth

Attribute Copernicus Sentinel data, USGS Landsat, ESA WorldCover and the Hong Kong boundary provider in outputs derived from their material. Refer to the current official provider terms for the exact attribution and redistribution conditions. ESA WorldCover 2021 v200 is provided under CC BY 4.0; see its official documentation for the required citation. This repository does not replace source terms or guarantee all downstream uses are permitted.

## Supplementary sources

- **District boundaries:** [Home Affairs Department district boundary JSON, via DATA.GOV.HK](https://data.gov.hk/en-data/dataset/hk-had-json1-hong-kong-administrative-boundaries/resource/c3810fd6-7b47-40f8-91bc-3e5bc9618cc8). Credit the Government of the Hong Kong Special Administrative Region, the Home Affairs Department and DATA.GOV.HK. The Government and any relevant rights holders retain their rights. See the [DATA.GOV.HK terms](https://data.gov.hk/en/terms-and-conditions).
- **Terrain:** [5 m Digital Terrain Model, Lands Department via DATA.GOV.HK](https://data.gov.hk/en-data/dataset/hk-landsd-openmap-5m-grid-dtm). The original DTM is not bundled.
- **Rainfall:** Hong Kong Observatory, Government of the Hong Kong Special Administrative Region. The six [source links and values](../supplementary/rainfall_context/hko_monthly_rainfall.csv) are for the Observatory station, not individual study districts. See the [Observatory’s conditions for reuse](https://www.hko.gov.hk/en/appweb/applink.htm). This project is not endorsed by the source agencies.

## What is not included

Raw satellite rasters and basemap/reference tiles are not bundled. The monthly supplement includes the exact Home Affairs Department district boundary snapshot used in that analysis. The rainfall supplement contains six monthly observations and their normals transcribed from the Hong Kong Observatory. The repository also excludes course materials, proposal PDFs, presentation/report artifacts or private group messages. An incomplete third-party imagery-fetching helper is excluded. The included numeric tables are project-derived review outputs, not the raw source products or independently verified ground truth.

Private cloud project names, Drive file/folder links and IDs, task IDs, credentials and absolute workstation paths are stripped from the public snapshot. Sanitized IDs are placeholders, not working download references. The source manifest is a provenance/checksum aid, not a grant of access.

## Code license remains undecided

No blanket software license is granted by this snapshot. Confirm project contributors' ownership and consent before adding MIT, Apache-2.0 or another software license. Public visibility does not automatically make code open source. Do not apply a future software license to third-party data, documents or imagery without authority.

## Review safeguards

A whitelist was used to assemble the snapshot, rather than copying the entire working directory. A static secret/path scan and compilation/test checks are described in VERIFICATION.md. No automated scan proves the absence of every possible sensitive value. Before adding files, inspect `git diff --cached`, exclude credentials/private manifests, and verify data rights. Never commit an unsanitized live Earth Engine/Drive task manifest.
