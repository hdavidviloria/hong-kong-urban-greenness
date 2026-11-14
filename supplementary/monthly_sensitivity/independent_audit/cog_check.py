from pathlib import Path
import os,json
import numpy as np
import rasterio
from rasterio.vrt import WarpedVRT
from rasterio.transform import Affine
from rasterio.windows import Window
from rasterio.enums import Resampling
P=Path(__file__).resolve().parents[1]/'yau_tsim_mong_district';O=P.parent/'independent_audit';m=json.loads((P/'run_manifest.json').read_text());items=json.loads((P/'selected_items.json').read_text());land=np.load(P/'derived_arrays.npz')['land'];t=Affine(*m['grid']['transform']);rows=[]
env=dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_TIMEOUT='45',GDAL_HTTP_MAX_RETRY='2')
if os.environ.get('SSL_CERT_FILE'): env.update(CURL_CA_BUNDLE=os.environ['SSL_CERT_FILE'],GDAL_CURL_CA_BUNDLE=os.environ['SSL_CERT_FILE'])
for year in [2024,2025]:
 for f in [x for x in items if x['datetime'].startswith(str(year)) and 'T50QKK' in x['id']]:
  cache=np.load(P/'scene_cache'/(f['id']+'.npz'))['reflectance'];rr,cc=np.where(land&np.isfinite(cache).all(axis=0))
  if len(rr)>100:break
 assert len(rr)>100
 points=[(int(rr[k]),int(cc[k])) for k in [len(rr)//4,len(rr)//2,3*len(rr)//4]]
 values={}
 for band in ['scl','blue','green','red','nir']:
  with rasterio.Env(**env),rasterio.open(f['assets'][band]['href'],OVERVIEW_LEVEL='NONE') as src:
   with WarpedVRT(src,crs='EPSG:32650',transform=t,width=m['grid']['width'],height=m['grid']['height'],src_nodata=0,nodata=0,resampling=Resampling.nearest) as vrt:
    values[band]=[vrt.read(1,window=Window(max(0,c-4),max(0,r-4),8,8)) for r,c in points]
 for j,(r,c) in enumerate(points):
  r=max(0,r-4);c=max(0,c-4);good=~np.isin(values['scl'][j],[0,1,3,8,9,10,11])
  for i,band in enumerate(['blue','green','red','nir']):
   meta=f['assets'][band]['raster:bands'][0];raw=values[band][j];new=raw.astype('float32')*meta['scale']+meta['offset'];new[~good|(raw==meta['nodata'])]=np.nan;old=cache[i,r:r+8,c:c+8];ok=np.allclose(old,new,atol=1e-8,rtol=1e-7,equal_nan=True);finite=np.isfinite(old)&np.isfinite(new);rows.append(dict(scene=f['id'],year=year,band=band,row=r,col=c,pixels=int(new.size),finite_pixels=int(finite.sum()),max_abs_difference=float(np.max(np.abs(old[finite]-new[finite]))) if finite.any() else None,passed=bool(ok)))
result=dict(checks=len(rows),failed=sum(not x['passed'] for x in rows),window_size='8x8',scenes=2,method='Fresh HTTPS COG window reads of SCL and four optical bands; TLS verification retained; compare metadata-scaled and SCL-masked pixels to cached values.',results=rows);(O/'cog_checks.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(result['failed']))
