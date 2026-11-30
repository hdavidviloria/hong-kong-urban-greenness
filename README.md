# Hong Kong urban greenness

CCST9083 project on satellite-derived greenness in Central & Western, Yau Tsim Mong, Sha Tin and Yuen Long (including Tin Shui Wai). The main analysis uses October–December imagery from 2019 to 2025. The supplements cover monthly sensitivity, terrain and rainfall.

## Run the offline checks

From the repository root, with Python 3.12:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r district_analysis/requirements.txt
.venv/bin/python -m unittest discover -s district_analysis/tests -v
.venv/bin/python outputs/district_revision_audit/stats_checks/check_statistics.py
.venv/bin/python supplementary/verify_package.py
```

These checks use the files in the repository. To rerun the satellite analysis, follow the [district setup guide](district_analysis/README.md#required-data-and-reproducibility-limits) and obtain the source rasters separately.

## Files

- [District analysis](district_analysis/README.md): configuration, analysis scripts and [current result tables](district_analysis/results/).
- [Research workflow](docs/RESEARCH_WORKFLOW.md) and [function map](docs/FUNCTION_MAP.md): inputs, processing and outputs.
- [Supplementary analyses](supplementary/README.md): monthly sensitivity, terrain and rainfall.
- [Verification](docs/DISTRICT_VERIFICATION.md) and [data sources and terms](docs/DATA_AND_LICENSING.md).

The earlier three-region analysis is retained in `phase2_analysis/` and `scripts/`. Its results are not comparable district-for-district with the current analysis. NDVI measures spectral greenness, and the land-cover labels are not field-verified.
