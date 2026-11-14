# Hong Kong urban greenness

A reproducible research codebase examining **temporal greenness, built-environment contrasts and vegetation-index performance** in Central & Western, Yau Tsim Mong, Sha Tin and Yuen Long (including Tin Shui Wai).

The main analysis uses October–December imagery for **2019–2025**. Supplementary investigations examine monthly/observation-count sensitivity in **2024–2025**, historical terrain context, and official rainfall records.

## Start here

| What you want to check | Where to go |
|---|---|
| How the research steps connect | [Research workflow and process maps](docs/RESEARCH_WORKFLOW.md) |
| What each function does | [Function map](docs/FUNCTION_MAP.md) |
| Exact district definitions, parameters and run instructions | [District analysis guide](district_analysis/README.md) · [design.json](district_analysis/design.json) |
| Main calculations and figures | [Analysis code](district_analysis/run_analysis.py) · [figure code](district_analysis/make_figures.py) · [results](district_analysis/results/) |
| Source acquisition and provenance | [Acquisition guide](district_analysis/data/README_ACQUISITION.md) · [input manifest](district_analysis/results/input_manifest.json) · [data attribution](docs/DATA_AND_LICENSING.md) |
| Monthly and observation-count investigation | [Monthly sensitivity package](supplementary/monthly_sensitivity/) |
| Central & Western terrain investigation | [Terrain package](supplementary/terrain/) |
| Rainfall data and calculations | [Rainfall context package](supplementary/rainfall_context/) |
| Independent numerical checks | [Verification record](docs/DISTRICT_VERIFICATION.md) · [CSV-based checker](outputs/district_revision_audit/stats_checks/check_statistics.py) |

## Review the recorded calculations

From the repository root, using Python 3.12:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r district_analysis/requirements.txt
.venv/bin/python -m unittest discover -s district_analysis/tests -v
.venv/bin/python outputs/district_revision_audit/stats_checks/check_statistics.py
.venv/bin/python supplementary/verify_package.py
```

These commands check methods and the included result tables without downloading source rasters. For a full raw-data rerun, first follow the [required-data setup](district_analysis/README.md#required-data-and-reproducibility-limits), then run `district_analysis/run_analysis.py`. Each supplementary package has its own inputs and reproduction instructions. No notebook is required for this review route.

## Repository layout

```text
district_analysis/      Current four-district pipeline, configuration and results
supplementary/          Monthly, terrain and rainfall investigations
docs/                   Workflow, function map, source and verification guides
outputs/district_*/     Recorded analysis and independent audit evidence
scripts/, phase2_analysis/
                        Preserved acquisition helpers and earlier three-region work
```

Use `district_analysis/results/` for current district findings. The preserved earlier-region outputs are historical records, not interchangeable with district results. Raw satellite files and large regenerable caches are stored separately; access requirements are documented in the relevant run guide.
