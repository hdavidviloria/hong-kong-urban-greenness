# Data, attribution, privacy and licensing

## Source documentation

- Sentinel-2 harmonized surface reflectance: https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED
- Landsat 8 C2 T1 L2: https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2
- ESA WorldCover 2021 v200: https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200
- ESA WorldCover product documentation and validation: https://esa-worldcover.org/en/data-access
- Hong Kong Home Affairs Department district boundaries: https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json
- Earth Engine authentication: https://developers.google.com/earth-engine/guides/auth

Attribute Copernicus Sentinel data, USGS Landsat, ESA WorldCover and the Hong Kong boundary provider in outputs derived from their material. Refer to the current official provider terms for the exact attribution and redistribution conditions. ESA WorldCover 2021 v200 is provided under CC BY 4.0; see its official documentation for the required citation. This repository does not replace source terms or guarantee all downstream uses are permitted.

## Deliberate exclusions

Raw satellite rasters, basemap/reference tiles and boundary downloads are not bundled. Neither are course materials, proposal PDFs, presentation/report artifacts or private group messages. An incomplete third-party imagery-fetching helper is excluded. The included numeric tables are project-derived review outputs, not the raw source products or independently verified ground truth.

Private cloud project names, Drive file/folder links and IDs, task IDs, credentials and absolute workstation paths are stripped from the public snapshot. Sanitized IDs are placeholders, not working download references. The source manifest is a provenance/checksum aid, not a grant of access.

## Code license remains undecided

No blanket software license is granted by this snapshot. Confirm project contributors' ownership and consent before adding MIT, Apache-2.0 or another software license. Public visibility does not automatically make code open source. Do not apply a future software license to third-party data, documents or imagery without authority.

## Review safeguards

A whitelist was used to assemble the snapshot, rather than copying the entire working directory. A static secret/path scan and compilation/test checks are described in VERIFICATION.md. No automated scan proves the absence of every possible sensitive value. Before adding files, inspect `git diff --cached`, exclude credentials/private manifests, and verify data rights. Never commit an unsanitized live Earth Engine/Drive task manifest.
