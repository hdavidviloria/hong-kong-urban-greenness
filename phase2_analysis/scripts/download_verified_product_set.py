#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Download one requested product family from your own verified Drive task manifest and check its file hashes.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Sequentially download and verify one Phase 1 product family."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import ee
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload


def file_md5(path: Path) -> str:
    """Compute the local file checksum used by the verified-download workflow."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    """Run this script’s workflow: Download one requested product family from your own verified Drive task manifest and check its file hashes."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", required=True)
    parser.add_argument(
        "--project", required=True, help="Your authorized Earth Engine project ID"
    )
    parser.add_argument("--tasks", default="outputs/04_exports/full_export_tasks.json")
    parser.add_argument("--output-dir", default="phase2_analysis/work/rasters")
    parser.add_argument(
        "--log", default="phase2_analysis/00_audit/download_verification.csv"
    )
    args = parser.parse_args()

    tasks = [
        item
        for item in json.loads(Path(args.tasks).read_text(encoding="utf-8"))
        if item["product"] == args.product
    ]
    if not tasks:
        raise SystemExit(f"No tasks for product {args.product}")
    tasks.sort(key=lambda item: (item["region_id"], item.get("year") or 0))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ee.Initialize(project=args.project)
    drive = build(
        "drive",
        "v3",
        credentials=ee.data.get_persistent_credentials(),
        cache_discovery=False,
    )
    rows = []
    for position, task in enumerate(tasks, 1):
        record = task["drive_files"][0]
        target = output_dir / record["name"]
        partial = target.with_suffix(target.suffix + ".partial")
        status = "ALREADY_VERIFIED"
        if (
            not target.exists()
            or target.stat().st_size != int(record["size"])
            or file_md5(target) != record["md5Checksum"]
        ):
            if target.exists():
                raise SystemExit(f"Existing file failed verification: {target}")
            request = drive.files().get_media(fileId=record["id"])
            with partial.open("wb") as handle:
                downloader = MediaIoBaseDownload(
                    handle, request, chunksize=8 * 1024 * 1024
                )
                done = False
                while not done:
                    _, done = downloader.next_chunk()
            if (
                partial.stat().st_size != int(record["size"])
                or file_md5(partial) != record["md5Checksum"]
            ):
                raise SystemExit(f"Downloaded file failed verification: {partial}")
            partial.replace(target)
            status = "DOWNLOADED_VERIFIED"
        print(f"[{position}/{len(tasks)}] {target.name}: {status}", flush=True)
        rows.append(
            {
                "product": args.product,
                "region_id": task["region_id"],
                "year": task.get("year", ""),
                "path": str(target),
                "bytes": target.stat().st_size,
                "md5": record["md5Checksum"],
                "drive_file_id": record["id"],
                "earth_engine_task_id": task["task_id"],
                "status": status,
            }
        )

    log = Path(args.log)
    prior = []
    if log.exists():
        prior = [
            row for row in csv.DictReader(log.open()) if row["product"] != args.product
        ]
    fields = list(rows[0])
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(prior + rows)
    print(
        json.dumps(
            {
                "product": args.product,
                "files": len(rows),
                "bytes": sum(row["bytes"] for row in rows),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
