"""离线重建和交付核验。研究资产保持只读。"""
from pathlib import Path
import sys,subprocess,os,csv,hashlib,json,datetime,argparse
Z=Path(__file__).resolve().parent
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tbl(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def call(args):
 print('RUN',*args,flush=True)
 subprocess.run([sys.executable,'-B',*args],check=True,cwd=Z,env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','MPLCONFIGDIR':str(Z/'.runtime/mpl'),'GIT_OPTIONAL_LOCKS':'0'})
def stages(R,O,names):
 for k in names.split():
  call([k+'.py','--repo',str(R),'--out',str(O)])
def compare(O,record):
 out=[]
 for p in sorted(O.rglob('*')):
  if not p.is_file() or '.runtime' in p.relative_to(O).parts:continue
  f=p.relative_to(O);name=f.as_posix();ref=Z/f
  h=sha(p);g=sha(ref) if ref.exists() else 'missing'
  out.append(dict(path=name,bytes=p.stat().st_size,sha256=g,rebuilt=h,identical=g==h))
 bad=[r['path'] for r in out if not r['identical']]
 if record:
  with (Z/'reproducibility/rebuild.csv').open('w',encoding='utf-8-sig',newline='') as fp:
   w=csv.DictWriter(fp,list(out[0]));w.writeheader();w.writerows(out)
 elif (Z/'reproducibility/rebuild.csv').exists():
  assert set(x['path'] for x in out)==set(x['path'] for x in tbl(Z/'reproducibility/rebuild.csv'))
 print('rebuilt',len(out),'unmatched',bad);assert not bad
base='src/study src/mechanism3 src/events3 src/inputs3 src/aggregate tests/raw3 tests/mechanism3 tests/events3 tests/inputs3 tests/historical3'
last='src/supplement src/plot3 tests/boundary3 tests/numeric3'
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('mode',choices=['rebuild','verify','core','finish','compare']);p.add_argument('--repo',type=Path,default=Z.parents[1]);p.add_argument('--out',type=Path);p.add_argument('--record',action='store_true')
 a=p.parse_args();R=a.repo.resolve();O=a.out.resolve() if a.out else Z/'.runtime'/('run_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
 if a.mode=='verify':
  call(['Training_step3_kit/tools/check.py','--handoff',str(Z)])
  call(['src/baseline.py','verify','--repo',str(R),'--out',str(Z)])
  call(['tests/sources3.py','--repo',str(R),'--out',str(Z)])
  for row in tbl(Z/'reproducibility/outputs.csv'):assert sha(Z/row['path'])==row['sha256'],row['path']
  rep=json.loads((Z/'reproducibility/receipt.json').read_text(encoding='utf8'))
  assert rep['manifest_sha256']==sha(Z/'reproducibility/outputs.csv')
  print('offline verification PASS')
 else:
  assert O.is_relative_to(Z/'.runtime') and not O==Z/'.runtime'
  if a.mode in ('core','rebuild'):
   assert not O.exists() or not list(O.iterdir())
   O.mkdir(parents=True,exist_ok=True);stages(R,O,base)
  if a.mode in ('finish','rebuild'):stages(R,O,last)
  if a.mode!='core':compare(O,a.record)
