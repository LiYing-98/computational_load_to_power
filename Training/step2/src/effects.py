from common import *
from itertools import combinations
def portion(a,b):
 f0,p0=a;f1,p1=b
 net=p1-p0
 if min(f0,f1)<=0:return (0.,0.,net)
 x=p0/f0;y=p1/f1
 return .5*(f0+f1)*(y-x),.5*(x+y)*(f1-f0),0.
def run(o):
 get=lambda p:pd.read_csv(o/'nlr'/(p+'.csv'))
 st=get('states');jobs=get('jobs');j=jobs.query("window_kind=='full'");dips=get('dips')
 specs=[];combined=[]
 for rule,b in dips.groupby('rule_id'):
  a=b.groupby('run_id').agg(n_dips=('duration_s','size'),cumulative_s=('duration_s','sum'),max_s=('duration_s','max'),first_s=('start_s','min'),last_s=('end_s','max'),early_s=('early_s','sum'),middle_s=('middle_s','sum'),late_s=('late_s','sum'),all_low_s=('all_cards_lt350_s','sum'),med_start_gap=('start_gap_s','median'),med_end_gap=('gap_after_previous_s','median'),censored=('censored','sum'))
  l=b[b.duration_s>=5].groupby('run_id').agg(long_s=('duration_s','sum'),long_n=('duration_s','size'))
  a=a.join(l,how='left').join(j.set_index('run_id')[['config_id','valid_s','span_s','p95_W','task','n']])
  a['rule_id']=rule;a['share']=a.cumulative_s/a.valid_s;a['fully_low_card_time']=a.all_low_s/a.cumulative_s
  combined.append(a.reset_index())
 di=pd.concat(combined,ignore_index=True);write('nlr/dip_jobs',di,o)
 extras=[]
 for rule in ['fixed','relative']:
  b=st[st.rule_id==rule].copy()
  b.loc[b.label!='deep','label']='other'
  b['rule_id']=rule+'_binary'
  keys=['run_id','config_id','window_kind','rule_id','label']
  extras.append(b.groupby(keys,as_index=False).agg(valid_s=('valid_s','sum'),time_share=('time_share','sum'),mean_contribution_W=('mean_contribution_W','sum')))
 st=pd.concat([st,*extras],ignore_index=True)
 agg=[];ct=[];eff=[];cl=[];ranges=[]
 hosts=read('nlr/runs').set_index('run_id').host_group
 for (rule,win),subset in st.groupby(['rule_id','window_kind']):
  obs=jobs[jobs.window_kind==win].set_index('run_id')
  valid=obs[obs.eligible].index
  groups={}
  for cfg,h in subset[subset.run_id.isin(valid)].groupby('config_id'):
   ids=sorted(h.run_id.unique());z=obs.loc[ids]
   for wt in ['job','seconds']:
    summary=dict(rule_id=rule,window_kind=win,config_id=cfg,weighting=wt,job_n=len(ids),member_ref='|'.join(ids),distinct_hosts=len(set('|'.join(hosts[ids]).split('|'))),sd_between_W=z.mean_W.std(),min_W=z.mean_W.min(),max_W=z.mean_W.max())
    w=np.ones(len(z)) if wt=='job' else z.valid_s.values
    for k in ['mean_W','p95_W','span_s','valid_s','group_kWh','group_W','per_card_W','proxy_W']:summary[k]=np.average(z[k],weights=w)
    vals={}
    for label,b in h.groupby('label'):
     b=b.set_index('run_id').loc[ids]
     f=np.average(b.time_share,weights=w);fp=np.average(b.mean_contribution_W,weights=w)
     summary[label+'_share']=f;summary[label+'_W']=fp/f if f>0 else None
     summary[label+'_s']=np.average(b.valid_s,weights=w)
     summary[label+'_fp']=fp
     vals[label]=(f,fp)
    assert abs(sum(v[0] for v in vals.values())-1)<1e-8 and abs(sum(v[1] for v in vals.values())-summary['mean_W'])<1e-6
    agg.append(summary);groups[cfg,wt]=summary,vals
  for wt in ['job','seconds']:
   for k0,k1 in combinations(sorted({k for k,t in groups if t==wt}),2):
    same=k0.split('-')[0]==k1.split('-')[0]
    if not same and k0[-2:]!=k1[-2:]:continue
    name=f'{k0}_to_{k1}-{rule}-{win}-{wt}';(a,av),(b,bv)=groups[k0,wt],groups[k1,wt]
    delta=b['mean_W']-a['mean_W']
    common=dict(contrast_id=name,layer='position' if rule=='position' else 'power',rule_id=rule,weighting=wt,left=k0,right=k1,window_kind=win)
    ct.append(dict(**common,question_id='Q3',left_group_ref=a['member_ref'],right_group_ref=b['member_ref'],left_source_ids='S01',right_source_ids='S01',scope='共同有效秒上的节点四卡均摊',match_rule='同任务跨规模' if same else '同规模跨任务',controlled='Kestrel,4 GPU/node',changed='节点数、全局批量、达标路径' if same else '训练任务、模型和优化过程',unknown='主机、并行通信、限值、真实工作量、独占',independent_units=f"{a['job_n']} / {b['job_n']} 个作业ID",hardware_reuse=f"{a['distinct_hosts']} / {b['distinct_hosts']} 个主机代号",work_unit='非固定量',metric='G4',unit='W',value0=a['mean_W'],value1=b['mean_W'],delta=delta,dispersion_ref='nlr/groups.csv',limitation='联合变化，非因果',evidence_path='nlr/jobs.csv'))
    components=[]
    for state,(f0,p0) in av.items():
     f1,p1=bv[state];power,time,rest=portion((f0,p0),(f1,p1))
     components.append((power,time,rest))
     eff.append(dict(**common,state=state,f0=f0,f1=f1,fP0_W=p0,fP1_W=p1,P0_W=p0/f0 if f0 else None,P1_W=p1/f1 if f1 else None,power_effect_W=power,time_effect_W=time,undivided_W=rest,net_W=p1-p0,reason='共同状态' if min(f0,f1)>0 else '非共有状态，净贡献',evidence_path='nlr/states.csv'))
    x,y,z=np.sum(components,0);err=delta-x-y-z
    assert abs(err)<1e-6
    cl.append(dict(**common,delta_W=delta,sum_power_effect_W=x,sum_time_effect_W=y,sum_undivided_W=z,residual_W=err,tolerance_W=1e-6,evidence_path='results/decomposition.csv'))
 write('nlr/groups',agg,o)
 for title,rows in [('contrasts',ct),('decomposition',eff),('closure',cl)]:write('results/'+title,rows,o,True)
 # Sensitivity and counterexamples. These are cross-job pairs, never treated as independent.
 for rule in ['relative','fixed']:
  for task in ['LoRA','SD']:
   b=di[(di.rule_id==rule)&(di.task==task)]
   for metric in ['cumulative_s','max_s','p95_W','share','early_s','middle_s','late_s']:
    left=b[b.n==2][metric].values;right=b[b.n==16][metric].values;v=(right[:,None]-left).ravel()
    ranges.append(dict(rule_id=rule,task=task,metric=metric,first_n=len(left),last_n=len(right),diff_of_means=v.mean(),min_difference=v.min(),max_difference=v.max(),negative=int((v<0).sum()),positive=int((v>0).sum()),between_groups_range=b.groupby('n')[metric].mean().max()-b.groupby('n')[metric].mean().min(),overall_min=b[metric].min(),overall_max=b[metric].max()))
 write('nlr/spread',ranges,o)
 nd=get('nodes');nd=nd.query("position=='full'")
 byrun=nd.groupby(['run_id','config_id']).agg(nodes=('host_id','size'),min_C=('proxy_W','min'),max_C=('proxy_W','max'),C=('proxy_W','mean'),sd_C=('proxy_W','std'),min_G=('G4_W','min'),max_G=('G4_W','max'),G=('G4_W','mean')).reset_index()
 byrun['range_C']=byrun.max_C-byrun.min_C;byrun['range_G']=byrun.max_G-byrun.min_G
 assert abs(byrun.set_index('run_id').C-j.set_index('run_id').proxy_W).max()<1e-6
 write('nlr/cpu_spread',byrun,o)
 u=nd.groupby('host_id').agg(jobs=('run_id','nunique'),configs=('config_id','nunique'),min_C=('proxy_W','min'),max_C=('proxy_W','max')).reset_index()
 write('nlr/reuse',u,o)
 a=st[(st.rule_id=='position')].pivot(index='run_id',columns='label',values='CPU_proxy_W')
 write('nlr/cpu_groups',byrun.join(a,on='run_id').groupby('config_id').agg(jobs=('C','size'),job_median_W=('C','median'),job_min_W=('C','min'),job_max_W=('C','max'),host_range_median_W=('range_C','median'),host_range_max_W=('range_C','max'),early_W=('early','mean'),middle_W=('middle','mean'),late_W=('late','mean')).reset_index(),o)
 cs=get('sensitivity');write('nlr/filters',cs.groupby(['gap_factor','required','config_id']).agg(total=('eligible','size'),kept=('eligible','sum'),min_cov=('coverage','min'),max_cov=('coverage','max')).reset_index(),o)
 sim=get('simplification')
 stats=[]
 for key,g in sim.groupby(['origin_s','rule_id','scale_s','representation']):
  w=g.loc[g.max_abs_error_W.idxmax()]
  stats.append(dict(zip(['origin_s','rule_id','scale_s','representation'],key))|dict(jobs=len(g),bins=g.bins_kept.sum(),median_segments=g.segment_count.median(),job_median_MAE_W=g.weighted_mae_W.median(),job_mean_MAE_W=g.weighted_mae_W.mean(),seconds_MAE_W=np.average(g.weighted_mae_W,weights=g.valid_s),median_peak_bias_W=g.peak_bias_W.median(),max_MAE_W=g.weighted_mae_W.max(),worst_W=w.max_abs_error_W,worst_run=w.run_id,bin_start_s=w.worst_bin_ref,total_abs_kWh=g.sum_abs_error_kWh.sum()))
 write('nlr/compression',stats,o)
if __name__=='__main__':run(outdir())
