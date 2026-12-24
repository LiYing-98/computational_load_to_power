"""Run from Training/step1. No network, no inference and no model fitting."""
from pathlib import Path
import os,sys,subprocess,datetime,json,csv,hashlib,time,concurrent.futures,tempfile
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0,str(ROOT/'src'))
from seal import sha
from merge import read
from guard import audit_nlr
assert __debug__ and sys.flags.optimize==0
B=os.environ.get('STEP1_PDF_PYTHON',str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'))
os.environ.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',MPLCONFIGDIR=str(ROOT/'.runtime/mpl'))
def call(*args,pdf=False,log=False):
 proc=subprocess.run([B if pdf else sys.executable,'-B','-X','utf8',*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
 if proc.returncode or log:print(proc.stdout,flush=True)
 proc.check_returncode();print('PASS',*args,flush=True)
def build():
 start=time.monotonic()
 o=Path(tempfile.mkdtemp(dir='.runtime',prefix='replay_'))
 print('Output',o,flush=True)
 def nlr():
  call('src/nlr.py','--out',o)
  call('src/paper.py',o,pdf=True)
  call('src/stats.py',o)
  call('tests/independent.py',o)
 def branches():
  call('src/survey.py','--out',o)
  call('src/boards.py','--out',o)
  call('src/node_branch.py','--out',o,pdf=True)
  call('tests/node_checks.py','--out',o,pdf=True)
 with concurrent.futures.ThreadPoolExecutor(2) as pool:
  tasks=[pool.submit(x) for x in [nlr,branches]]
  for f in tasks:f.result()
 call('src/merge.py',o)
 call('src/plot.py',o)
 print('NLR windows',audit_nlr(o))
 data={}
 for p in sorted(o.rglob('*')):
  if p.is_file():
   rel=p.relative_to(o);a=sha(p);b=sha(rel) if rel.exists() else None
   data[rel.as_posix()]=dict(sha256=a,matched=a==b)
 diffs=[k for k,v in data.items() if not v['matched']]
 rec=dict(output=o.name,files=len(data),matched=len(data)-len(diffs),differences=diffs,checks=data,elapsed_s=time.monotonic()-start)
 (o/'comparison.json').write_text(json.dumps(rec,indent=2))
 print('File comparison:',len(data),'differences',diffs,flush=True)
 assert not diffs
def verify():
 for a in read('reproducibility/outputs.csv'):
  assert sha(a['path'])==a['sha256'],a['path']
 for a in read('reproducibility/upstream.csv'):
  assert a['before']==a['after']==sha(Path('../..')/a['path']),a['path']
 for key,name in [('run_id','data/runs'),('window_id','data/windows'),('contrast_id','results/contrasts'),('stat_id','results/power_stats'),('trace_id','results/temporal'),('summary_id','data/literature')]:
  d=read(name+'.csv');keys=[a[key] for a in d]
  assert all(keys) and len(keys)==len(set(keys)),name
 r=read('data/runs.csv');w=read('data/windows.csv')
 assert not ({a['run_id'] for a in w}-{a['run_id'] for a in r})
 assert {x['seed_id'] for x in read('Training_step1_kit/seed_sources.csv')}<={x['seed_id'] for x in read('sources/sources.csv')}
 for a in read('results/coverage.csv'):
  assert int(a['candidates_n'])==sum(int(a[k]) for k in ['included_n','excluded_n','pending_n'])
 for a in w:
  if a['coverage']:assert -1e-8<=float(a['coverage'])<=1+1e-7,a['window_id']
  if all(a[k] for k in ['valid_s','energy_kWh','mean_W']):assert abs(float(a['valid_s'])*float(a['mean_W'])/3600000-float(a['energy_kWh']))<1e-6,a['window_id']
 print('Verified keys, clocks and energies',len(r),len(w),audit_nlr(ROOT))
 for f in read('figures/index.csv'):
  from PIL import Image
  assert Path(f['data_ref']).is_file() and Path(f['vector']).is_file()
  with Image.open(f['file_path']) as im:im.verify()
 call('tests/test_rules.py',log=True)
 call('tests/node_checks.py','--out','.')
 call('tests/survey_review.py')
 assert json.loads(Path('boards/verification.json').read_text())['status']=='PASS'
 call('Training_step1_kit/tools/check.py','--review','.',log=True)
 print('Offline audit PASS')
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['rebuild','verify','ingest']);args=p.parse_args()
 if args.mode=='rebuild':build()
 elif args.mode=='ingest':
  if Path('.runtime/nlr/index.csv').exists():raise SystemExit('NLR cache present; use rebuild')
  call('src/extract.py')
 else:verify()
