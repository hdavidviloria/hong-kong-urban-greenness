#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Download a single described export through the authenticated Drive API and check it against saved metadata.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Download one Phase 1 Drive export by manifest task and verify size/MD5."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import ee
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload


def main() -> None:
    """Run this script’s workflow: Download a single described export through the authenticated Drive API and check it against saved metadata."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project", required=True, help="Your authorized Earth Engine project ID"
    )
    parser.add_argument("--tasks", default="outputs/04_exports/full_export_tasks.json")
    parser.add_argument("--description", required=True)
    parser.add_argument("--output-dir", default="phase2_analysis/work/rasters")
    args = parser.parse_args()

    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    matches = [task for task in tasks if task["description"] == args.description]
    if len(matches) != 1:
        raise SystemExit(
            f"Expected one task named {args.description!r}; found {len(matches)}"
        )
    task = matches[0]
    if task.get("task_state") != "COMPLETED" or not task.get("output_verified"):
        raise SystemExit("Task is not recorded as COMPLETED and output-verified")
    files = task.get("drive_files", [])
    if len(files) != 1:
        raise SystemExit(f"Expected exactly one Drive file; found {len(files)}")
    record = files[0]

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / record["name"]
    partial = target.with_suffix(target.suffix + ".partial")

    if target.exists():
        observed_md5 = hashlib.md5(target.read_bytes()).hexdigest()
        if (
            target.stat().st_size == int(record["size"])
            and observed_md5 == record["md5Checksum"]
        ):
            print(
                json.dumps(
                    {
                        "status": "ALREADY_VERIFIED",
                        "path": str(target),
                        "md5": observed_md5,
                    }
                )
            )
            return
        raise SystemExit(f"Existing target failed verification: {target}")

    ee.Initialize(project=args.project)
    credentials = ee.data.get_persistent_credentials()
    drive = build("drive", "v3", credentials=credentials, cache_discovery=False)
    request = drive.files().get_media(fileId=record["id"])
    with partial.open("wb") as handle:
        downloader = MediaIoBaseDownload(handle, request, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"{status.progress() * 100:.1f}%", flush=True)

    observed_size = partial.stat().st_size
    observed_md5 = hashlib.md5(partial.read_bytes()).hexdigest()
    if observed_size != int(record["size"]) or observed_md5 != record["md5Checksum"]:
        raise SystemExit(
            f"Verification failed: size={observed_size}, md5={observed_md5}; "
            f"expected size={record['size']}, md5={record['md5Checksum']}"
        )
    partial.replace(target)
    print(
        json.dumps(
            {
                "status": "DOWNLOADED_VERIFIED",
                "path": str(target),
                "size": observed_size,
                "md5": observed_md5,
                "drive_file_id": record["id"],
                "task_id": task["task_id"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
