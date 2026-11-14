"""Consolidate the completed supplementary pilot, without altering original results."""
from pathlib import Path
import json,hashlib
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
folders=['central_and_western_district','yau_tsim_mong_district','sha_tin_district','yuen_long_district']
short=['Central & Western','Yau Tsim Mong','Sha Tin','Yuen Long']
tables=[];sens=[];brief=[];compat=[]
original=pd.read_csv(ROOT/'original_q1_annual.csv')
for slug,label in zip(folders,short):
    path=ROOT/slug
    assert json.loads((path/'run_manifest.json').read_text())['status']=='COMPLETED'
    d=pd.read_csv(path/'monthly_ndvi_and_clear_counts.csv',dtype={'period':str});tables.append(d)
    s=pd.read_csv(path/'seasonal_sensitivity_comparisons.csv');sens.append(s)
    x=d.set_index(['year','period'])
    r=dict(district=label,land_pixels=int(d.land_pixels.iloc[0]),six_month_common_pixels=int(d.common_six_month_pixels.iloc[0]),common_fraction=float(d.common_six_month_pixels.iloc[0]/d.land_pixels.iloc[0]),min3_common_pixels=int(d.common_min3_pixels.iloc[0]))
    for m in ['10','11','12']:
        r['change_'+m]=x.loc[(2025,m),'mean_ndvi_six_month_common']-x.loc[(2024,m),'mean_ndvi_six_month_common']
        r['clear_dates_2024_'+m]=x.loc[(2024,m),'clear_dates_mean'];r['clear_dates_2025_'+m]=x.loc[(2025,m),'clear_dates_mean']
    for method in ['seasonal_median_reflectance','equal_weight_monthly_ndvi','balanced_dates_seasonal_median']:
        ss=s[s.method.eq(method)]
        ss=ss[ss.support.eq('balanced_shared_support')]
        r[method+'_change']=float(ss.difference_2025_minus_2024.iloc[0]);r[method+'_pixels']=int(ss.pixels.iloc[0])
    brief.append(r)
    oslug='central_western_district' if slug=='central_and_western_district' else slug
    for year in [2024,2025]:
        old=original[(original.district==oslug)&(original.year==year)].iloc[0]
        new=x.loc[(year,'Q4')]
        compat.append(dict(district=label,year=year,original_annual_available_mean=old.ndvi_mean,pilot_annual_available_mean=new.mean_ndvi_available,pilot_minus_original=new.mean_ndvi_available-old.ndvi_mean,original_fixed_land_pixels=old.fixed_2021_land_pixels,pilot_fixed_land_pixels=new.land_pixels))
pd.concat(tables).to_csv(ROOT/'all_monthly_ndvi_and_clear_counts.csv',index=False)
pd.concat(sens).to_csv(ROOT/'all_seasonal_sensitivities.csv',index=False)
b=pd.DataFrame(brief);b.to_csv(ROOT/'district_summary.csv',index=False)
pd.DataFrame(compat).to_csv(ROOT/'original_annual_comparison.csv',index=False)
plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(figsize=(11,6))
colors=['#247A74','#6283B8','#B06C44','#8563A6']
for i,(label,c) in enumerate(zip(short,colors)):
    ax.plot([0,1,2],[brief[i]['change_'+m] for m in ['10','11','12']],'-o',label=label,color=c,lw=2.2)
ax.axhline(0,color='#444',lw=.8);ax.set_xticks([0,1,2],['October','November','December'])
ax.set_ylabel('Mean NDVI difference, 2025 minus 2024')
ax.set_title('Monthly comparison exposes a pronounced November signal',loc='left',fontweight='bold',pad=18)
ax.grid(axis='y',color='#e5e5e5');ax.legend(loc='lower left',frameon=False,ncol=2)
fig.text(.08,.025,'Supplementary Sentinel-2 Collection 1 diagnostic. Same six-month-valid land pixels within each district.\nYuen Long common support is only 38.8% of fixed land. No causal interpretation or confidence intervals.',fontsize=9,color='#444')
fig.subplots_adjust(left=.10,right=.97,top=.87,bottom=.18)
fig.savefig(ROOT/'monthly_ndvi_change_diagnostic.png',dpi=180)
print(b.to_string(index=False))
