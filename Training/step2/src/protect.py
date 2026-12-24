from pathlib import Path
import csv,hashlib,sys,platform,subprocess,json,datetime,importlib.metadata
S=Path(__file__).resolve().parents[1]; R=S.parents[1]; L=S.parent/'step1'; P=L/'.runtime/release_step1/readback/Training/step1'
def git(*cmd,cwd=R):return subprocess.check_output(['git','--no-optional-locks',*cmd],cwd=cwd)
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,rows):
 with (S/p).open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def paths():
 fs={R/r['path'] for r in read(L/'reproducibility/upstream.csv')}
 fs.update(p for p in L.rglob('*') if '.runtime' not in p.parts and p.is_file())
 for d in [P,*[L/'.runtime'/x for x in ('nlr','survey','node','boards')]]:
  fs.update(p for p in d.rglob('*') if p.is_file())
 fs.add(R/'README.md')
 return sorted(fs)
def snapshot(start):
 (S/'.runtime').mkdir(exist_ok=True);(S/'audit').mkdir(exist_ok=True)
 a='start' if start else 'end'
 status=git('status','--porcelain=v1','-uall','-z','--','.', ':(exclude)Training/step2')
 obj=dict(time=datetime.datetime.now().astimezone().isoformat(),branch=git('branch','--show-current').decode().strip(),head=git('rev-parse','HEAD').decode().strip(),public_commit=git('rev-parse','HEAD',cwd=P).decode().strip(),status_records=status.count(b'\0'),status_hash=hashlib.sha256(status).hexdigest(),platform=platform.platform(),python=platform.python_version(),dependencies={x:importlib.metadata.version(x) for x in ('numpy','pandas','matplotlib','pillow','pyarrow')},excluded='Training/step2',zip_sha256='26ff5374acf9742676fd5305483ea40953f26c5a15b011133082c56848a6363c')
 (S/'.runtime'/('status_'+a+'.bin')).write_bytes(status)
 (S/'audit'/(a+'.json')).write_text(json.dumps(obj,indent=2),encoding='utf8')
 print(obj,flush=True)
 files=paths()
 print('hashing',len(files),sum(p.stat().st_size for p in files),flush=True)
 listing=[dict(path=p.relative_to(R).as_posix(),sha256=digest(p),bytes=p.stat().st_size) for p in files]
 if start:
  dump('audit/upstream_start.csv',listing)
  pub=read(P/'PUBLIC_MANIFEST.csv')
  for r in pub:
   assert digest(P/r['path'])==r['sha256']
   if r['local_sha256']:assert digest(L/r['path'])==r['local_sha256']
  dump('audit/versions.csv',pub)
  assert all(digest(R/r['path'])==r['before'] for r in read(L/'reproducibility/upstream.csv'))
  print('verified public vs local',len(pub))
 else:
  old=json.loads((S/'audit/start.json').read_text())
  assert all(obj[k]==old[k] for k in ('branch','head','public_commit','status_hash'))
  before={r['path']:r['sha256'] for r in read(S/'audit/upstream_start.csv')}
  for r in listing:r['before']=before.get(r['path']);r['unchanged']=r['before']==r['sha256']
  assert len(before)==len(listing) and all(r['unchanged'] for r in listing)
  dump('reproducibility/upstream.csv',listing)
  print('ALL UNCHANGED')
if __name__=='__main__':snapshot(sys.argv[1]=='start')
