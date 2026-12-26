"""Read-only input checks, tracked receipt and branch state for the second revision."""
from pathlib import Path
import subprocess,hashlib,sys,json,csv,collections,os,datetime,platform,importlib.metadata,argparse
ROOT=Path(__file__).resolve().parents[1]
BASE='9afea29b65aca4823067b1ca5a07508b08e1d879'
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def put(p,L):
 p.parent.mkdir(exist_ok=True,parents=True)
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(L[0]),lineterminator='\n');w.writeheader();w.writerows(L)
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def git(r,*args):return subprocess.check_output(['git','--no-optional-locks','-C',r,*args],env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0'))
def snapshot(r):
 raw=git(r,'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step4/revision_2')
 return dict(branch=git(r,'branch','--show-current').decode().strip(),head=git(r,'rev-parse','HEAD').decode().strip(),
  exclude='Training/step4/revision_2',sha256=hashlib.sha256(raw).hexdigest(),
  counts=dict(collections.Counter(z[:2].decode(errors='replace') for z in raw.split(b'\0') if z)),reference=BASE,
  python=platform.python_version(),dependencies={p:importlib.metadata.version(p) for p in ['numpy','pandas','matplotlib','Pillow','scipy']},
  time=datetime.datetime.now().astimezone().isoformat())
def check(r,out,k,end=False):
 a=out/'audit';a.mkdir(parents=True,exist_ok=True);old=r/'Training/step4/revision';pub=old/'.runtime/release_revision/readback'
 t=snapshot(r)
 if end:
  start=json.loads((a/'begin.json').read_bytes())
  assert all(start[x]==t[x] for x in t if x!='time')
  for z in read(a/'protected.csv'):
   p=r.parent/z['project_path'];assert p.is_file() and digest(p)==z['sha256'],p.name
  dump(a/'end.json',t);print('protected AND external worktree unchanged');return
 dump(a/'begin.json',t)
 assert git(pub,'rev-parse','HEAD').decode().strip()==BASE
 assert digest(old/'reproducibility/outputs.csv')=='bac8d69632eae7ffed5cc7ffb08c873d2609a474c7fa2e32cb538067667fb67b'
 assert digest(pub/'Training/step4/revision/PUBLIC_MANIFEST.csv')=='ff15922c954c40cf2d231a9abae6ba341388494c5ba7b46e38fa5ec3a67ad883'
 def call(name,*args):
  data=subprocess.check_output([sys.executable,'-B',*args],cwd=k);(a/name).write_bytes(data);return data
 for line in (k/'SHA256SUMS').read_text(encoding='utf8').splitlines():
  h,n=line.split('  ',1);assert digest(k/n)==h
 j=json.loads(call('preflight.json','inputs/preflight.py',r));assert j['result']=='ALL_MATCH' and j['baseline']==BASE
 call('synthetic_selftest.txt','examples/check_cases.py')
 assert len(json.loads(call('inputs.json','examples/check_cases.py','--inputs')))==44
 protected={}
 def add(p,where,h=None):
  key=p.relative_to(r.parent).as_posix()
  x=digest(p)
  assert not h or h==x,key
  protected[key]=dict(project_path=key,bytes=p.stat().st_size,sha256=x,source=where)
 for z in read(old/'audit/inputs.csv'):add(r.parent/z['project_path'],'upstream',z['sha256'])
 for z in read(old/'reproducibility/outputs.csv'):add(old/z['path'],'revision',z['sha256'])
 add(old/'reproducibility/outputs.csv','revision')
 root=pub/'Training/step4/revision'
 for z in read(root/'PUBLIC_MANIFEST.csv'):add(root/z['path'],'public',z['sha256'])
 add(root/'PUBLIC_MANIFEST.csv','public')
 for p in sorted(k.rglob('*')):
  if p.is_file():add(p,'kit')
 for z in j['detail']:
  p=r/z['path'];assert digest(p)==z['observed_sha256']
  if p.relative_to(r.parent).as_posix() not in protected:add(p,'other_reference')
 put(a/'protected.csv',list(protected.values()))
 print('verified',j['files'],'listed,',len(protected),'protected')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--end',action='store_true')
 args=p.parse_args();r=args.repo.resolve();check(r,args.out.resolve(),r.parent/'.runtime/Training_step4_revision_2_kit_ceb81968',args.end)
