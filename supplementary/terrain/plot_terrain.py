import pandas as pd,matplotlib.pyplot as plt
from pathlib import Path
p=str(Path(__file__).resolve().parent)+'/';a=pd.read_csv(p+'exact_blocks_terrain_diagnostic.csv');a=a[(a.boundary_coverage_fraction==1)&a.zone.isin(['dense_built','mixed_built'])&a.district.str.contains('central')]
fig,ax=plt.subplots(figsize=(9,5.8))
for z,c in [('dense_built','#e57d49'),('mixed_built','#169879')]:
 f=a[a.zone==z];ax.scatter(f.dtm_median_m_full_grid,f.ndvi_mean,label=f'{z.replace("_"," ")} (n={len(f)})',color=c,s=55,edgecolors='white')
ax.set(xlabel='Median sampled DTM height within block (m)',ylabel='2021 seasonal mean NDVI',title='C&W: built-cover classes also separate by terrain');ax.legend();ax.spines[['top','right']].set_visible(False)
fig.text(.03,.055,'Exploratory: fully contained 500m blocks only; historical DTM, not causal evidence.',fontsize=8)
fig.text(.03,.025,'Derived from Lands Department / HKSAR Government DTM, via DATA.GOV.HK (2014/15 imagery), and project results.',fontsize=8)
fig.tight_layout(rect=(0,.09,1,1));fig.savefig(p+'cw_terrain_diagnostic.png',dpi=180)
