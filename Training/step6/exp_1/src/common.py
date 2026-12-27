"""Research inputs and read-only provenance checks. No downloads, training or production calls."""
from pathlib import Path
import os,sys,hashlib,json,csv,datetime,math,collections,subprocess,re,io
B=Path(__file__).resolve().parents[1];H=B.parent;T=H.parent;R=T.parent;W=R.parent
S=T/'step5';V=H/'revision';R3=R/'Node/step3'
K=Path(os.environ.get('EX1_KIT',W/'.runtime/Training_step6_exp_1_a582860a/Training_step6_exp_1')).resolve()
F=Path(os.environ.get('EX1_FIXED',K.parent/'fixed')).resolve()
P=F/'Training/step6';Q=P/'revision'
O=Path(os.environ.get('EX1_OUT',B)).resolve()
REF='3594842b6bf56b4bacf3132141eb6897805cb55c'
ZIP='a582860abe1cda70968b8fa2190b75a9bd30240468eb0bc93e034213a82f1aee'
assert __debug__ and (O==B or O.is_relative_to(B/'.runtime'))
def rows(p):
 with Path(p).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):
 if isinstance(p,bytes):return hashlib.sha256(p).hexdigest()
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def at(n):
 p=(O/n).resolve();assert p.is_relative_to(O);p.parent.mkdir(parents=True,exist_ok=True);return p
def table(n,rr,cols=None):
 rr=list(rr);keys=cols or list(dict.fromkeys(k for r in rr for k in r));assert keys
 with at(n).open('w',encoding='utf-8-sig',newline='')as f:
  w=csv.DictWriter(f,keys,lineterminator='\n');w.writeheader();w.writerows(rr)
def save(n,x):at(n).write_bytes((json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def git(d,*args):return subprocess.check_output(['git','--no-optional-locks','-C',str(d),*args],env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0'))
def state():
 v=git(R,'status','-z','--porcelain=v1','-uall','--','.',':(exclude)Training/step6/exp_1')
 return dict(sha256=sha(v),counts=collections.Counter(x[:2].decode()for x in v.split(b'\0')if x),head=git(R,'rev-parse','HEAD').decode().strip(),branch=git(R,'branch','--show-current').decode().strip())
def targets():
 keys={R/r['path'] for r in rows(K/'inputs/history.csv')}
 for d in [S,S/'revision',H,V]:
  m=d/'reproducibility/files.csv';keys.add(m);keys.update(d/r['path'] for r in rows(m))
 for d in [T/'step4/revision',T/'step4/revision_2']:
  for x in ('registry','reports','audit'):
   if (d/x).exists():keys.update(p for p in (d/x).rglob('*')if p.is_file())
 for p in ['Node/step3/evidence/host_raw/epa.json','Training/step2/results/components.csv','Training/step5/results/meter/host_windows.csv']:
  keys.add(R/p)
 for pat in ('KJOB*','S01*','eg_*.csv'):keys.update((H/'.runtime/sources').glob(pat))
 return {k.relative_to(R).as_posix():sha(k) if k.is_file() else None for k in sorted(keys)}
def redact(s):
 for key,p in [('OUT',O),('KIT',K),('FIXED',F),('STAGE',B),('REPO',R),('WORK',W),('HOME',Path.home())]:
  for t in [str(p).replace('\\','\\\\'),str(p),p.as_posix()]:s=s.replace(t,'$'+key)
 return s
def call(name,args,ok=(0,),cwd=K,env=None):
 a=[str(x)for x in args]
 r=subprocess.run([sys.executable,'-B','-X','utf8',*a],cwd=cwd,capture_output=True,env=dict(os.environ,**(env or {})))
 v=dict(args=[redact(x) for x in a],exit=r.returncode,stdout=redact(r.stdout.decode('utf-8','replace')),stderr=redact(r.stderr.decode('utf-8','replace')))
 try:v['stdout']=json.loads(v['stdout'])
 except ValueError:pass
 save('reproducibility/'+name+'.json',v)
 print(name,v['exit'],v['stdout'].get('counts',v['stdout'].get('status')) if isinstance(v['stdout'],dict) else v['stdout'][:250],v['stderr'][-300:],flush=True)
 assert r.returncode in ok
 return v['stdout']
def start():
 assert not (O/'audit/begin.json').exists()
 before=dict(utc=utc(),workspace=state(),protected=targets(),zip=ZIP,kit=sha(K/'SHA256SUMS'),protocol=sha(B/'audit/protocol.md'))
 save('audit/begin.json',before)
 call('kit',['tools/check.py'])
 loc=call('baseline_local',['tools/baseline.py',R,'--replay'],(0,1))
 call('checker_selftest',['qa/check.py','--self-test'])
 db=V/'.runtime/publish/readback'
 assert git(db,'rev-parse','HEAD').decode().strip()==REF
 tree={v.split(b'\t')[1].decode():v.split()[2].decode() for v in git(db,'ls-tree','-r',REF).splitlines()}
 ix=[]
 for x,y in zip(loc['files'],rows(K/'inputs/history.csv'),strict=True):
  n=x['path'];assert n==y['path'];p=(R if x['status']=='EXACT' else V/'.runtime/fixed')/n
  data=p.read_bytes();assert sha(data)==y['sha256'] and tree[n]==hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest(),n
  f=(F/n).resolve();assert f.is_relative_to(F) and not F.is_relative_to(R)
  if not f.exists():f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(data)
  assert sha(f)==sha(data)
  ix.append(dict(path=n,role=x['role'],status=x['status'],original=x['sha256'],selected=sha(f),source=p.relative_to(R).as_posix(),git_blob=tree[n]))
 table('audit/history.csv',ix)
 fixed=call('baseline_fixed',['tools/baseline.py',F,'--replay'])
 assert fixed['status']=='PASS' and len(fixed['plans'])==12
 at('audit/NOTICE.md').write_bytes((K/'inputs/NOTICE.md').read_bytes())
 print('fixed plans',len(fixed['plans']),'protected',len(before['protected']))
def finish():
 a=read(O/'audit/begin.json');z=targets();assert state()==a['workspace'] and z==a['protected']
 assert a['protocol']==sha(B/'audit/protocol.md') and a['kit']==sha(K/'SHA256SUMS')
 for v in rows(O/'audit/history.csv'):assert sha(F/v['path'])==v['selected']==sha(R/v['source'])
 save('audit/end.json',dict(utc=utc(),protected=len(z),workspace=a['workspace'],unchanged=True,fixed=72))
if __name__=='__main__':{'start':start,'finish':finish}[sys.argv[1]]()
