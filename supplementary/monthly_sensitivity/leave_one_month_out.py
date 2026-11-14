"""Exploratory leave-each-month-out diagnostics; not replacement estimates."""
import json
import numpy as np
from monthly_pilot import ROOT,NAMES,composite,writecsv

rows=[]
for name in NAMES:
    out=ROOT/name.lower().replace(' ','_')
    items=json.loads((out/'selected_items.json').read_text())
    items=[dict(id=f['id'],properties={'datetime':f['datetime']}) for f in items]
    arrays={f['id']:np.load(out/'scene_cache'/(f['id']+'.npz'))['reflectance'] for f in items}
    with np.load(out/'derived_arrays.npz') as d:
        common=d['common'].copy()
    for omitted in [10,11,12]:
        imgs={}
        for year in [2024,2025]:
            group=[f for f in items if f['properties']['datetime'].startswith(str(year)) and int(f['properties']['datetime'][5:7])!=omitted]
            imgs[year]=composite(group,arrays)
        mask=common&np.isfinite(imgs[2024])&np.isfinite(imgs[2025])
        a=float(imgs[2024][mask].mean(dtype='float64'));b=float(imgs[2025][mask].mean(dtype='float64'))
        rows.append(dict(district=name,omitted_month=omitted,common_pixels=int(mask.sum()),full_six_month_common_pixels=int(common.sum()),mean2024=a,mean2025=b,difference_2025_minus_2024=b-a,interpretation='Exploratory processing/window diagnostic; altered temporal support, not replacement estimate or causal test'))
    del arrays
    print('DONE',name,flush=True)
    writecsv(ROOT/'leave_one_month_out.csv',rows)
