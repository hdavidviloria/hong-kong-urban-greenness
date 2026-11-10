#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Read completed Earth Engine task and Drive metadata and record verified export details. It needs your own authenticated account and task manifest.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Refresh Earth Engine task states and verify completed exports in Google Drive."""
import argparse
import csv
import datetime as dt
import json
import pathlib

import ee
from googleapiclient.discovery import build


def main():
    """Run this script’s workflow: Read completed Earth Engine task and Drive metadata and record verified export details. It needs your own authenticated account and task manifest."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--tasks", default="outputs/04_exports/full_export_tasks.json")
    parser.add_argument(
        "--manifest", default="outputs/04_exports/full_export_manifest.csv"
    )
    args = parser.parse_args()

    ee.Initialize(project=args.project)
    task_path = pathlib.Path(args.tasks)
    tasks = json.loads(task_path.read_text(encoding="utf-8"))
    statuses = ee.data.getTaskStatus([task["task_id"] for task in tasks])

    credentials = ee.data.get_persistent_credentials()
    drive = build("drive", "v3", credentials=credentials, cache_discovery=False)
    folder_name = tasks[0]["drive_folder"]
    folder_query = (
        f"name = '{folder_name}' and mimeType = 'application/vnd.google-apps.folder' "
        "and trashed = false"
    )
    folders = (
        drive.files()
        .list(q=folder_query, fields="files(id,name)", pageSize=100)
        .execute()
        .get("files", [])
    )
    folder_ids = [folder["id"] for folder in folders]
    drive_files = []
    for folder_id in folder_ids:
        page_token = None
        while True:
            response = (
                drive.files()
                .list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields="nextPageToken,files(id,name,size,md5Checksum,mimeType,webViewLink,createdTime,modifiedTime)",
                    pageSize=1000,
                    pageToken=page_token,
                )
                .execute()
            )
            drive_files.extend(response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                break

    by_prefix = {}
    for file in drive_files:
        stem = (
            file["name"][:-4] if file["name"].lower().endswith(".tif") else file["name"]
        )
        by_prefix.setdefault(stem, []).append(file)

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for task, status in zip(tasks, statuses):
        task["task_status_checked_utc"] = now
        task["task_state"] = status.get("state")
        task["task_status"] = status
        matches = by_prefix.get(task["description"], [])
        task["drive_files"] = matches
        task["output_verified"] = status.get("state") == "COMPLETED" and bool(matches)

    task_path.write_text(json.dumps(tasks, indent=2) + "\n", encoding="utf-8")

    fields = [
        "product",
        "region_id",
        "year",
        "description",
        "task_id",
        "task_state",
        "drive_folder",
        "output_verified",
        "drive_file_count",
        "drive_names",
        "drive_file_ids",
        "drive_total_size_bytes",
        "drive_md5_checksums",
        "task_status_checked_utc",
        "error_message",
    ]
    manifest_path = pathlib.Path(args.manifest)
    with manifest_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for task in tasks:
            files = task.get("drive_files", [])
            writer.writerow(
                {
                    **task,
                    "drive_file_count": len(files),
                    "drive_names": ";".join(file["name"] for file in files),
                    "drive_file_ids": ";".join(file["id"] for file in files),
                    "drive_total_size_bytes": sum(
                        int(file.get("size", 0)) for file in files
                    ),
                    "drive_md5_checksums": ";".join(
                        file.get("md5Checksum", "") for file in files
                    ),
                    "error_message": task.get("task_status", {}).get(
                        "error_message", ""
                    ),
                }
            )

    counts = {}
    for task in tasks:
        counts[task["task_state"]] = counts.get(task["task_state"], 0) + 1
    verified = sum(bool(task["output_verified"]) for task in tasks)
    summary = {
        "checked_utc": now,
        "task_counts": counts,
        "drive_folder_name": folder_name,
        "drive_folder_ids": folder_ids,
        "drive_file_count": len(drive_files),
        "verified_task_outputs": verified,
        "all_tasks_completed": counts == {"COMPLETED": len(tasks)},
        "all_outputs_verified": verified == len(tasks),
    }
    pathlib.Path("outputs/05_qa/full_export_verification.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
