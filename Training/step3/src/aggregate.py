"""共同支持比较、分层，不修改原始分支输出。"""
from traces import *
import argparse
def aggregate(R,O):
 D=O/'results';S=R/'Training/step2'
 def get(k):return pd.read_csv(D/(k+'.csv'),low_memory=False)
 def save(k,d):
  d=pd.DataFrame(d);assert len(d)
  d.to_csv(D/(k+'.csv'),encoding='utf-8-sig',lineterminator='\n',float_format='%.12g',index=False)
 r=get('runs');primary=r[r.quality!='PASS_LIMITED'].copy()
 r['stratum']=r.nodes.map(lambda v:('%02d'%v) if pd.notna(v) else '').where(r.source=='S01',r.hardware)
 r['duration']=pd.cut(r.span_s,[0,1800,3600,np.inf],right=False,labels=['short','middle','long']).astype(str)
 keys=r[['run_id','task','stratum','duration','quality','config_key','hardware','span_s']]
 scores=get('scores').merge(keys,on='run_id')
 key=['run_id','protocol','scale_s','scenario']
 assert not scores.duplicated(key+['method']).any()
 # join only by identical support
 for name in ['M0','M1','M2','M4']:
  ref=scores[scores.method==name].set_index('support_id').error_mae_W
  scores['vs_'+name]=scores.support_id.map(ref)-scores.error_mae_W
 assert (scores.vs_M0-scores.improvement_W).abs().max()<1e-6
 save('pairwise',scores[['source','run_id','task','stratum','duration','support_id','scenario','protocol','scale_s','method','n_bins','error_mae_W','vs_M0','vs_M1','vs_M2','vs_M4']])
 summary=[]
 for level in ['all','task','stratum','duration','task_size','multi_box']:
  a=scores if level=='all' else scores[scores.scenario=='common'].copy()
  if level=='multi_box':a=a[a.n_bins>=2].copy()
  a['group']='all' if level in ('all','multi_box') else a.task+'-'+a.stratum if level=='task_size' else a[level]
  for k,v in a.groupby(['source','protocol','scale_s','scenario','method','group']):
   d=v.improvement_W.to_numpy();y=v.error_mae_W.to_numpy()
   q=np.quantile(d,[.25,.5,.75])
   summary.append(dict(zip(['source','protocol','scale_s','scenario','method','group'],k))|dict(layer=level,runs=len(v),bins=v.n_bins.sum(),median_bins=v.n_bins.median(),single=sum(v.n_bins==1),mae_med=np.median(y),mae_q25=np.quantile(y,.25),mae_q75=np.quantile(y,.75),improve_med=q[1],improve_q25=q[0],improve_q75=q[2],better=sum(d>1e-5),tie=sum(abs(d)<=1e-5),worse=sum(d< -1e-5),median_vs_M1=v.vs_M1.median(),better_M1=sum(v.vs_M1>1e-5),peak_bias_med=v.peak_bias_W.median(),swing_bias_med=v.swing_error_W.median(),signed_med_kWh=v.energy_bias_kWh.median(),abs_bins_med_kWh=v.abs_bin_kWh.median(),best=v.run_id.loc[v.improvement_W.idxmax()],worst=v.run_id.loc[v.improvement_W.idxmin()]))
 save('paired_summary',summary)
 par=get('parameters');c=get('coverage').merge(keys,on='run_id')
 drop=[]
 for k,v in c.groupby(['source','protocol','scenario','scale_s','task','stratum','duration']):
  drop.append(dict(zip(['source','protocol','scenario','scale_s','task','stratum','duration'],k))|dict(total=len(v),eligible=sum(v.n_bins>0),single=sum(v.n_bins==1),empty=sum(v.n_bins==0),bins=sum(v.n_bins),median_coverage=v.coverage.median()))
 save('attrition',drop)
 status=[]
 for (rid,lab),v in par.groupby(['run_id','protocol']):
  for name in ['M0','M1','M2','M3','M4','M2L','M4share']:
   p=v[v.method==name]
   ok=len(p)>0 and p.feasible.iloc[0]
   status.append(dict(run_id=rid,protocol=lab,method=name,identifiable=ok,reason=p.limits.iloc[0] if len(p) else '可辨周期组不足2',score_scope='另交覆盖表' if ok else '不可算'))
 save('applicability',pd.DataFrame(status).merge(keys,on='run_id'))
 sim=get('sim_scores')
 d=sim.groupby(['run_id','protocol','scale_s','scenario','support_id']).agg(draws=('seed','size'),min_W=('error_mae_W','min'),q25_W=('error_mae_W',lambda t:t.quantile(.25)),median_W=('error_mae_W','median'),q75_W=('error_mae_W',lambda t:t.quantile(.75)),max_W=('error_mae_W','max'),expected_W=('error_mae_W','mean'),improved=('improvement_W',lambda t:(t>1e-5).sum())).reset_index()
 d['mean_curve_W']=d.support_id.map(scores[scores.method=='M3'].set_index('support_id').error_mae_W)
 assert (d.draws==20).all() and (d.expected_W>=d.mean_curve_W-1e-6).all()
 save('simulation',d)
 d=scores[scores.method.isin(['M2','phase1','phase2','phase3'])].pivot(index='support_id',columns='method',values='error_mae_W').dropna()
 d['spread_W']=d.max(axis=1)-d.min(axis=1);save('phase_sensitivity',d.reset_index())
 edges=get('edges').merge(keys,on='run_id')
 save('edge_summary',edges.groupby(['source','quality','duration','omit','scope']).agg(n=('run_id','size'),affected=('overlap_s',lambda t:(t>1e-7).sum()),median_overlap_s=('overlap_s','median'),median_kWh=('error_kWh','median'),median_W=('bias_W','median'),min_W=('bias_W','min'),max_W=('bias_W','max')).reset_index())
 # Native spot vs retained high and low states, split by device and workload.
 d=get('detection').merge(keys,on='run_id')
 s=get('states').query("scope=='full'")[['run_id','high_W','low_W','high_s','low_s','D_up','D_down','trans_s','not_low_W','not_high_W']]
 z=d[d.rule=='main'].merge(s,on='run_id').merge(r[['run_id','mean_W','sd_ratio','peak_W','cards','card_cv','group_cv']],on='run_id')
 z=z.merge(get('spectrum').query("scope=='full'")[['run_id','ac_lag_s','ac_peak','peak_period_s','peak_share']],on='run_id')
 z=z.merge(pd.read_csv(S/'revision/results/z35/settings.csv')[['run_id','save','microbatch_size','grad_accum_steps','sequence_length','precision','stage_points']],on='run_id',how='left')
 save('profiles',z)
 t=z.groupby(['source','quality','task','stratum'],dropna=False).agg(runs=('run_id','size'),no_body=('body_dips',lambda g:sum(g==0)),chains=('T_s','count'),stable=('chain_stable','sum'),min_high=('high_W','min'),max_high=('high_W','max'),low_n=('low_W','count'),mean_W=('mean_W','mean'),PH_med=('high_W','median'),PL_med=('low_W','median'),PH_iqr=('high_W',lambda q:q.quantile(.75)-q.quantile(.25)),PL_iqr=('low_W',lambda q:q.quantile(.75)-q.quantile(.25)),T_med=('T_s','median'),T_iqr=('T_s',lambda q:q.quantile(.75)-q.quantile(.25)),D_med=('D','median'),ac_med=('ac_lag_s','median'),sd_ratio_med=('sd_ratio','median')).reset_index()
 save('domain_summary',t)
 d=get('dips')
 d=d.merge(keys,on='run_id')
 d['event_id']=d.run_id+'-low'+d.groupby('run_id').cumcount().astype(str)
 d['activity']='独立功率低谷，缺同次事件时标';d['match_kind']='不可配对';d['calibration']='相对秒，未独立校准';d['evidence']='dips.csv';d['unit']='s'
 d['native_counter']=np.nan;d['during_W']=d.mean_W;d['matched_id']=np.nan
 save('unmatched',d)
 z=z[z.quality!='PASS_LIMITED']
 rows=[]
 for item in z.itertuples():
  vals=d[(d.run_id==item.run_id)&(~d.truncated)]
  peer=z[(z.task==item.task)&(z.run_id!=item.run_id)&(z.source==item.source)&(z.stratum==item.stratum)]
  def med(a):return np.median(a) if len(a) else None
  rows.append(dict(run_id=item.run_id,source=item.source,task=item.task,hardware=item.hardware,scale=item.stratum,peers=len(peer),no_body_peers=(peer.body_dips==0).sum(),no_long_peers=sum(peer['count']==0),no_chain_peers=sum(peer.chains==0),example='|'.join(peer.loc[peer.body_dips==0,'run_id'].to_list()[:3]),anchor_n=len(vals),median_width_s=med(vals.duration_s),median_gap_s=med(np.diff(vals.start_s)),median_W=med(vals.mean_W),save=item.save,stage_points=item.stage_points,qualifier='同任务同规模或卡型，未控制其他条件'))
 save('peers',rows)
 # High/low algebra on measured cycles, matched disjoint states only.
 a=get('cycles').query('complete==True').copy()
 a['R']=a.tL_s/a.tH_s;a['D_from_R']=1/(1+a.R)
 a['closure_J']=a.tH_s*a.PH_W+a.tL_s*a.PL_W-a.energy_kWh*3.6e6
 a['D_error']=a.D_from_R-a.duty
 save('identities',a[['run_id','cycle_id','period_s','R','duty','D_from_R','D_error','closure_J']])
 claims=[
 ('W01','P02','S01','LoRA','无连续长谷链仍可有短周期相关峰','已验证事实',4,3,3,'profiles.csv','数据迭代、通信或采集','相对时钟','同一流的微批与同步事件'),
 ('W02','P03','S01','N10742981','内层可重现，外层只有两个间隔','已验证事实',4,3,3,'groups.csv','生成、去噪、同步等待','论文计数相同不足以校时','训练配置与事件日志'),
 ('W03','P04','X04','X04_083/025','同类完整低谷间距可见，保存触发未证实','科学假设',4,3,4,'peers.csv','评估、数据等待、降采样','600点抽选','逐卡原件及保存开始结束'),
 ('W04','P05','S01+X04','两态','D与时长比的闭合不识别等待','已验证事实',4,4,4,'identities.csv','计算阶段也可能低功率','代数闭合','独立计算和等待时间线'),
 ('W05','P06','S01+X04','A/B','方波需要分业务、切分与时间尺度复查','阶段性判断',4,3,4,'paired_summary.csv','首尾功率与位置提示','无外部容差','相同配置独立运行与误差预算'),
 ('W06','P07','S01+X04','C','不能认定最少充分输入','未解决问题',4,4,4,'decisions.csv','独立标定不足','可见字段不等于可预测','跨作业独立参数库')]
 cc=get('claims_events')
 save('claims',pd.concat([pd.DataFrame(claims,columns=cc.columns),cc],ignore_index=True))
 re=get('relations_events')
 extra=pd.DataFrame([['W-R','占空比','GPU','两态完整周期','R=tL/tH, D=1/(1+R)','比例','高低态交叠秒','无','强制互斥','identity','另读周期秒数和能量，非独立活动验证',a.D_error.abs().max(),len(a),'阈值不能区分有效计算、等待和重叠','results/identities.csv']],columns=re.columns)
 save('relations',pd.concat([get('relations_mech'),re,extra],ignore_index=True))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=Path('../..'));p.add_argument('--out',type=Path,default=Path('.'))
 a=p.parse_args();aggregate(a.repo.resolve(),a.out.resolve())
