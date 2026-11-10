#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Construct the original three study areas from the official HAD boundary file. The code does not implement the proposed four-district design.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Build clearly provisional study geometries from the official HAD dataset."""
import json
from pathlib import Path

SOURCE = Path("outputs/01_scope/source_hksar_18_district_boundary.json")
OUTPUT = Path("outputs/01_scope/approved_or_provisional_areas.geojson")
SOURCE_URL = "https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json"
SOURCE_VERSION = (
    "2023 District Council boundary; DATA.GOV.HK resource last updated 2026-09-12"
)
SOURCE_RETRIEVED_UTC = "2026-10-29"


def as_multipolygon(geometries):
    """Combine polygon components without relabelling the result as a single administrative district."""
    coordinates = []
    for geometry in geometries:
        if geometry["type"] == "Polygon":
            coordinates.append(geometry["coordinates"])
        elif geometry["type"] == "MultiPolygon":
            coordinates.extend(geometry["coordinates"])
        else:
            raise ValueError(f"Unsupported geometry: {geometry['type']}")
    return {"type": "MultiPolygon", "coordinates": coordinates}


source = json.loads(SOURCE.read_text(encoding="utf-8"))
by_name = {feature["properties"]["District"]: feature for feature in source["features"]}
island_names = [
    "Central and Western District",
    "Wan Chai District",
    "Eastern District",
    "Southern District",
]

features = [
    {
        "type": "Feature",
        "properties": {
            "region_id": "pilot_hk_island_example_roi",
            "region_name": "Proposal example rectangle",
            "approval_status": "PILOT_ONLY",
            "boundary_source": "Proposal explicit example",
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [114.14, 22.26],
                    [114.20, 22.26],
                    [114.20, 22.30],
                    [114.14, 22.30],
                    [114.14, 22.26],
                ]
            ],
        },
    },
    {
        "type": "Feature",
        "properties": {
            "region_id": "hong_kong_island",
            "region_name": "Hong Kong Island - four District Council districts",
            "approval_status": "IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE",
            "component_districts": island_names,
            "boundary_source": SOURCE_URL,
            "boundary_version": SOURCE_VERSION,
            "source_retrieved_utc": SOURCE_RETRIEVED_UTC,
        },
        "geometry": as_multipolygon(
            [by_name[name]["geometry"] for name in island_names]
        ),
    },
    {
        "type": "Feature",
        "properties": {
            "region_id": "sha_tin_district",
            "region_name": "Sha Tin District",
            "approval_status": "IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE",
            "component_districts": ["Sha Tin District"],
            "boundary_source": SOURCE_URL,
            "boundary_version": SOURCE_VERSION,
            "source_retrieved_utc": SOURCE_RETRIEVED_UTC,
        },
        "geometry": by_name["Sha Tin District"]["geometry"],
    },
    {
        "type": "Feature",
        "properties": {
            "region_id": "yuen_long_district",
            "region_name": "Yuen Long District",
            "approval_status": "IMPLEMENTED_2026-10-29_NOT_FINAL_GROUP_SCOPE",
            "component_districts": ["Yuen Long District"],
            "boundary_source": SOURCE_URL,
            "boundary_version": SOURCE_VERSION,
            "source_retrieved_utc": SOURCE_RETRIEVED_UTC,
            "interpretation_warning": "The full district is the Phase 1 processing boundary, not a peri-urban label. RQ2 subzones remain to be defined.",
        },
        "geometry": by_name["Yuen Long District"]["geometry"],
    },
]

OUTPUT.write_text(
    json.dumps(
        {"type": "FeatureCollection", "features": features},
        ensure_ascii=False,
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
print(f"Wrote {OUTPUT} with {len(features)} features")
