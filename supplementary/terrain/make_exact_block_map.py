from pathlib import Path
import json,hashlib,sys

import numpy as np,pandas as pd,matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch
from matplotlib.colors import Normalize
from pyproj import Transformer
p=Path(__file__).parent
boundary=p/'boundaries_current.json'; expected='ab2123b5a48c2e39e29ce594a0c51590cf6081922ab2c5c14ff78338b788f760'
assert hashlib.sha256(boundary.read_bytes()).hexdigest()==expected
j=json.loads(boundary.read_text());g=next(f['geometry'] for f in j['features'] if f['properties']['District']=='Central and Western District')
t=Transformer.from_crs(4326,32650,always_xy=True); rings=[]
for ring in g['coordinates']:
 x,y=t.transform(*np.array(ring).T);rings.append((np.array(x)/1000,np.array(y)/1000))
a=pd.read_csv(p/'exact_blocks_terrain_diagnostic.csv');a=a[a.district=='central_western_district'].copy()
a['in_terrain_comparison']=(a.boundary_coverage_fraction==1)&a.zone.isin(['dense_built','mixed_built'])
assert a[a.in_terrain_comparison].groupby('zone').size().to_dict()=={'dense_built':10,'mixed_built':9}
assert (a.dtm_valid_samples==2500).all()
fig,axes=plt.subplots(1,3,figsize=(15,6.7)); colors={'dense_built':'#df7845','mixed_built':'#149879','excluded':'#ececec'}
for ax in axes:
 for x,y in rings:ax.plot(x,y,c='#333333',lw=1.0,zorder=5)
 ax.set_xlim(201.8,208.2);ax.set_ylim(2463.2,2468.3);ax.set_aspect('equal');ax.set_xlabel('UTM easting (km)');ax.tick_params(labelsize=8)
 ax.plot([202.1,203.1],[2467.9,2467.9],c='black',lw=3);ax.text(202.6,2468.02,'1 km',ha='center',fontsize=8)
 ax.annotate('Grid N',xy=(207.8,2468.0),xytext=(207.8,2467.5),ha='center',arrowprops=dict(arrowstyle='->'),fontsize=9)
axes[0].set_ylabel('UTM northing (km)')
for r in a.itertuples():
 x=(180000+r.block_x*500)/1000;y=(2520000-(r.block_y+1)*500)/1000
 for k,ax in enumerate(axes):
  if k==0:color=colors[r.zone]
  elif r.in_terrain_comparison:color=plt.cm.terrain(Normalize(0,450)(r.dtm_median_m_full_grid)) if k==1 else plt.cm.YlGn(Normalize(0,.9)(r.ndvi_mean))
  else:color='#f4f4f4'
  hatch='////' if r.zone=='mixed_built' and not r.in_terrain_comparison else None
  ax.add_patch(Rectangle((x,y),.5,.5,facecolor=color,edgecolor='#777',lw=.4,hatch=hatch,zorder=2))
 for label,bid in [('D1','central_western_district|49|105'),('D2','central_western_district|50|105'),('M','central_western_district|53|110')]:
  if r.block_id==bid:
   for ax in axes:ax.text(x+.25,y+.25,label,ha='center',va='center',fontsize=8,fontweight='bold',bbox=dict(facecolor='white',alpha=.85,edgecolor='none',pad=1),zorder=10)
axes[0].set_title('A. Exact Q2 block classification',fontsize=12)
axes[1].set_title('B. Historical median DTM height',fontsize=12)
axes[2].set_title('C. 2021 seasonal NDVI',fontsize=12)
axes[0].legend(handles=[Patch(color=colors['dense_built'],label='Dense-built'),Patch(color=colors['mixed_built'],label='Mixed-built'),Patch(facecolor='white',edgecolor='#777',hatch='////',label='Partial boundary: omitted from B/C'),Patch(color='#ececec',label='Other eligible blocks')],loc='lower left',fontsize=7,framealpha=.95)
for ax,cmap,norm,label in [(axes[1],'terrain',Normalize(0,450),'DTM height (m)'),(axes[2],'YlGn',Normalize(0,.9),'NDVI')]:
 cb=fig.colorbar(plt.cm.ScalarMappable(norm=norm,cmap=cmap),ax=ax,fraction=.045,pad=.02,shrink=.7);cb.set_label(label,fontsize=9);cb.ax.tick_params(labelsize=8)
fig.suptitle('Central & Western: the dense–mixed comparison also separates landscape settings',fontsize=16,y=.98)
fig.text(.035,.125,'B/C retain all 10 dense and 9 of 12 mixed blocks fully inside the district; 3 partial mixed blocks are hatched. Other blocks are grey.',fontsize=9)
fig.text(.035,.093,'Examples D1/D2 are equally close to the dense group’s median height; M is the mixed median. Selection is by height, not maximum NDVI contrast.',fontsize=9)
fig.text(.035,.061,'DTM: Lands Department / HKSAR Government via DATA.GOV.HK, 2014/15 aerial photography; includes some non-ground surfaces. No causal attribution.',fontsize=8.5)
fig.text(.035,.029,'Land-focused extent; northern waters cropped. HAD boundary matches project hash. EPSG:32650. Derived project NDVI / built fractions; not label validation.',fontsize=8.5)
fig.subplots_adjust(left=.055,right=.965,bottom=.19,top=.87,wspace=.29)
fig.savefig(p/'cw_exact_block_map.png',dpi=200);fig.savefig(p/'cw_exact_block_map.pdf')
a.to_csv(p/'cw_terrain_map_audit.csv',index=False)
print('Saved figures and audit; verified boundary hash, group counts, sample coverage.')
