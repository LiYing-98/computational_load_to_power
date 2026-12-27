"""Delivery checks. Fails closed on any discrepancy, keeps upstream negative cases."""
from common_rev import *
from decimal import Decimal as D
def main():
 b=rows(B/'audit/recalc.csv')
 def val(n,method,key,den,unit,expected,actual,path,tol=0):
  delta=actual-expected
  assert abs(delta)<=tol,(n,expected,actual)
  b.append(dict(item=n,method=method,keys=key,denominator=den,unit=unit,reference=expected,actual=actual,difference=delta,evidence=path,status='PASS'))
 def get(n):return read(B/n)
 def reg(n):return rows(B/n)
 v='audit/inputs.csv';a=reg(v)
 val('R00','SHA256 fixed + pre/post local','path',362,'files',362,sum(sha(F/x['path'])==x['used_hash'] and x['pre_hash']==x['post_hash'] for x in a),v)
 assert snap()==get('audit/begin.json')['state'] and protect()==get('audit/begin.json')['protected']
 val('R00 history','re-read original histories','path',603,'paths',603,len(get('audit/begin.json')['protected']),'audit/end.json')
 for t,k,start,end in [('hours','case/step_s',5,10),('interfaces','case',8,18)]:
  for name,m in [('before',start),('after',end)]:
   n=f'tests/{name}/{t}.json';x=get(n)
   val(t+' '+name,'count actual successful cases',k,end,'cases',m,sum(y['status']=='PASS' for y in x['cases']),n)
 n='tests/after/hours.json'
 val('R01','scheduled intervals by independent grid counts','case/step_s',10,'windows',3*(365*24+365*96)+2*(24+96),sum(x['checked_windows'] for x in get(n)['cases']),n)
 n='tests/omissions.json';a=get(n)
 val('R01 time','actual segment removal or replacement','known/unknown/overlap',3,'caught',3,sum([a['lost_known_detected'],a['lost_unknown_detected'],a['offsetting_gap_overlap']['detected']]),n)
 n='tests/hour_extra.json';z=get(n)
 val('R01 energy','two grids, nonzero windows removed','first/interior/end',6,'caught',6,sum(x['detected'] and x['lost_kWh']>x['tolerance_kWh'] for x in z['h4_missing_windows']),n)
 assert all(abs(x['difference_ulp'])<=1 for x in z['replay']['changes'])
 n='plans/deployment.csv';u,=[x for x in reg(n) if x['plan']=='LoRA_one_named']
 assert [u[i] for i in ['declared_hosts','named_hosts','missing_hosts','deployment_complete']]==['2','1','1','False']
 f=reg('plans/summary.csv');r={x['plan']:x for x in f}
 val('R02','named scope from deployment','LoRA_one_named',1,'node h',(float(u['end'])-float(u['start']))*int(u['named_hosts'])/3600,float(r[u['plan']]['unknown_node_h']),n)
 n='audit/regrid.json';z=get(n)
 val('R03','independent integer cursor integration','windows',55320,'windows',39441,z['L_eligible']['windows'],n)
 val('R03','count paired negatives','L',34599,'windows',35,z['paired']['negative_L'],n)
 val('R03','count paired negatives','Z',34599,'windows',0,z['paired']['negative_Z'],n)
 n='results/eagle/support.csv';y,=[x for x in reg(n) if x['stage']=='tail_or_short']
 val('R03 tails','sum end-distance strata','end+duration',15832,'windows',15832,int(y['last6h'])+int(y['prior6h']),n)
 n='audit/timechain_review.json';q=get(n)['check']
 for key,m in [('events',1000),('summaries',80)]:
  val('R03 '+key,'independent raw event re-extraction','job edge width mapping or summary',m,'max delta',0,q[key]['max_abs_diff'],n,1e-10)
 n='results/transfer/field_check.csv'
 val('R04','EPA configuration join','pd_id/configuration',969,'discrepancies',0,sum(int(x['difference']) for x in reg(n)),n)
 n='results/transfer/holdouts.csv'
 val('R04 BW','decomposition closure','holdout/method',30,'max W',0,max(abs(float(x['eB_W'])-float(x['eC_arithmetic'])-float(x['eR_arithmetic'])) for x in reg(n)),n,1e-7)
 n='results/papers/levels.csv';s=reg(n)
 x=[float(i['N'])-float(i['G']) for i in s if i['state']=='LLM_QLoRA']
 val('R05 lower bound','minimax absolute via range','LLM both hosts',10,'W',584,(max(x)-min(x))/2,n)
 n='plans/balance.csv'
 for key in ['SD','LoRA','mixed_real','midnight_real','four_dense','four_spread']:
  t=[x for x in reg(n) if x['plan']==key]
  for field,mult in [('unknown_node_h','unknown_hosts'),('known_kWh','known_kW')]:
   if not r[key][field]:continue
   w=sum((D(x['end'])-D(x['start']))*D(x[mult])/3600 for x in t if x[mult])
   val('R05 '+key,'derive energy and duration from atomic ledger',field,len(t),field,float(w),float(r[key][field]),n,1e-10)
 n='tests/planning_check.json'
 val('R05','kit projection','case',9,'tests',9,get(n)['stdout']['checks'],n)
 n='results/measurement/coverage.json';a=get(n)
 for k in ['job_q','host_q','job_seconds','host_seconds']:
  val('R06 '+k,'raw NVML RAPL intervals vs Step5 history','run,host,grid',46,k,get('reproducibility/compute.json')['stdout']['history'][k],a['reconstructed'][k],n,1e-7)
 assert a['matched_N_host_q']==a['matched_N_job_q']==0
 table('audit/rechecks.csv',b)
 print('PASS',len(b))
if __name__=='__main__':main()
