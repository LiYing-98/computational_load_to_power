"""Verify offline delivery; optionally rebuild from the original archived inputs."""
from common_rev import *
import importlib.metadata,platform
def formal():
 return sorted(p for d in B.iterdir() if not d.name.startswith('.') for p in ([d] if d.is_file() else d.rglob('*')) if p.is_file() and p!=B/'reproducibility/files.csv')
def digest(vals):return sha(json.dumps(vals,sort_keys=True,ensure_ascii=False).encode())
def compare(o,store=False):
 assert o!=B and o.is_relative_to(B/'.runtime')
 delta=[];logs=[];key='reproducibility/'
 for p in sorted(o.rglob('*')):
  n=p.relative_to(o).as_posix()
  if n.startswith('.') or not p.is_file():continue
  a=B/n;kind='exact'
  if sha(p)!=sha(a):
   x,y=read(a),read(p)
   if n in ['audit/end.json','audit/begin.json']:
    x.pop('utc');y.pop('utc');kind='only utc'
   elif n in [key+i+'.json' for i in ['review','baseline','after','compute','pre_fixed','end_fixed']]:
    x['args']=[z.replace('$OUT\\.runtime\\fixed','$FIXED') for z in x['args']]
    y['args']=[z.replace('$REPO\\Training\\step6\\revision','$OUT') for z in y['args']]
    kind='only fixed and output alias'
   assert x==y,n
  delta.append(dict(path=n,delivered=sha(a),repeated=sha(p),comparison=kind))
 print('rebuild',len(delta),collections.Counter(r['comparison'] for r in delta))
 def inside(n,*list_):return any(n.startswith(a) for a in list_)
 def outputs(tag,n):
  return {'common_rev_start':inside(n,'audit/begin','audit/initial.csv','audit/NOTICE','tests/before/',*[key+r+'.json' for r in ['kit','pre_local','pre_fixed','review','compute','baseline']]),
   'common_rev_after':inside(n,'tests/after/',key+'after.json'),'common_rev_finish':inside(n,'audit/end','audit/inputs',key+'end_fixed'),
   'visual':inside(n,'audit/visual_support','audit/initial_figures') or re.match('^figures/A0[1-5]',n),'charts':bool(re.match('^figures/(index|A0[6-9])',n)),
   'timechain':inside(n,'audit/timechain'),'eagle':inside(n,'results/eagle') and not inside(n,'results/eagle/same_'),
   'regrid':inside(n,'audit/regrid'),'transfer':inside(n,'audit/transfer','results/transfer'),'measure':inside(n,'results/measurement'),
   'checks':inside(n,'audit/independent','audit/recalc','results/eagle/same_'),'means':inside(n,'results/papers'),
   'hours_extra':inside(n,'tests/hour_extra','tests/omissions'),'scenarios':inside(n,'tests/planning','tests/prototype','plans/'),
   'catalog':inside(n,'results/clock.csv','results/candidates','results/errors','prototype/','cpu_patch/',key+'changes')}[tag]
 l={p.stem:read(p) for p in sorted((o/'.runtime/logs').glob('*.json'))}
 assert len(l)==15
 for v in delta:assert sum(bool(outputs(t,v['path'])) for t in l)==1,v['path']
 if not store:
  assert [v['path'] for v in delta]==[v['path'] for v in rows(B/key/'comparison.csv')]
  return
 table(key+'comparison.csv',delta)
 inputset={p:sha(B/p) for p in ['audit/begin.json','audit/initial.csv','audit/transfer_inputs.csv','audit/timechain_sources.csv','audit/timechain_archives.csv','audit/regrid.json','results/measurement/coverage.json','reproducibility/changes.csv','audit/protocol.md']}
 save(key+'input_set.json',inputset)
 for t,v in l.items():
  assert v['exit']==0 and v['program']==sha(B/v['command'].split()[2]),t
  save(key+'logs/'+t+'.json',v)
  group={i['path']:i['repeated'] for i in delta if outputs(t,i['path'])}
  assert group
  logs.append(dict(test=t,program=v['program'],input_hash=digest(inputset),command=v['command'].strip(),exit_code=v['exit'],output_hash=digest(group),comparison='PASS',interpretation=str(len(group))+' files, comparison.csv',keys={'visual':'row_id','eagle':'row_id,i,step','timechain':'job,host,edge,width,metric,mapping','regrid':'row_id,i','transfer':'pd_id,configuration,window_id','measure':'run,host,index','means':'condition,host,regime,model','scenarios':'plan,host,start,end','hours_extra':'step_s,pool,window','checks':'row_id,scale,condition','charts':'figure','catalog':'scope,method'}.get(t,'manifest and case IDs')))
 table(key+'replay.csv',logs)
 save(key+'environment.json',dict(python=platform.python_version(),platform=platform.system(),font='Microsoft YaHei',encoding='utf-8',packages={x:importlib.metadata.version(x) for x in ['pandas','numpy','pyarrow','matplotlib','tzdata','pillow']}))
def inspect():
 lock=read(B/'audit/visual_lock.json')
 assert lock['text']==sha(B/'audit/visual.md') and all(sha(B/'figures'/p)==h for p,h in lock['images'].items())
 pths=formal()
 for p in pths:
  if p.suffix=='.png':continue
  text=p.read_text(encoding='utf-8-sig')
  assert not re.search(r'(?i)\b[A-Z]:[\\/]|/home/\w+/|ghp_\w{18}|-----BEGIN [A-Z ]*PRIVATE KEY',text),p
  if p.suffix=='.md':
   for u in re.findall(r'\]\(([^)]+)\)',text):
    if '://' not in u:assert (p.parent/u.split('#')[0]).is_file(),(p,u)
  if p.suffix=='.csv':
   with p.open(encoding='utf-8-sig',newline='') as f:
    z=csv.reader(f);head=next(z);assert len(head)==len(set(head)) and all(len(row)==len(head) for row in z),p
  if p.suffix=='.json':read(p)
 for f in (K/'templates').rglob('*.csv'):
  n=f.relative_to(K/'templates')
  with (B/n).open(encoding='utf-8-sig') as g, f.open(encoding='utf-8-sig') as q:
   assert set(next(csv.reader(q)))<=set(next(csv.reader(g))),n
 assert len(rows(B/'audit/inputs.csv'))==362
 for n in ['clock','transfer','candidates','errors']:assert rows(B/'results'/(n+'.csv'))
 assert all(r['approved']=='false' and not r['value'] for r in rows(B/'results/candidates.csv'))
 for i in rows(B/'figures/index.csv'):assert (B/'figures'/i['figure']).is_file()
 for i in rows(B/'plans/summary.csv'):
  if i['evidence']!='synthetic_only':assert all(not i[k] for k in ('full_kW','full_kWh','scenario_kW','scenario_kWh'))
 assert all(r['status']=='PASS' for r in rows(B/'audit/rechecks.csv'))
 print('format, links, keys and boundaries OK',len(pths))
def verify():
 entries=rows(B/'reproducibility/files.csv')
 for e in entries:
  p=B/e['path'];assert p.stat().st_size==int(e['bytes']) and sha(p)==e['sha256'],p
 print('verified',len(entries),'manifest entries')
if __name__=='__main__':
 action=sys.argv[1] if len(sys.argv)>1 else 'verify'
 if action=='record':compare((B/'.runtime/replay03').resolve(),True)
 elif action=='check':inspect()
 elif action=='seal':
  assert O==B
  inspect()
  table('reproducibility/files.csv',[dict(path=p.relative_to(B).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in formal()])
  verify()
 elif action in ('full','verify'):
  verify()
  if action=='full':
   assert F.is_dir() and (K/'SHA256SUMS').exists()
   scratch=B/'.runtime'/('recompute_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f'))
   subprocess.run([sys.executable,'-B',str(B/'src/replay.py')],env=dict(os.environ,REVR_OUT=str(scratch)),check=True,cwd=B)
   compare(scratch)
   subprocess.run([sys.executable,'-B',str(K/'tools/check.py'),'--handoff',str(B)],cwd=K,check=True)
 else:raise ValueError(action)
