#!/usr/bin/env python3
"""Independent CSV-only verification; imports no implementation code."""
from pathlib import Path
import json, hashlib
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, rankdata
from scipy.spatial.distance import cdist
ROOT=Path(__file__).resolve().parents[3]
D=ROOT/'district_analysis/results'; OUT=Path(__file__).resolve().parent
checks=[]
def ck(name, actual, expected, tol=1e-10):
    ok=bool(np.isclose(actual,expected,atol=tol,rtol=tol,equal_nan=True)) if isinstance(expected,(int,float,np.number)) else actual==expected
    checks.append(dict(check=name,actual=actual,expected=expected,pass_check=ok))
def ba(y,p):
    if len(set(y))<2:return np.nan
    return (p[y==1].mean()+(~p[y==0]).mean())/2

def auc(y,s):
    if len(set(y))<2:return np.nan
    return mannwhitneyu(s[y==1],s[y==0],alternative='two-sided',method='asymptotic').statistic/(sum(y==1)*sum(y==0))

def opt(y,s):
    u=np.unique(s); cuts=np.r_[np.nextafter(u.min(),-np.inf),u,np.nextafter(u.max(),np.inf)]
    v=np.array([ba(y,s>=c) for c in cuts]); ties=np.flatnonzero(np.abs(v-v.max())<=1e-12)
    return cuts[ties[(len(ties)-1)//2]],v.max()

def q2(f,reps):
    f=f[f.zone.isin(['dense_built','mixed_built'])&f.ndvi_mean.notna()]
    a=f[f.zone=='dense_built'];b=f[f.zone=='mixed_built']; keys=sorted(f.cluster_2km.unique())
    r=dict(dense_n=len(a),mixed_n=len(b),cluster_n=len(keys),dense_mean=a.ndvi_mean.mean(),mixed_mean=b.ndvi_mean.mean(),mixed_minus_dense=b.ndvi_mean.mean()-a.ndvi_mean.mean(),ci_low=np.nan,ci_high=np.nan,bootstrap_valid_replicates=0,status='INSUFFICIENT_GROUP_BLOCKS')
    if min(len(a),len(b))<5:return r
    if len(keys)<5:r['status']='DESCRIPTIVE_TOO_FEW_CLUSTERS';return r
    rng=np.random.default_rng(9083);v=[]
    # Independent multinomial-weight formulation, preserving paired cluster draws.
    sums=np.array([[f.loc[(f.cluster_2km==k)&(f.zone==z),'ndvi_mean'].sum() for z in ['dense_built','mixed_built']] for k in keys])
    counts=np.array([[sum((f.cluster_2km==k)&(f.zone==z)) for z in ['dense_built','mixed_built']] for k in keys])
    for _ in range(reps):
        weights=np.bincount(rng.integers(len(keys),size=len(keys)),minlength=len(keys)); den=weights@counts
        if min(den)>0:
            means=(weights@sums)/den;v.append(means[1]-means[0])
    r['bootstrap_valid_replicates']=len(v)
    if len(v)>=.8*reps:r['ci_low'],r['ci_high']=np.quantile(v,[.025,.975]);r['status']='EXPLORATORY_CLUSTER_INTERVAL'
    else:r['status']='INSUFFICIENT_BOOTSTRAP_REPLICATES'
    return r

def main():
    manifest=json.loads((D/'run_manifest.json').read_text());reps=manifest['bootstrap_replicates']; ck('four_districts',len(manifest['districts_run']),4); ck('bootstrap_replicates',reps,2000)
    q1=pd.read_csv(D/'q1_annual.csv'); ends=pd.read_csv(D/'q1_endpoints.csv')
    for _, r in ends.iterrows():
        f=q1[q1.district==r.district].set_index('year');first=f.loc[r.first_year];last=f.loc[r.last_year]
        ck(f'Q1/{r.district}/common_support_endpoint_arithmetic',r.mean_change_all_year_common,last.ndvi_mean_all_year_common-first.ndvi_mean_all_year_common)
        ck(f'Q1/{r.district}/constant_common_count',f.all_year_common_land_pixels.nunique(),1)
        ck(f'Q1/{r.district}/common_count_le_endpoint',bool(first.all_year_common_land_pixels<=r.common_endpoint_land_pixels),True)
        ck(f'Q1/{r.district}/endpoint_count_le_valid_endpoints',bool(r.common_endpoint_land_pixels<=min(first.valid_land_pixels,last.valid_land_pixels)),True)
    for _, r in q1.iterrows():
        ck(f'Q1/{r.district}/{r.year}/coverage_arithmetic',r.land_coverage_fraction,r.valid_land_pixels/r.fixed_2021_land_pixels)
    by=pd.read_csv(D/'q2_block_years.csv');audit=pd.read_csv(D/'q2_block_audit.csv');contrasts=pd.read_csv(D/'q2_contrasts.csv')
    for _,r in contrasts.iterrows():
        f=by[(by.district==r.district)&(by.year==r.year)]
        for k,v in q2(f,reps).items():ck(f'Q2/{r.district}/{r.year}/{k}',r[k],v)
    for _,r in pd.read_csv(D/'q2_continuous_2021.csv').iterrows():
        f=audit[audit.district==r.district].merge(by[(by.district==r.district)&(by.year==2021)][['block_id','ndvi_mean']],on='block_id')
        f=f[(f.boundary_coverage_fraction>=.5)&(f.water_fraction<=.1)&f.ndvi_mean.notna()]
        corr=np.corrcoef(rankdata(f.built_fraction),rankdata(f.ndvi_mean))[0,1]
        ck(f'continuous/{r.district}/rho',r.spearman_built_ndvi,corr);ck(f'continuous/{r.district}/n',r.n_blocks,len(f))
    for _,r in pd.read_csv(D/'q2_threshold_sensitivity.csv').iterrows():
        f=audit[audit.district==r.district].merge(by[(by.district==r.district)&(by.year==2021)][['block_id','ndvi_mean']],on='block_id')
        valid=(f.boundary_coverage_fraction>=.5)&(f.water_fraction<=.1)
        f['zone']=np.select([valid&(f.built_fraction>=r.dense_cutoff),valid&f.built_fraction.between(r.mixed_low,r.mixed_high)],['dense_built','mixed_built'],default='excluded')
        for k,v in q2(f,reps).items():ck(f'Q2sensitivity/{r.district}/{r.dense_cutoff}/{r.mixed_low}/{k}',r[k],v)
    s=pd.read_csv(D/'q3b_samples.csv'); metrics=pd.read_csv(D/'q3b_metrics.csv');paired=pd.read_csv(D/'q3b_paired_auc.csv');sens=pd.read_csv(D/'q3b_sensitivity.csv');indices=['NDVI','SAVI','EVI','GREEN_RED_RATIO'];distrows=[]
    ck('sample_duplicate_coordinates',s.duplicated(['utm_x','utm_y']).sum(),0);ck('sample_duplicate_class_block',s.duplicated(['block_500m','worldcover_class']).sum(),0)
    ck('train_test_clusters_overlap',len(set(s[s.split=='train'].superblock_2km)&set(s[s.split=='test'].superblock_2km)),0)
    expected=['test' if int(hashlib.sha256(f'9083|{int(x)}|{int(y)}'.encode()).hexdigest()[:8],16)%10<3 else 'train' for x,y in zip(s.sx,s.sy)]
    ck('coordinate_hash_split_mismatch',sum(s.split!=expected),0)
    ck('500m_block_x_mismatch',sum(s.bx!=np.floor((s.utm_x-180000)/500)),0);ck('500m_block_y_mismatch',sum(s.by!=np.floor((2520000-s.utm_y)/500)),0)
    ck('2km_block_x_mismatch',sum(s.sx!=np.floor((s.utm_x-180000)/2000)),0);ck('2km_block_y_mismatch',sum(s.sy!=np.floor((2520000-s.utm_y)/2000)),0)
    for name,classes in [('grassland_vs_built',[30,50]),('tree_or_grass_vs_built',[10,30,50])]:
        f=s[s.worldcover_class.isin(classes)].copy();f['label']=(f.worldcover_class!=50).astype(int)
        tr=f[f.split=='train'];te=f[f.split=='test']; y=te.label.to_numpy();ty=tr.label.to_numpy(); scores=te[indices].to_numpy()
        distances=cdist(te[['utm_x','utm_y']],tr[['utm_x','utm_y']]).min(axis=1)
        for k,d in zip(te.sample_id,distances):distrows.append(dict(scenario=name,sample_id=k,nearest_training_m=d))
        clusters=te.superblock_2km.unique(); positions=[np.where(te.superblock_2km==c)[0] for c in clusters];rng=np.random.default_rng(9083);boot=[]
        for _ in range(reps):
            chosen=rng.integers(len(clusters),size=len(clusters));ix=np.concatenate([positions[c] for c in chosen])
            if len(set(y[ix]))==2:boot.append([auc(y[ix],scores[ix,j]) for j in range(4)])
        boot=np.asarray(boot)
        for j,index in enumerate(indices):
            r=metrics[(metrics.scenario==name)&(metrics['index']==index)].iloc[0];cut,tba=opt(ty,tr[index].to_numpy());av=auc(y,scores[:,j]);lo,hi=np.quantile(boot[:,j],[.025,.975])
            expect=dict(train_n=len(tr),test_n=len(te),train_clusters=tr.superblock_2km.nunique(),test_clusters=len(clusters),train_positive_n=sum(ty),test_positive_n=sum(y),test_auc=av,auc_ci_low=lo,auc_ci_high=hi,bootstrap_valid_replicates=len(boot),threshold=cut,train_balanced_accuracy=tba,test_balanced_accuracy=ba(y,scores[:,j]>=cut))
            for k,v in expect.items():ck(f'Q3B/{name}/{index}/{k}',r[k],v)
            for k in range(j):
                r=paired[(paired.scenario==name)&(paired.index_a==index)&(paired.index_b==indices[k])].iloc[0];lo,hi=np.quantile(boot[:,j]-boot[:,k],[.025,.975])
                for key,value in dict(auc_a_minus_b=av-auc(y,scores[:,k]),ci_low=lo,ci_high=hi,valid_replicates=len(boot)).items():ck(f'paired/{name}/{index}/{indices[k]}/{key}',r[key],value)
            for _,r in sens[(sens.scenario==name)&(sens['index']==index)].iterrows():
                tag=str(r.buffer_m);c=cut
                if tag=='district_only':part=te[te.district==r.district]
                elif tag=='EVI_minus1_to1':
                    part=te[te.EVI.between(-1,1)];rt=tr[tr.EVI.between(-1,1)];c,_=opt(rt.label.to_numpy(),rt.EVI.to_numpy())
                else:part=te[distances>=float(tag)]
                py=part.label.to_numpy();ps=part[index].to_numpy()
                expected=dict(test_n=len(part),positive_n=sum(py),negative_n=sum(py==0),test_auc=auc(py,ps),test_balanced_accuracy=ba(py,ps>=c),threshold_used=c)
                if pd.notna(r.get('test_clusters',np.nan)):expected['test_clusters']=part.superblock_2km.nunique()
                for k,v in expected.items():ck(f'sensitivity/{name}/{index}/{tag}/{r.get("district","")}/{k}',r[k],v)
    pd.DataFrame(distrows).to_csv(OUT/'independent_nearest_training_distances.csv',index=False)
    result=pd.DataFrame(checks);result.to_csv(OUT/'statistical_checks.csv',index=False)
    summary=dict(status='PASS' if result.pass_check.all() else 'FAIL',checks=len(result),failed=int((~result.pass_check).sum()),source_manifest_sha256=hashlib.sha256((D/'run_manifest.json').read_bytes()).hexdigest(),limitations=['CSV recomputation validates statistical aggregation, not underlying raster extraction or reference-label truth.','WorldCover is a provisional satellite-derived label source; bootstrap intervals are exploratory and conditional on sampling/split.'],input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in D.glob('*.csv')})
    summary['q1_check_count']=sum(v['check'].startswith('Q1/') for v in checks)
    summary['current_code_matches_manifest']=manifest['code_sha256']==hashlib.sha256((ROOT/'district_analysis/run_analysis.py').read_bytes()).hexdigest()
    (OUT/'statistical_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2));print(result[~result.pass_check].to_string(index=False))
    raise SystemExit(0 if result.pass_check.all() else 1)
if __name__=='__main__':main()
