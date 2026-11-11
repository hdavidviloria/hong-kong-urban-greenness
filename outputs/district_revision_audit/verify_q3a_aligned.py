"""Independent Q3A raster audit: direct grid-centre lookup, no pipeline imports."""
from pathlib import Path
import json,numpy as np,pandas as pd,rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom
P=Path(__file__).resolve().parents[2];out=Path(__file__).parent;target=P/'district_analysis/results'
cfg=json.load(open(P/'district_analysis/design.json'));source=json.load(open(P/'outputs/01_scope/source_hksar_18_district_boundary.json'));geoms={x['properties']['District']:x['geometry'] for x in source['features']};m=json.load(open(target/'input_manifest.json'));saved=pd.read_csv(target/'q3a_sensor_metrics.csv');checks=[]
def locate(d,suffix):
 suffixes=[suffix,suffix.replace('WorldCover_2021','WorldCover2021').replace('aligned_30m','aligned30m')];row=next(r for r in m if r['district']==d and any(r['file'].endswith(z) for z in suffixes));return P/('district_analysis/data' if row['source']=='new_earth_engine_download' else 'phase2_analysis/work/rasters')/row['file']
for d,spec in cfg['districts'].items():
 geom=geoms[spec['official_name']]
 with rasterio.open(locate(d,'WorldCover_2021_10m.tif')) as wcsrc:
  w=wcsrc.read(1);wt=wcsrc.transform;good=np.isin(w,[10,20,30,40,50,60,70,80,90,95,100]);inside=rasterize([(transform_geom('EPSG:4326',wcsrc.crs,geom),1)],out_shape=w.shape,transform=wt,fill=0).astype(bool);w=np.where(good&inside,w,0)
 for year in cfg['years']:
  with rasterio.open(locate(d,f'{year}_S2_L8_aligned_30m.tif')) as s:
   t=s.transform;a=s.read(masked=True).filled(np.nan).astype(float)
   assert s.crs.to_epsg()==32650 and t.a==30 and t.e==-30 and t.b==t.d==0 and (t.c-180000)%30==0 and (2520000-t.f)%30==0
   mask=rasterize([(transform_geom('EPSG:4326',s.crs,geom),1)],out_shape=s.shape,transform=t,fill=0).astype(bool)
   rr,cc=np.indices(s.shape);x=t.c+(cc+.5)*30;y=t.f-(rr+.5)*30;wc_col=np.floor((x-wt.c)/10).astype(int);wc_row=np.floor((wt.f-y)/10).astype(int);inr=(wc_row>=0)&(wc_row<w.shape[0])&(wc_col>=0)&(wc_col<w.shape[1]);labels=np.zeros(s.shape)
   labels[inr]=w[wc_row[inr],wc_col[inr]];valid=mask&np.isin(labels,[10,20,30,40,50,60,70,90,95,100])&np.isfinite(a).all(axis=0)
   for j,index in enumerate(['NDVI','SAVI','EVI','GREEN_RED_RATIO']):
    u=a[j][valid];v=a[j+4][valid];du=u-u.mean();dv=v-v.mean();delta=u-v
    values={'paired_pixels':len(u),'correlation':float(np.sum(du*dv)/np.sqrt(np.sum(du**2)*np.sum(dv**2))),'mean_S2':u.mean(),'mean_L8':v.mean(),'bias_S2_minus_L8':delta.mean(),'rmse':np.sqrt((delta**2).mean()),'mae':np.abs(delta).mean()}
    row=saved[(saved.district==d)&(saved.year==year)&(saved['index']==index)].iloc[0]
    for name,value in values.items():checks.append({'district':d,'year':year,'index':index,'metric':name,'recomputed':value,'saved':row[name],'abs_error':abs(value-row[name]),'pass':bool(abs(value-row[name])<1e-12)})
pd.DataFrame(checks).to_csv(out/'q3a_raster_checks.csv',index=False);summary={'status':'PASS' if all(r['pass'] for r in checks) else 'FAIL','aligned_rasters':28,'metric_rows':112,'checks':len(checks),'failed':sum(not r['pass'] for r in checks),'max_abs_error':max(r['abs_error'] for r in checks),'mask_method':'Direct nearest WorldCover cell from 30 m pixel centre; independently rasterized official boundary; nonwater and all eight finite bands'};(out/'q3a_raster_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
raise SystemExit(0 if summary['failed'] == 0 else 1)
