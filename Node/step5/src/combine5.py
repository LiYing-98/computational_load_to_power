from common5 import *
sys.path.insert(0,str(R))
from lookup import ask,job_for,normalize
from ledger5 import grants,scale
def merge():
 dat={};core=set(header('windows'))
 for table,key in zip(['sources','hosts','deployments','channels','windows','pairs'],['source_id','host_id','deployment_id','channel_id','window_id','pair_id']):
  rows=[]
  for d in ['evidence/bw_','evidence/base_','orfeo/','trace/','compressed/','extra/','cooling/']:
   f=d+table+'.csv'
   if not (R/f).exists():
    assert f=='evidence/base_pairs.csv';continue
   for v in read(f):
    if table=='windows':
     v={k:x for k,x in v.items()if k in core or k in ('N_W','G_W','B_W','C_W','R_W','R_proxy_W','C_proxy_W','B_arithmetic_W','R_arithmetic_W','model','level','installed_gpus','active_gpus','statistic','boundary','unit','mask_id','joined_mask','mask_X','N_Wh','G_Wh','B_Wh','R_Wh','G0_W','G1_W','join_NG','join_NGC','coverage','observed_s','passed95','PDU_W','rack_W','X_W','B_lo','B_hi','R_lo','R_hi','B_lo_W','B_hi_W','R_lo_W','R_hi_W','reported_windows','nominal_total_s','C_scope','G_scope','dram_scope','check_sum_s','mask_sum','C_check_W','Sum_check_W','check_status','sum_channel_id','pass95_NG','pass95_NGC')}
    rows.append(dict(v,detail=f))
  if table=='sources':
   ref=next(r for r in read('history/directory.csv')if r['source_id']=='TP'and r['stage']=='Node4')
   rows.append(dict(source_id='S01',study_id='TPB',family_id='TokenPowerBench',title='TokenPowerBench',version='9a50272213885bd9bba8427e34ebdf345c2204fe',url=ref['safe_base_url'],locator='history/tpb.csv',accessed='2026-12-20',license='see original',original_unit='J and W',data_level='reported aggregate',input_sha256=sha('history/tpb.csv'),notes='IPMI candidate only',detail='history/tpb_conditional_X.csv'))
  assert len(set(r[key]for r in rows))==len(rows) and all(r[key]for r in rows),table
  dat[table]={r[key]:r for r in rows}
  if table=='pairs':
   for r in rows:
    a,b=[dat['windows'][r[k]]for k in ('from_window','to_window')]
    for col in ['source_id','family_id']:r[col]=a[col]
    for col in ['host_id','deployment_id','boundary','statistic','installed_gpus','active_gpus']:
     r[col]=r.get(col)or '|'.join(dict.fromkeys((a.get(col,''),b.get(col,''))))
    for k in 'NGCBR':
     v=num(r.get('delta'+k+'_W'))
     if v!=None and a.get(k+'_W')and b.get(k+'_W'):assert abs(v-float(b[k+'_W'])+float(a[k+'_W']))<1e-4,r['pair_id']
  out('evidence/'+table+'.csv',rows,header(table))
 for r in dat['windows'].values():
  for k,j in [('source_id','sources'),('host_id','hosts'),('deployment_id','deployments')]:assert r[k]in dat[j]
 return dat
def project(t,job,reg,links=()):
 if t['target_id']!=job.get('target_id') or t['usage_mode']!=job.get('use_mode'):raise ValueError('错配目标')
 valid=yes(t['applicable']);mode=t['usage_mode'];quant=t['quantity']
 a=ask(job,reg)[0] if valid else {}
 formal=a.get('formal',False)
 diag=mode=='X' and a.get('status','').startswith('原报')
 calc=formal or diag
 linked=calc or a.get('status')=='条件情景'
 info={}
 if formal:
  bound=normalize(job)
  rates={k:format(bound[k+'_req_s'],'.15g') if k+'_req_s' in bound else '' for k in ('from','to')}
  info=dict(active_gpus=bound.get('active_gpus',''),from_rate=rates['from'],to_rate=rates['to'],
            plan_req_s='→'.join(s for s in rates.values() if s) or t['planned_level'])
 return dict(**info,target_id=t['target_id'],group_id=t['group_id'],mode=mode,quantity=quant,applicable=valid,clue=bool(links),links=' '.join(sorted(set(links))),calculable=calc,formal=formal,transfer=bool(formal and a['can_plan']),refused=valid and not calc,source_id=a.get('source','') if linked else '',keys=a.get('keys','') if linked else '',diagnostic_W=a['value_W'] if diag else None,predicted_W=a['value_W'] if formal else None,reason=a.get('reason',t['exclusion']),direct=a.get('direct',False) if quant.startswith('B') else None,split=a.get('split',False) if quant.startswith('B') else None,status=a.get('status','不适用'),conditional_W=a.get('value_W') if a.get('status')=='条件情景' else None,**{k:a.get(k) for k in 'residual family_id host_id deployment_id version model calibration_ref record_id route direct_key split_key residual_key direct_W split_W residual_W direct_evidence split_evidence residual_evidence total_kW energy_MWh'.split()})
def request_for(t,cases,extra):
 if t['usage_mode']=='X' and t['case_ids'] and t['quantity'][1:] in ('2','22'):
  j,=t['case_ids'].split();q=dict(cases[j],target_id=t['target_id'],use_mode='X',target=('d' if len(t['quantity'])==3 else '')+t['quantity'])
  if len(t['quantity'])==2:q.update(from_state='',from_req_s='')
  return q
 return job_for(t,extra)
def score(d):
 b={r['reference_id']:r for r in read('parameters/base.csv')};cases={r['case_id']:r for r in read('examples/planning_cases.csv')}
 reg=json.loads((R/'parameters/registry.json').read_bytes())
 rows=[];summary=[];maps=[]
 supplement=read('parameters/target_bindings.csv')
 binding={r['target_id']:r for r in supplement}
 assert len(binding)==len(supplement) and set(binding)<={r['target_id'] for r in read('scope/targets_v1.csv')}
 for t in read('scope/targets_v1.csv'):
  valid=yes(t['applicable']);quant=t['quantity'];q=quant[0];s=quant[1:];mode=t['usage_mode'];end=t['to_state'];links=[]
  # Clues are keyed upstream sources for an endpoint; they need not identify a deployment.
  for k in t['step3_refs'].split():
   v=b[k];st0=v['state']
   if ('0'in s and st0=='reported_idle'and (v['N_b_W']or v['lower_exclusive_W']))or('1'in s and st0=='resident_unknown'and t['deployment_id'].startswith('Qwen'))or('2'in s and(st0=='running'or k=='N09')):links.append(v['source_id'])
  if '2'in s:
   if 'Blackwell'in t['gpu_sku']:links.append('S02')
   if t['platform']=='Kestrel':links.append('NLR')
   if 'ML.ENERGY'in t['platform']:links.append('MLENERGY')
   if 'TokenPowerBench'in t['platform']:links.append('TPB')
  if s=='0' and t['gpu_sku']=='B200' and t['installed_gpus']=='8':links.append('L5-N06')
  if s=='0' and t['gpu_sku']=='H100 SXM' and t['installed_gpus']=='8':links+=['L5-F01','L5-F02']
  if not valid:links=[]
  job=request_for(t,cases,binding.get(t['target_id']))
  row=project(t,job,reg,links);rows.append(row)
  maps.append(dict(target_id=t['target_id'],status=row['status'],request_json=json.dumps({k:v for k,v in job.items() if v!='' and k not in ('case_id','review_note')},ensure_ascii=False,sort_keys=True),**{k:row.get(k) or job.get(k,'') for k in 'host_id version family_id source_id keys model deployment_id calibration_ref target_start target_parent target_reading time_scale_s from_state to_state from_req_s to_req_s route direct split'.split()}))
 out('validation/target_map.csv',maps)
 for key,v in groups(rows,'mode','quantity').items():
  # Count distinct measured evidence keys across the eligible routes. A pair can
  # reuse its endpoints. X windows and signed P/K evidence have separate namespaces.
  if key[0]=='X':
   keys={k for r in v for k in r['keys'].split('|') if k}
   meas=[d['windows'][k] for k in keys if k in d['windows']]
  else:
   keys={r[a+'_evidence'] for r in v if r['formal'] for a in ('direct','split','residual') if r[a]}
   meas=list({x['evidence_id']:x for x in reg.get('evidence',[]) if x['evidence_id'] in keys}.values())
  summary.append(dict(mode=key[0],quantity=key[1],total=len(v),**{k:sum(bool(x[k])for x in v)for k in ['applicable','clue','calculable','formal','transfer','refused']},direct=sum(bool(x['direct'])for x in v)if key[1][0]=='B'else None,split=sum(bool(x['split'])for x in v)if key[1][0]=='B'else None,families=len(set(x['family_id']for x in meas)),hosts=len(set(x['host_id']for x in meas)),known_sessions=len(set(x['session_id']for x in meas if x.get('session_id'))),source_means=len(meas)))
 out('validation/all_targets.csv',rows);out('parameters/coverage.csv',summary)
 overall=[]
 for (mode,),v in groups(rows,'mode').items():
  bq=[r for r in v if r['quantity'].startswith('B')and r['applicable']]
  for route in ['direct','split']:
   m=[r for r in bq if r[route]]
   overall.append(dict(mode=mode,route=route,total_B=len(bq),n=len(m),refused=len(bq)-len(m),refusal_rate=1-len(m)/len(bq),unique_keys=len({r.get(route+'_evidence') or r['keys'] for r in m}),official=sum(r['formal']for r in m),note='X按终点及双端原报算术，非预测；P K 须准入'))
 out('validation/route_coverage.csv',overall)
 print('cover',[(r['mode'],r['n'])for r in overall])
 return rows
def params(d):
 p=[];sums=[]
 for x in d['windows'].values():
  k=x['evidence_grade']
  if x.get('B_arithmetic_W')or x.get('passed95')and not yes(x['passed95']):continue
  if x['source_id']=='O5N':
   if x['duration_s']!='900':continue
  for y in 'BR':
   w=x.get(y+'_W')or x.get(y+'_arithmetic_W')or x.get(y+('_NG_W'if y=='B'else'_NGC_W'))or x.get(y+'_proxy_W')
   if not w:continue
   sec=x['valid_NG_s' if y=='B'else 'valid_NGC_s']
   sec=sec or x.get('observed_s')
   if x['source_id']=='O5N'and float(sec)<855:continue
   p.append(dict(key=x['window_id'],host=x['host_id'],source=x['source_id'],deployment=x['deployment_id'],state=x['state'],level=x['plan_req_s'],component=y+('_proxy'if x.get(y+'_proxy_W')else''),conditional_W=w,seconds=sec,boundary=x.get('boundary'),grade=k,qualified=x['eligible_'+y],reason=x['exclusion']))
 for key,g in groups(p,'source','host','deployment','state','component').items():
  v=list(map(lambda t:float(t['conditional_W']),g))
  sums.append(dict(zip(('source','host','deployment','state','component'),key),n=len(v),mean_W=st.mean(v),median_W=st.median(v),low=min(v),high=max(v),sd=st.stdev(v)if len(v)>1 else None,seconds=sum(float(r['seconds'])for r in g)if all(r['seconds']for r in g)else None,grade=g[0]['grade'],qualified=all(yes(r['qualified'])for r in g),reason=g[0]['reason'],meaning='跨档或跨时离散度；参见分表同档重复'))
 out('parameters/conditions.csv',p);out('parameters/group_stats.csv',sums)
 use=[r for r in d['pairs'].values()if not r.get('passed95')or yes(r['passed95'])]
 out('parameters/changes.csv',[{k:r.get(k)for k in header('pairs')+['source_id','family_id','detail','passed95','deltaR_proxy_W','deltaC_proxy_W']}for r in use])
 out('parameters/change_summary.csv',[dict(source_id=key[0],host=key[1],deployment=key[2],contrast=key[3],n=len(v),unique_baseline=len(set(i['from_window']for i in v)),actual_events=sum(yes(i['observed_event'])for i in v),**{y+'_'+direction:sum(num(i['delta'+y+'_W'])*sgn>0 for i in v if i.get('delta'+y+'_W'))if any(i.get('delta'+y+'_W')for i in v)else None for y in ('B','R','R_proxy') for direction,sgn in [('up',1),('down',-1)]})for key,v in groups(use,'source_id','host_id','deployment_id','contrast').items()])
def main():
 for f,h in json.loads((R/'scope/lock.json').read_bytes())['sha256'].items():assert sha(f)==h
 d=merge();score(d);params(d)
if __name__=='__main__':main()
