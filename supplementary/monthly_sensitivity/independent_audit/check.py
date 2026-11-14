from pathlib import Path
import json,hashlib,warnings,sys,tempfile,zipfile,shutil,atexit
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
P=Path(__file__).resolve().parents[1]/(sys.argv[1] if len(sys.argv)>1 else 'yau_tsim_mong_district');O=Path(__file__).parent/P.name;O.mkdir(exist_ok=True)
A=np.load(P/'derived_arrays.npz');items=json.loads((P/'selected_items.json').read_text());checks=[]
def ck(n,a,b):checks.append({'check':n,'pass':bool(np.allclose(a,b,rtol=1e-7,atol=1e-8,equal_nan=True))})
land=A['land'];common=land.copy();cm3=land.copy();arr={}
tmp=tempfile.TemporaryDirectory(prefix='audit_mmap_',dir=Path(__file__).parent);atexit.register(tmp.cleanup)
for x in items:
 target=Path(tmp.name)/(x['id']+'.npy')
 with zipfile.ZipFile(P/'scene_cache'/(x['id']+'.npz')) as z, z.open('reflectance.npy') as src,target.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
 arr[x['id']]=np.load(target,mmap_mode='r')
def median(selected):
 shape=arr[selected[0]['id']].shape;r=np.empty(shape,dtype=np.float32)
 for row in range(0,shape[1],32):r[:,row:row+32]=np.nanmedian(np.array([arr[x['id']][:,row:row+32] for x in selected]),axis=0)
 return r
for y in [2024,2025]:
 for m in [10,11,12,'Q4']:
  key=f'{y}_{m}';sel=[x for x in items if x['datetime'].startswith(str(y) if m=='Q4' else f'{y}-{m}')];by={}
  for x in sel:
   date=x['datetime'][:10];valid=np.isfinite(arr[x['id']]).all(axis=0)
   if date in by:by[date] |= valid
   else:by[date]=valid
  count=sum(v.astype('uint16') for v in by.values());ck(key+'/datecounts',count,A['count_'+key])
  with warnings.catch_warnings():
   warnings.simplefilter('ignore');r=median(sel)
  ok=np.all(np.isfinite(r)&(r>=0)&(r<=1),axis=0)&((r[2]+r[3])>.02);nd=np.full(ok.shape,np.nan);nd[ok]=(r[3][ok]-r[2][ok])/(r[3][ok]+r[2][ok]);ck(key+'/ndvi',nd,A[key])
  if m!='Q4':common &= np.isfinite(nd);cm3 &= np.isfinite(nd)&(count>=3)
ck('common',common,A['common']);ck('common_min3',cm3,A['common_min3'])
for y in [2024,2025]:ck(f'Q4finite_common/{y}',np.isfinite(A[f'{y}_Q4'][common]).all(),True)
rows=pd.read_csv(P/'monthly_ndvi_and_clear_counts.csv')
for _,r in rows.iterrows():
 k=f'{r.year}_{r.period}';a=A[k];c=A['count_'+k];v=land&np.isfinite(a)
 for name,val in dict(land_pixels=land.sum(),valid_pixels=v.sum(),valid_fraction=v.sum()/land.sum(),mean_ndvi_available=a[v].mean(dtype=np.float64),common_six_month_pixels=common.sum(),mean_ndvi_six_month_common=a[common].mean(dtype=np.float64),common_min3_pixels=cm3.sum(),mean_ndvi_common_min3=a[cm3].mean(dtype=np.float64),clear_dates_mean=c[land].mean(),clear_dates_median=np.median(c[land]),clear_dates_p10=np.quantile(c[land],.1),clear_dates_zero_fraction=(c[land]==0).mean()).items():ck(k+'/'+name,r[name],val)
pairs=pd.read_csv(P/'matched_acquisition_dates.csv');chosen={2024:set(),2025:set()}
for m in [10,11,12]:
 ds={y:sorted({x['datetime'][:10] for x in items if x['datetime'].startswith(f'{y}-{m}')}) for y in [2024,2025]};cost=np.array([[abs(int(a[-2:])-int(b[-2:])) for b in ds[2025]] for a in ds[2024]]);i,j=linear_sum_assignment(cost);q=pairs[pairs.month==m];ck(f'match/{m}/n',len(q),min(map(len,ds.values())));ck(f'match/{m}/optimal_cost',q.day_distance.sum(),cost[i,j].sum())
 for y in [2024,2025]:chosen[y].update(q[f'date{y}']);ck(f'match/{m}/{y}/unique',q[f'date{y}'].nunique(),len(q))
for y in [2024,2025]:
 with warnings.catch_warnings():
  warnings.simplefilter('ignore');r=median([x for x in items if x['datetime'][:10] in chosen[y]])
 ok=np.all(np.isfinite(r)&(r>=0)&(r<=1),axis=0)&((r[2]+r[3])>.02);nd=np.full(ok.shape,np.nan);nd[ok]=(r[3][ok]-r[2][ok])/(r[3][ok]+r[2][ok]);ck(f'balanced/{y}',nd,A[f'balanced{y}'])
for _,r in pd.read_csv(P/'seasonal_sensitivity_comparisons.csv').iterrows():
 mask=cm3 if r.support=='common_min3_dates_every_month' else common.copy()
 if r.support=='balanced_shared_support':mask &= np.isfinite(A['balanced2024'])&np.isfinite(A['balanced2025'])
 vals={y:(A[f'{y}_Q4'] if r.method=='seasonal_median_reflectance' else (A[f'balanced{y}'] if r.method=='balanced_dates_seasonal_median' else np.mean([A[f'{y}_{m}'] for m in [10,11,12]],axis=0)))[mask].mean(dtype=np.float64) for y in [2024,2025]}
 for k,v in dict(pixels=mask.sum(),mean2024=vals[2024],mean2025=vals[2025],difference_2025_minus_2024=vals[2025]-vals[2024]).items():ck(f'{r.support}/{r.method}/{k}',r[k],v)
result={'district':P.name,'checks':len(checks),'failed':sum(not x['pass'] for x in checks),'manifest_sha256':hashlib.sha256((P/'run_manifest.json').read_bytes()).hexdigest(),'source_code_sha256':hashlib.sha256((P.parent/'monthly_pilot.py').read_bytes()).hexdigest(),'limitations':['Cached source reflectance values were not independently re-read from COGs.','Provider-specific diagnostic, not an exact reproduction of original EE or causal attribution.']};pd.DataFrame(checks).to_csv(O/'checks.csv',index=False);(O/'summary.json').write_text(json.dumps(result,indent=2));print(result);print([x for x in checks if not x['pass']]);raise SystemExit(bool(result['failed']))
