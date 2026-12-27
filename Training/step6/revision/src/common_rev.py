from pathlib import Path
import sys,os,subprocess,datetime,hashlib,json,csv,collections,math,re
B=Path(__file__).resolve().parents[1];H=B.parent;T=H.parent;R=T.parent;S=T/'step5'
F=B/'.runtime/fixed';P=F/'Training/step6'
K=Path(os.environ.get('REVR_KIT',R.parent/'.runtime/Training_step6_revision_93a639c0/Training_step6_revision')).resolve()
O=Path(os.environ.get('REVR_OUT',B)).resolve()
assert __debug__ and (O==B or O.is_relative_to(B/'.runtime'))
REF='5bceefd5e64cff1bfcd4c84c2837981d540f4d28'
def rows(p):
 with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def read(p):return json.loads(Path(p).read_bytes())
def sha(b):
 if isinstance(b,bytes):return hashlib.sha256(b).hexdigest()
 with Path(b).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(n,x):
 p=O/n;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes((json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode())
def table(n,t,cols=None):
 p=O/n;p.parent.mkdir(parents=True,exist_ok=True);t=list(t)
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols or list(t[0]),lineterminator='\n')
  w.writeheader();w.writerows(t)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def git(d,*args):return subprocess.check_output(['git','--no-optional-locks','-C',str(d),*args],env=dict(os.environ,GIT_NO_LAZY_FETCH='1'))
def snap():
 b=git(R,'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step6/revision')
 return dict(head=git(R,'rev-parse','HEAD').decode().strip(),branch=git(R,'branch','--show-current').decode().strip(),status=sha(b),counts=collections.Counter(x[:2].decode() for x in b.split(b'\0') if x))
def protect():
 names={x['path'] for x in rows(K/'inputs/files.csv')}
 for root in (H,S,S/'revision'):
  m=root/'reproducibility/files.csv'
  for p in [m]+[root/x['path'] for x in rows(m)]:names.add(p.relative_to(R).as_posix())
 names.update(['Training/step2/results/components.csv','Node/step3/evidence/host_raw/epa.json'])
 names.update(p.relative_to(R).as_posix() for p in (H/'.runtime/eagle').glob('*.zip'))
 names.update(p.relative_to(R).as_posix() for p in (H/'.runtime/sources').glob('eg_*.csv'))
 return {n:sha(R/n) if (R/n).is_file() else None for n in sorted(names)}
def cmd(tag,args,allow=(0,)):
 p=subprocess.run([sys.executable,'-B',*map(str,args)],cwd=K,capture_output=True,env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'})
 out=p.stdout.decode();err=p.stderr.decode();print(tag,p.returncode,out[:105],err[-260:],flush=True)
 rec=dict(args=[str(s) for s in args],exit=p.returncode,stderr=err,stdout=out)
 for k,a in [('OUT',O),('KIT',K),('FIXED',F),('REPO',R),('HOME',Path.home())]:
  for i in ['stdout','stderr']:rec[i]=rec[i].replace(str(a),'$'+k).replace(str(a).replace('\\','\\\\'),'$'+k)
  rec['args']=[s.replace(str(a),'$'+k) for s in rec['args']]
 if out.lstrip().startswith('{'):rec['stdout']=json.loads(rec['stdout'])
 save('reproducibility/'+tag+'.json',rec)
 assert p.returncode in allow,tag
 return rec['stdout']
def start():
 assert not (O/'audit/begin.json').exists()
 save('audit/begin.json',dict(utc=utc(),state=snap(),protected=protect(),protocol=sha(B/'audit/protocol.md'),kit=sha(K/'SHA256SUMS'),zip_sha256='93a639c07565465c8de88ec8a71cb0b83c0f123a3964b2f0a63151f0c545e7b1'))
 cmd('kit',['tools/check.py'])
 local=cmd('pre_local',['inputs/preflight.py',R],(0,1))
 print(local['counts'])
 h=H/'.runtime/publish/readback';assert git(h,'rev-parse','HEAD').decode().strip()==REF
 tree={p.split(b'\t')[1].decode():p.split()[2].decode() for p in git(h,'ls-tree','-r',REF).splitlines()}
 refs=[]
 for r in local['files']:
  n=r['path'];p=R/n
  if n.startswith('Training/step6/'):p=h/n
  elif n.startswith('Training/step5/revision/'):p=S/'revision/.runtime/publish/readback'/n
  elif r['status']!='PUBLIC':
   p=(R/'Node/step3/.runtime/rev1/publish/release' if n.startswith('Node/') else T/'step2/revision/.runtime/release_revision/readback')/n
  b=p.read_bytes()
  assert sha(b)==r['baseline_sha256'] and tree[n]==hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest(),n
  q=F/n
  if not q.exists():q.parent.mkdir(exist_ok=True,parents=True);q.write_bytes(b)
  assert sha(q)==sha(b)
  refs.append(dict(path=n,pre_hash=r['local_sha256'],post_hash='',used_hash=sha(b),ref=REF,change=r['status'],reason='fixed blob verified',source=p.relative_to(R).as_posix(),git_blob=tree[n]))
 table('audit/initial.csv',refs)
 assert cmd('pre_fixed',['inputs/preflight.py',F])['counts']=={'PUBLIC':362}
 (O/'audit/NOTICE.md').write_bytes((K/'inputs/NOTICE.md').read_bytes())
 cmd('review',[P/'review.py'])
 cmd('compute',['qa/review/compute.py',P,T/'step2',S])
 cmd('baseline',['tools/run_qa.py',F,O/'tests/before'])
def finish():
 a=read(O/'audit/begin.json');assert snap()==a['state'] and protect()==a['protected'] and a['protocol']==sha(B/'audit/protocol.md')
 t=rows(O/'audit/initial.csv')
 for v in t:
  n=v['path'];v['post_hash']=sha(R/n) if (R/n).exists() else ''
  assert v['pre_hash']==v['post_hash'] and v['used_hash']==sha(F/n)==sha(R/v['source'])
 table('audit/inputs.csv',t)
 assert cmd('end_fixed',['inputs/preflight.py',F])['counts']=={'PUBLIC':362}
 save('audit/end.json',dict(utc=utc(),protected=len(a['protected']),unchanged=True,version=REF,workspace=a['state']))
if __name__=='__main__':{'start':start,'finish':finish,'after':lambda:cmd('after',['tools/run_qa.py',F,O/'tests/after','--revision',B])}[sys.argv[1]]()
