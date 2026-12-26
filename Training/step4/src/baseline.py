"""Step4 inventory. No checkout, historical directories are never used for outputs."""
from pathlib import Path
import sys, csv, hashlib, subprocess, json, datetime, os, platform, collections, importlib.metadata as md
S=Path(__file__).resolve().parents[1]; R=S.parents[1]; T=R/'Training'; A=S/'audit';K=R.parent/'.runtime/Training_step4_kit_dcf8db9f'
M=S/'reproducibility/inputs.csv'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def dump(p,data):p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
def run(c,*args):
 return subprocess.check_output(args,cwd=c,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1'))
def git(c,*args):return run(c,'git','--no-optional-locks',*args)
def stamp():return datetime.datetime.now().astimezone().isoformat()
def checks():
 A.mkdir(parents=True,exist_ok=True)
 def kit(f,*args):
  b=run(K,sys.executable,'-B',*args);(A/f).write_bytes(b);print(f,b[:180],flush=True)
 kit('package.json','tools/check.py')
 kit('preflight_local.json','inputs/preflight.py','--repo',R)
 kit('examples.log','examples/check_examples.py')
 args=[];cs={}
 for name in ['step1','step2','step2/revision','step3','step3/revision']:
  snap=T/name/'.runtime'/('release_'+name.split('/')[-1])/'readback'
  q=snap/'Training'/name; tag=name.replace('/','_')
  info={'commit':git(snap,'rev-parse','HEAD').decode().strip(),'path':q.relative_to(R).as_posix()}
  if name=='step3/revision':
   info['cluster_public_blob']=git(snap,'rev-parse','HEAD:cluster/step1/decision.md').decode().strip()
   info['cluster_local_blob']=git(R,'hash-object','cluster/step1/decision.md').decode().strip()
   assert info['cluster_public_blob']==info['cluster_local_blob']
  cs[tag]=info;args.extend(['--'+tag.replace('_','-'),q])
 kit('preflight_public.json','inputs/preflight.py',*args)
 for tag in ('local','public'):
  d=json.loads((A/f'preflight_{tag}.json').read_text(encoding='utf8'));print(tag,d['counts'])
  assert len(d['files'])==38 and all(r['commit']==cs[r['stage']]['commit'] and r['status'] in (['PUBLIC_MATCH'] if tag=='public' else ['PUBLIC_MATCH','PUBLIC_EOL_ONLY','KNOWN_LOCAL_VARIANT']) for r in d['files'])
 dump(A/'copies.json',cs)
def snap(mode):
 st=git(R,'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step4')
 g={'branch':git(R,'branch','--show-current').decode().strip(),'commit':git(R,'rev-parse','HEAD').decode().strip(),'codes':dict(collections.Counter(i[:2].decode(errors='replace') for i in st.split(b'\0') if i)),'sha256':hashlib.sha256(st).hexdigest()}
 print(g,flush=True)
 if mode=='start':
  assert not M.exists()
  M.parent.mkdir(parents=True,exist_ok=True)
  inp={R/'README.md',R/'cluster/step1/decision.md'}
  for n in ('step1','step2','step3'):
   for dr,ds,fs in os.walk(T/n):
    ds[:]=[d for d in ds if d not in ('.runtime','.git','__pycache__')]
    inp.update(Path(dr)/f for f in fs)
  inp.update((T/'step1/.runtime/nlr').rglob('*.npz'))
  inp.update(i for i in K.rglob('*') if i.is_file())
  with M.open('x',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(['project_path','bytes','sha256'])
   for i in sorted(inp):w.writerow([i.relative_to(R.parent).as_posix(),i.stat().st_size,sha(i)])
  dump(A/'start.json',dict(time=stamp(),git=g,preexisting_step4_files=0,zip_sha256='dcf8db9fa969ef0cb599d1fc7eb9aa2ff4679e802d4e31d8f7a1094edcf5ebea',python=sys.version,system=platform.platform(),deps={k:md.version(k) for k in ('numpy','pandas','scipy','matplotlib','Pillow')},inputs=len(inp),manifest=sha(M)))
  print(len(inp))
 else:
  old=json.loads((A/'start.json').read_text(encoding='utf8'));assert sha(M)==old['manifest']
  bad=[r['project_path'] for r in load(M) if sha(R.parent/r['project_path'])!=r['sha256']]
  state=dict(time=stamp(),git=g,git_same=g==old['git'],unchanged=len(load(M))-len(bad),changes=bad,manifest=sha(M))
  print(state)
  if mode=='end':dump(A/'end.json',state)
  assert not bad and g==old['git']
if __name__=='__main__':
 mode=sys.argv[1];assert mode in ('checks','start','end','verify')
 if mode=='checks':checks()
 else:snap(mode)
