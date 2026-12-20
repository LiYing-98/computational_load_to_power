"""Node step 4. Always offline; no writes to upstream stages. No python -O."""
from pathlib import Path
import sys,subprocess,os,time,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from common4 import *
def pipeline(fast=False,tests=False):
 steps=['check_inputs.py --repo ../..']
 if not tests:
  steps+=['src/history4.py','src/comparison4.py']
  if not fast:steps+=['src/idle4_extract.py']
  steps+=['src/idle4.py','src/kestrel4.py'+(' --tables'if fast else''),'src/newpairs4.py','src/orfeo4.py','src/evidence4.py','src/interface4.py','src/scenarios4.py','measurement_plan/design.py','src/fig4a.py','src/fig4b.py','lookup.py --input examples/planning_cases.csv --output results/planning_answers.csv']
 steps+=['tests/test_ledger.py','tests/test_lookup.py','kestrel/check.py --sources --receipt','tests/independent.py','tests/accept.py']
 env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONHASHSEED='0',PYTHONIOENCODING='utf-8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
 records=[]
 for s in steps:
  print('>',s,flush=True);start=time.monotonic()
  p=subprocess.run([sys.executable,'-B','-X','utf8',*s.split()],cwd=R,capture_output=True,env=env)
  records.append(dict(command='python -B -X utf8 '+s,seconds=round(time.monotonic()-start,2),exit_code=p.returncode,stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),stderr=p.stderr.decode('utf8','replace')[-550:]))
  if p.returncode:
   print((p.stdout+p.stderr).decode('utf8','replace')[-1600:]);raise RuntimeError(s)
 from delivery4 import dictionary
 dictionary()
 out('reproducibility/'+('tests'if tests else'fast'if fast else'full')+'_run.csv',records)
def sigs():
 files=[]
 for d in ('kestrel','newpairs','idle','orfeo','figures','evidence','parameters','validation','measurement_plan','audit','results','tests','scope'):
  for f in sorted((R/d).glob('*')):
   if f.suffix in {'.csv','.svg','.png','.json'}and f.name not in ('lock.json','check_inputs.json','history.json','kit.json','evidence.json'):files.append(f)
 return {f.relative_to(R).as_posix():sha(f)for f in files}
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Do not disable assertions')
 ap=argparse.ArgumentParser()
 for k in ('fast','tests','replay','history'):ap.add_argument('--'+k,action='store_true')
 a=ap.parse_args()
 if a.history:subprocess.run([sys.executable,'-B','-X','utf8','src/frozen4.py'],cwd=R,check=True)
 pipeline(a.fast,a.tests)
 if a.replay:
  assert not a.tests
  before=sigs();pipeline(True);after=sigs()
  delta=sorted(k for k in before.keys()|after.keys()if before.get(k)!=after.get(k))
  out('reproducibility/replay_files.csv',[dict(path=k,first_sha256=v,second_sha256=after.get(k,''),identical=after.get(k)==v)for k,v in before.items()])
  save('reproducibility/replay.json',dict(first='fast'if a.fast else'full',second='fast',checked=len(before),changed=delta,passed=not delta))
  assert not delta,delta
 print('PASS',flush=True)
