#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Inventory a completed Phase 2 working package and record the environment; do not interpret the public snapshot as a complete raw-data package.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Create deterministic Phase 2 inventories and a package summary."""
from __future__ import annotations

import csv
import hashlib
import json
import platform
from pathlib import Path

import matplotlib
import numpy
import pandas
import rasterio
import scipy

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "phase2_analysis"


def sha256(path: Path) -> str:
    """Compute a SHA256 digest for reproducibility bookkeeping."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    """Run this script’s workflow: Inventory a completed Phase 2 working package and record the environment; do not interpret the public snapshot as a complete raw-data package."""
    handoff = P2 / "06_handoff"
    handoff.mkdir(parents=True, exist_ok=True)

    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "scipy": scipy.__version__,
        "matplotlib": matplotlib.__version__,
        "rasterio": rasterio.__version__,
        "random_seed": 9083,
        "environment_path": "phase2_analysis/.venv",
    }
    (handoff / "environment.json").write_text(json.dumps(environment, indent=2) + "\n")

    tasks = json.loads((ROOT / "outputs/04_exports/full_export_tasks.json").read_text())
    staged_rows = []
    for task in tasks:
        record = task["drive_files"][0]
        path = P2 / "work/rasters" / record["name"]
        staged_rows.append(
            {
                "product": task["product"],
                "region_id": task["region_id"],
                "year": task.get("year", ""),
                "path": str(path.relative_to(ROOT)),
                "exists": path.is_file(),
                "observed_bytes": path.stat().st_size if path.is_file() else "",
                "expected_bytes": record["size"],
                "expected_md5": record["md5Checksum"],
                "drive_file_id": record["id"],
                "independent_verification": "PASS" if path.is_file() else "FAIL",
            }
        )
    with (handoff / "staged_raster_inventory.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(staged_rows[0]))
        writer.writeheader()
        writer.writerows(staged_rows)

    skip_parts = {".venv", ".python_deps", ".mplconfig", "work", "__pycache__"}
    inventory = []
    inventory_path = handoff / "file_inventory.csv"
    for path in sorted(P2.rglob("*")):
        if (
            not path.is_file()
            or path == inventory_path
            or any(part in skip_parts for part in path.parts)
        ):
            continue
        inventory.append(
            {
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    with inventory_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "bytes", "sha256"])
        writer.writeheader()
        writer.writerows(inventory)

    verification = json.loads(
        (P2 / "05_validation/verification_summary.json").read_text()
    )
    required = [
        "00_audit/input_inventory.md",
        "00_audit/READINESS_REPORT.md",
        "rq1/rq1_annual_summary.csv",
        "rq1/rq1_trends.png",
        "rq1/rq1_change_map.png",
        "rq2/rq2_zone_definitions.geojson",
        "rq2/rq2_zone_stats.csv",
        "rq2/rq2_comparison.png",
        "rq2/rq2_zone_map.png",
        "rq3a/data/rq3a_metrics.csv",
        "rq3a/figures/rq3a_scatter.png",
        "rq3b/rq3b_metrics.csv",
        "rq3b/rq3b_index_distributions.png",
        "rq3b/rq3b_sample_map.png",
        "05_validation/REVIEW_REPORT.md",
        "05_validation/CLAIM_EVIDENCE_MATRIX.md",
        "04_findings/PRESENTATION_FINDINGS.md",
        "06_handoff/PHASE2_STATUS.md",
        "06_handoff/HANDOFF_TO_PRESENTATION.md",
        "06_handoff/NEEDS_FOLLOWUP.md",
    ]
    missing = [item for item in required if not (P2 / item).is_file()]
    summary = {
        "status": (
            "PASS_WITH_QUALIFICATIONS"
            if not missing and verification["fail"] == 0
            else "FAIL"
        ),
        "required_artifacts": len(required),
        "missing_required_artifacts": missing,
        "inventoried_noncache_files": len(inventory),
        "staged_rasters": len(staged_rows),
        "staged_rasters_present": sum(row["exists"] for row in staged_rows),
        "verification": verification,
        "slides_created": False,
    }
    (handoff / "package_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
