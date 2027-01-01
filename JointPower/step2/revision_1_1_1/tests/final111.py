"""Link the two acceptance levels without recertifying stale evidence. The final external ZIP gate is separate."""
from pathlib import Path
import sys,collections,hashlib,subprocess,json,csv,gzip,time,functools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical111
from materials111 import A,N,U,MF,LOCK,sha,rows,pre
from stable111 import encode,atomic,table,load_json as read,require_bytes,loads
ROOT='ROOT/JointPower/step2/revision_1_1_1'
M=N/'acceptance111.json';C=N/'acceptance_matrix111.csv'
compact=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
@functools.lru_cache(None)
def dig(f):
 assert (N/f).resolve().is_relative_to(N)
 return sha(N/f)
def replay():
 for k in ['materials111','judge','log111_check','dep111_check','cmd111_check','ser111','physical111']:
  cmd=[sys.executable,'-I','-S','-B','-X','utf8','tests/'+k+'.py']
  p=subprocess.run(cmd,cwd=N,capture_output=True)
  if p.returncode:raise ValueError(k+' '+p.stderr.decode('utf8')[-780:])
  assert p.stdout.strip(),k
def controls(key,label,args):
 src=U/'controls'/(key+'.py');f='logs/'+label+'.json';v=read(N/f)
 assert v['command']==['python','-I','-S','-B','-X','utf8',ROOT+'/'+src.relative_to(N).as_posix(),*args],key
 assert v['script_sha256']==sha(src) and v['cwd']==ROOT and v['start_ns']>read(A/'plan111.lock')['time_ns'] and v['end_ns']>v['start_ns']
 assert type(v['exit']) is int and v['exit']==0 and type(v['pid']) is type(v['start_ns']) is type(v['end_ns']) is int and v['pid']>0 and not v['stderr']
 z=loads(v['stdout']);assert z['status']=='PASS'
 return f,z
def common(old,plans):
 out=[]
 def add(i,x,file):
  tag='CHK-'+i
  out.append(dict(id=tag,negative=False,passed=True,expected=plans[tag]['rule'],actual=x,evidence=file))
 q=read(A/'physical111/check.json');r=read(A/'restart.json')
 assert q['status']==r['status']=='PASS'
 data=q['tracks']; assert data.keys()==r['checks'].keys()==physical111.T.keys()
 pairs={p['pair'].removeprefix('results/'):p for p in r['matched']}
 assert set(pairs)=={k for k in data if k.endswith('_resume')}
 for k,x in data.items():
  v=r['checks'][k];assert x['run_id']==v['identity'] and x['processes']==len(set(v['workers']))
  add('01/'+k,dict(identity=v['identity'],groups=x['layers'],workers=v['workers'],starts=v['starts'],checkpoint_count=v['checkpoints'],age_checks=v['checks_of_running_jobs']),'audit/restart.json#checks/'+k)
  if k in pairs:
   p=pairs[k];assert p['max_error']==0 and p['first_difference'] is None and p['compared_checkpoints']
   assert len(v['workers'])>1 and v['restored']
   add('01/'+k+'.restart',dict(comparison=p,restored=v['restored']),'audit/restart.json#matched/'+str(r['matched'].index(p)))
  add('02/'+k,x,'audit/physical111/check.json#tracks/'+k)
 part=loads(read(N/'logs/partial11.json')['stdout'])
 assert part['status']=='PASS' and part['windows']==35 and part['cases']==7 and part['input_sha256']==sha(A/'partial_windows.json')
 add('01/partial',part,'logs/partial11.json#stdout')
 z=read(A/'core/change3.json')
 sec=[(v['training']['row']['job_id'],v['training']['age_s'],v['overlap_s']) for v in z['segments']]
 assert sec==[('C1',108076,1),('C2',0,2)] and z['run_id']==data['C/compat750']['run_id']
 midnight=[(v['offset'],v['age_s']) for v in read(A/'core/seconds.json') if v['offset'] in (86399,86400,86401,172799,172800,172801)]
 assert midnight==[(86399,89999),(86400,90000),(86401,90001),(172799,68322),(172800,68323),(172801,68324)]
 add('01/trace',dict(transition=sec,midnight=midnight,inside=read(A/'state/proof.json')['interior']),'audit/core/change3.json#segments')
 short={k:[v['integration'][f] for f in ['unmet_s','shortfall_kWh','out_band_s']] for k,v in data.items() if k.startswith('B/')}
 assert all(row[0]==(26 if 'low' in k else 44 if 'high' in k else 40) and row[2]==0 for k,row in short.items())
 add('02/shortage',short,'audit/physical111/check.json#tracks')
 for key,label in [('roles','roles111'),('cli23','cli23_111'),('compare16','compare16_111')]:
  path,v=controls(key,label,[ROOT] if key=='cli23' else ['--base',ROOT[:-2],'--candidate',ROOT])
  if key=='roles':assert v['pairs']==36 and v['kv_used']==6 and v['kv_unused']==30 and v['tracks']==len(data)
  elif key=='cli23':assert v['cases']==len(set(v['id_list']))==23 and v['run_py']==sha(N/'run.py')
  else:
   assert v['tracks']==len(data) and v['restart_pairs']==len(pairs) and v['base_manifest_sha256']==MF and v['totals']['segments.csv.gz']==q['totals']['events']
   v={k:x for k,x in v.items() if k!='comparisons'}
  add('03/'+key,v,path+'#stdout')
 a=read(N/'acceptance.json')
 assert a['status']=='PASS' and a['scores']==counts(old) and a['requirements']==len(rows(U/'reference/requirements_1_1.csv'))
 add('03/old94',a['scores'],'acceptance.json#scores')
 p=read(A/'delivery/preflight.json')
 assert p['manifest_negative'] is p['recovered'] is p['real_project'] is True
 assert p['negative']['invocation']['exit']==1 and 'manifest mismatch audit/core/user.json' in p['negative']['observed']
 assert p['repaired']['exit']==p['live']['exit']==0 and p['status']==p['resume']['status']=='PASS' and set(p['queried'])==set('ABCD')
 add('04/preflight',dict(index=p['index'],corruption=p['negative']['observed'],repaired=p['repaired']['exit'],project=p['resume'],external='review/check_package.py + receipt.json outside zip'),'audit/delivery/preflight.json')
 b=read(A/'protect/before.json');z=read(A/'protect/after.json')
 assert not any((b['changed_since_base'],z['changed'],z['changed_meta'])) and z['files']==len(b['files'])
 assert all(dig(f)==h for f,h in read(A/'initial111.json')['source'].items())
 add('04/protected',z,'audit/protect/after.json')
 return out
def counts(items):
 st=collections.Counter(x['status'] for x in items)
 return dict(tested=st['PASS']+st['FAIL'],passed=st['PASS'],failed=st['FAIL'],blocked=st['BLOCKED'],not_run=st['NOT_RUN'],expected_rejections=sum(x['status']=='PASS' and x['negative'] for x in items))
def deliver():
 pre()
 oldp=read(A/'original_ids.json.gz');old=read(A/'tests.json')
 assert oldp.keys()==old.keys()
 req=rows(U/'reference/requirements_1_1.csv');extra=rows(U/'templates/acceptance_delta.csv')
 rules={r['id']:r for r in req+extra}
 assert len(rules)==len(req)+len(extra)
 changes=[]
 for i,x in old.items():
  p=oldp[i]
  assert x['id']==i and x['status']=='PASS' and x['negative'] is p['negative'] and x['requirement']==p['requirement'] and x['requirement']==i.split('/')[0],i
  assert 'actual' in x and 'expected' in x and type(x['exit']) is int and x['sha256']==dig(x['source']),i
  if encode(p['expected'])!=encode(x['expected']):
   changes.append(dict(id=i,previous=p['expected'],current=x['expected'],basis=x['source'],receipt=x['sha256']))
  assert x['process']['command_logs'] and all(dig(k)==v for k,v in x['process']['command_logs'].items()),i
 draft=read(A/'plan_root111.json');pfiles={k:'audit/plan_root111.json' for k in draft}
 group={}
 for section in ['dep','cmd','log','ser']:
  f='audit/plan_'+section+'111.json'
  if section!='ser':
   cases=read(N/f)['cases']
   if type(cases)==list:
    byid={c['id']:c for c in cases}
    assert len(byid)==len(cases);cases=byid
   assert not set(cases)&draft.keys()
   pfiles.update({i:f for i in cases});draft.update(cases)
  group[section]=read(A/(section+'111/cases.json'))
 group['chk']=common(list(old.values()),draft)
 new={};observed=[];caseplan=[]
 for name,data in group.items():
  file='audit/'+name+'111/cases.json'
  for x in data:
   i=x['id'];p=draft[i];tag=i.split('/')[0];key=tag.split('-')[0]
   assert key==name.upper() and tag in rules and i not in old and i not in new,i
   expectation=p.get('expected',p.get('rule'))
   assert x['passed'] is True and x['negative'] is p['negative'] and type(x['negative']) is bool and encode(x['expected'])==encode(expectation) and x['actual'] is not None,i
   src,_,ptr=x['evidence'].partition('#');h=dig(src)
   if 'sha256' in x:assert x['sha256']==h,i
   new[i]=dict(id=i,requirement=tag,status='PASS',negative=x['negative'],expected=expectation,actual=x['actual'],pointer=x['evidence'],sha256=h,source=file)
 assert draft.keys()==new.keys()
 assert {x['requirement'] for x in old.values()}=={r['id'] for r in req}
 assert {x['requirement'] for x in new.values()}=={r['id'] for r in extra}
 oldlist=list(old.values());newlist=list(new.values())
 def head(i):
  return i.split('/')[0]
 def source_log(i,x):
  if i in old:return x['process']['command_logs']
  key=head(i).split('-')[0]
  tag=i.split('/',1)[1]
  f=x['pointer'].partition('#')[0]
  if key=='CHK':
   refs={'roles':'roles111','cli23':'cli23_111','compare16':'compare16_111','old94':'judgeread11','trace':'small_trace','partial':'partial11','shortage':'site_shortage','preflight':'preflight11','protected':'protect11'}
   v=['logs/'+refs[tag]+'.json'] if tag in refs else ['audit/processes/results_'+tag.split('.')[0].replace('/','_')+'.json','logs/numeric111.json']
  elif key=='DEP':v=['logs/dep111_'+s+'.json' for s in ('study','query','probes')]
  elif key=='SER':v=['audit/ser111/replays.json']
  elif key=='CMD':v=[f] if f.startswith('logs/') else ['logs/evd_fault11.json']
  elif key=='LOG':v=['audit/log111/raw.json.gz','logs/log111_offline.json']
  return {j:dig(j) for j in v}
 for x in oldlist+newlist:
  i=x['id'];tag=head(i);orig=i in old
  f='audit/original_ids.json.gz' if orig else pfiles[i]
  p=oldp[i] if orig else draft[i]
  spec=rules[tag];logs=source_log(i,x)
  a=x['actual'] if type(x['actual'])==dict else {}
  field=x['source'] if orig else x['pointer'].partition('#')[0]
  target=x.get('target_exit',x.get('exit',a.get('declined',a.get('exit',''))))
  plan=p.get('expected',p.get('rule'))
  note='继承 ID。本次重验与原执行证据见逐例索引' if orig else '新增断言。嵌套的多入口试验按锁定 ID 计一次'
  pointer='audit/tests.json#'+i if orig else x['source']+'#'+str(next(ix for ix,r in enumerate(group[tag.split('-')[0].lower()]) if r['id']==i))
  command=x.get('entry','python -I -S -B -X utf8 tests/'+({'DEP':'dep111_check','LOG':'log111_check','SER':'ser111','CMD':'cmd111_check','CHK':'final111'}.get(tag.split('-')[0],'judge'))+'.py')
  caseplan.append(dict(case_id=i,requirement_ids=tag,inherited_ids=i if orig else spec.get('previous_refs',''),scenario=i.split('/',1)[-1],mode='recheck' if orig else 'delta',command_template=compact(command) if type(command)==list else command,input_reference=f+'#'+i,change='继承项映射' if orig else spec['scope'],condition=spec['criterion'],expected_type='predicate / typed' if type(plan)==str else type(plan).__name__,allow_null=('按原判据' if orig else 'false'),expected_value_or_rule=compact(plan),independent_source=p.get('independent',('audit/plan11/lock.json' if orig else U.name+'/templates/acceptance_delta.csv#'+tag)),abs_tol='原专项阈值' if orig else '见条款',rel_tol='见条款',unit='按字段',expected_stage=tag,expected_reason='预期拒绝' if p['negative'] else '正向校验',expected_target_exit='以各子计划为准',expected_runner_exit='按入口规则',evidence_path=pointer))
  observed.append(dict(case_id=i,plan_sha256=dig(f),code_version='1.1.1',run_id=a.get('run_id',a.get('identity','')),command_log=compact(list(logs)),command_sha256=compact(list(logs.values())),runner_exit=x.get('process',{}).get('runner_exit','见原始记录'),target_exit=target,observed_stage=x.get('stage',tag),observed_reason=x.get('code') or x.get('pointer') or x['scenario'],actual_source=field,actual_sha256=dig(field),pointer=pointer,comparator=x.get('tolerance','按锁定计划和独立断言'),max_abs=x.get('max_error',''),max_rel='',location=x.get('where',i),expected_rejection=x['negative'],status=x['status'],note=note))
 matrix=[];allrows=oldlist+newlist
 for tag,spec in rules.items():
  entries=[x for x in allrows if x['requirement']==tag]
  assert entries
  stats=counts(entries)
  assert stats['passed']==len(entries)
  matrix.append(dict(id=tag,scope=spec['scope'],previous_refs=spec.get('previous_refs',tag),criterion=spec['criterion'],status='PASS',case_ids='|'.join(r['id'] for r in entries),**stats,max_diff='见逐例与分量表',evidence_path='audit/observations111.csv#'+tag,notes='另核对外层正式解压回执' if tag=='CHK-04' else '按唯一 ID 计数'))
 counts_by_section={k:counts([x for x in newlist if x['requirement'].startswith(k.upper()+'-')]) for k in group}
 inherited=counts(oldlist)
 assert inherited==read(N/'acceptance.json')['scores']
 report=dict(status='PASS',scope='internal checks only; final decision also requires external receipt + check_package.py',formal=False,frozen=False,plan=LOCK,requirements=len(matrix),inherited_requirements=len(req),additional_requirements=len(extra),scores=counts(allrows),inherited=inherited,delta=counts(newlist),by_group=counts_by_section,prior_verification_separate=dict(baseline_manifest=MF,commands=len(loads((A/'baseline111/oldfull.out').read_bytes().split(b'\n',1)[1])['commands']),double_counted=False),updated_expectations=len(changes))
 files={A/'chk111/cases.json':encode(group['chk']),A/'expected_changes111.json':encode(changes),A/'case_plan111.csv':table(caseplan),A/'observations111.csv':table(observed),C:table(matrix)}
 report['index']={f.relative_to(N).as_posix():hashlib.sha256(v).hexdigest() for f,v in files.items()}
 files[M]=encode(report)
 return files
if __name__=='__main__':
 if not __debug__ or sys.argv[1:] not in ([],['--record']):raise ValueError('unsupported flags')
 try:
  replay()
  for f,v in deliver().items():
   if '--record' in sys.argv:atomic(f,v)
   require_bytes(f,v)
  print(compact(read(M)))
 except Exception:
  if '--record' in sys.argv:
   for p in [M,C]:p.unlink(missing_ok=True)
  raise

