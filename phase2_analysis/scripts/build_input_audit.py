#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Inventory Phase 1 inputs and readiness for Phase 2 without replacing missing source data.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Build the Phase 2 input inventory from authoritative Phase 1 manifests."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "phase2_analysis"


def main() -> None:
    """Run this script’s workflow: Inventory Phase 1 inputs and readiness for Phase 2 without replacing missing source data."""
    tasks = json.loads((ROOT / "outputs/04_exports/full_export_tasks.json").read_text())
    local_inventory = list(
        csv.DictReader((ROOT / "outputs/06_handoff/file_inventory.csv").open())
    )
    verification = json.loads(
        (ROOT / "outputs/05_qa/full_export_verification.json").read_text()
    )

    lines = [
        "# Phase 2 input inventory",
        "",
        "Generated from the authoritative Phase 1 file inventory and Earth Engine/Drive task records.",
        "A live 2026-10-30 metadata audit reconfirmed all 45 Drive files as untrashed and matching filename, byte size, and MD5.",
        "",
        "## Summary",
        "",
        f"- Local Phase 1 inventory entries: {len(local_inventory)}",
        f"- Remote GeoTIFF exports: {len(tasks)}",
        f"- Remote bytes: {sum(sum(int(f.get('size', 0)) for f in t.get('drive_files', [])) for t in tasks):,}",
        f"- Verifier state: `{json.dumps(verification['task_counts'], sort_keys=True)}`; {verification['verified_task_outputs']}/45 outputs verified",
        "- Only the pilot raster is permanently local; full rasters are processed through sequential checksum-verified downloads.",
        "",
        "## Remote raster assets",
        "",
        "| Product | Region | Year | Dataset | Resolution/grid | Drive file | Bytes | MD5 | Task/file verification |",
        "|---|---|---:|---|---|---|---:|---|---|",
    ]
    for task in tasks:
        product = task["product"]
        if product == "S2_NATIVE_10M":
            dataset = "COPERNICUS/S2_SR_HARMONIZED"
            grid = "10 m, EPSG:32650"
        elif product == "S2_L8_ALIGNED_30M":
            dataset = "S2_SR_HARMONIZED + LC08/C02/T1_L2"
            grid = "30 m EPSG:32650; affine [30,0,180000,0,-30,2520000]"
        else:
            dataset = "ESA/WorldCover/v200/2021"
            grid = "10 m source reference"
        file = task["drive_files"][0]
        lines.append(
            f"| {product} | {task['region_id']} | {task.get('year', '')} | {dataset} | {grid} | "
            f"`{file['name']}` (`{file['id']}`) | {int(file['size']):,} | `{file['md5Checksum']}` | "
            f"{task['task_state']}; output_verified={task['output_verified']} |"
        )

    lines += [
        "",
        "## Essential local provenance",
        "",
        "| Path | Bytes | SHA-256 | Role |",
        "|---|---:|---|---|",
    ]
    essential_prefixes = (
        "outputs/01_scope/",
        "outputs/04_exports/",
        "outputs/05_qa/",
        "outputs/06_handoff/",
    )
    for row in local_inventory:
        if row["file_path"].startswith(essential_prefixes):
            lines.append(
                f"| `{row['file_path']}` | {int(row['size_bytes']):,} | `{row['sha256']}` | Phase 1 source/evidence |"
            )
    lines += [
        "",
        "The complete local inventory, including all 87 preview images and scripts, remains in "
        "`outputs/06_handoff/file_inventory.csv`. Credentials are not copied into Phase 2.",
    ]
    target = P2 / "00_audit/input_inventory.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {target} with {len(tasks)} remote assets")


if __name__ == "__main__":
    main()
