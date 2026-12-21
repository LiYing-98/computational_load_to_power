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
def patch52(sealed):
 import ast
 root='revision/patch52/'
 before,after=[doc(root+k+'_52.json') for k in ('before','after')]
 failures={'F%02d'%n for n in range(1,10)}
 controls={'P%02d'%n for n in range(1,11)}
 assert before['exit_code']==1 and set(before['failed'])==failures and len(before['failed'])==9
 assert after['exit_code']==0 and after['failed']==[]
 for a in (before,after):
  assert a['frozen_diff_before']==a['frozen_diff_after']==[]
  assert set(a['checks'])==failures|controls
  assert all(v['ok']==(k not in a['failed']) for k,v in a['checks'].items())
 assert all(before['checks'][k]==after['checks'][k] for k in controls)
 frozen=unique(root+'frozen_diff','path')
 assert len(frozen)==24
 for k,a in frozen.items():assert a['expected']==a['before']==a['after']==sig(k) and a['changed']=='False' and a['passed']=='True',k
 db=doc('parameters/registry.json')
 assert not db['records'] and not db['events'] and not rd('parameters/target_bindings')
 assert len(rd('revision/acceptance_matrix'))==30 and doc('revision/acceptance.json')['version']=='5.1'
 tally=rd('parameters/coverage')
 assert sum(int(t['applicable']) for t in tally)==4944
 levels={}
 for mode,comp in itertools.product('PKX','BR'):
  v=[t for t in tally if t['mode']==mode and t['quantity'][0]==comp]
  n,calc,formal=[sum(int(t[j])for t in v) for j in ('applicable','calculable','formal')]
  assert (n,calc,formal)==(824,6 if mode=='X' else 0,0)
  levels[mode+comp]=dict(applicable=n,calculable=calc,formal=formal)
 table=rd('results/step6_interface')
 flags={k for k in table[0] if k.startswith('can_')}
 assert len(flags)==8 and len(table)==18329 and sum(r['row_type']=='demand' for r in table)==5502
 assert all(all(r[k]=='False' for k in flags) and r['observed_event']=='False' and not r['predicted_W'] for r in table)
 fields=unique('results/field_dictionary','field')
 assert all('禁止' in fields[k]['definition'] for k in ('predicted_W','direct_W','split_W','residual_W'))
 old=doc('reproducibility/replay_current.json')
 assert old==doc('reproducibility/replay_previous.json')==doc('revision/tests/first_fingerprints.json')
 changed=sorted(k for k,h in old.items() if sig(k)!=h)
 assert len(old)==309 and changed==['results/field_dictionary.csv']
 a=doc(root+'approval.json')
 assert a['synthetic'] and a['count']==len(a['each'])==346 and a['after_return']==a['after_failed']==0
 assert all(x['after']['passed'] for x in a['each'])
 assert doc(root+'arithmetic/after.json')['passed']==84 and doc(root+'events/after.json')['failed']==0
 assert doc(root+'mask/after.json')['exit_code']==0
 replay=doc(root+'mask/replay.json')
 assert replay['exit_code']==0 and replay['changed']==[] and len(replay['sha256'])==24
 assert all(sig(k)==h['reference']==h['replay'] for k,h in replay['sha256'].items())
 assert replay['audit']['legacy_replay_n']==replay['audit']['new_n']==10752
 methods={(p.stem,cl.name,m.name) for p in (P/'tests').glob('test*.py') for cl in ast.parse(p.read_text('utf-8-sig')).body
          if isinstance(cl,ast.ClassDef) for m in cl.body if isinstance(m,ast.FunctionDef) and m.name.startswith('test_')}
 old_n=sum(not mod.endswith('52') for mod,_,_ in methods)
 assert old_n==24 and len(methods)==38
 assert len(rd('tests/query_results'))==32 and all(v['passed']=='True' for v in rd('tests/query_results'))
 assert Counter(r['origin']for r in rd('tests/ledger_results'))=={'kit':42,'extension':110}
 assert all(r['passed']=='True'for r in rd('tests/ledger_results'))
 if sealed:
  result=doc(root+'acceptance.json')
  assert result['status']=='PASS' and result['version']=='5.2' and result['methods']==len(methods)
  assert doc(root+'review51_after.json')['exit_code']==0
  assert doc(root+'history_after.json')['changed']==doc(root+'history_before.json')['changed']==[]
  matrix=unique(root+'acceptance_52','编号')
  assert set(matrix)==failures|controls|{'S01','S02','S03','S04','D01','D02','D03'}
  for r in matrix.values():
   assert r['状态']=='通过' and all(r.values())
   for f in r['证据路径'].split('|'):assert (P/root/f).is_file(),f
  run=doc(root+'regression.json')
  assert len(run)==5 and all(t['exit_code']==0 for t in run)
  ran=set(re.findall(r'\((test_\w+)\.(\w+)\.(test_\w+)\) \.\.\. ok',run[0]['stderr']))
  assert ran==methods and ('Ran %d tests'%len(methods)) in run[0]['stderr']
 return dict(program='5.2',table_schema='5.1',methods=len(methods),original=old_n,frozen=len(frozen),
             repro_fixed=9,positive=10,changed_derived=changed,coverage=levels,enabled_permissions=0)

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
 r['program_patch']=patch52(not sys.argv[1:])
 r['version']='5.2'
 print(json.dumps(r,ensure_ascii=False))
