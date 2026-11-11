import sys, os, json, pathlib, importlib.metadata as md, subprocess, hashlib
import rasterio, numpy as np, pandas, scipy, matplotlib, affine, ee
from rasterio.warp import transform
from rasterio.transform import xy, rowcol

root = pathlib.Path.cwd()
prefix = root / "district_analysis/.venv"
assert pathlib.Path(sys.prefix).resolve() == prefix.resolve()
assert sys.version_info[:2] == (3, 12)
assert not os.environ.get("PYTHONPATH") and not os.environ.get("PYTHONHOME")
modules = [rasterio, np, pandas, scipy, matplotlib, affine, ee]
assert all(
    str(prefix.resolve()) in str(pathlib.Path(m.__file__).resolve()) for m in modules
)
t = affine.Affine(10, 0, 180000, 0, -10, 2520000)
assert list(t)[:6] == [10, 0, 180000, 0, -10, 2520000]
x, y = xy(t, [0, 2], [0, 3])
r, c = rowcol(t, x, y)
assert list(r) == [0, 2] and list(c) == [0, 3]
x2, y2 = transform("EPSG:4326", "EPSG:32650", [114.17], [22.31])
assert np.isfinite(x2 + y2).all()
test = subprocess.run(
    [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        "district_analysis/tests",
        "-v",
    ],
    text=True,
    capture_output=True,
)
(root / "district_analysis/clean_environment_tests.log").write_text(
    test.stdout + test.stderr
)
check = subprocess.run(
    [sys.executable, "-m", "pip", "check"], text=True, capture_output=True
)
result = {
    "status": "PASS" if test.returncode == 0 and check.returncode == 0 else "FAIL",
    "python": sys.version,
    "python_executable": sys.executable,
    "venv_created_from": "/usr/local/bin/python3 -m venv district_analysis/.venv",
    "include_system_site_packages": False,
    "inherited_pythonpath": False,
    "direct_packages": {
        n: md.version(n)
        for n in [
            "numpy",
            "pandas",
            "scipy",
            "matplotlib",
            "rasterio",
            "affine",
            "earthengine-api",
            "black",
        ]
    },
    "module_sources": {m.__name__: m.__file__ for m in modules},
    "affine_iteration_and_roundtrip_smoke": "PASS",
    "crs_transform_smoke": "PASS",
    "unit_tests_exit_code": test.returncode,
    "unit_tests_output": test.stdout + test.stderr,
    "pip_check_exit_code": check.returncode,
    "pip_check_output": check.stdout + check.stderr,
    "tested_analysis_code_sha256": hashlib.sha256(
        (root / "district_analysis/run_analysis.py").read_bytes()
    ).hexdigest(),
    "scope": "Fresh isolated Python 3.12 dependency install, imports, local geometry transformations, unit tests. Not an authenticated EE network run.",
}
(root / "district_analysis/clean_environment_verification.json").write_text(
    json.dumps(result, indent=2) + "\n"
)
print(result["status"])
print(test.stdout + test.stderr)
print(check.stdout + check.stderr)
