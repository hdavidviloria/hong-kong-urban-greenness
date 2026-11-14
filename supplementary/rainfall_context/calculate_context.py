"""Recalculate descriptive HKO rainfall context from the cited manual transcription.

No web scraping, NDVI model, district rainfall allocation, or causal test occurs.
Trace rainfall is retained as missing numerical magnitude, never silently zeroed.
"""
from pathlib import Path
import csv
import json
from decimal import Decimal

ROOT = Path(__file__).resolve().parent

def load_rows(path):
    """Read six monthly source records and reject missing/duplicate months."""
    with path.open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    assert {(int(r['year']), int(r['month'])) for r in rows} == {
        (y, m) for y in (2024, 2025) for m in (10, 11, 12)
    }
    assert len(rows) == 6
    for row in rows:
        assert row['rainfall_flag'] in ('numeric', 'trace')
        assert (row['rainfall_mm'] == '') == (row['rainfall_flag'] == 'trace')
        assert row['source_url'].startswith('https://www.hko.gov.hk/')
    return rows

def summarize(rows):
    """Return Q4 2025 versus normal and exact numeric year-on-year contrasts."""
    lookup = {(int(r['year']), int(r['month'])): r for r in rows}
    rain = sum(Decimal(lookup[(2025, m)]['rainfall_mm']) for m in (10, 11, 12))
    normal = sum(Decimal(lookup[(2025, m)]['normal_mm']) for m in (10, 11, 12))
    changes = {}
    for month in (10, 11, 12):
        old, new = lookup[(2024, month)], lookup[(2025, month)]
        changes[str(month)] = (
            float(Decimal(new['rainfall_mm']) - Decimal(old['rainfall_mm']))
            if old['rainfall_flag'] == new['rainfall_flag'] == 'numeric' else None
        )
    assert rain == Decimal('44.7') and normal == Decimal('188.4')
    return {'q4_2025_mm': float(rain), 'q4_normal_mm': float(normal),
            'q4_2025_percent_of_normal': float(100 * rain / normal),
            'q4_2025_percent_below_normal': float(100 * (1 - rain / normal)),
            'monthly_2025_minus_2024_mm': changes,
            'december_comparison': '2024 trace; 2025 6.5 mm. Exact difference not computed.',
            'scope': 'HKO monthly station-level context, not district rainfall or causal attribution.'}

def main():
    """Write a small auditable result; source CSV remains unchanged."""
    result = summarize(load_rows(ROOT / 'hko_monthly_rainfall.csv'))
    (ROOT / 'rainfall_context_summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
