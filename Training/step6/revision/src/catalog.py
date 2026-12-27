"""Cross references, denominator/scale registry and program deltas."""
from common_rev import *
import difflib
from statistics import fmean
def programs():
 changes=[]
 for d in ['cpu_patch','prototype']:
  diff=''
  for p in sorted((B/d).rglob('*')):
   if not p.is_file():continue
   q=p.relative_to(B);n=q.as_posix()
   if n.endswith('.diff'):continue
   old=P/(q if d=='cpu_patch' else p.relative_to(B/d))
   prev=old.is_file()
   kind=('inherited' if sha(p)==sha(old) else 'edited') if prev else 'new'
   changes.append(dict(path=n,kind=kind,original=old.relative_to(P).as_posix() if prev else '',original_sha256=sha(old) if prev else '',current_sha256=sha(p)))
   if d=='cpu_patch' and p.name!='planner.py':assert kind=='inherited'
   if kind=='inherited':continue
   a=old.read_text(encoding='utf-8-sig').splitlines() if prev else []
   diff+='\n'.join(difflib.unified_diff(a,p.read_text(encoding='utf-8-sig').splitlines(),'Step6/'+old.relative_to(P).as_posix() if prev else '/dev/null','revision/'+n,lineterm=''))+'\n'
  dest=O/d/'changes.diff';dest.parent.mkdir(exist_ok=True);dest.write_bytes(diff.encode())
 table('reproducibility/changes.csv',changes)
def go():
 programs()
 c=[];e=[];bank=[]
 def add(t,y,m,scope,g,unit,n,s,w,k,v,lim):
  t.append(dict(zip('target method scope group unit n valid_s weighting metric value limitation'.split(),[y,m,scope,g,unit,n,s,w,k,v,lim])))
 def clock(src,h,origin,ind,hosts,jobs,runs,n,s,p,k,v,u,lim):
  c.append(dict(zip('source hypothesis time_origin independent_evidence host_set jobs segments windows valid_s paired_s statistic value unit verdict unresolved'.split(),[src,h,origin,ind,hosts,jobs,runs,n,s,p,k,v,u,'diagnostic only',lim])))
 for x in rows(O/'audit/timechain_leave.csv'):
  if x['omit'] not in ['none','r103u17'] or x['metric'] not in ['N','G'] or not x['n_events'] or int(x['n_events'])==0:continue
  clock('301×295',x['metric']+' '+x['mapping'],'Slurm UTC '+x['edge']+' '+x['width_s'],'event '+x['scope']+', omit '+x['omit'],x['n_hosts'],x['n_events'],'','','','','median change',x['delta_median'],'W','isolated ends all timeout, edges not synchronized')
 old=rows(P/'results/diagnostic/runs.csv')
 for tag,z in [('full_available',old),('run_covered',[x for x in old if x['covered']=='True'])]:
  t=[x for x in z if float(x['valid_s'])>0]
  if not t:continue
  s=math.fsum(float(x['valid_s']) for x in t)
  v=math.fsum(float(x['B_W'])*float(x['valid_s']) for x in t)/s
  clock('295 '+tag,'L','Denver','original available duration','45 codes overall','',len(t),'',s,'','weighted B*',v,'W','includes tails, unmatched')
 for x in rows(O/'results/eagle/support.csv'):
  clock('295 '+x['stage'],'L','Denver','q900',x['codes'],x['parents'],x['segments'],x['n'],x['L_effective_s'],int(x['n'])*900 if x['stage']=='both_full' else '','neg_L',x['neg_L'],'count','not necessarily matched')
 for x in rows(O/'results/eagle/weighted.csv'):
  s=int(x['n'])*int(x['step'])
  for k in ['L_W','Z_W','signed_W','abs_W','p95_abs_W','max_abs_W','net_kWh','sum_abs_kWh']:
   if k.endswith('kWh') and x['weight']!='window':continue
   clock('295 '+x['scope']+' '+x['step'],'L' if k=='L_W' else 'Z' if k=='Z_W' else 'Z-L','N Denver, G Denver / UTC',x['weight']+' n='+x['units'],x['codes'],x['parents'],x['segments'],x['n'],s,s,k,x[k],k.split('_')[-1],'no certified time or port')
 for x in rows(O/'results/eagle/archive.csv'):
  s=int(x['n'])*900
  clock('301 '+x['subset'],'Z-L','same','301 shared stream',x['codes'],x['parents'],x['segments'],x['n'],s,s,'MAE',x['mean_abs'],'W','no pool')
 table('results/clock.csv',c)
 for x in rows(O/'results/papers/summary.csv'):
  for k in ['MAE','bias','worst','abs_pct_N','cancellation_W']:
   add(e,x['y']+'_table',x['method']+' '+x['agg'],x['edition'],x['host']+' '+x['state'],'%' if k=='abs_pct_N' else 'W',x['n'],'','one cell one vote',k,x[k],'published condition, no synchronized steady load')
 for x in rows(O/'results/eagle/loss.csv'):
  for k in ['MAE_time','MAE_run','mean_peak_bias','max_AE','net_kWh','sum_abs_kWh']:
   add(e,'B* '+x['clock'],'own mean',x['step'],x['scope']+' '+x['support'],'kWh' if 'kWh' in k else 'W',x['n_windows'],int(x['step'])*int(x['n_windows']),'segment' if k in ('MAE_run','mean_peak_bias') else 'window',k,x[k],'conditional ex post')
 for x in rows(O/'results/eagle/prior.csv'):
  for k in ['time_MAE','parent_MAE','bias','max_AE']:
   add(e,'B* '+x['clock'],'earlier code','900','earlier unlinked parents','W',x['n'],int(x['n'])*900,'parent' if k.startswith('parent') else 'window',k,x[k],'availability unconfirmed')
 for y,fields,source,lim in [('B','N G','295: clock unresolved, S01: no N','no matched N and installed G'),('R','N G C','VIN: summary only','no qualified package intersection'),('R_proxy','N G C_proxy','S01: no N','no same-domain N')]:
  for group in ['forward readable','leave host','leave business','leave platform']:
   for step in ['900','3600','run','run energy']:
    for weight in ['valid seconds within job, equal jobs','node time']:
     for k in ['MAE','bias','max_abs','median_abs']:
      add(e,y,'prospective',step,group,'kWh' if step=='run energy' else 'W',0,0,weight,k,'',lim)
  for m,f,req in [('运行绝对值','相容平台、全卡配置、运行占用','作业等权，另验节点时和中位数'),('状态分档','增加空闲、就绪、部分或全卡','需要状态日志和分档独立重复'),('共用基础加增量','增加可识别基础域、业务','同域基础与交错增量缺失'),('活跃卡数','增加本机工作卡位','多档同任务同状态重复不足'),('业务族','增加任务类别','需同机同卡数对照及换机'),('配置单因素','增加一项已核实装配差异','缺单因素换配同状态对照'),('训推共用运行值','增加相容业务范围','无同机两业务配对')]:
   bank.append(dict(target=y,method=m,evidence_class='待审结构',scope='每物理机每状态，限同端口同配置',known_at_plan=f,inputs='历史标签需 '+fields,jobs=0,hosts=0,source=source,unit='W/node',value='',use_limit=req,disqualifier=lim,approved='false'))
 table('results/candidates.csv',bank);table('results/errors.csv',e)
 assert all(v['value']=='' for v in bank)
 print('catalog entries',len(c),len(bank),len(e));print([i for i in c if i['statistic']=='weighted B*'])
if __name__=='__main__':go()
