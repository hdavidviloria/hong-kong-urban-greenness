"""Read-only public STAC inventory for the bounded 2024/25 Q4 pilot."""
from pathlib import Path
import json, csv, datetime, hashlib
import requests
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parent
BOUNDARY=ROOT/'inputs'/'district_boundaries.geojson'
NAMES=['Yau Tsim Mong District','Central and Western District','Sha Tin District','Yuen Long District']
FEATURES={f['properties']['District']:f for f in json.loads(BOUNDARY.read_text())['features'] if f['properties']['District'] in NAMES}
API='https://earth-search.aws.element84.com/v1'

def inventory():
    allitems={}
    for year in [2024,2025]:
        file=ROOT/f'catalog_{year}.json'
        if file.exists():
            items=json.loads(file.read_text())
        else:
            url=API+'/search'
            params={'collections':'sentinel-2-c1-l2a','bbox':'113.87,22.25,114.26,22.54','datetime':f'{year}-10-01T00:00:00Z/{year}-12-31T23:59:59Z','limit':100}
            items={}
            while url:
                r=requests.get(url,params=params,timeout=60);r.raise_for_status();j=r.json()
                items.update({f['id']:f for f in j['features']})
                nexts=[x for x in j['links'] if x['rel']=='next']
                url=nexts[0]['href'] if nexts else None;params=None
            items=list(items.values());file.write_text(json.dumps(items))
        allitems.update({f['id']:f for f in items})
    rows=[]
    for name in NAMES:
        geom=shape(FEATURES[name]['geometry'])
        selected=[f for f in allitems.values() if shape(f['geometry']).intersects(geom)]
        for year in [2024,2025]:
            for month in [10,11,12]:
                raw=[f for f in selected if f['properties']['datetime'].startswith(f'{year}-{month:02}')]
                filt=[f for f in raw if f['properties']['eo:cloud_cover']<30]
                dates=sorted(set(f['properties']['datetime'][:10] for f in filt))
                rows.append(dict(district=name,year=year,month=month,raw_tile_items=len(raw),filtered_tile_items=len(filt),unique_acquisition_dates=len(dates),dates=';'.join(dates)))
    with (ROOT/'monthly_catalog_counts.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print(json.dumps(rows,indent=2),flush=True)
    return list(allitems.values())

if __name__=='__main__':inventory()
