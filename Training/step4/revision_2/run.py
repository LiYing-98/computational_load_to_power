"""Second revision. Local audit and reproducible replay only. Run without -O."""
import sys,os,datetime,json,time,csv,argparse,subprocess,hashlib,collections,shutil
from pathlib import Path
V=Path(__file__).resolve().parent;R=V.parents[2]
sys.path.insert(0,str(V/'src'))
from baseline import read,digest,put,dump,check
KEYS={
 'results/selection.csv':'protocol run_id',
 'results/paired_windows.csv':'protocol run_id method origin_s start_s end_s',
 'results/paired_jobs.csv':'protocol run_id method',
 'results/cohorts.csv':'rule cohort weighting method',
 'results/catalog_delta.csv':'model_id',
 'results/cases.csv':'family case_id clock version',
 'results/regression.csv':'check_id',
 'results/m/contributions.csv':'rule subgroup',
 'results/m/contrast.csv':'rule run_id',
 'results/m/representatives.csv':'rule cohort representative',
 'results/m/events.csv':'protocol run_id method start_s end_s',
 'results/m/templates.csv':'representative start_s end_s',
 'results/m/history.csv':'split_id donor',
 'results/m/plans.csv':'split_id method',
 'results/reg/catalog.csv':'model_id',
 'results/reg/schedules.csv':'plan_id scenario seed origin',
 'audit/m_isolation.csv':'split_id mode',
 'audit/ib_extra.csv':'case',
 'audit/independent_jobs.csv':'rule protocol run_id method',
 'audit/reg_independent.csv':'check_id'}
def compare(o):
 assert (V/'.runtime').resolve() in o.parents
 checks=[];files=[]
 for p,k in KEYS.items():
  keys=k.split()
  def bykey(d):
   z=read(d/p)
   m={tuple(r[f] for f in keys):r for r in z}
   assert len(z)==len(m) and m,('key',p)
   return m
  x=bykey(V);y=bykey(o);changed=sum(x[h]!=y[h] for h in x.keys()&y.keys())
  checks.append(dict(path=p,key=k,formal=len(x),rebuilt=len(y),missing=len(x.keys()-y.keys()),extra=len(y.keys()-x.keys()),changed=changed,status='PASS' if x==y else 'FAIL'))
 put(o/'audit/keys.csv',checks)
 def material(d):
  for sub in ['audit','results','figures']:
   for f in sorted((d/sub).rglob('*')):
    if not f.is_file() or f.suffix=='.md':continue
    if sub=='audit' and (f.name in ['start.json','begin.json','end.json','registration.csv','commands.json','keys.csv','compare.csv','acceptance.csv','status.json','outputs.csv','issues.csv','changes.csv','verification.json','history.json','independent.json','provenance.json','readback.json','inventory.csv','source_versions.csv','templates.csv']):continue
    if sub=='figures' and f.name=='index.csv':continue
    yield f.relative_to(d)
 A=set(material(V));B=set(material(o))
 for p in sorted(A|B):
  x=digest(V/p) if p in A else '';y=digest(o/p) if p in B else ''
  files.append(dict(path=p.as_posix(),formal_sha256=x,replay_sha256=y,status='PASS' if x==y else 'FAIL'))
 put(o/'audit/compare.csv',files)
 bad=[z['path'] for z in checks+files if z['status']!='PASS']
 print('key tables',len(checks),'key rows',sum(c['formal'] for c in checks),'files',len(files),'differences',len(bad),bad[:15],flush=True)
 assert not bad
def verify():
 inv=V/'audit/outputs.csv'
 L=read(inv)
 disk={p.relative_to(V).as_posix() for p in V.rglob('*') if p.is_file() and p!=inv and p.relative_to(V).parts[0]!='.runtime' and '__pycache__' not in p.parts}
 assert len(L)==len(disk) and disk=={z['path'] for z in L}
 for z in L:assert digest(V/z['path'])==z['sha256'],z['path']
 for z in read(V/'audit/protected.csv'):assert digest(R.parent/z['project_path'])==z['sha256'],z['project_path']
 assert all(z['status']=='PASS' for z in read(V/'audit/acceptance.csv'))
 print('PASS formal',len(L)+1,'protected',len(read(V/'audit/protected.csv')))
def main():
 if not __debug__:raise RuntimeError('Do not disable assertions')
 os.chdir(V)
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['all','verify','preflight','compare','independent','m','ib','reg']);p.add_argument('--out',type=Path);a=p.parse_args()
 if a.action=='verify':return verify()
 o=(a.out or Path('.runtime')/(a.action+'_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))).resolve()
 if (V/'.runtime').resolve() not in o.parents:raise ValueError('output below revision_2/.runtime/ only')
 if a.action=='compare':return compare(o)
 if o.exists() and any(o.iterdir()):raise FileExistsError('Please specify a fresh output directory')
 (o/'audit').mkdir(parents=True,exist_ok=True)
 log=[];dest=o.relative_to(V)
 print('clean output',dest,flush=True)
 env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',GIT_OPTIONAL_LOCKS='0',MPLCONFIGDIR=str(o/'.runtime/mpl'))
 def call(path,*args):
  cmd=[sys.executable,'-B',path,'--repo','../../..','--out',dest.as_posix(),*args]
  t=time.monotonic();begin=datetime.datetime.now().astimezone().isoformat()
  print('start',path,*args,flush=True)
  x=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
  out=x.stdout.decode('utf-8','replace').replace(str(R.parent),'[workspace]')
  log.append(dict(command='python '+' '.join(cmd[1:]),started=begin,elapsed_s=round(time.monotonic()-t,3),code=x.returncode,log_tail=out[-450:].strip() if x.returncode==0 else 'FAILED'))
  dump(o/'audit/commands.json',log)
  if x.returncode:print(out[-1100:],flush=True)
  x.check_returncode()
  print('PASS',path,log[-1]['elapsed_s'],flush=True)
 call('src/baseline.py')
 if a.action=='preflight':return
 if a.action=='independent':
  shutil.copytree(V/'results',o/'results',dirs_exist_ok=True)
  for n in ['m_actual.json','ib_actual.json','ib_frozen.json','m_cases.csv','ib_cases.csv','ib_extra.csv','m_isolation.csv','m_samples','reg_binding.json']:
   p=V/'audit'/n
   if p.is_dir():shutil.copytree(p,o/'audit'/n)
   else:shutil.copyfile(p,o/'audit'/n)
 if a.action in ('all','m'):call('src/m.py','--part','legacy')
 if a.action in ('all','ib'):call('tests/ib_cases.py','--part','frozen')
 if a.action in ('all','m'):
  for phase in ('seal','view','score'):call('src/m.py','--part',phase)
 if a.action in ('all','ib'):call('tests/ib_cases.py','--part','corrected')
 if a.action in ('all','reg'):call('src/regression.py')
 if a.action in ('all','independent','m'):call('tests/independent_m.py')
 if a.action in ('all','independent','reg'):call('tests/reg_check.py')
 if a.action in ('all','independent'):call('tests/cases.py')
 call('src/baseline.py','--end')
 if a.action=='all':compare(o)
 if a.action=='independent':
  for p in ('independent_m.json','independent_jobs.csv','independent_ib.csv','median_permutations.csv','case_verdict.json','reg_independent.csv','reg_summary.json'):
   assert digest(V/'audit'/p)==digest(o/'audit'/p),p
  print('independent tables match the review copy')
if __name__=='__main__':main()
