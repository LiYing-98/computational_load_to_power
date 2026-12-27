from pathlib import Path
import os,sys,hashlib,subprocess,json,collections,csv,datetime,shutil
B=Path(__file__).resolve().parents[1];R=B.parents[1];W=R.parent;T=B.parent;S=T/'step5'
K=Path(os.environ.get('STEP6_KIT',W/'.runtime/Training_step6_8466af16/Training_step6')).resolve()
O=Path(os.environ.get('STEP6_OUT',B)).resolve()
FIX='605f91c64864c5bab2d82453288bbe9a5a49ea44'
RB=S/'revision/.runtime/publish/readback';A=RB/'Training/step5/revision'
F=B/'.runtime/fixed'
assert __debug__ and (O==B or O.is_relative_to(B/'.runtime'))
def rows(p):
 with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else Path(x).read_bytes()).hexdigest()
def save(p,x):
 p=O/p;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes((json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode())
def table(n,data,cols=None):
 data=list(data);p=O/n;p.parent.mkdir(parents=True,exist_ok=True)
 if not cols:cols=list(data[0]) if data else (K/'templates'/n).read_text(encoding='utf-8-sig').strip().splitlines()[0].split(',')
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(data)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def git(d,*cmd):return subprocess.check_output(['git','--no-optional-locks','-C',str(d),*cmd],env=dict(os.environ,GIT_NO_LAZY_FETCH='1'))
def snap():
 state=git(R,'status','-uall','--porcelain=v1','-z','--','.',':(exclude)Training/step6')
 return dict(head=git(R,'rev-parse','HEAD').decode().strip(),branch=git(R,'branch','--show-current').decode().strip(),status=sha(state),counts=collections.Counter(x[:2].decode() for x in state.split(b'\0') if x),excluded='Training/step6')
def hist():
 assert git(RB,'rev-parse','HEAD').decode().strip()==FIX
 hashes={}
 for m in (S/'reproducibility/files.csv',S/'revision/reproducibility/files.csv',A/'PUBLIC_MANIFEST.csv'):
  root=m.parents[1] if m.name=='files.csv' else m.parent
  for f in [m]+[root/r['path'] for r in rows(m)]:hashes[f.relative_to(R).as_posix()]=sha(f)
 for a in rows(K/'inputs/files.csv'):
  p=R/a['path'];hashes[a['path']]=sha(p) if p.exists() else None
 return hashes
def check():
 snap0=snap();H=hist()
 save('audit/begin.json',dict(utc=now(),state=snap0,protected=H,kit={p.relative_to(K).as_posix():sha(p) for p in sorted(K.rglob('*')) if p.is_file()},protocol=sha(B/'audit/protocol.md'),zip_sha256='8466af165c297cf68f26d0237d4d2082154d9521fe40b45aff2da895826c4aa6'))
 print(snap0,len(H),flush=True)
 prep=[]
 def run(key,args,allow=(0,)):
  cmd=[sys.executable,'-B',*map(str,args)]
  x=subprocess.run(cmd,cwd=K,capture_output=True)
  prep.append(dict(label=key,command=cmd,exit=x.returncode,stdout=x.stdout.decode(),stderr=x.stderr.decode()))
  save('reproducibility/preflight.json',prep);assert x.returncode in allow,prep[-1]
  if 'inputs/preflight.py' in args:
   s=json.loads(x.stdout);print(key,s['counts'],flush=True);return s['files']
  print(x.stdout.decode()[:150],flush=True)
 run('kit',['tools/check.py'])
 local=run('local',['inputs/preflight.py',R],(0,1))
 lookup={'Node/step3':'Node/step3/.runtime/rev1/publish/release','Training/step2':'Training/step2/revision/.runtime/release_revision/readback','Training/step3':'Training/step3/revision/.runtime/release_revision/readback','Training/step4':'Training/step4/revision_2/.runtime/publish2/readback','Training/step5':'Training/step5/revision/.runtime/publish/readback'}
 out=[]
 for a in local:
  n=a['path'];p=R/n
  if a['status']!='PUBLIC':p=R/lookup['/'.join(n.split('/')[:2])]/n
  b=p.read_bytes();assert sha(b)==a['baseline_sha256'],n
  dest=F/n
  if not dest.exists():
   dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
  assert sha(dest)==sha(b)
  out.append(dict(path=n,source_ref=FIX,baseline_sha256=a['baseline_sha256'],local_sha256=a['local_sha256'],status=a['status'],used_ref=p.relative_to(R).as_posix(),used_sha256=sha(dest),end_sha256='',differences='' if p==R/n else 'local variant or absent',decision='fixed bytes'))
 run('selected',['inputs/preflight.py',F])
 run('fixture self test',['fixtures/check.py','--self-test'])
 run('annual self test',['annual/compare.py','--self-test'])
 run('legacy self test',['annual/legacy/examples/check.py'])
 table('audit/initial.csv',out)
 (O/'audit/NLR_NOTICE.md').write_bytes((F/'Training/step5/audit/NLR_NOTICE.md').read_bytes())
def finish():
 ini=load(O/'audit/begin.json')
 assert ini['protected']==hist() and ini['protocol']==sha(B/'audit/protocol.md')
 assert ini['kit']=={p.relative_to(K).as_posix():sha(p) for p in sorted(K.rglob('*')) if p.is_file()}
 st=snap();assert st==ini['state'],st
 out=rows(O/'audit/initial.csv')
 for a in out:
  a['end_sha256']=sha(F/a['path']);assert a['end_sha256']==a['used_sha256']==sha(R/a['used_ref'])
 table('audit/inputs.csv',out)
 save('audit/end.json',dict(utc=now(),state=st,protected=len(ini['protected']),same=True,inputs=len(out)))
 print('unchanged',len(ini['protected']),len(out))
if __name__=='__main__':{'start':check,'finish':finish}[sys.argv[1]]()
