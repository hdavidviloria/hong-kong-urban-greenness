#!/usr/bin/env python3
"""Read-only independent local QA for acquired YTM products; run in the pinned district venv."""
import hashlib
import json
from pathlib import Path
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads(
    (ROOT / "district_analysis/data/acquisition_manifest.json").read_text()
)
assert manifest["status"] == "VERIFIED"
assert set(manifest["years"]) == set(map(str, range(2019, 2026)))
records = []
for year, entry in sorted(manifest["years"].items()):
    for kind in ["s2_native10", "aligned30"]:
        item = entry[kind]
        path = ROOT / item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        with rasterio.open(path) as ds:
            a = ds.read(masked=True)
            assert ds.count == 8 and ds.nodata == -9999
            assert list(ds.descriptions) == item["bands"]
            if kind == "s2_native10":
                blue, green, red, nir = a[:4].astype("float64")
                predicted = [
                    (nir - red) / (nir + red),
                    1.5 * (nir - red) / (nir + red + 0.5),
                    2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1),
                    green / red,
                ]
                for i, pred in enumerate(predicted, 4):
                    valid = ~(np.ma.getmaskarray(a[i]) | np.ma.getmaskarray(pred))
                    assert (
                        np.max(
                            np.abs(np.asarray(a[i])[valid] - np.asarray(pred)[valid])
                        )
                        < 2e-5
                    )
            assert [int(x.count()) for x in a] == item["qa"]["valid_pixels_by_band"]
            if kind == "aligned30":
                mask = np.ma.getmaskarray(a)
                assert all(np.array_equal(mask[0], x) for x in mask[1:])
            records.append(
                {
                    "year": year,
                    "product": kind,
                    "checksum_match": True,
                    "band_counts_match": True,
                    "common_mask_identical": True if kind == "aligned30" else None,
                }
            )
wc = manifest["worldcover_2021"]
assert hashlib.sha256((ROOT / wc["path"]).read_bytes()).hexdigest() == wc["sha256"]
with rasterio.open(ROOT / wc["path"]) as ds:
    a = ds.read(1, masked=True)
    classes = sorted(map(int, np.unique(a.compressed())))
    assert set(classes).issubset({10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100})
result = {
    "status": "PASS",
    "annual_rasters_checked": len(records),
    "checks": records,
    "worldcover_classes": classes,
    "worldcover_valid_pixels": int(a.count()),
    "limitations": "Numerical/local provenance QA only; not independent land-cover ground truth or a manual cloud inspection.",
}
out = ROOT / "district_analysis/data/download_integrity_check.json"
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({k: v for k, v in result.items() if k != "checks"}))
