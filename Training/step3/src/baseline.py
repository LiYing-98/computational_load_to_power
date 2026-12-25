import csv,sys,os,json,subprocess,hashlib,shutil,platform,importlib.metadata as im
from pathlib import Path
from datetime import datetime
import argparse,collections
Z=Path(__file__).resolve().parents[1]
K=Z/'Training_step3_kit'
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def run(*a,cwd=Z):return subprocess.check_output(a,cwd=cwd,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',PYTHONDONTWRITEBYTECODE='1'))
def now():return datetime.now().astimezone().isoformat()
def snapshot(R):
 def git(*args):return run('git','--no-optional-locks',*args,cwd=R)
 status=git('status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step3').split(b'\0')[:-1]
 return dict(head=git('rev-parse','HEAD').decode().strip(),branch=git('branch','--show-current').decode().strip(),count=len(status),codes=dict(collections.Counter(r[:2].decode(errors='replace') for r in status)),status_hash=digest(b'\0'.join(status)))
def main(R,O,mode):
 A=O/'audit';A.mkdir(parents=True,exist_ok=True)
 p=R/'Training'
 paths=['step1','step2','step2/revision']
 snap=snapshot(R)
 print(snap,flush=True)
 m=O/'reproducibility/inputs.csv';m.parent.mkdir(exist_ok=True)
 if mode=='start':
  assert not (A/'start.json').exists()
  save(A/'start.json',dict(timestamp=now(),zone='local UTC+08:00, relative seconds in analysis',python=sys.version,system=platform.platform(),deps={k:im.version(k) for k in ('numpy','pandas','scipy','matplotlib','Pillow')},protocol=sha(A/'protocol.md'),git=snap,kit='51f2ba9acb3d867a7a6275897fa40438777e89e448e08c12475b8335f6d57ebe'))
  ix=rows(K/'inputs/source_index.csv')
  paths_used=set(R/r['repo_path'] for r in ix)
  for s in ['step1','step2']:
   for root,dirs,files in os.walk(p/s):
    dirs[:]=[k for k in dirs if k not in ('.runtime','.git','__pycache__') and not k.endswith('_kit')]
    paths_used.update(Path(root)/f for f in files)
  paths_used.update((p/'step1/.runtime/nlr').glob('*.npz'))
  paths_used.update(K.rglob('*.*'))
  paths_used.add(R/'README.md')
  with m.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(['repo_path','bytes','sha256'])
   for path in sorted(paths_used):
    if path.is_file():w.writerow([path.relative_to(R).as_posix(),path.stat().st_size,sha(path)])
  print(len(paths_used),flush=True)
  dest={}
  for s in paths:
   name=s.split('/')[-1];cl=p/s/'.runtime'/('release_'+name)/'readback'
   h=run('git','rev-parse','HEAD',cwd=cl).decode().strip()
   assert h==next(i['commit'] for i in ix if i['stage']==name)
   src=cl/'Training'/s
   copy=O/'.runtime'/'snapshot'/name
   shutil.copytree(src,copy,dirs_exist_ok=True)
   dest[name]=copy
   for row in rows(copy/'PUBLIC_MANIFEST.csv'):
    assert sha(copy/row['path'])==row['sha256']
   res=run(sys.executable,'-B','review.py',cwd=copy)
   (A/('review_'+name+'.log')).write_bytes(res)
   print(name,h,len(res),flush=True)
  pub=run(sys.executable,'-B',K/'inputs/preflight.py',*(v for k,d in dest.items() for v in ['--'+k,str(d)]))
  (A/'preflight_public.json').write_bytes(pub)
  assert json.loads(pub)['counts']=={'PUBLIC_MATCH':42}
 else:
  before=json.loads((A/'start.json').read_text(encoding='utf8'))
  assert before['git']==snap and before['protocol']==sha(A/'protocol.md')
  files=rows(m)
  diff=[r['repo_path'] for r in files if sha(R/r['repo_path'])!=r['sha256']]
  print(len(files),len(diff))
  assert not diff,diff[:4]
  if mode=='end':save(A/'end.json',dict(timestamp=now(),git=snap,unchanged=len(files),changes=diff,protocol=before['protocol']))
if __name__=='__main__':
 ap=argparse.ArgumentParser()
 ap.add_argument('--repo',type=Path,default=Z.parents[1]);ap.add_argument('--out',type=Path,default=Z);ap.add_argument('mode')
 a=ap.parse_args();main(a.repo.resolve(),a.out.resolve(),a.mode)
