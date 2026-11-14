"""Offline packaging and source-consistency checks; not a fresh raster audit.

Run from anywhere: python supplementary/verify_package.py
Uses only the standard library and leaves archived results unchanged.
"""
from pathlib import Path
import csv
import hashlib
import json
import runpy

ROOT = Path(__file__).resolve().parent

def read_csv(path):
    """Return dictionary records from an auditable UTF-8 CSV."""
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))

def main():
    """Check archived integrity, source lineage, terrain counts and rainfall arithmetic."""
    monthly = ROOT / 'monthly_sensitivity'
    manifest = json.loads((monthly / 'PACKAGE_SHA256.json').read_text())
    for relative, digest in manifest.items():
        assert hashlib.sha256((monthly / relative).read_bytes()).hexdigest() == digest, relative
    print(f'PASS: {len(manifest)} archived monthly package hashes')
    core = ROOT.parent / 'district_analysis/results'
    # The supplement compares against the existing canonical Q1 table, not a relabeled version.
    assert read_csv(monthly / 'original_q1_annual.csv') == read_csv(core / 'q1_annual.csv')
    print('PASS: monthly original-Q1 snapshot equals canonical table')
    terrain = ROOT / 'terrain'
    canonical = {r['block_id']: r for r in read_csv(core / 'q2_block_audit.csv')}
    years = {(r['block_id'], r['year']): r for r in read_csv(core / 'q2_block_years.csv')}
    rows = read_csv(terrain / 'cw_ytm_exact_blocks_2021.csv')
    for row in rows:
        source = canonical[row['block_id']]
        assert row['zone'] == source['zone']
        assert abs(float(row['built_fraction']) - float(source['built_fraction'])) < 1e-12
        assert abs(float(row['ndvi_mean']) - float(years[(row['block_id'], '2021')]['ndvi_mean'])) < 1e-12
    print(f'PASS: {len(rows)} terrain input rows agree with canonical Q2 source fields')
    retained = [r for r in read_csv(terrain / 'exact_blocks_terrain_diagnostic.csv')
                if r['district'] == 'central_western_district'
                and float(r['boundary_coverage_fraction']) == 1
                and r['zone'] in ('dense_built', 'mixed_built')]
    assert sum(r['zone'] == 'dense_built' for r in retained) == 10
    assert sum(r['zone'] == 'mixed_built' for r in retained) == 9
    assert all(int(r['dtm_valid_samples']) == 2500 for r in retained)
    print('PASS: terrain map inclusion and sample counts')
    rainfall = runpy.run_path(str(ROOT / 'rainfall_context/calculate_context.py'))
    computed = rainfall['summarize'](rainfall['load_rows'](ROOT / 'rainfall_context/hko_monthly_rainfall.csv'))
    assert computed == json.loads((ROOT / 'rainfall_context/rainfall_context_summary.json').read_text())
    print('PASS: rainfall arithmetic and trace handling')
    print('Scope: archived integrity/source consistency only; no remote pixels or DTM re-sampling.')

if __name__ == '__main__':
    main()
