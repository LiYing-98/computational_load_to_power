"""Independent spot checks of retained Q1/Q4 and AC findings; no model fitting."""
import sys,statistics as st,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from baseline import *
o=Path(sys.argv[sys.argv.index('--out')+1]);e='results/retained.csv'
pts=rows(S/'boards/points.csv')
data=[];checks=[]
def avg(g,k):return st.mean(float(x[k]) for x in g)
def emit(obj,source,key,n,stats):
 for k,v in stats.items():
  data.append(dict(subject=obj,source=source,group_key=key,n=n,metric=k,value=v))
for gpu in sorted({x['gpu_sku'] for x in pts if x['phase']=='core'}):
 for w in ('W3','W4','W5'):
  a=[x for x in pts if x['gpu_sku']==gpu and x['phase']=='core' and x['workload']==w]
  emit('board','boards/points.csv',gpu+'|'+w,len(a),dict(board=len(set(x['hardware_id'] for x in a)),jobs=len(a),mean_W=avg(a,'mean_W'),
   range_W=max(float(x['mean_W']) for x in a)-min(float(x['mean_W']) for x in a),
   P05min=min(float(x['p05_W']) for x in a),P95max=max(float(x['p95_W']) for x in a)))
a=[x for x in rows(S/'node/attempts.csv') if (x['port'],x['multiple'],x['threshold'])==('ac','3','0.95') and x['mean_W']]
for c in sorted({x['config_id'] for x in a}):
 q=[x for x in a if x['config_id']==c]
 d=dict(runs=len(q),usable=sum(int(x['usable']) for x in q),t_s=avg(q,'benchmark_s'),W=avg(q,'mean_W'),kWh=avg(q,'kWh_per_record'))
 if all(r['work_done'] for r in q):d['work']=avg(q,'work_done')
 emit('AC','node/attempts.csv',c,len(q),d)
for g in ['H100','H200']:
 for phase in ['core','steady','resume']:
  q=[r for r in pts if r['gpu_sku']==g and r['workload']=='W3' and r['phase']==phase]
  assert len(q)==3
  w=st.mean(float(x['energy_kWh'])*3.6e6/float(x['valid_s']) for x in q)
  u=st.mean(float(x['energy_kWh'])*3.6e6/float(x['work_units']) for x in q)
  assert abs(w-avg(q,'mean_W'))<1e-5 and abs(u-avg(q,'J_per_unit'))<1e-5
  emit('energy','boards/points.csv',g+'|W3|'+phase,len(q),dict(W=w,J_per_unit=u))
save(o/e,data)
def comp(source,key,unit,ref,v,eps=0):
 assert abs(v-ref)<=eps,(key,ref,v)
 checks.append(dict(check_id='Z08',metric=key,source_ref=source,evidence_level='公开明细重算与审查/原报告核对',sample_scope='单板调用按板型与任务，AC 按配置下合格尝试，W3 按阶段',weighting='组内记录等权，数量直接计',unit=unit,reference_value=ref,recomputed_value=v,delta=v-ref,tolerance=eps,tolerance_basis='整数精确，审查值保留约十位有效数或原报告两位小数',explanation='功率与能量按原设备范围分别核对',evidence_path=e))
for name,subject,keycol in [('10_board.csv','board',['gpu_sku','workload']),('11_AC.csv','AC',['config_id'])]:
 ref=rows(K/'reference/out'/name)
 d={('|'.join(r[k] for k in keycol),k):float(v) for r in ref for k,v in r.items() if k not in keycol and v}
 rec=[r for r in data if r['subject']==subject]
 assert {(r['group_key'],r['metric']) for r in rec}==set(d)
 for r in rec:
  k=r['group_key'];metric=r['metric'];v=float(r['value']);w=d[k,metric]
  unit={'t_s':'s','kWh':'kWh','board':'块','jobs':'次','runs':'次','usable':'窗','work':'原报位置'}.get(metric,'W')
  eps=0 if metric in ['board','jobs','runs','usable','work'] else max(1e-9,10**(math.floor(math.log10(max(1e-10,abs(w))))-9)*.501,1e-8)
  comp('reference/out/'+name,k+' / '+metric,unit,w,v,eps)
for r in data:
 if r['subject']!='energy':continue
 v={'core':[(234.89,33.43),(205.31,36.07)],'steady':[(199.63,39.84),(202.74,36.01)],'resume':[(209.49,36.21),(190.32,40.97)]}
 g,_,phase=r['group_key'].split('|')
 ref=v[phase][int(g=='H200')][int(r['metric']=='J_per_unit')]
 comp('Training/step2/reports/final_research_report.md Q4',r['group_key']+' / '+r['metric'],r['metric'],ref,r['value'],.00500001)
save(o/'audit/check_other.csv',checks)
print(len(checks),'retained results checked')
