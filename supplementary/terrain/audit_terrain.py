import pandas as pd,numpy as np,zipfile,sys,hashlib,json

from pyproj import Transformer
from pathlib import Path
p=Path(__file__).resolve().parent
a=pd.read_csv(p/'cw_ytm_exact_blocks_2021.csv')
t=Transformer.from_crs(32650,2326,always_xy=True)
rows=[];cs=[]
for r in a.itertuples():
 x,y=np.meshgrid(180000+r.block_x*500+np.arange(5,500,10),2520000-r.block_y*500-np.arange(5,500,10))
 e,n=t.transform(x.ravel(),y.ravel());rows.append(np.floor((799997.5+9601*5-n)/5).astype(int));cs.append(np.floor((e-799997.5)/5).astype(int))
rows=np.array(rows);cs=np.array(cs);v=np.full(rows.shape,np.nan)
with zipfile.ZipFile(str(p/'Whole_HK_DTM_5m.zip')) as z:
 with z.open('Whole_HK_DTM_5m.asc') as f:
  for _ in range(6):next(f)
  for i,line in enumerate(f):
   if i>rows.max():break
   wh=np.where(rows==i)
   if len(wh[0]):
    vals=np.fromstring(line.decode(),sep=' ');v[wh]=vals[cs[wh]]
v[v==-9999]=np.nan
a['dtm_median_m_full_grid']=np.nanmedian(v,axis=1);a['dtm_p10_m_full_grid']=np.nanpercentile(v,10,axis=1);a['dtm_p90_m_full_grid']=np.nanpercentile(v,90,axis=1);a['dtm_valid_samples']=np.isfinite(v).sum(axis=1)
a.to_csv(p/'exact_blocks_terrain_diagnostic.csv',index=False)
f=a[(a.boundary_coverage_fraction==1)&a.zone.isin(['dense_built','mixed_built'])]
print(f.groupby(['district','zone']).dtm_median_m_full_grid.agg(['count','median','min','max']).to_string())
print(f[f.district.str.contains('central')][['block_id','zone','ndvi_mean','dtm_median_m_full_grid']].to_string(index=False))
print('zip sha256',hashlib.sha256(Path(str(p/'Whole_HK_DTM_5m.zip')).read_bytes()).hexdigest())
