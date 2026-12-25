"""R00 read-only fingerprinting. Copies verified before any interpretation."""
import os,sys,subprocess,json,csv,shutil,hashlib,datetime,argparse,platform,collections
from pathlib import Path
import importlib.metadata as md
def now():return datetime.datetime.now().astimezone().isoformat()
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def put(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf8')
def run(p,*cmd):return subprocess.check_output(cmd,cwd=p,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1'))
def capture(R,O):
 p=R/'Training';S=p/'step3';K=S/'.runtime/Training_step3_revision_kit';a=O/'audit';a.mkdir(parents=True,exist_ok=True)
 def go(name,cwd,*args):
  b=run(cwd,sys.executable,'-B',*args)
  (a/(name+'.json')).write_bytes(b)
 go('kit',K,'tools/check.py')
 go('preflight_local',K,'inputs/preflight.py','--repo',R)
 x=[];info={}
 for s in ['step1','step2','step2/revision','step3']:
  n=s.split('/')[-1];src=p/s/'.runtime'/('release_'+n)/'readback/Training'/s
  q=O/'.runtime/snapshots'/n
  shutil.copytree(src,q)
  head=run(src,'git','--no-optional-locks','rev-parse','HEAD').decode().strip()
  txt=run(q,sys.executable,'-B','review.py').decode()
  info[n]=dict(commit=head,exit=0,report=txt.replace(str(q),'.')[:1400])
  x.extend(['--'+n,str(q)])
 go('preflight_public',K,'inputs/preflight.py',*x)
 put(a/'copies.json',dict(time=now(),checks=info))
def baseline(R,O,mode):
 p=R/'Training';S=p/'step3';K=S/'.runtime/Training_step3_revision_kit';a=O/'audit'
 m=O/'reproducibility/inputs.csv';m.parent.mkdir(parents=True,exist_ok=True)
 def git(*cmd):return run(R,'git','--no-optional-locks',*cmd)
 st=git('status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step3/revision',':(exclude)Training/step3/.runtime/Training_step3_revision_kit')
 g=dict(head=git('rev-parse','HEAD').decode().strip(),branch=git('branch','--show-current').decode().strip(),count=st.count(b'\0'),codes=dict(collections.Counter(i[:2].decode(errors='replace') for i in st.split(b'\0') if i)),status_sha256=hashlib.sha256(st).hexdigest())
 print(g,flush=True)
 if mode=='start':
  assert not m.exists()
  pub=json.loads((a/'preflight_public.json').read_text())['files'];c=json.loads((a/'copies.json').read_text(encoding='utf8'))['checks']
  assert len(pub)==63 and all(i['status']=='PUBLIC_MATCH' and i['commit']==c[i['stage']]['commit'] and c[i['stage']]['exit']==0 for i in pub)
  orig=rows(S/'reproducibility/outputs.csv')
  assert all(sha(S/r['path'])==r['sha256'] for r in orig)
  inputs={R/'README.md'}
  for t in ['step1','step2','step3']:
   for d,dirs,files in os.walk(p/t):
    dirs[:]=[f for f in dirs if f not in ('.runtime','.git','__pycache__') and Path(d)/f!=S/'revision']
    inputs.update(Path(d)/f for f in files)
  for d in [S/'.runtime/mech',K,p/'step1/.runtime/nlr']:
   inputs.update(i for i in d.rglob('*') if i.is_file() and '__pycache__' not in i.parts and (d.name!='nlr' or i.suffix=='.npz'))
  with m.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(['repo_path','bytes','sha256'])
   for path in sorted(inputs):w.writerow([path.relative_to(R).as_posix(),path.stat().st_size,sha(path)])
  put(a/'start.json',dict(time=now(),zone='elapsed seconds from common start, no civil-quarter alignment',git=g,revision_preexisting=0,original_step3=len(orig),kit_zip_sha256='4127fe63b9329fb874ea198e067f2e8d589306c6011ca23823279569ed868dad',python=sys.version,system=platform.platform(),deps={k:md.version(k) for k in ('numpy','pandas','scipy','matplotlib','Pillow')},inputs=len(inputs),manifest=sha(m)))
  print(len(inputs))
 else:
  b=json.loads((a/'start.json').read_text(encoding='utf8'))
  assert sha(m)==b['manifest']
  diff=[i['repo_path'] for i in rows(m) if sha(R/i['repo_path'])!=i['sha256']]
  print('files',len(rows(m)),'changes',len(diff),'same git',g==b['git'])
  if mode=='end':put(a/'end.json',dict(time=now(),git=g,git_same=g==b['git'],unchanged=len(rows(m))-len(diff),changes=diff,manifest=sha(m)))
  assert not diff and b['git']==g
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['copies','start','end','verify']);ap.add_argument('--repo',type=Path,default=Path('../../..'));ap.add_argument('--out',type=Path,default=Path('.'));x=ap.parse_args()
 if x.mode=='copies':capture(x.repo.resolve(),x.out.resolve())
 else:baseline(x.repo.resolve(),x.out.resolve(),x.mode)
