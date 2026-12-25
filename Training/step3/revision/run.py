"""Training_step3 revision. Offline integrity, read-only inputs and isolated replay."""
from pathlib import Path
import sys,argparse,os,hashlib,csv,subprocess,json,re
Z=Path(__file__).resolve().parent;sys.path.insert(0,str(Z/'src'))
from baseline import sha,now,rows,put,baseline
READ='audit/observation_lock.json'
def listfiles(p,dirs):
 return sorted(f.relative_to(p).as_posix() for d in dirs for f in (p/d).rglob('*') if f.is_file() and '__pycache__' not in f.parts)
def inputs(R):
 for r in rows(Z/'reproducibility/inputs.csv'):
  assert sha(R/r['repo_path'])==r['sha256'],r['repo_path']
 for r in rows(Z/'results/stage/inputs.csv'):
  f=Z/r['locator'] if r['path'].startswith('https://') else R/r['path']
  assert sha(f)==r['sha256'],r['path']
def aggregate():
 t=[]
 for k in ['root','scale','stage','ab']:t+=rows(Z/('audit/check_'+k+'.csv'))
 assert len({r['test_id'] for r in t})==len(t) and all(r['status']=='PASS' for r in t)
 assert set(r['task'] for r in t)=={'R%02d'%i for i in range(9)}
 with (Z/'audit/rechecks.csv').open('w',newline='',encoding='utf-8-sig') as fp:
  w=csv.DictWriter(fp,fieldnames=t[0].keys());w.writeheader();w.writerows(t)
 print('rechecks',len(t))
def compare(O):
 items=[i for i in listfiles(Z,['figures','results']) if i!='results/decisions.csv']+['audit/check_'+s+'.csv' for s in ['root','scale','stage','ab']]+['audit/zoom.csv','audit/seconds.csv','reports/ab.md','reports/scale.md']
 out=[]
 for k in items:
  p=Z/k;q=O/k
  assert q.is_file(),k
  same=sha(p)==sha(q);d=0.;state='identical'
  if not same:
   assert k=='audit/check_stage.csv',k
   a=rows(p);b=rows(q);assert len(a)==len(b)
   for x,y in zip(a,b):
    assert all(x[i]==y[i] for i in x if i!='delta') and x['status']==y['status']=='PASS'
    dz=abs(float(x['delta'])-float(y['delta']))
    assert dz<=min(1e-8,float(x['tolerance'])),x['test_id']
    d=max(d,dz)
   state='roundoff_only'
  out.append([k,sha(p),sha(q),state,d])
 print('replay',len(out),'byte-identical',sum(t[3]=='identical' for t in out))
 return out
def record(O):
 out=compare(O);aggregate()
 with (Z/'reproducibility/rebuild.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow('path actual_sha256 replay_sha256 state max_numeric_delta'.split());w.writerows(out)
def checks():
 lock=json.loads((Z/READ).read_text(encoding='utf8'))
 for k,d in lock['sha256'].items():assert sha(Z/k)==d,k
 protocol=json.loads((Z/'audit/protocol_lock.json').read_text(encoding='utf8'))
 assert sha(Z/READ)==protocol['eyes'] and sha(Z/'audit/protocol.md')==protocol['protocol']
 acc=rows(Z/'audit/acceptance.csv')
 assert len(acc)==9 and {t['task'] for t in acc if t['status']=='PASS'}=={'R%02d'%t for t in [0,1,2,3,4,6,7,8]}
 assert [t['task'] for t in acc if t['status']=='BLOCKED']==['R05']
 issues=rows(Z/'audit/issues.csv')
 assert {t['inherited_id'] for t in issues if t['status']=='BLOCKED'}=={'P04-3','P04-4','H02','H03'}
 for f in ['reports/changes.csv','results/decisions.csv','audit/acceptance.csv','audit/issues.csv','audit/rechecks.csv']:
  for t in rows(Z/f):
   assert (Z/t['evidence']).exists(),(f,t['evidence'])
   if 'figure_id' in t:
    assert t['row_key'] and any((Z/'figures'/a/(t['figure_id']+'.png')).exists() for a in ['atlas',''])
   if 'test_id' in t:assert t['status']=='PASS'
 for p in [Z/'README.md',*list((Z/'reports').glob('*.md')),Z/'figures/atlas/README.md']:
  for link in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf8')):
   if link.startswith(('https://','http://','#')):continue
   assert (p.parent/link.split('#')[0]).exists(),(p.name,link)
 for k in ['audit/kit.json','audit/handoff.json']:assert json.loads((Z/k).read_text(encoding='utf8'))['checks_ok']
 end=json.loads((Z/'audit/end.json').read_text(encoding='utf8'))
 assert end['git_same'] and end['unchanged']==len(rows(Z/'reproducibility/inputs.csv')) and not end['changes']
 for r in rows(Z/'reproducibility/rebuild.csv'):
  assert sha(Z/r['path'])==r['actual_sha256'] and r['state'] in ['identical','roundoff_only'],r['path']
 assert len(rows(Z/'results/jobs.csv'))==297 and len(rows(Z/'results/observations.csv'))==686
 return {r['task']:r['status'] for r in acc}
def collect():
 return ['README.md','run.py']+listfiles(Z,['src','tests','reports','audit','results','figures'])+[f'reproducibility/{k}' for k in ['inputs.csv','rebuild.csv','README.md']]
def seal(R):
 kit=R/'Training/step3/.runtime/Training_step3_revision_kit'
 (Z/'audit/handoff.json').write_bytes(subprocess.check_output([sys.executable,'-B',kit/'tools/check.py','--handoff',Z],cwd=kit))
 acc=checks();inputs(R)
 m=Z/'reproducibility/outputs.csv'
 with m.open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow(['path','bytes','sha256'])
  for name in sorted(collect()):
   p=Z/name;w.writerow([name,p.stat().st_size,sha(p)])
 put(Z/'reproducibility/receipt.json',dict(time=now(),stage='Training/step3/revision',status='completed_with_blockers',review='pending',tasks=acc,rechecks=len(rows(Z/'audit/rechecks.csv')),rebuilt=len(rows(Z/'reproducibility/rebuild.csv')),outputs=len(rows(m)),manifest_sha256=sha(m)))
def verify(R,local):
 m=Z/'reproducibility/outputs.csv';r=json.loads((m.parent/'receipt.json').read_text(encoding='utf8'))
 assert sha(m)==r['manifest_sha256']
 assert sorted(collect())==sorted(i['path'] for i in rows(m))
 for i in rows(m):
  p=Z/i['path'];assert p.stat().st_size==int(i['bytes']) and sha(p)==i['sha256'],i['path']
 assert checks()==r['tasks']
 if local:inputs(R)
 print('PASS',r['status'],'files',r['outputs'],'rechecks',r['rechecks'],'rebuilt',r['rebuilt'],'historical inputs',local)
def rebuild(R,O):
 if O.exists() or Z/'.runtime' not in O.parents:raise ValueError('choose a new subdirectory of revision/.runtime/')
 inputs(R);O.mkdir(parents=True)
 env=dict(os.environ,MPLCONFIGDIR=str(O/'.runtime/mpl'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONUTF8='1',GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',PYTHONDONTWRITEBYTECODE='1')
 for script in ['src/raw','src/atlas','src/views','src/scale','src/stage','src/omit','src/impact','src/ab','tests/check','tests/scale','tests/stage','tests/ab']:
  subprocess.run([sys.executable,'-B',Z/(script+'.py'),'--repo',R,'--out',O],cwd=Z,env=env,check=True)
 compare(O);inputs(R)
if __name__=='__main__':
 if not __debug__:raise SystemExit('Enable Python assertions')
 ap=argparse.ArgumentParser()
 ap.add_argument('action',choices=['verify','verify-local','rebuild','compare','assemble','receipt'])
 ap.add_argument('--repo',type=Path,default=Z.parents[2]);ap.add_argument('--out',type=Path,default=Z/'.runtime/isolated')
 x=ap.parse_args();R=x.repo.resolve();O=x.out.resolve()
 if x.action=='assemble':record(O)
 elif x.action=='compare':compare(O)
 elif x.action=='receipt':seal(R)
 elif x.action=='rebuild':rebuild(R,O)
 else:verify(R,x.action=='verify-local')
