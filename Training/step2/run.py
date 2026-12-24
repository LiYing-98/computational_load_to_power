"""Read-only offline verification and separate fresh replay. Network is not used here."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
import os,sys,subprocess,hashlib,json,tempfile,csv,io
S=Path(__file__).resolve().parent;R=S.parents[1];D=S/'reproducibility'
os.chdir(S)
os.environ.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(S/'.runtime/mpl'),OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
if not __debug__:raise RuntimeError('Do not disable checks')
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def dump(p,rows):
 with p.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def call(name,*args):
 print('START',name,*args,flush=True)
 t=subprocess.run([sys.executable,'-B','-X','utf8',name,*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
 print('EXIT',name,t.returncode,t.stdout.strip(),flush=True)
 if t.returncode:raise RuntimeError(name)
def checks():
 assert digest(S/'audit/protocol.md')==json.loads((S/'audit/protocol_stamp.json').read_text())['sha256']
 old=load(S/'audit/upstream_start.csv')
 for r in old:
  assert digest(R/r['path'])==r['sha256'],r['path']
 print('pre-registered upstream intact',len(old),flush=True)
def stream(o,k):
 for script in k:
  call(script,'--out',o)
def replay(o):
 # Exclusive output path created by this command. Gaps and counters are recalculated from inputs.
 with ThreadPoolExecutor(max_workers=3) as pool:
  jobs=[pool.submit(stream,o,k) for k in [
   ['src/nlr.py','src/effects.py','src/support.py','tests/raw_review.py'],['src/node.py'],['src/boards.py','tests/boards_closure.py'],['src/survey.py','src/extension.py'],['src/common.py']]]
  for j in jobs:j.result()
 stream(o,['src/integrate.py','src/figures.py'])
 for branch in ['boards','node','survey']:call('tests/'+branch+'_review.py','--out',o)
 call('tests/checks.py','--out',o)
def compare(o):
 rows=[]
 for p in sorted(o.rglob('*')):
  if not p.is_file():continue
  k=p.relative_to(o).as_posix()
  before=digest(S/k) if (S/k).is_file() else ''
  rows.append(dict(path=k,baseline=before,replayed=digest(p),bytes=p.stat().st_size))
 diff=[r['path'] for r in rows if r['baseline']!=r['replayed']]
 assert len(rows)>100 and all(any(x['path'].startswith(prefix+'/') for x in rows) for prefix in ('boards','node','survey','extension','nlr','data','results','figures','prior','sources'))
 dump(o.parent/(o.name+'_comparison.csv'),rows)
 print('COMPARED',len(rows),'MISMATCHES',diff,flush=True)
 if diff:raise AssertionError(diff)
 return rows
def verify():
 for p,root in [(D/'outputs.csv',S),(D/'cache.csv',S)]:
  rows=load(p);assert rows
  for r in rows:
   assert digest(root/r['path'])==r['sha256'],r['path']
  print(p.name,len(rows),'current digests verified',flush=True)
 for r in load(D/'rebuild.csv'):
  assert r['baseline']==r['replayed']==digest(S/r['path']),r['path']
 for k in ['boards_review','node_review','survey_review','checks','test_rules']:call('tests/'+k+'.py','--out','.')
 call('Training_step2_kit/tools/check.py','--review','.')
 print('OFFLINE CHECKS PASS')
if __name__=='__main__':
 mode=sys.argv[1];assert mode in ('rebuild','verify')
 print('local start',datetime.now().astimezone().isoformat(),flush=True)
 checks()
 if mode=='rebuild':
  (S/'.runtime').mkdir(exist_ok=True)
  o=Path(tempfile.mkdtemp(prefix='replay_',dir=S/'.runtime')).relative_to(S)
  print('replay',o.as_posix(),flush=True);replay(o);compare(o)
 else:verify()
 print('local finish',datetime.now().astimezone().isoformat(),flush=True)
