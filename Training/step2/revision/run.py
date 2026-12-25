"""Training_step2 revision only. Run with python -B, no network or training."""
import os,sys,subprocess,tempfile,datetime,json,re,hashlib,shutil,csv
from pathlib import Path
from urllib.parse import unquote
Z=Path(__file__).resolve().parent
sys.path.insert(0,str(Z/'src'))
from baseline import S,T,K,A,rows,save,sha,P,Q
E={**os.environ,'MPLCONFIGDIR':str(Z/'.runtime/mpl'),'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','PYTHONHASHSEED':'0','PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
D=Z/'reproducibility';D.mkdir(exist_ok=True)
def now():return datetime.datetime.now().astimezone().isoformat()
def rel(p,root=Z):return p.relative_to(root).as_posix()
def call(file,*args,cwd=Z):
 print('Run',rel(Z/file),*[str(x) if not isinstance(x,Path) else x.name for x in args],flush=True)
 cp=subprocess.run([sys.executable,'-B',str(Z/file),*map(str,args)],env=E,cwd=cwd,encoding='utf8',errors='replace',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 print(cp.stdout,flush=True)
 cp.check_returncode()
def calculations(o):
 for k in ('z12','z35','z04','z06','z07','figures'):call('src/'+k+'.py','--out',o)
def checks(o):
 (o/'audit').mkdir(exist_ok=True)
 for k in ('z12','z35','z04','z67','other'):call('tests/'+k+'.py','--out',o)
 nums=[x for p in sorted((o/'audit').glob('check_*.csv')) for x in rows(p)]
 for r in nums:
  assert abs(float(r['delta']))<=float(r['tolerance']) and (o/r['evidence_path']).is_file(),r
 save(o/'audit/rechecks.csv',nums)
 print('numeric records',len(nums))
def generated(root):
 return {rel(p,root):sha(p) for d in ('audit','figures','results','prior') for p in (root/d).rglob('*') if p.is_file() and (d!='audit' or p.name.startswith('check_') or p.name=='rechecks.csv')}
def compare(o):
 x,y=generated(Z),generated(o)
 assert x.keys()==y.keys(),(x.keys()-y.keys(),y.keys()-x.keys())
 lines=[dict(path=f,sha256=x[f],rebuild_sha256=y[f],identical=x[f]==y[f]) for f in sorted(x)]
 diff=[r['path'] for r in lines if not r['identical']]
 print('new output files',len(y),'differences',diff,flush=True)
 assert not diff
 return lines
def handoff():
 call('Training_step2_revision_kit/tools/check.py','--baseline',P,'--handoff',Z)
def indexed():
 for d in ('src','tests','reports','figures','audit','results','prior','reproducibility'):
  for p in sorted((Z/d).rglob('*')):
   if p.is_file() and not ('__pycache__' in p.parts or p.suffix=='.pyc' or (p.parent==D and p.name in ['outputs.csv','receipt.json','verify.log'])):yield p
 for n in ['README.md','run.py','FIELDS.md']:yield Z/n
def inspect(stage='final'):
 fs=list(indexed())
 for p in fs:
  assert p.stat().st_size>0
  if p.suffix=='.md':
   for link in re.findall(r'\]\(([^)\n]+)\)',p.read_text(encoding='utf-8-sig')):
    if link.startswith(('http','#')):continue
    dest=(p.parent/unquote(link.split('#')[0])).resolve()
    if stage=='seal' and dest.parent==D and dest.name in ('verify.log','outputs.csv','receipt.json'):continue
    if stage=='verify' and dest==D/'receipt.json' and not dest.exists():continue
    assert dest.is_relative_to(S.parent) and dest.is_file(),(p,link)
  if p.suffix=='.csv':
   with p.open(encoding='utf-8-sig',newline='') as g:
    rd=csv.reader(g,strict=True);h=next(rd)
    assert len(h)==len(set(h)) and all(len(v)==len(h) for v in rd),p
 print('artifact links and CSV checked',len(fs))
 return fs
def verify():
 m=rows(D/'outputs.csv');fs=inspect('verify')
 assert {rel(p):sha(p) for p in fs}=={x['path']:x['sha256'] for x in m}
 call('src/baseline.py','verify')
 call('src/public.py','--read-only')
 handoff()
 with tempfile.TemporaryDirectory(dir=Z/'.runtime',prefix='validate_') as name:
  o=Path(name)
  for branch in ('results','prior','figures'):shutil.copytree(Z/branch,o/branch)
  checks(o)
  compare(o)
 for r in rows(D/'rebuild.csv'):assert r['sha256']==r['rebuild_sha256']==sha(Z/r['path'])
 if (D/'receipt.json').is_file():
  a=json.loads((D/'receipt.json').read_text(encoding='utf8'))
  for f,v in a['checksums'].items():assert sha(D/f)==v,f
 print('OFFLINE VERIFY PASS')
if __name__=='__main__':
 if not __debug__:raise ValueError('Do not use optimized Python for validation')
 (Z/'.runtime').mkdir(exist_ok=True)
 mode=sys.argv[1];print('local',now(),mode)
 if mode=='rebuild':
  with tempfile.TemporaryDirectory(dir=Z/'.runtime',prefix='empty_') as name:
   o=Path(name);assert not list(o.iterdir())
   calculations(o);checks(o);summary=compare(o)
   if '--record' in sys.argv:save(D/'rebuild.csv',summary)
 elif mode=='verify':verify()
 elif mode=='prepare':
  calculations(Z);checks(Z)
 elif mode=='seal':
  fs=inspect('seal');save(D/'outputs.csv',[dict(path=rel(p),bytes=p.stat().st_size,sha256=sha(p)) for p in fs])
 elif mode=='handoff':handoff()
 else:raise ValueError(mode)
 print('local',now(),'PASS',mode)
