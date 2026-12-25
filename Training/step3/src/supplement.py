"""公开导出与目录核对，逐箱稳健幅差，额外候选与证据联系。"""
import argparse,hashlib
from pathlib import Path
import pandas as pd,numpy as np
ap=argparse.ArgumentParser();ap.add_argument('--repo',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
a=ap.parse_args();D=a.out/'results';S=a.repo/'Training/step2'
def save(f,t):pd.DataFrame(t).to_csv(D/(f+'.csv'),index=False,encoding='utf-8-sig',float_format='%.12g',lineterminator='\n')
def read(k):return pd.read_csv(D/(k+'.csv'),low_memory=False)
r=read('runs');g=pd.read_csv(S/'survey/x04_curves.csv').groupby('run_id')
rr=pd.read_csv(S/'survey/x04_runs.csv')
ans=[]
for row in rr.itertuples():
 x=g.get_group(row.run_id);p=x.iloc[:,2:6].sum(axis=1).to_numpy()
 t=x.time_s.to_numpy();dt=np.diff(t);w=dt.sum()
 joules=np.trapezoid(p,t);avg=joules/w;left=np.dot(dt,p[:-1])/w
 assert abs(avg-row.mean_W)<1e-5 and abs(left-row.hold_W)<1e-5
 ans.append(dict(run_id=row.run_id,quality=row.quality_status,task=row.method,model=row.model,gpu=row.gpu_type,nominal_dt_s=row.sampling_interval_observed_median_s,nominal_points=row.num_samples,export_points=len(x),first_s=t[0],last_s=t[-1],dt_min_s=dt.min(),dt_med_s=np.median(dt),dt_p95_s=np.quantile(dt,.95),dt_max_s=dt.max(),refresh='unknown',family=row.source_family,stage_points=row.stage_points,catalog_W=row.mean_total_power_w,export_W=avg,delta_W=avg-row.mean_total_power_w,delta_Wh=joules/3600-row.total_energy_wh,hold_minus_linear_W=left-avg,unobserved_tail_s=row.duration_observed_s-t[-1],basis='目录差含起止与算法，不能识别点误差或唯一压缩损失',eligibility='原 quality.csv 主层' if row.quality_status=='PASS_MAIN' else '原 quality.csv 受限，保留质量标签，不升级'))
save('export_check',ans)
# Independently verified dose of candidate intervals. Across a chain use no time-origin information from other groups.
c=read('cycles');g=c[c.complete].groupby('run_id')
t=[]
for rid,v in g:
 for phase,h in [('all',v),('pre',v[v.end_s<=r.loc[r.run_id==rid,'span_s'].iloc[0]/2]),('post',v[v.start_s>=r.loc[r.run_id==rid,'span_s'].iloc[0]/2])]:
  if not len(h):continue
  row=dict(run_id=rid,half=phase,n=len(h),transition_s=h.transition_s.sum(),basis='全窗标签事后分层，不用于B估参或标签')
  for k in ['PH_W','PL_W','period_s','duty','tH_s','tL_s']:
   v0=h[k].to_numpy()
   row.update({k+'_'+name:u for name,u in zip(['q25','median','q75'],np.quantile(v0,[.25,.5,.75]))})
  t.append(row)
save('cycle_halves',t)
w=read('windows');w=w[(w.origin_s==0)&w.scored.str.contains('common',na=False)].copy()
by=['support_id','method'];g=w.groupby(by)
out=g.size().rename('n').reset_index().set_index(by)
for f,prefix in [('actual_W','true'),('reconstructed_W','recon')]:
 out[prefix+'_peak']=g[f].max();out[prefix+'_swing']=g[f].max()-g[f].min()
 out[prefix+'_p95_p05']=g[f].quantile(.95)-g[f].quantile(.05)
out['robust_bias_W']=out.recon_p95_p05-out.true_p95_p05
out['can_compare_swing']=out.n>1;save('bin_extrema',out.reset_index())
# Exposure and paired denominator for each decision; count per physical port in the source-specific detail only.
u=read('ev/run');meter=read('ev/meter');x=read('ev/x06_capture');bo=read('mech/s15a');su=read('mech/x09')
def rows(frame,ref,source,domain,role):
 for i,z in enumerate(frame.itertuples()):
  yield dict(source=getattr(z,'source',source),run_id=getattr(z,'run_id',getattr(z,'capture',getattr(z,'run',str(i+2)))),domain=getattr(z,'domain',domain),reference=ref,row=i+2,role=role)
supp=[]
meter=meter.merge(u[['source','run_id']],on='run_id',validate='m:1')
for params in [(u,'ev/run.csv','ML61/S04','活动时钟','应用事件'),(meter,'ev/meter.csv','ML61/S04','端口','按尝试内端口配对'),(x,'ev/x06_capture.csv','X06','活动','短捕获，不作功率曲线'),(bo,'mech/s15a.csv','S15a','单板','按 phase 区分核心和其他阶段'),(su,'mech/x09.csv','X09','平台','按原表可用及排除标记，仅片段对照')]:
 supp+=list(rows(*params))
save('auxiliary',supp)
