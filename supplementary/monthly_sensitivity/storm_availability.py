"""Catalogue-only feasibility screen, not a storm-impact result."""
import json,csv
import requests
from shapely.geometry import shape
from catalog import ROOT,FEATURES,NAMES,API
url=API+'/search'
params={'collections':'sentinel-2-c1-l2a','bbox':'113.87,22.25,114.26,22.54','datetime':'2025-09-10T00:00:00Z/2025-10-08T23:59:59Z','limit':100}
items={}
while url:
    r=requests.get(url,params=params,timeout=60);r.raise_for_status();j=r.json()
    items.update({f['id']:f for f in j['features']})
    links=[x for x in j['links'] if x['rel']=='next'];url=links[0]['href'] if links else None;params=None
(ROOT/'storm_availability_catalog.json').write_text(json.dumps(list(items.values())))
rows=[]
for name in NAMES:
    geom=shape(FEATURES[name]['geometry'])
    selected=[f for f in items.values() if shape(f['geometry']).intersects(geom) and f['properties']['eo:cloud_cover']<30]
    for label,start,end in [('pre','2025-09-10','2025-09-23'),('post','2025-09-25','2025-10-08')]:
        group=[f for f in selected if start<=f['properties']['datetime'][:10]<=end]
        dates=sorted(set(f['properties']['datetime'][:10] for f in group))
        rows.append(dict(district=name,window=label,start_inclusive=start,end_inclusive=end,filtered_tile_items=len(group),unique_acquisition_dates=len(dates),dates=';'.join(dates),interpretation='Catalogue availability only; per-pixel clear coverage and pre/post NDVI not evaluated'))
with (ROOT/'storm_availability_only.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print(json.dumps(rows,indent=2))
