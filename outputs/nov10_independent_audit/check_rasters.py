# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Independently verify 2021 raster formulas, every saved Q3B sample and Q2 block counts/means. This verifies arithmetic and provenance, not land-cover truth.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
from pathlib import Path
import json, hashlib
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import xy, rowcol
from scipy.spatial import cKDTree

R = Path(__file__).resolve().parents[2]
out = Path(__file__).parent
samples = pd.read_csv(R / "phase2_analysis/rq3b/rq3b_samples.csv")
audit = pd.read_csv(R / "phase2_analysis/rq2/rq2_zone_audit.csv")
annual = pd.read_csv(R / "phase2_analysis/rq2/rq2_block_annual_stats.csv")
manifest = pd.read_csv(R / "outputs/04_exports/export_manifest.csv")
results = {}
checks = []
for region in samples.region.unique():
    sf = R / f"phase2_analysis/work/rasters/CCST9083_{region}_2021_S2_10m.tif"
    wf = R / f"phase2_analysis/work/rasters/CCST9083_{region}_WorldCover_2021_10m.tif"
    with rasterio.open(sf) as s, rasterio.open(wf) as w:
        arr = s.read(masked=True).astype(float).filled(np.nan)
        wc = w.read(1)
        h, wd = wc.shape
        result = {
            "shape": list(wc.shape),
            "crs": str(s.crs),
            "transform": [
                s.transform.a,
                s.transform.b,
                s.transform.c,
                s.transform.d,
                s.transform.e,
                s.transform.f,
            ],
            "grids_identical": s.crs == w.crs
            and all(
                getattr(s.transform, k) == getattr(w.transform, k)
                for k in ["a", "b", "c", "d", "e", "f"]
            )
            and s.shape == w.shape,
        }
        for f in (sf, wf):
            match = manifest[manifest.notes == f.name].iloc[0]
            result[f.name + "_checksum_match"] = (
                hashlib.md5(f.read_bytes()).hexdigest()
                == match["checksum"].split(":")[-1]
            )
        blue, green, red, nir = arr[:4]
        formulas = {
            "NDVI": ((nir - red) / (nir + red), 4),
            "SAVI": (1.5 * (nir - red) / (nir + red + 0.5), 5),
            "EVI": (2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1), 6),
            "GREEN_RED_RATIO": (green / red, 7),
        }
        result["formula_checks"] = {}
        for name, (expected, b) in formulas.items():
            valid = np.isfinite(arr[b])
            diff = abs(arr[b][valid] - expected[valid])
            result["formula_checks"][name] = {
                "n_finite": int(valid.sum()),
                "max_abs_error": float(diff.max()),
                "p99_abs_error": float(np.quantile(diff, 0.99)),
            }
        ss = samples[samples.region == region]
        errors = {"label": 0, "purity": 0, "coordinates": 0, "indices": 0, "rowcol": 0}
        for q in ss.itertuples():
            rr, cc = int(q.raster_row), int(q.raster_col)
            x = s.transform.c + (cc + 0.5) * s.transform.a
            y = s.transform.f + (rr + 0.5) * s.transform.e
            rrc = int(np.floor((q.utm_y - s.transform.f) / s.transform.e))
            ccc = int(np.floor((q.utm_x - s.transform.c) / s.transform.a))
            errors["rowcol"] += int((rr, cc) != (rrc, ccc))
            errors["coordinates"] += int(
                not (abs(x - q.utm_x) < 1e-8 and abs(y - q.utm_y) < 1e-8)
            )
            errors["label"] += int(wc[rr, cc] != q.worldcover_class)
            errors["purity"] += int(
                not np.all(wc[rr - 1 : rr + 2, cc - 1 : cc + 2] == q.worldcover_class)
            )
            errors["indices"] += int(
                not all(
                    abs(getattr(q, n) - arr[b, rr, cc]) < 1e-8
                    for n, (_, b) in formulas.items()
                )
            )
        result["Q3B_sample_checks"] = {"n_samples": len(ss), "mismatches": errors}
        # Independent geometric 500 m windows, no original project helper functions.
        q2 = audit[audit.region == region]
        count_errors = []
        mean_errors = []
        for q in q2.itertuples():
            cols = np.arange(wd)
            rows = np.arange(h)
            xx = s.transform.c + (cols + 0.5) * s.transform.a
            yy = s.transform.f + (rows + 0.5) * s.transform.e
            co = np.flatnonzero((xx >= q.xmin_utm) & (xx < q.xmax_utm))
            ro = np.flatnonzero((yy >= q.ymin_utm) & (yy < q.ymax_utm))
            wcpart = wc[np.ix_(ro, co)]
            val = np.isin(wcpart, [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100])
            n = int(val.sum())
            bu = int((wcpart == 50).sum())
            wa = int((wcpart == 80).sum())
            if (
                n != q.worldcover_valid_pixels
                or bu != q.built_pixel_count
                or wa != q.water_pixel_count
            ):
                count_errors.append(q.block_id)
            if q.zone != "excluded":
                ndvi = arr[4][np.ix_(ro, co)]
                keep = (
                    val
                    & (wcpart != 80)
                    & np.isfinite(ndvi)
                    & (ndvi >= -1)
                    & (ndvi <= 1)
                )
                record = annual[
                    (annual.block_id == q.block_id) & (annual.year == 2021)
                ].iloc[0]
                if (
                    abs(ndvi[keep].mean() - record.mean_ndvi) > 1e-10
                    or keep.sum() != record.valid_pixel_count
                ):
                    mean_errors.append(
                        {
                            "block_id": q.block_id,
                            "error": float(ndvi[keep].mean() - record.mean_ndvi),
                        }
                    )
        result["Q2_checks"] = {
            "n_audited_blocks": len(q2),
            "count_mismatches": count_errors,
            "2021_mean_or_count_mismatches": mean_errors,
        }
        test = ss[ss.split == "test"]
        train = ss[ss.split == "train"]
        distances = cKDTree(train[["utm_x", "utm_y"]]).query(test[["utm_x", "utm_y"]])[
            0
        ]
        result["cross_split_nearest_m"] = {
            "min": float(distances.min()),
            "median": float(np.median(distances)),
            "n_test_with_train_within_100m": int((distances < 100).sum()),
            "n_test_with_train_within_500m": int((distances < 500).sum()),
            "n_test": len(test),
        }
        results[region] = result
json.dump(results, open(out / "raster_audit_results.json", "w"), indent=2)
print(json.dumps(results, indent=2))
