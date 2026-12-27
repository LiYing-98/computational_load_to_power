"""Read-only origin audit, kit checks and planner baseline."""
import sys,os,subprocess,json,hashlib,csv,datetime,collections,shutil,platform
from pathlib import Path
B=Path(__file__).resolve().parents[1]
O=Path(os.environ.get("REV_OUT",B)).resolve()
S=Path(os.environ.get("REV_LOCAL",B.parent)).resolve()
P=Path(os.environ.get("REV_BASE",S/'.runtime/publish5/readback/Training/step5')).resolve()
K=Path(os.environ.get("STEP5_KIT",S.parents[2]/'.runtime/Training_step5_revision_input/Training_step5_revision')).resolve()
if (O!=B and not (O.is_relative_to(B) and (B/'.runtime') in O.parents)) or os.getenv('STEP5_OUT') or not __debug__:
 raise ValueError("Expected revision or an isolated output there, assertions enabled, STEP5_OUT unset")
FIX="4ff520dc2678f5a2dce241a8a04adb097919bd44"
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.read_bytes()).hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
def table(p,rr):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rr[0]);w.writeheader();w.writerows(rr)
def git(r,*a):return subprocess.check_output(['git','--no-optional-locks','-C',str(r),*a],env=dict(os.environ,GIT_NO_LAZY_FETCH='1'))
def snapshot():
 st=git(S.parents[1],'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step5/revision')
 info=dict(head=git(S.parents[1],'rev-parse','HEAD').decode().strip(),branch=git(S.parents[1],'branch','--show-current').decode().strip(),status_sha256=sha(st),status_counts=collections.Counter(q[:2].decode() for q in st.split(b'\0') if q),excluded='Training/step5/revision')
 pin=git(P.parents[1],'rev-parse','HEAD').decode().strip()
 assert pin==FIX
 hist={}
 for label,base,m,d in [('local',S,'reproducibility/files.csv','98eaa68b87f41c435c104535b41f88d1341d3227ea8a1f65320fd3094976ae22'),('public',P,'PUBLIC_MANIFEST.csv','fc94a8bcd6b06682e19f02cb17dc4049c96f18454510dc3dd222eb929e0f6ab9')]:
  assert sha(base/m)==d
  items={a['path']:a['sha256'] for a in rows(base/m)};items[m]=d
  for n,h in items.items():assert sha(base/n)==h,n
  hist[label]=items
 assert len(hist['local'])==229
 hist['kit']={p.relative_to(K).as_posix():sha(p) for p in sorted(K.rglob('*')) if p.is_file()}
 return dict(git=info,public_commit=pin,inputs=hist,protocol=sha(B/'audit/protocol.md'))
def preflight():
 assert __debug__ and sys.version_info[:2]==(3,12) and not os.getenv('STEP5_OUT')
 st=snapshot()
 save(O/'audit/start.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),version=sys.version,system=platform.platform(),**st))
 print(st['git'],{k:len(v) for k,v in st['inputs'].items()},flush=True)
 for name in ['audit','tests','reproducibility']:(O/name).mkdir(exist_ok=True,parents=True)
 shutil.copyfile(P/'audit/NLR_NOTICE.md',O/'audit/NLR_NOTICE.md')
 logs=[]
 for n,args in [('kit',['tools/check.py']),('local',['inputs/preflight.py',S.parents[1]]),('fixed',['inputs/preflight.py',P.parents[1]]),('example',['examples/check.py']),('synthetic',['fixtures/check_research.py']),('baseline',['fixtures/check_scope.py','--mode','baseline',P/'src/planner.py'])]:
  x=subprocess.run([sys.executable,'-B',*args],cwd=K,capture_output=True,env=dict(os.environ,PYTHONUTF8='1',STEP5_KIT=str(K),PYTHONDONTWRITEBYTECODE='1'))
  dest='tests/baseline.jsonl' if n=='baseline' else 'audit/preflight_'+n+('.json' if n in ('local','fixed','kit') else '.txt')
  (O/dest).write_bytes(x.stdout)
  logs.append(dict(step=n,args=list(map(str,args)),returncode=x.returncode,output=dest,stderr=x.stderr.decode()))
  save(O/'reproducibility/preflight.json',logs)
  print(n,x.returncode,x.stdout.decode()[-115:] if n not in ('fixed','local') else json.loads(x.stdout)['counts'],flush=True)
  assert x.returncode==0 or (n=='local' and x.returncode==1),x.stderr
def finish():
 j=json.loads((O/'audit/start.json').read_bytes());st=snapshot()
 for name,val in st.items():assert j[name]==val,name
 lu={r['path']:r for r in json.loads((O/'audit/preflight_local.json').read_bytes())['files']}
 rr=[]
 for r in rows(K/'inputs/files.csv'):
  n=r['repo_path'];k=n.removeprefix('Training/step5/');before=j['inputs']['public'][k];after=st['inputs']['public'][k]
  a=lu[n];assert before==after==r['sha256']
  rr.append(dict(repo_path=n,sha256_before=before,sha256_after=after,match='MATCH',source=FIX,action='按指定提交只读副本核验并采用',evidence='audit/preflight_fixed.json',local_status=a['status'],local_sha256=a['sha256'],scope=r['scope']))
 assert len(rr)==40
 table(O/'audit/inputs.csv',rr)
 L=st['inputs']['local'];Q=st['inputs']['public']
 table(O/'audit/versions.csv',[dict(path=n,local=L.get(n,''),public=Q.get(n,''),relation='same' if L.get(n)==Q.get(n) else ('public_only' if n not in L else 'changed' if n in Q else 'local_only')) for n in sorted(set(L)|set(Q))])
 save(O/'audit/unchanged.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),git=st['git'],fixed=FIX,counts={k:len(v) for k,v in st['inputs'].items()},baseline_identical=True,protocol=j['protocol']))
 print('All historical manifests, inputs, kit and git status unchanged.')
if __name__=='__main__':
 assert (O==B or O.is_relative_to(B)) and __debug__
 {'start':preflight,'finish':finish}[sys.argv[1]]()
