"""Supplementary native 10 m monthly/count pilot, not the original EE rerun.

Reads public Earth Search v1 sentinel-2-c1-l2a COGs. No remote writes, exports,
account authentication, or changes to the project's canonical outputs.
"""
from pathlib import Path
import os, json, csv, hashlib, warnings, argparse, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from shapely.geometry import shape
from scipy.optimize import linear_sum_assignment
from catalog import ROOT, FEATURES, NAMES, BOUNDARY, inventory

BANDS=['blue','green','red','nir']
MASKED_SCL=[0,1,3,8,9,10,11]
CA=os.environ.get('SSL_CERT_FILE')
ENV=dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_TIMEOUT='45',GDAL_HTTP_MAX_RETRY='2',CPL_VSIL_CURL_CACHE_SIZE=128000000)
if CA: ENV.update(CURL_CA_BUNDLE=CA,GDAL_CURL_CA_BUNDLE=CA)

def checksum(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def writecsv(path,rows):
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)

def grid(name):
    geom=transform_geom('EPSG:4326','EPSG:32650',FEATURES[name]['geometry'])
    x0,y0,x1,y1=shape(geom).bounds
    left=180000+np.floor((x0-180000)/10)*10
    top=2520000-np.floor((2520000-y1)/10)*10
    width=int(np.ceil((x1-left)/10));height=int(np.ceil((top-y0)/10))
    transform=Affine(10,0,left,0,-10,top)
    inside=geometry_mask([geom],out_shape=(height,width),transform=transform,invert=True)
    return transform,width,height,inside

def read_asset(href,transform,width,height):
    with rasterio.Env(**ENV):
        with rasterio.open(href,OVERVIEW_LEVEL='NONE') as src:
            with WarpedVRT(src,crs='EPSG:32650',transform=transform,width=width,height=height,src_nodata=0,nodata=0,resampling=Resampling.nearest) as vrt:
                return vrt.read(1)

def load_scene(args):
    f,transform,width,height,cache=args
    path=cache/(f['id']+'.npz')
    if path.exists():return f['id'],np.load(path)['reflectance']
    scl=read_asset(f['assets']['scl']['href'],transform,width,height)
    good=~np.isin(scl,MASKED_SCL)
    result=[]
    for band in BANDS:
        asset=f['assets'][band];metadata=asset['raster:bands'][0]
        # Collection 1 advertises unadjusted DN and explicit radiometric offset.
        assert metadata['scale']==0.0001 and metadata.get('offset',0)==-0.1
        raw=read_asset(asset['href'],transform,width,height)
        a=raw.astype('float32')*metadata['scale']+metadata.get('offset',0)
        a[~good | (raw==metadata.get('nodata',0))]=np.nan
        result.append(a)
    a=np.stack(result)
    np.savez_compressed(path,reflectance=a)
    print('READ',f['id'],flush=True)
    return f['id'],a

def composite(items,arrays):
    # Row chunks bound temporary memory when checking the larger districts.
    first=arrays[items[0]['id']]
    r=np.full(first.shape,np.nan,dtype='float32')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',RuntimeWarning)
        for row in range(0,first.shape[1],64):
            r[:,row:row+64]=np.nanmedian(np.stack([arrays[f['id']][:,row:row+64] for f in items]),axis=0)
    valid=np.isfinite(r).all(axis=0)&(r>=0).all(axis=0)&(r<=1).all(axis=0)&((r[2]+r[3])>0.02)
    out=np.full(valid.shape,np.nan,dtype='float32')
    out[valid]=(r[3,valid]-r[2,valid])/(r[3,valid]+r[2,valid])
    return out

def datecounts(items,arrays):
    bydate={}
    for f in items:
        date=f['properties']['datetime'][:10];a=arrays[f['id']]
        ok=np.isfinite(a).all(axis=0)
        if date not in bydate:bydate[date]=ok
        else:bydate[date]|=ok
    # Same-date overlapping tiles count only once, unlike tile-item counts.
    return np.sum(np.stack(list(bydate.values())),axis=0).astype('uint16')

def run(name,items):
    slug=name.lower().replace(' ','_');out=ROOT/slug;out.mkdir(exist_ok=True)
    cache=out/'scene_cache';cache.mkdir(exist_ok=True)
    transform,width,height,inside=grid(name)
    geom=shape(FEATURES[name]['geometry'])
    items=[f for f in items if shape(f['geometry']).intersects(geom) and f['properties']['eo:cloud_cover']<30]
    assert len({f['id'] for f in items})==len(items)
    selected=[dict(id=f['id'],datetime=f['properties']['datetime'],cloud=f['properties']['eo:cloud_cover'],baseline=f['properties']['s2:processing_baseline'],assets={b:f['assets'][b] for b in BANDS+['scl']}) for f in items]
    (out/'selected_items.json').write_text(json.dumps(selected,indent=2))
    world=np.zeros((height,width),dtype='uint8')
    for lon in [111,114]:
        if geom.bounds[0]<lon+3 and geom.bounds[2]>lon:
            href=f'https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N21E{lon}_Map.tif'
            tile=read_asset(href,transform,width,height);world[tile>0]=tile[tile>0]
    land=inside&(world>0)&(world!=80)
    print('GRID',name,width,height,'land',land.sum(),'items',len(items),flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        arrays=dict(pool.map(load_scene,[(f,transform,width,height,cache) for f in items]))
    imgs={};counts={};groups={};rows=[]
    for year in [2024,2025]:
        for month in [10,11,12]:
            sub=[f for f in items if f['properties']['datetime'].startswith(f'{year}-{month:02}')]
            assert sub
            key=f'{year}_{month}';groups[key]=sub
            imgs[key]=composite(sub,arrays);counts[key]=datecounts(sub,arrays)
        sub=[f for f in items if f['properties']['datetime'].startswith(str(year))]
        imgs[f'{year}_Q4']=composite(sub,arrays);counts[f'{year}_Q4']=datecounts(sub,arrays)
    common=land&np.logical_and.reduce([np.isfinite(imgs[f'{y}_{m}']) for y in [2024,2025] for m in [10,11,12]])
    # A valid monthly composite does not logically guarantee seasonal validity.
    # Fail instead of quietly reporting NaN or changing the advertised support.
    assert all(np.isfinite(imgs[f'{y}_Q4'][common]).all() for y in [2024,2025]), 'Q4 invalid on six-month common support'
    common3=common&np.logical_and.reduce([counts[f'{y}_{m}']>=3 for y in [2024,2025] for m in [10,11,12]])
    for year in [2024,2025]:
        for period in [10,11,12,'Q4']:
            key=f'{year}_{period}';a=imgs[key];valid=land&np.isfinite(a);c=counts[key]
            rows.append(dict(district=name,year=year,period=str(period),land_pixels=int(land.sum()),valid_pixels=int(valid.sum()),valid_fraction=float(valid.sum()/land.sum()),mean_ndvi_available=float(a[valid].mean(dtype='float64')),common_six_month_pixels=int(common.sum()),mean_ndvi_six_month_common=float(a[common].mean(dtype='float64')),common_min3_pixels=int(common3.sum()),mean_ndvi_common_min3=float(a[common3].mean(dtype='float64')) if common3.any() else None,clear_dates_mean=float(c[land].mean()),clear_dates_median=float(np.median(c[land])),clear_dates_p10=float(np.quantile(c[land],.1)),clear_dates_zero_fraction=float((c[land]==0).mean())))
    writecsv(out/'monthly_ndvi_and_clear_counts.csv',rows)
    balanced={2024:[],2025:[]};pairs=[]
    for month in [10,11,12]:
        dates={y:sorted({f['properties']['datetime'][:10] for f in groups[f'{y}_{month}']}) for y in [2024,2025]}
        cost=np.abs(np.array([int(x[-2:]) for x in dates[2024]])[:,None]-np.array([int(x[-2:]) for x in dates[2025]])[None,:])
        ii,jj=linear_sum_assignment(cost)
        for i,j in zip(ii,jj):pairs.append(dict(month=month,date2024=dates[2024][i],date2025=dates[2025][j],day_distance=int(cost[i,j])))
        for y,inds in [(2024,ii),(2025,jj)]:
            chosen={dates[y][k] for k in inds}
            balanced[y].extend([f for f in groups[f'{y}_{month}'] if f['properties']['datetime'][:10] in chosen])
    writecsv(out/'matched_acquisition_dates.csv',pairs)
    bimgs={y:composite(balanced[y],arrays) for y in [2024,2025]}
    bcommon=common&np.isfinite(bimgs[2024])&np.isfinite(bimgs[2025])
    comparisons=[]
    for label,mask in [('all_six_month_common',common),('common_min3_dates_every_month',common3),('balanced_shared_support',bcommon)]:
        if not mask.any():continue
        for method in ['seasonal_median_reflectance','equal_weight_monthly_ndvi','balanced_dates_seasonal_median']:
            if method=='balanced_dates_seasonal_median' and label!='balanced_shared_support':continue
            vals={}
            for y in [2024,2025]:
                a=imgs[f'{y}_Q4'] if method=='seasonal_median_reflectance' else (np.mean([imgs[f'{y}_{m}'] for m in [10,11,12]],axis=0) if method=='equal_weight_monthly_ndvi' else bimgs[y])
                vals[y]=float(a[mask].mean(dtype='float64'))
            comparisons.append(dict(district=name,support=label,method=method,pixels=int(mask.sum()),mean2024=vals[2024],mean2025=vals[2025],difference_2025_minus_2024=vals[2025]-vals[2024]))
    writecsv(out/'seasonal_sensitivity_comparisons.csv',comparisons)
    classrows=[]
    for code in sorted(np.unique(world[common])):
        mask=common&(world==code)
        for m in [10,11,12,'Q4']:
            a=float(imgs[f'2024_{m}'][mask].mean(dtype='float64'));b=float(imgs[f'2025_{m}'][mask].mean(dtype='float64'))
            classrows.append(dict(worldcover2021_class=int(code),period=str(m),pixels=int(mask.sum()),mean2024=a,mean2025=b,difference_2025_minus_2024=b-a))
    writecsv(out/'fixed2021_class_descriptive.csv',classrows)
    np.savez_compressed(out/'derived_arrays.npz',**imgs,**{'count_'+k:v for k,v in counts.items()},land=land,worldcover=world,common=common,common_min3=common3,balanced2024=bimgs[2024],balanced2025=bimgs[2025])
    manifest=dict(status='COMPLETED',district=name,collection='Earth Search v1 sentinel-2-c1-l2a',boundary_sha256=checksum(BOUNDARY),script_sha256=checksum(__file__),grid=dict(crs='EPSG:32650',transform=list(transform)[:6],width=width,height=height),scope='Supplementary 2024/2025 October-December monthly and observation-count sensitivity; not an exact original Earth Engine reproduction',scene_filter='eo:cloud_cover < 30',masked_scl=MASKED_SCL,reflectance='DN * 0.0001 - 0.1; explicit Collection 1 per-asset metadata; mask source DN zero',composite='Per-band median after SCL masking; all four composite reflectances within [0,1]; NDVI denominator >0.02',counts='Unique acquisition dates with SCL-unmasked, non-nodata values in all four bands at each pixel; overlapping tiles OR-combined per date',count_limit='Clear-count eligibility does not add a physical-range test to each single observation; physical-range validation is applied after compositing to match the original preprocessing order',common_support='Fixed 2021 WorldCover nonwater >0, district pixel centres, finite NDVI in all six monthly composites',balanced_dates='Within each month, minimum-total day-of-month distance assignment of the smaller date set to the larger; all tile items retained for chosen dates; not identical clear-pixel counts',storm_scope='No storm-specific attribution or before/after claim. Q4 follows Ragasa, with seasonality and weather confounding.',outputs={p.name:checksum(p) for p in out.glob('*.csv')})
    (out/'run_manifest.json').write_text(json.dumps(manifest,indent=2))
    print('RESULTS',json.dumps(comparisons,indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--district',choices=NAMES,default=NAMES[0]);a=p.parse_args()
    items=inventory();run(a.district,items)
