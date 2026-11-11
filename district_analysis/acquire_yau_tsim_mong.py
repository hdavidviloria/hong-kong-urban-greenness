#!/usr/bin/env python3
"""Download exact Yau Tsim Mong district with official EE API; no Drive exports.
Run with district_analysis/.venv/bin/python. Local raster QA defaults to the same installed interpreter.
2023 is always verified before other requested years. Existing valid files resume.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gee_phase1_full as base
import ee

GRID10 = [10, 0, 180000, 0, -10, 2520000]
DATA = ROOT / "district_analysis/data"
MANIFEST = DATA / "acquisition_manifest.json"
QA_PYTHON = Path(sys.executable)


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path, bands, scale):
    # EE direct download has fill values but does not consistently set nodata.
    code = """import json,sys,rasterio,numpy as np
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
p,names,s=sys.argv[1],json.loads(sys.argv[2]),float(sys.argv[3])
b=len(names)
with rasterio.open(p,'r+') as ds:
 ds.nodata=-9999
 for i,name in enumerate(names,1): ds.set_band_description(i,name)
 boundary=json.load(open(sys.argv[4]))
 geometry=next(f['geometry'] for f in boundary['features'] if f['properties']['District']=='Yau Tsim Mong District')
 projected=transform_geom('EPSG:4326',ds.crs,geometry)
 inside=geometry_mask([projected],out_shape=(ds.height,ds.width),transform=ds.transform,invert=True)
 values=ds.read()
 values[:,~inside]=-9999
 ds.write(values)
 assert ds.count==b and ds.crs.to_string()=='EPSG:32650'
 t=ds.transform
 assert t.a==s and t.e==-s and t.b==0 and t.d==0
 assert abs((t.c-180000)/s-round((t.c-180000)/s))<1e-8
 assert abs((2520000-t.f)/s-round((2520000-t.f)/s))<1e-8
 a=ds.read(masked=True)
 n=[int(x.count()) for x in a]
 assert min(n)>0
 assert np.isfinite(a.compressed()).all()
 print(json.dumps(dict(status='VERIFIED',shape=[ds.height,ds.width],bands=ds.count,crs=ds.crs.to_string(),transform=[t.a,t.b,t.c,t.d,t.e,t.f],nodata=ds.nodata,valid_pixels_by_band=n,range_by_band=[[float(x.min()),float(x.max())] for x in a])))
"""
    return json.loads(
        subprocess.check_output(
            [
                str(QA_PYTHON),
                "-c",
                code,
                str(path),
                json.dumps(bands),
                str(scale),
                str(ROOT / "outputs/01_scope/source_hksar_18_district_boundary.json"),
            ],
            text=True,
        )
    )


def download(image, region, name, bands, transform):
    path = DATA / name
    if not path.exists():
        params = {
            "region": region,
            "crs": base.TARGET_CRS,
            "crs_transform": transform,
            "format": "GEO_TIFF",
            "filePerBand": False,
        }
        for attempt in range(3):
            try:
                url = image.toFloat().unmask(-9999).getDownloadURL(params)
                tmp = path.with_suffix(".part")
                urllib.request.urlretrieve(url, tmp)
                tmp.replace(path)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
    qa = verify(path, bands, transform[0])
    return {
        "path": str(path.relative_to(ROOT)),
        "sha256": checksum(path),
        "bytes": path.stat().st_size,
        "bands": bands,
        "requested_crs": base.TARGET_CRS,
        "requested_grid_transform": transform,
        "download_method": "ee.Image.getDownloadURL GEO_TIFF (local only)",
        "qa": qa,
    }


def main():
    global QA_PYTHON
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True)
    p.add_argument("--qa-python", type=Path, default=Path(sys.executable))
    p.add_argument("--years", default="2023,2019,2020,2021,2022,2024,2025")
    args = p.parse_args()
    QA_PYTHON = args.qa_python
    years = [int(x) for x in args.years.split(",")]
    if not set(years).issubset(range(2019, 2026)):
        raise ValueError("Only 2019–2025 authorized")
    years = [2023] + [x for x in years if x != 2023]
    ee.Initialize(project=args.project)
    boundary = ROOT / "outputs/01_scope/source_hksar_18_district_boundary.json"
    feature = next(
        f
        for f in json.loads(boundary.read_text())["features"]
        if f["properties"]["District"] == "Yau Tsim Mong District"
    )
    region = ee.Geometry(feature["geometry"])
    DATA.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest.update(
        {
            "district": "Yau Tsim Mong District",
            "district_scope_status": "PROVISIONAL working comparison district",
            "project": args.project,
            "boundary_source": str(boundary.relative_to(ROOT)),
            "boundary_sha256": checksum(boundary),
            "datasets": [base.S2_DATASET, base.L8_DATASET, base.WORLDCOVER_DATASET],
            "preprocessing_source": "scripts/gee_phase1_full.py",
            "preprocessing_sha256": checksum(ROOT / "scripts/gee_phase1_full.py"),
            "method": {
                "composite": "per-band median of masked/scaled reflectance, indices calculated after median",
                "s2_scene_cloud_percent_lt": 30,
                "s2_masked_scl": base.S2_MASKED_SCL,
                "s2_scale": 0.0001,
                "l8_scene_cloud_percent_lt": 30,
                "l8_qa_masked_bits": [0, 1, 2, 3, 4, 5],
                "l8_qa_radsat_eq": 0,
                "l8_scale": 0.0000275,
                "l8_offset": -0.2,
                "valid_reflectance_range_inclusive": [0, 1],
                "index_denominator_gt": {
                    "NDVI": 0.02,
                    "SAVI": 0.5,
                    "EVI": 0.1,
                    "GREEN_RED_RATIO": 0.01,
                },
                "aligned30": "Inherited aligned_stack: S2 index mean aggregation from default 10m projection; L8 indices bilinear; shared eight-band valid-mask intersection. Explicit fixed30 export transform.",
                "primary10": "Explicit fixed10 download transform; no scale-only export. Local pixel-center district mask applied to all products to replace EE bounding-box padding with nodata.",
                "worldcover": "2021 ancillary candidate labels, not independent validation or year-specific ground truth",
            },
            "updated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "status": "RUNNING",
        }
    )
    manifest.setdefault("years", {})
    for year in years:
        print("Preparing", year, flush=True)
        start, end, sr, sf, lr, lf, s2, l8 = base.collections_and_stacks(region, year)
        metadata = ee.Dictionary(
            {
                "s2_raw_count": sr.size(),
                "s2_filtered_count": sf.size(),
                "s2_image_ids": sf.aggregate_array("system:index"),
                "s2_times_ms": sf.aggregate_array("system:time_start"),
                "l8_raw_count": lr.size(),
                "l8_filtered_count": lf.size(),
                "l8_image_ids": lf.aggregate_array("system:index"),
                "l8_times_ms": lf.aggregate_array("system:time_start"),
            }
        ).getInfo()
        assert metadata["s2_filtered_count"] and metadata["l8_filtered_count"]
        metadata.update({"start_inclusive": start, "end_exclusive": end})
        s2bands = [
            "S2_" + x
            for x in [
                "BLUE",
                "GREEN",
                "RED",
                "NIR",
                "NDVI",
                "SAVI",
                "EVI",
                "GREEN_RED_RATIO",
            ]
        ]
        pairbands = [
            prefix + "_" + x
            for prefix in ["S2", "L8"]
            for x in ["NDVI", "SAVI", "EVI", "GREEN_RED_RATIO"]
        ]
        metadata["s2_native10"] = download(
            s2,
            region,
            f"yau_tsim_mong_district_{year}_S2_native10m.tif",
            s2bands,
            GRID10,
        )
        metadata["aligned30"] = download(
            base.aligned_stack(s2, l8),
            region,
            f"yau_tsim_mong_district_{year}_S2_L8_aligned30m.tif",
            pairbands,
            base.GRID_30M_TRANSFORM,
        )
        manifest["years"][str(year)] = metadata
        base.write_json(MANIFEST, manifest)
        print(
            "VERIFIED",
            year,
            json.dumps(
                {
                    k: metadata[k]["qa"]["valid_pixels_by_band"]
                    for k in ["s2_native10", "aligned30"]
                }
            ),
            flush=True,
        )
    wc = ee.ImageCollection(base.WORLDCOVER_DATASET).first().select("Map").clip(region)
    manifest["worldcover_2021"] = download(
        wc, region, "yau_tsim_mong_district_WorldCover2021_10m.tif", ["Map"], GRID10
    )
    manifest["worldcover_2021"]["image_id"] = (
        ee.ImageCollection(base.WORLDCOVER_DATASET)
        .first()
        .get("system:index")
        .getInfo()
    )
    manifest["status"] = (
        "VERIFIED" if len(manifest["years"]) == 7 else "PARTIAL_VERIFIED"
    )
    manifest["updated_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    base.write_json(MANIFEST, manifest)
    print("FINISHED", manifest["status"], flush=True)


if __name__ == "__main__":
    main()
