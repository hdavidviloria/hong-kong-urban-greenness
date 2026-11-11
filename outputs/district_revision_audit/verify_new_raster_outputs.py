"""Independent raster/CSV audit for revised district outputs; never imports pipeline."""
import json,csv,hashlib,sys
from pathlib import Path
import numpy as np,pandas as pd,rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from scipy.ndimage import minimum_filter,maximum_filter
P=Path(__file__).resolve().parents[2]
O=Path(__file__).parent; target=Path(sys.argv[1]) if len(sys.argv)>1 else P/'district_analysis/results'
D=json.load(open(P/'district_analysis/design.json'));source=json.load(open(P/'outputs/01_scope/source_hksar_18_district_boundary.json'))
geoms={f['properties']['District']:f['geometry'] for f in source['features']}
manifest=json.load(open(target/'input_manifest.json'));bounds=json.load(open(target/'district_boundaries.geojson'))
q2=pd.read_csv(target/'q2_block_audit.csv');byr=pd.read_csv(target/'q2_block_years.csv');samples=pd.read_csv(target/'q3b_samples.csv');annual=pd.read_csv(target/'q1_annual.csv');run=json.load(open(target/'run_manifest.json'));result={'output_directory':str(target),'districts':{},'manifest_mismatches':[],'pipeline_code_sha_matches':hashlib.sha256((P/'district_analysis/run_analysis.py').read_bytes()).hexdigest()==run['code_sha256'],'boundary_source_sha_matches':hashlib.sha256((P/'outputs/01_scope/source_hksar_18_district_boundary.json').read_bytes()).hexdigest()==run['boundary_sha256'],'design_matches_run_manifest':D==run['design']}
def file_for(district,suffix):
 alternates=[suffix,suffix.replace('WorldCover_2021','WorldCover2021').replace('S2_10m','S2_native10m')]
 rows=[r for r in manifest if r['district']==district and any(r['file'].endswith(z) for z in alternates)]
 if len(rows)!=1:raise ValueError((district,suffix,len(rows)))
 r=rows[0];path=P/('district_analysis/data' if r['source']=='new_earth_engine_download' else 'phase2_analysis/work/rasters')/r['file'];return path
for row in manifest:
 path=P/('district_analysis/data' if row['source']=='new_earth_engine_download' else 'phase2_analysis/work/rasters')/row['file']
 if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:result['manifest_mismatches'].append(row['file'])
for district in q2.district.unique():
 geom=geoms[D['districts'][district]['official_name']];bound=next(f for f in bounds['features'] if f['properties']['district']==district)
 wp=file_for(district,'WorldCover_2021_10m.tif')
 with rasterio.open(wp) as w:
  wc=w.read(1);t=w.transform;shape=wc.shape
  inside=rasterize([(transform_geom('EPSG:4326',w.crs,geom),1)],out_shape=shape,transform=t,fill=0).astype(bool)
  good=inside&np.isin(wc,[10,20,30,40,50,60,70,80,90,95,100]);land=good&(wc!=80)
  rr,cc=np.indices(shape);x=t.c+(cc+.5)*t.a;y=t.f+(rr+.5)*t.e;bx=np.floor((x-180000)/500).astype(int);by=np.floor((2520000-y)/500).astype(int)
  sub=q2[q2.district==district];checks={'boundary_matches_official_geometry':bound['geometry']==geom,'n_audit_blocks':len(sub),'native_grid_mismatches':[],'native_band_name_mismatches':[],'q2_block_count_mismatches':[],'q2_mean_count_mismatches':[],'annual_mean_mismatches':[],'q3b_mismatches':[],'q3b_formula_max_abs_errors':{},'n_q3b_samples':int((samples.district==district).sum())}
  masks={}
  for row in sub.itertuples():
   cols=np.flatnonzero(bx[0,:]==row.block_x);rows=np.flatnonzero(by[:,0]==row.block_y);sl=np.ix_(rows,cols);m=good[sl];ww=wc[sl];n=int(m.sum());b=int(((ww==50)&m).sum());water=int(((ww==80)&m).sum());masks[row.block_id]=(sl,land[sl])
   if (n,b,water)!=(row.valid_wc_pixels,row.built_pixels,row.water_pixels):checks['q2_block_count_mismatches'].append(row.block_id)
   expected='excluded' if n/2500<.5 or water/n>.1 else ('dense_built' if b/n>=.6 else ('mixed_built' if .1<=b/n<=.3 else 'excluded'))
   if row.zone!=expected:checks['q2_block_count_mismatches'].append('ZONE:'+row.block_id)
  for year in D['years']:
   fp=file_for(district,f'{year}_S2_10m.tif')
   with rasterio.open(fp) as s:
    if s.shape!=shape or s.crs!=w.crs or any(getattr(s.transform,k)!=getattr(t,k) for k in ['a','b','c','d','e','f']):checks['native_grid_mismatches'].append(year)
    if s.descriptions!=tuple('S2_'+n for n in ['BLUE','GREEN','RED','NIR','NDVI','SAVI','EVI','GREEN_RED_RATIO']):checks['native_band_name_mismatches'].append(year)
    ndvi=s.read(5,masked=True).filled(np.nan).astype(float);valid=land&np.isfinite(ndvi)&(ndvi>=-1)&(ndvi<=1)
    a=annual[(annual.district==district)&(annual.year==year)].iloc[0]
    if abs(float(ndvi[valid].mean())-a.ndvi_mean)>1e-12 or valid.sum()!=a.valid_land_pixels:checks['annual_mean_mismatches'].append(year)
    for row in byr[(byr.district==district)&(byr.year==year)].itertuples():
     sl,m=masks[row.block_id];local=ndvi[sl];keep=m&valid[sl];n=int(keep.sum());den=int(m.sum());expected=float(local[keep].mean()) if n and n/den>=.7 else np.nan
     mismatch=not ((np.isnan(expected) and pd.isna(row.ndvi_mean)) or abs(expected-row.ndvi_mean)<1e-12)
     if n!=row.valid_pixels or den!=row.eligible_land_pixels or mismatch:checks['q2_mean_count_mismatches'].append({'block_id':row.block_id,'year':year})
    if year==2021:
     arr=s.read(masked=True).filled(np.nan).astype(float);safe=np.where(good,wc,0).astype('uint8');pure=(minimum_filter(safe,3,mode='constant',cval=0)==safe)&(maximum_filter(safe,3,mode='constant',cval=0)==safe)
     for row in samples[samples.district==district].itertuples():
      r,c=row.raster_row,row.raster_col
      if wc[r,c]!=row.worldcover_class or not pure[r,c] or not inside[r,c]:checks['q3b_mismatches'].append(row.sample_id+':label/purity/inside')
      if abs(x[r,c]-row.utm_x)>1e-8 or abs(y[r,c]-row.utm_y)>1e-8:checks['q3b_mismatches'].append(row.sample_id+':coordinate')
      if not np.isfinite(arr[4:8,r,c]).all() or any(not np.isfinite(getattr(row,n)) or abs(getattr(row,n)-arr[j+4,r,c])>1e-10 for j,n in enumerate(['NDVI','SAVI','EVI','GREEN_RED_RATIO'])):checks['q3b_mismatches'].append(row.sample_id+':index')
     blue,green,red,nir=arr[:4]
     formulas=[(nir-red)/(nir+red),1.5*(nir-red)/(nir+red+.5),2.5*(nir-red)/(nir+6*red-7.5*blue+1),green/red]
     for j,n in enumerate(['NDVI','SAVI','EVI','GREEN_RED_RATIO']):checks['q3b_formula_max_abs_errors'][n]=float(np.nanmax(np.abs(formulas[j]-arr[j+4])))
  result['districts'][district]=checks
failures = len(result['manifest_mismatches'])
failures += sum(not result[k] for k in ['pipeline_code_sha_matches', 'boundary_source_sha_matches', 'design_matches_run_manifest'])
for district_checks in result['districts'].values():
 failures += not district_checks['boundary_matches_official_geometry']
 failures += sum(len(v) for k, v in district_checks.items() if k.endswith('_mismatches'))
 failures += sum(v > 1e-5 for v in district_checks['q3b_formula_max_abs_errors'].values())
result['status'] = 'PASS' if failures == 0 else 'FAIL'
result['failure_count'] = int(failures)
result['pipeline_code_sha256'] = hashlib.sha256((P/'district_analysis/run_analysis.py').read_bytes()).hexdigest()
result['source_manifest_sha256'] = hashlib.sha256((target/'run_manifest.json').read_bytes()).hexdigest()
O.mkdir(exist_ok=True);outfile=O/('final_raster_checks.json' if target.name=='results' else 'pilot_raster_checks.json');outfile.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
raise SystemExit(0 if failures == 0 else 1)
