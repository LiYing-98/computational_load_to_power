"""Independent review from distributable derived data only. No third-party packages."""
import csv,json,hashlib,math,statistics as s,itertools,sys,re
from collections import Counter,defaultdict
from pathlib import Path
P=Path(__file__).resolve().parents[1]
def rd(n):
 with (P/(n+'.csv')).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def doc(n):return json.loads((P/n).read_bytes())
def sig(n):return hashlib.sha256((P/n).read_bytes()).hexdigest()
def unique(n,k):
 v=rd(n);d={x[k]:x for x in v};assert ''not in d and len(d)==len(v),(n,k);return d
def eq(a,b,tol=1e-6):assert abs(float(a)-float(b))<tol,(a,b)
def pc(err):
 a=sorted(abs(x) for x in err);h=(len(a)-1)*.90
 return a[int(h)]+(h-int(h))*(a[math.ceil(h)]-a[int(h)])
def supplemental():
 from statistics import mean
 metrics={}
 for r in rd('revision/blackwell/calibration'):
  key=(r['rate'],r['quantity'],r['operator'])
  assert key not in metrics
  tests=[z for z in rd('revision/blackwell/calibration_errors') if (z['rate'],z['quantity'],z['operator'])==key]
  assert len({x['test'] for x in tests})==len(tests)==8
  errors=[float(x['predicted_W'])-float(x['observed_W']) for x in tests]
  eq(mean(errors),r['bias_W']);eq(mean(map(abs,errors)),r['MAE_W']);eq(pc(errors),r['P90_W']);eq(max(map(abs,errors)),r['max_W'])
  for t in (5,10,20,50):eq(sum(abs(x)>t for x in errors)/8,r['rate_over_'+str(t)+'W'])
  metrics[key]=r
 assert len(metrics)==20
 folds=rd('revision/blackwell/folds');assert len(folds)==180
 for r in folds:
  if r['route']=='split':eq(float(r['error_W'])**2,float(r['eC_W'])**2+float(r['eR_W'])**2+float(r['cross_W2']))
 mask=doc('revision/orfeo/mask/audit.json')
 assert mask['legacy_replay_n']==mask['new_n']==len(rd('revision/orfeo/mask/comparison'))
 assert not mask['missing_inputs'] and max(mask['max_abs_legacy_vs_archive'].values())<1e-6
 checks=rd('revision/orfeo/mask/independent')
 assert all(abs(float(v))<1e-6 for r in checks for k,v in r.items() if k.startswith('max_') and v)
 routes=doc('revision/orfeo/routes/check.json')
 assert routes['status']=='PASS'
 for path,h in routes['inputs'].items():assert sig(path)==h
 assert sig('parameters/registry.json')==doc('revision/tests/original/worktree.json')['registry']
 for k in ['approval','bidirectional','entry_consistency','account/actions','account/gpu','account/scaling']:
  a=rd('revision/tests/'+k);assert a and all(x['passed']=='True' for x in a)
 answered=Counter(x['mode'] for x in rd('validation/all_targets')if x['calculable']=='True')
 assert answered=={'X':12} and all(x['formal']=='False' for x in rd('validation/all_targets'))
 return dict(calibration_cells=len(metrics),folds=len(folds),raw_check_groups=len(checks),mask_changes=len(mask['recovered_NGC_support']),comparison=routes['status'],calculable_by_mode=dict(answered))
def history():
 assert len(unique('history/interface_keys','row_id'))==8197
 assert len(unique('history/reference_links','reference_id'))==67
 for r in rd('history/J4_windows'):
  assert r['unit']=='W/通道';eq(float(r['kept_J'])/float(r['effective_s']),r['historical_W'])
 table=rd('history/pair_errors')
 for r in rd('history/p90'):
  sub={x['pair']:float(x['prediction_W'])-float(x['truth_proxy_W'])for x in table if x['mode']==r['mode']and x['model']==r['model']}
  assert len(sub)==int(r['pairs']);eq(pc(sub.values()),r['revised_P90_W'])
 assert all(r['passed']=='True'for r in rd('tests/ledger_results')+rd('tests/query_results'))
 vals={x['reference_id']:x for x in rd('audit/idle_recheck')}
 for r in vals.values():
  eq(float(r['N_W'])-float(r['G_W']),r['B_arithmetic_W'])
  if r['C_W']:eq(float(r['B_arithmetic_W'])-float(r['C_W']),r['R_arithmetic_W'])
 eq(vals['N03']['R_arithmetic_W'],217.471)
 assert vals['F04']['grade']=='auxiliary_connector_only'and vals['N04']['grade']=='incompatible_quantile'
 for r in rd('history/tpb_conditional_X'):eq(float(r['ipmi_candidate_W'])-float(r['visible0_W'])-float(r['visible1_W']),r['signed_X_W'])
def bw():
 w=unique('evidence/bw_windows','window_id');pred=unique('validation/bw_predictions','prediction_id');scores=defaultdict(list);n=0
 for r in w.values():
  eq(float(r['N_W'])-float(r['G_W']),r['B_W']);eq(float(r['B_W'])-float(r['C_W']),r['R_W'])
  assert abs(float(r['R_W'])-float(r['DRAM_W'])-float(r['other_reported_W']))<=2.5
 for r in pred.values():
  eq(float(r['predicted_W'])-float(r['observed_W']),r['error_W'])
  if r['regime']not in ('level','adjacent'):continue
  k=r['deployment_id'];key=r['sample_id'].split('__');train=[x for x in w if w[x]['deployment_id']==k and x not in key]
  assert set(train)==set(r['train_keys'].split()) and len(set(key))==len(key)==(1 if r['regime']=='level'else 2)
  if len(key)==2:assert int(w[key[1]]['plan_req_s'])==2*int(w[key[0]]['plan_req_s'])
  def f(y,op,t):
   v=[float(w[u][y+'_W'])for u in train]
   if op=='median':return s.median(v)
   if op=='mean':return s.mean(v)
   x=lambda u:(math.log2 if op=='log'else float)(float(w[u]['plan_req_s']))
   model=s.linear_regression(list(map(x,train)),v)
   return model.intercept+model.slope*x(t)
  def p(t):
   m=r['model_id']
   if m.startswith('B_'):return f('B',m[2:],t)
   if m.startswith('CR_'):return f('C',m[3:],t)+f('R',m[3:],t)
   return sum(f(a[0],a[1:],t)for a in m.split('_'))
  b=lambda z:float(w[z]['B_W'])
  target=lambda op:op(key[-1])-(op(key[0])if len(key)==2 else 0)
  eq(target(p),r['predicted_W']);eq(target(b),r['observed_W'])
  for dep in [k,'ALL']:scores[r['regime'],dep,r['model_id']].append(target(p)-target(b))
  n+=1
 for r in rd('validation/bw_metrics'):
  v=scores[r['regime'],r['deployment_id'],r['model_id']];assert len(v)==int(r['n'])
  eq(pc(v),r['P90_W']);eq(max(map(abs,v)),r['max_W']);eq(s.mean(map(abs,v)),r['MAE_W']);eq(s.mean(v),r['bias_W'])
  for x in [5,10,20,50]:eq(sum(abs(m)>x for m in v)/len(v),r['rate_over_'+str(x)+'W'])
 for r in rd('validation/bw_cancellation'):eq(float(r['MSE_C_W2'])+float(r['MSE_R_W2'])+float(r['cross_W2']),r['MSE_B_W2'])
 for r in rd('validation/bw_conditional_node'):eq(r['error_N_W'],r['error_B_W'])
 return n
def orfeo():
 masks=defaultdict(list);counts=Counter();full=Counter();drift=defaultdict(list);n=0;paper=0
 for r in rd('orfeo/intervals'):
  g=masks[r['mask_id']];l,h=float(r['start_s']),float(r['end_s']);assert h>l and (not g or l>=g[-1][1]);g.append((l,h))
 for r in rd('orfeo/windows'):
  if r['source_id']=='O5P':
   for q in 'BR':eq(float(r['N_W'])-float(r['G_W'])-(float(r['C_W'])if q=='R'else 0),r[q+'_W'])
   paper+=1;continue
  n+=1;left=int(r['raw_locator'].split('@')[-1]);w=int(r['duration_s']);host=r['host_id']
  for mask in ['NG','NGC']:
   valid=sum(max(0,min(h,left+w)-max(l,left))for l,h in masks[host+mask]);eq(valid,r['valid_'+mask+'_s'])
   if valid<.95*w:continue
   k=mask+'_'+str(w);counts[k]+=1;full[k]+=int(abs(valid-w)<1e-6)
   a=float(r['N_'+mask+'_W'])-float(r['G_'+mask+'_W']);eq(a,r['B_'+mask+'_W'])
   if mask=='NGC':eq(a-float(r['C_NGC_W']),r['R_NGC_W'])
   if w==60:drift[host,mask,int(left>=43200)].append(a)
 hosts=set(k[0]for k in drift)
 ma=[s.mean(s.mean(abs(s.mean(drift[h,k,0])-x)for x in drift[h,'NGC',1])for h in hosts)for k in ['NGC','NG']]
 eq(ma[0],15.61,.0051);eq(ma[1],14.26,.0051)
 assert paper==8 and n==10752 and len(hosts)==7
 return dict(grid=n,passed95=dict(counts),complete=dict(full),same_and_expanded_mae=list(map(lambda v:round(v,5),ma)))
def links():
 for f,h in doc('scope/lock.json')['sha256'].items():assert sig(f)==h
 assert doc('scope/extension_lock.json')['sha256']==sig('scope/extension.md')
 targets=unique('scope/targets_v1','target_id');allq=unique('validation/all_targets','target_id');assert allq.keys()==targets.keys()and len(targets)==5502
 sets={k:set(unique('evidence/'+k+'s',k+'_id'))for k in ('source','host','deployment','channel')}
 w=unique('evidence/windows','window_id');pairs=unique('evidence/pairs','pair_id')
 for r in w.values():
  for k,v in sets.items():
   if k=='channel':
    assert set(re.split(r'[ ,|;]+',r['channel_ids']))-{''}<=v,r['channel_ids']
   else:assert r[k+'_id']in v
  assert all(r[k]=='False'for k in ('eligible_B','eligible_R'))
 for r in pairs.values():
  x,y=w[r['from_window']],w[r['to_window']]
  for k in ['N','G','C','B','R','R_proxy']:
   q=k+'_W'
   if r.get('delta'+q)and x.get(q)and y.get(q):eq(float(y[q])-float(x[q]),r['delta'+q])
 assert not doc('parameters/registry.json')['events']
 for r in rd('parameters/coverage'):
  sub=[q for i,q in allq.items()if targets[i]['usage_mode']==r['mode']and targets[i]['quantity']==r['quantity']]
  for k in ['applicable','clue','calculable','formal','transfer','refused']:assert sum(q[k]=='True'for q in sub)==int(r[k])
  assert int(r['formal'])==0 and int(r['applicable'])==int(r['refused'])+int(r['calculable'])
 for x in allq.values():
  if x['calculable']=='True':
   assert x['mode']=='X'
   ids=x['keys'].split('|');v=[float(w[i][x['quantity'][0]+'_W'])for i in ids]
   eq(x['diagnostic_W'],v[-1]-(v[0]if len(v)>1 else 0))
 table=unique('results/step6_interface','row_id');d=next(iter(table.values()))
 assert set(d)=={r['field']for r in rd('results/field_dictionary')}
 assert {r['target_id']for r in table.values()if r['row_type']=='demand'}==set(targets)
 for r in table.values():
  assert all(r[k]=='False'for k in d if k.startswith('can_'))
  if r['source_id']:assert r['source_id']in sets['source']
  if r['row_type']=='window':assert r['record_keys']in w
  if r['row_type']=='contrast':assert r['record_keys']in pairs
  assert sum(bool(r[k])for k in ['predicted_W','measured_W','derived_W','scenario_W','signed_delta_W'])<=1
 ans=rd('results/planning_answers')
 assert len(ans)==21 and len(set(r['case_id']for r in ans))==20
 assert [float(x['value_W'])for x in ans if x['mode']=='X']==[31,31,13]
 assert not any(r['value_W']for r in ans if r['mode']!='X'and r['status']!='条件情景')
 assert len(rd('measurement_plan/schedule'))==45 and sum(int(r['stable_s'])for r in rd('measurement_plan/schedule'))==13500
 for r in rd('results/scale'):
  v=float(r['single_W'])*int(r['nodes']or r['racks']or r['active_nodes'])/1000
  eq(r['power_kW'],v);eq(v*float(r['hours'])/1000,r['energy_MWh'])
 return dict(windows=len(w),pairs=len(pairs),targets=len(targets),interface=len(table),query_outputs=len(ans),kit_and_extension=len(rd('tests/ledger_results')),additional_queries=len(rd('tests/query_results')))
if __name__=='__main__':
 if not __debug__:raise RuntimeError('enable assertions')
 sys.path.insert(0,str(P/'reproducibility'))
 from review_relations import check
 history();r=dict(version='5.1',relations=check(),revision=supplemental(),BW_refit=bw(),ORFEO=orfeo(),registry=links(),status='PASS')
 if sys.argv[1:] not in ([],['--tables']):raise SystemExit(2)
 if not sys.argv[1:]:
  assert doc('reproducibility/public_check.json')==r
  for name in ('files','public_manifest'):
   for a in rd('reproducibility/'+name):
    assert sig(a['path'])==a['sha256'] and (P/a['path']).stat().st_size==int(a['bytes']),a['path']
 print(json.dumps(r,ensure_ascii=False))
