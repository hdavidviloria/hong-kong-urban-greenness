from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
O=Path(__file__).parent;R=O.parent;rows=[]
for slug in ['yau_tsim_mong_district','central_and_western_district','sha_tin_district','yuen_long_district']:
 p=R/slug;s=O/slug/'summary.json'
 if not s.exists():continue
 result=json.loads(s.read_text());a=np.load(p/'derived_arrays.npz');checks=[]
 for _,r in pd.read_csv(p/'fixed2021_class_descriptive.csv').iterrows():
  mask=a['common']&(a['worldcover']==r.worldcover2021_class);v=[a[f'{y}_{r.period}'][mask].mean(dtype=np.float64) for y in [2024,2025]]
  for k,value in dict(pixels=mask.sum(),mean2024=v[0],mean2025=v[1],difference_2025_minus_2024=v[1]-v[0]).items():checks.append(dict(check=f'{r.worldcover2021_class}/{r.period}/{k}',passed=bool(np.isclose(r[k],value,rtol=1e-7,atol=1e-8))))
 checks.append(dict(check='audited_manifest_unchanged',passed=result['manifest_sha256']==hashlib.sha256((p/'run_manifest.json').read_bytes()).hexdigest()))
 pd.DataFrame(checks).to_csv(O/slug/'extra.csv',index=False);rows.append(dict(district=slug,main_checks=result['checks'],extra_checks=len(checks),failed=result['failed']+sum(not x['passed'] for x in checks),manifest_sha256=result['manifest_sha256']))
summary=dict(districts=len(rows),checks=sum(x['main_checks']+x['extra_checks'] for x in rows),failed=sum(x['failed'] for x in rows),results=rows)
if (O/'cog_checks.json').exists():
 c=json.loads((O/'cog_checks.json').read_text());summary['fresh_cog_checks']=c['checks'];summary['fresh_cog_failures']=c['failed']
(O/'aggregate.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
