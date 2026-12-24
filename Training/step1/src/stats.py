from pathlib import Path
import sys
import pandas as pd,numpy as np
from nlr import csvout
def build(out):
 d=Path(out)/'nlr'
 df=pd.read_csv(d/'jobs.csv');ix=pd.read_csv(Path(out)/'sources/nlr_map.csv')
 ss=[];cc=[];cov=[];xx=[];pairs=[];comparison=[]
 for (cfg,phase),group in df.groupby(['config_id','phase']):
  ok=group[group.eligible]
  for target,name in [('G4','mean_W'),('CPU代理','cpu_proxy_W'),('作业卡组','G_group_W')]:
   if ok.empty:continue
   v=ok[name];avg=v.mean();m=v.median();time=np.average(v,weights=ok.valid_s)
   ss.append(dict(stat_id=f'{cfg}-{phase}-{name}',source_id='S01',target=target,group_key=cfg,scope=phase,evidence_type='同窗均摊' if target!='作业卡组' else '同窗合计',weighting='作业等权',runs_n=len(ok),jobs_n=len(ok),hosts_n=ix[ix.job_id.astype(str).isin(ok.run_id.str[1:])].host_id.nunique(),configs_n=1,valid_s=ok.valid_s.sum(),mean_W=avg,sd_W=v.std(),cv_pct=v.std()/avg*100 if len(v)>2 else None,min_W=v.min(),max_W=v.max(),p25_W=v.quantile(.25),p50_W=m,p75_W=v.quantile(.75),iqr_W=v.quantile(.75)-v.quantile(.25),range_W=v.max()-v.min(),time_weighted_W=time,uncertainty='作业离散；物理主机反复出现',support_ref='|'.join(ok.run_id),limitation='跨机墙钟条件，非完整作业'))
  if phase=='observed':
   for target,reason in [('G4',''),('C_proxy',''),('N','无节点输入'),('B','无整机'),('C','封装覆盖未证'),('R','无整机且封装覆盖未证'),('step','无步事件'),('E_full','无完整起止及独立电量')]:
    good=ok if not reason else ok.iloc[:0]
    cov.append(dict(source_id='S01',target=target,evidence_type=cfg,unit_of_count='原始作业',candidates_n=len(group),included_n=len(good),excluded_n=len(group)-len(good),pending_n=0,jobs_n=len(group),hosts_n=ix[ix.job_id.astype(str).isin(group.run_id.str[1:])].host_id.nunique(),gpu_skus_n=1,unknowns='主机独占与时钟',reason=reason or '共同有效>=95%',origin_ref='nlr/jobs.csv'))
    for j in set(group.run_id)-set(good.run_id):xx.append(dict(record_id=j,record_level='job',source_id='S01',target=target,decision='excluded',primary_reason=reason or '覆盖不足',evidence_path='nlr/jobs.csv'))
   comparison.append(dict(config_id=cfg,raw_n=len(group),valid_n=len(ok),span_mean_s=group.span_s.mean(),span_min_s=group.span_s.min(),span_max_s=group.span_s.max(),valid_s_mean=ok.valid_s.mean(),GPU_job_W=ok.G_group_W.mean(),covered_gpu_kWh_mean=ok.G_kWh.mean(),G4_W=ok.mean_W.mean(),C_proxy_W=ok.cpu_proxy_W.mean()))
 for phase in ['observed','inner80','inner60','strict']:
  valid=df[(df.phase==phase)&df.eligible]
  for n in [2,4,8,16]:
   a,b=[valid[valid.config_id==f'{k}-{n:02}'] for k in ['LoRA','SD']]
   if a.empty or b.empty:continue
   for target,col in [('G4','mean_W'),('C_proxy','cpu_proxy_W')]:
    l=a[col];r=b[col];pairs.append(dict(phase=phase,target=target,n=n,n_l=len(l),n_r=len(r),LoRA_median_W=l.median(),SD_median_W=r.median(),diff_W=r.median()-l.median(),diff_pct=100*(r.median()/l.median()-1),LoRA_range_W=l.max()-l.min(),SD_range_W=r.max()-r.min(),all_pairs_gt=int((r.values[:,None]>l.values).sum()),all_pairs=len(l)*len(r),strict_separation=max(l)<min(r) or max(r)<min(l),basis='同平台同节点数，不同算法/数据/批量/卸载，组合数非重复数'))
    cc.append(dict(contrast_id=f'{phase}-{target}-{n}',target=target,left_ref='|'.join(a.run_id),right_ref='|'.join(b.run_id),direction='SD-LoRA',changed='模型与训练任务',controls='Kestrel 4卡×'+str(n),unknowns='主机批次、独占、限频',work_definition='任务不同',comparability='共同变化；无等量比较',scope=phase,p0_W=l.median(),p1_W=r.median(),delta_W=r.median()-l.median(),rel_P_pct=100*(r.median()/l.median()-1),counts=f'{len(l)}/{len(r)}',evidence_path='nlr/jobs.csv',limitation='时长电量不可作等工作量比'))
 for task in ['LoRA','SD']:
  a=df[(df.phase=='observed')&df.eligible&(df.task==task)]
  for n,g in a.groupby('n'):
   if not len(g):continue
   i,j=g.loc[g.valid_s.idxmin()],g.loc[g.valid_s.idxmax()]
   if i.run_id==j.run_id:continue
   cc.append(dict(contrast_id=f'duration-{task}-{n}',target='作业卡组',left_ref=i.run_id,right_ref=j.run_id,direction='最长有效窗减最短',changed='重复作业',controls=task+'-'+str(n),unknowns='各次实际训练量和评估次数',work_definition='同名配置观测范围',comparability='关键条件未知',scope='observed',p0_W=i.G_group_W,p1_W=j.G_group_W,t0_s=i.valid_s,t1_s=j.valid_s,e0_kWh=i.G_kWh,e1_kWh=j.G_kWh,delta_W=j.G_group_W-i.G_group_W,delta_s=j.valid_s-i.valid_s,delta_kWh=j.G_kWh-i.G_kWh,rel_P_pct=100*(j.G_group_W/i.G_group_W-1),counts='1/1',evidence_path='nlr/jobs.csv',limitation='差量仅描述有效窗，无等量加速或节能率'))
 for name,rows in [('power_stats',ss),('contrasts',cc),('coverage',cov),('exclusions',sorted(xx,key=lambda x:(x['record_id'],x['target']))),('between',pairs)]:csvout(d,name,rows)
 b=pd.read_csv(d/'paper.csv').merge(pd.DataFrame(comparison),validate='1:1');b['delta_span_paper_s']=b.span_mean_s-b.duration_s
 b['release_matches_caption']=b.raw_n==b.caption_n
 csvout(d,'paper_check',b)
 f=df.pivot(index='run_id',columns='phase',values=['coverage','mean_W','cpu_proxy_W','eligible']).astype(float)
 r=pd.DataFrame(index=f.index)
 for ph in ['observed','inner80','inner60','strict']:
  for var in ['coverage','mean_W','cpu_proxy_W','eligible']:r[var+'_'+ph]=f[var,ph]
 r['inner60_minus80_W']=r.mean_W_inner60-r.mean_W_inner80
 r['strict_minus_base_W']=r.mean_W_strict-r.mean_W_observed
 r['left_minus_trap_W']=df[df.phase=='observed'].set_index('run_id').left_G4_W-r.mean_W_observed
 csvout(d,'sensitivity',r.reset_index())
if __name__=='__main__':build(sys.argv[1])
