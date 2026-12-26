"""Audit index and scale-specific decision tables. No parameter selection on test cases."""
from common4 import *
R,O,D=cli();U=O/'results';J=jobs(D)
import raw
def fine():
 t=group([r for r in read(U/'predictions.csv') if r['tier'] in ('B0','B1','B2','B3') and r['protocol']=='same'],'target_key')
 out=[]
 for k,h in J.items():
  x=raw.load(O,k,R)
  # X04: use exported elementary linear pieces at native support, never interpolate to 1 s.
  edges=np.arange(0,int(x.end)+1,dtype=float) if x.s else x.e
  v,e=x.integ(edges);v=np.diff(v);e=np.diff(e)
  idx=np.where(v>=(.95-1e-8 if x.s else 1e-8))[0];y=e[idx]/v[idx];s=v[idx]
  for q in t[k]:
   assert q['eligible']=='1'
   level,first,d=map(float,[q['level_W'],q['initial_W'],q['startup_s']])
   overlap=np.diff(x.integ(np.minimum(edges,d))[0])[idx]
   z=level+(first-level)*overlap/s
   p=q['prediction_id'];er=abs(z-y)
   out.append(dict(run_id=k,prediction_id=p,source=h['source'],business=h['task'],gpu=h['hardware'],cards=int(h['active_cards']),tier=q['tier'],method=q['requested_method'],branch=q['actual_branch'],scale='1s' if x.s else 'export_interval',intervals=len(idx),valid_s=s.sum(),card_h=s.sum()*x.n*4/3600,mae_W=er@s/s.sum(),bias_W=(z-y)@s/s.sum(),worst_W=er.max(),worst_start_s=edges[idx[er.argmax()]],peak_W=y.max(),estimated_peak_W=z.max(),abs_group_kWh=abs((z-y)@s)*x.n/3.6e6))
 g=pd.DataFrame(out);assert len(g)==2016
 write(U/'fit/fine.csv',g)
 c=['source','business','gpu','cards','tier','scale'];p=g.pivot(index=c+['run_id','card_h'],columns='method',values='mae_W').reset_index()
 p['gain_F_to_S']=p.F-p.S;p['gain_H_to_S']=p.H-p.S
 z=summarize(p,c,['F','H','S','gain_F_to_S','gain_H_to_S'])
 for b in z:b['use']='相对零点敏感性，非确定性秒级曲线。补刷新与活动锚再选周期' if b['source']=='S01' else '真实导出线段均值，秒级不可推，须取原频率'
 write(U/'fit/fine_summary.csv',z)
def collect():
 checks=[]
 for f in sorted((O/'audit').glob('check_*.csv')):checks+=read(f)
 assert len(checks)==len(set(r['check_id'] for r in checks)) and all(r['status']=='PASS' for r in checks)
 write(O/'audit/rechecks.csv',checks)
 indices=[]
 for f in sorted((O/'figures').glob('*.png')):
  p=f.stem
  if p.startswith('cases_'):src='results/case_minutes.csv';feature='实测、事后重构、启动与历史分段对照。'+('前推上限' if p.startswith('cases_prior') else '同档留一')
  else:src,feature={
   'duration':('transfer/duration','分钟负荷持续曲线，按分位数对齐'),
   'mechanism':('mechanism/parameters','扩散谷宽、间隔及断段敏感性，另见 mechanism/sensitivity'),
   'fit_levels':('fit/levels','不同卡数、分层和输入收益'),
   'fit_prior':('fit/historical_prior','逐作业前推上限的启动项'),
   'shape_parameters':('shape/chains','连续链的参数分布'),
   'shape_scales':('shape/scores','同作业删减与尺度'),
   'shape_low':('shape/detail937','937 长低平台与 988 缺口，另见 shape/gap_rule'),
   'shape_x04':('shape/x04_windows','083 和 014 的同标签对照'),
   'plan_phase':('plan/metrics','同步和随机重复的聚合差异'),
   'plan_year':('plan/annual','资源曲线、卡时与缺项')}[p];src='results/'+src+'.csv'
  assert (O/src).is_file()
  indices.append(dict(figure_id=p,path='figures/'+f.name,content=feature,data=src))
 write(O/'figures/index.csv',indices)
 a=[]
 def dec(task,level,scope,tier,business,gpu,cards,scale,rec,extra,avoid,base,gain,unit,cov,case,lim,ev,need):
  assert (O/ev).is_file(),ev
  a.append(['D%03d'%(len(a)+1),task,level,scope,tier,business,gpu,cards,scale,rec,extra,avoid,base,gain,unit,cov,case,lim,ev,need])
 for r in read(U/'fit/choices.csv'):
  sel=r['S_W'] if r['task']=='LoRA' and r['tier']!='B0' else r['F_W']
  b=r['b0_F_W'];ok=b and sel
  dec('T06','阶段性判断',r['source']+'同档留一 · 记录零点条件，0为全段',r['tier'],r['task'],r['gpu'],r['cards'],r['scale_s'],r['guidance'],r['first_inputs'],'事后形态与终点','B0/F',float(b)-float(sel) if ok else None,'W4 · 档内入场S对B0/F' if r['task']=='LoRA' and r['tier']!='B0' else 'W4 · 当层F对B0/F',r['n_scored']+'/'+r['n_total'],r['S_worst_window'] if r['task']=='LoRA' and r['tier']!='B0' else r['F_worst_window'],r['fallback_rule']+'。无共同窗时不计增益','results/fit/choices.csv','独立计划起点与同配记录')
 dec('T03','已验证事实','事后重构','实测','SD','H100','4–64','900','分段平台含长低台','真实阶段位置','二次扣谷','仅启动',41.48,'W4','25/25','937整段替换','依赖本次实测','results/shape/scores.csv','独立阶段锚')
 dec('T04','阶段性判断','同档留一','B1','SD','H100','4–64','900','并列五分钟历史段','业务和已知起点','真实阶段','同供体保首平推',29.46,'W4','25/25','N10743003','先结束上限同供体仅6胜5负','results/transfer/summary.csv','跨批次独立留出')
 dec('T04','已验证事实','先结束上限','B1','LoRA','H100','8–64','900','主体加入场项','计划起点','终点','H',165.30,'W4','11/21','另10无同业务参照','实际可读时间未知','results/fit/historical_prior.csv','可读时间')
 dec('T04','已验证事实','先结束上限','B1','SD','H100','4–64','900','不普遍套启动','计划起点','终点','H',-34.17,'W4','11/25','N10742995','仅三次改善','results/fit/historical_prior.csv','同档异形标志')
 dec('T08','科学假设','有短谷段整档留出','B1','SD','H100','4–64','阶段','卡数反比估段内谷数','阶段类型和活动卡数','总工作量','其他档等权次数',81.10,'次','20/25','64卡规则敏感','不能反推完工时间','results/mechanism/scale.csv','事件与更新计数')
 dec('T08','阶段性判断','段内跨档共享','B1','SD','H100','4–64','原频率','共享谷间时长作为备选','逐档谷宽','具体活动身份','同档独估',None,'秒','25/25','981与982','谷间非周期','results/mechanism/summary.csv','对时日志')
 dec('T06','未解决问题','压缩导出','全部','语言','多型','4','秒','秒级弃算','原频率与刷新','导出插值峰值','未知',None,'W4','短谷可查2/122','X04_083','不足以排除短谷','results/jobs.csv','原时标')
 dec('T07','阶段性判断','千卡规划','B1','LoRA','H100','16+4','8760h','分别报告已知分项','分组、接续和状态','空闲置零','历史全窗',None,'MWh','896卡有参','4卡LoRA','全年仅条件','results/pool.csv','小组与未运行功率')
 write(U/'decisions.csv',a,'decision_id task level scope tier business gpu cards scale_s recommended_expression extra_inputs avoided_inputs baseline gain unit coverage counterexample limits evidence minimum_next'.split())
 print('checks',len(checks),'figures',len(indices),'decisions',len(a))
fine();collect()
