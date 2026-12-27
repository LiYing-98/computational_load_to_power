from base import *
from decimal import Decimal as D
def get(n):return rows(O/n)
def uniq(a,*keys):
 b={tuple(x[k] for k in keys):x for x in a}
 assert len(a)==len(b);return b
def go():
 c=[]
 def check(label,ref,obs,src,unit='count',tol='0'):
  diff=abs(D(str(ref))-D(str(obs)))
  assert diff<=D(tol),(label,diff)
  c.append(dict(check_id=len(c)+1,subject=label,input_key=label,expected_or_reference=ref,actual=obs,unit=unit,difference=diff,tolerance=tol,status='PASS',evidence=src))
 check('fixed inputs',34,len(get('audit/initial.csv')),'audit/initial.csv')
 check('components',2245,sum(int(i['records']) for i in get('audit/component_census.csv')),'audit/component_census.csv')
 check('Kestrel host quarters',1013,sum(int(i['GC_proxy_host_q15']) for i in get('audit/kestrel.csv')),'audit/kestrel.csv')
 for name in ['audit/paper_verify.csv','audit/table_check.csv','audit/eagle_verify_windows.csv','audit/alt_verify.csv']:
  a=get(name);assert a;check(name,len(a),sum(x['status']=='PASS' for x in a),name)
 keys=('condition','host','regime','model')
 hist=uniq(get('audit/latif_verify.csv'),*keys);main=uniq(get('results/means/loo.csv'),*keys)
 assert len(main)==64 and main.keys()==hist.keys()
 check('64 paired predictions max delta',0,max(abs(D(main[k]['prediction_W'])-D(hist[k]['prediction_W'])) for k in main),'audit/latif_verify.csv','W','1e-8')
 a=get('results/diagnostic/scales.csv')
 for q in [60,900,3600]:
  d={x['subset']:x for x in a if int(x['step_s'])==q}
  check('Wh conservation '+str(q),d['entire']['B_kWh'],sum(D(d[k]['B_kWh'] or '0') for k in ['first','later','tail','short','full_gap']),'results/diagnostic/scales.csv','kWh','1e-8')
 check('post hoc alt support',get('audit/alt_verify.csv')[0]['n'],len(get('results/diagnostic/alternative.csv')),'audit/alt_verify.csv')
 x=get('audit/events_posthoc_totals.csv')[0];check('301 mapped',x['matched_primary'],x['paired'],'audit/events_posthoc_totals.csv')
 x=load(O/'tests/interfaces.json');assert x['status']=='SYNTHETIC_MATCH'
 for k,n in [('synthetic_cases',14),('ordered_and_altered',14),('differences',0),('independent_checks',885)]:check(k,n,x[k],'tests/interfaces.json')
 y=load(O/'tests/annual/summary.json');assert y['unchanged_original'] and y['cli_passed'] and y['omission_detected'] and y['partial_matches_history']
 for k,n in [('before',4),('after',8),('comparisons',6),('regression',173),('order',320),('candidates',30),('called',18),('changed_responses',0)]:check(k,n,y[k],'tests/annual/summary.json')
 check('patch programs changed',1,sum(x['changed']=='True' for x in get('tests/annual/patch.csv')),'tests/annual/patch.csv')
 table('audit/rechecks.csv',c)
 # Explicit fail-closed decisions, linked to stage-wise exclusions, not a forecasting API.
 a=get('audit/coverage.csv')
 ids={s['source_id'] for s in get('audit/sources.csv')}
 assert {s['id'] for s in rows(K/'inputs/leads.csv')}<=ids
 rejected=[s for s in a if s['state']=='rejected' and s['target'] in ['B','R','R_proxy']]
 assert {s['source_id'] for s in rejected}>=ids and all(float(s['full_windows'] or '0')==0 for s in rejected)
 for n in ['audit/splits.csv','results/windows.csv','results/metrics.csv','results/predictions.csv']:table(n,[])
 defs=[
 ('平台+测量域+运行台数','mean_job(Y)；median_job(Y) 对照','无可信同域共同时间','独立同配置重复作业'),
 ('M0+明确状态','mean_job(Y | state)','缺同机同域状态切换','空闲/就绪/部分/全卡真值及各自复测'),
 ('M0+本机活跃卡数k','a + b*k','仅有短均值或固定卡数','固定装机与批量并行，改变活跃数和卡位'),
 ('M0+业务类型','mean_job(Y | class)','平台与业务交叉不足','相同主机、卡数、状态的多类更新'),
 ('M0+单一事前负荷量x','a + b*x','无可信负荷或时滞对照','事先可知的计划批量等单因素及独立历史')]
 decisions=[];registry=[]
 for row in rows(K/'templates/results/decisions.csv'):
  t=row['target'];m=row['candidate'];i=int(m[1]);fields,form,reason,more=defs[i]
  gate={'B':'N+全部实装卡同钟同窗，含CPU','R':'NGC交集，C为完整互斥封装','R_proxy':'NGC_proxy交集，C_proxy拓扑和代理一致'}[t]
  pid=f'DISABLED.{t}.{m}'
  why=gate+'缺证。'+reason
  decisions.append(dict(candidate=m,target=t,scope=gate,eligibility='0 formal windows',inputs=fields,comparison='同窗作业等权M0，正式指标空',evidence='audit/coverage.csv',verdict='disabled',reason=why,missing_data=more,formula=form,unit='W/node',coefficient_source='仅限目标开始前结束且可读的独立同域历史，未估计',param_id=pid))
  registry.append(dict(param_id=pid,target=t,method=m,platform='none_qualified',boundary=gate,state='in_scope_only',business='matched',min_inputs=fields,coefficient=form,value='',unit='W/node',support_runs=0,support_hosts=0,validation_ref='results/decisions.csv',status='disabled',fallback='M0须独立合格，否则只报已知分项' if i else '已知分项或单位偏差',exclusion=why,provenance='audit/coverage.csv'))
 table('results/decisions.csv',decisions);table('registry/parameters.csv',registry)
 print('no issued values',len(registry),'checks',len(c))
if __name__=='__main__':go()
