#!/usr/bin/env python3
# Public source snapshot: original three-region design, reviewed 10 November 2026.
# Purpose: Provide shared raster reading, projected-grid, coordinate and block geometry helpers for Q2.
# Usage, data prerequisites and caveats: README.md and docs/USAGE.md.
"""Small, dependency-light geospatial helpers for the Phase 2 Q2 workflow."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import tifffile


REGIONS = ("hong_kong_island", "sha_tin_district", "yuen_long_district")
YEARS = tuple(range(2019, 2026))
WORLD_COVER_CLASSES = frozenset((10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100))
GRID_SIZE = 500.0
GRID_X0 = 180000.0
GRID_Y0 = 2520000.0


def md5_file(path: Path) -> str:
    """Compute the file digest expected by the export manifest."""
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_geotiff(path: Path) -> tuple[np.ndarray, dict]:
    """Read a north-up GeoTIFF and return a Y/X/band array plus grid metadata."""
    with tifffile.TiffFile(path) as tif:
        page = tif.pages[0]
        array = tif.asarray()
        axes = tif.series[0].axes
        if array.ndim == 2:
            array = array[:, :, None]
        elif array.ndim == 3:
            # Earth Engine exports are normally YXS. Some TIFF writers use a
            # generic Q axis; dimensions still unambiguously identify <=32
            # bands versus the much larger spatial axes.
            if array.shape[-1] <= 32 and array.shape[0] > 32:
                pass
            elif array.shape[0] <= 32 and array.shape[-1] > 32:
                array = np.moveaxis(array, 0, -1)
            elif axes == "SYX":
                array = np.moveaxis(array, 0, -1)
            elif axes != "YXS":
                raise ValueError(
                    f"Ambiguous TIFF axes {axes!r} and shape {array.shape} in {path}"
                )
        else:
            raise ValueError(f"Unsupported TIFF rank {array.ndim} in {path}")
        scale = tuple(float(v) for v in page.tags["ModelPixelScaleTag"].value)
        tie = tuple(float(v) for v in page.tags["ModelTiepointTag"].value)
        nodata = page.tags.get("GDAL_NODATA")
        nodata_value = float(nodata.value) if nodata is not None else None
        geokeys = page.geotiff_tags or {}
    if int(geokeys.get("ProjectedCSTypeGeoKey", -1)) != 32650:
        raise ValueError(
            f"Expected EPSG:32650, got {geokeys.get('ProjectedCSTypeGeoKey')} in {path}"
        )
    return array, {
        "x0": tie[3] - tie[0] * scale[0],
        "y0": tie[4] + tie[1] * scale[1],
        "dx": scale[0],
        "dy": scale[1],
        "nodata": nodata_value,
        "crs": "EPSG:32650",
        "shape": array.shape,
    }


def pixel_centres(meta: dict) -> tuple[np.ndarray, np.ndarray]:
    """Calculate projected coordinates at pixel centres rather than pixel corners."""
    height, width = meta["shape"][:2]
    xs = meta["x0"] + (np.arange(width, dtype=np.float64) + 0.5) * meta["dx"]
    ys = meta["y0"] - (np.arange(height, dtype=np.float64) + 0.5) * meta["dy"]
    return xs, ys


def block_indices(xs: np.ndarray, ys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Assign coordinates to the fixed projected grid cells."""
    cols = np.floor((xs - GRID_X0) / GRID_SIZE).astype(np.int32)
    rows = np.floor((GRID_Y0 - ys) / GRID_SIZE).astype(np.int32)
    return cols, rows


def block_id(region: str, col: int, row: int) -> str:
    """Create a stable identifier for a region and projected grid cell."""
    return f"{region}_c{col:+05d}_r{row:+05d}"


def block_bounds(col: int, row: int) -> tuple[float, float, float, float]:
    """Return the projected extent of one fixed grid block."""
    xmin = GRID_X0 + col * GRID_SIZE
    ymax = GRID_Y0 - row * GRID_SIZE
    return xmin, ymax - GRID_SIZE, xmin + GRID_SIZE, ymax


def utm50_to_lonlat(easting: float, northing: float) -> tuple[float, float]:
    """Inverse WGS84 UTM zone 50N, sufficient for GeoJSON block corners."""
    a = 6378137.0
    ecc_sq = 0.00669438
    k0 = 0.9996
    ecc_prime_sq = ecc_sq / (1.0 - ecc_sq)
    x = easting - 500000.0
    y = northing
    m = y / k0
    mu = m / (
        a * (1.0 - ecc_sq / 4.0 - 3.0 * ecc_sq**2 / 64.0 - 5.0 * ecc_sq**3 / 256.0)
    )
    e1 = (1.0 - math.sqrt(1.0 - ecc_sq)) / (1.0 + math.sqrt(1.0 - ecc_sq))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4.0 * mu)
        + 151.0 * e1**3 / 96.0 * math.sin(6.0 * mu)
        + 1097.0 * e1**4 / 512.0 * math.sin(8.0 * mu)
    )
    n1 = a / math.sqrt(1.0 - ecc_sq * math.sin(phi1) ** 2)
    t1 = math.tan(phi1) ** 2
    c1 = ecc_prime_sq * math.cos(phi1) ** 2
    r1 = a * (1.0 - ecc_sq) / (1.0 - ecc_sq * math.sin(phi1) ** 2) ** 1.5
    d = x / (n1 * k0)
    lat = phi1 - (n1 * math.tan(phi1) / r1) * (
        d**2 / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * ecc_prime_sq) * d**4 / 24.0
        + (
            61.0
            + 90.0 * t1
            + 298.0 * c1
            + 45.0 * t1**2
            - 252.0 * ecc_prime_sq
            - 3.0 * c1**2
        )
        * d**6
        / 720.0
    )
    lon = (
        d
        - (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1**2 + 8.0 * ecc_prime_sq + 24.0 * t1**2)
        * d**5
        / 120.0
    ) / math.cos(phi1)
    return 117.0 + math.degrees(lon), math.degrees(lat)


def block_polygon_lonlat(col: int, row: int) -> list[list[list[float]]]:
    """Build a display polygon for a projected block."""
    xmin, ymin, xmax, ymax = block_bounds(col, row)
    corners = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), (xmin, ymin)]
    return [
        [
            [round(lon, 8), round(lat, 8)]
            for lon, lat in (utm50_to_lonlat(x, y) for x, y in corners)
        ]
    ]


def sample_raster_nearest(
    array: np.ndarray, meta: dict, xs: np.ndarray, ys: np.ndarray
) -> np.ndarray:
    """Nearest-neighbour sample of the first band; outside pixels become -1."""
    cols = np.floor((xs - meta["x0"]) / meta["dx"]).astype(np.int64)
    rows = np.floor((meta["y0"] - ys) / meta["dy"]).astype(np.int64)
    output = np.full(xs.shape, -1, dtype=np.int16)
    inside = (
        (rows >= 0) & (rows < array.shape[0]) & (cols >= 0) & (cols < array.shape[1])
    )
    sampled = array[rows[inside], cols[inside], 0]
    safe_sampled = np.full(sampled.shape, -1, dtype=np.int16)
    finite = np.isfinite(sampled)
    safe_sampled[finite] = sampled[finite].astype(np.int16)
    output[inside] = safe_sampled
    return output
