#!/usr/bin/env python3
"""Read-only descriptive summaries for the four-district analysis report.
Q1 slopes and year correlations use seven annual all-year-common land means.
No temporal independence assumption, p-values, or causal interpretation.
"""
from pathlib import Path
import json
import pandas as pd
from scipy.stats import spearmanr, pearsonr, linregress
ROOT=Path(__file__).resolve().parents[2]
R=ROOT/'district_analysis/results'
a=pd.read_csv(R/'q1_annual.csv')
q1=[]
for district,g in a.groupby('district',sort=False):
    g=g.sort_values('year'); x=g.year; y=g.ndvi_mean_all_year_common
    q1.append(dict(district=district,n_years=len(g),land_cells=int(g.all_year_common_land_pixels.iloc[0]),first_mean=y.iloc[0],last_mean=y.iloc[-1],endpoint_change=y.iloc[-1]-y.iloc[0],peak_year=int(g.loc[y.idxmax(),'year']),peak_mean=y.max(),slope_ndvi_per_year=linregress(x,y).slope,pearson_year_ndvi=pearsonr(x,y).statistic,spearman_year_ndvi=spearmanr(x,y).statistic))
pd.DataFrame(q1).to_csv(Path(__file__).parent/'q1_temporal_descriptive.csv',index=False)
s=pd.read_csv(R/'q3a_sensor_metrics.csv')
q3a=[]
for (district,index),g in s.groupby(['district','index'],sort=False):
    q3a.append(dict(district=district,index=index,n_years=len(g),paired_count_min=int(g.paired_pixels.min()),paired_count_max=int(g.paired_pixels.max()),r_min=g.correlation.min(),r_max=g.correlation.max(),bias_min=g.bias_S2_minus_L8.min(),bias_max=g.bias_S2_minus_L8.max(),rmse_min=g.rmse.min(),rmse_max=g.rmse.max(),mae_min=g.mae.min(),mae_max=g.mae.max()))
pd.DataFrame(q3a).to_csv(Path(__file__).parent/'q3a_annual_metric_ranges.csv',index=False)
t=pd.read_csv(R/'q2_threshold_sensitivity.csv')
threshold=[]
for district,g in t.groupby('district',sort=False):
    eligible=g[g.status.isin(['EXPLORATORY_CLUSTER_INTERVAL','DESCRIPTIVE_TOO_FEW_CLUSTERS'])]
    threshold.append(dict(district=district,total_definitions=len(g),eligible_contrasts=len(eligible),positive_eligible_contrasts=int((eligible.mixed_minus_dense>0).sum()),contrast_min=eligible.mixed_minus_dense.min() if len(eligible) else None,contrast_max=eligible.mixed_minus_dense.max() if len(eligible) else None,status_counts=g.status.value_counts().to_dict()))
payload=dict(q1=q1,q3a=q3a,q2_thresholds=threshold)
(Path(__file__).parent/'report_summary.json').write_text(json.dumps(payload,indent=2)+'\n')
print(json.dumps(payload,indent=2))
