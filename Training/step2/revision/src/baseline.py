"""Local read-only baseline and comparison. Git status excludes only this revision."""
import subprocess,sys,platform,json,hashlib,csv,importlib.metadata,datetime,os
from pathlib import Path
from collections import Counter
Z=Path(__file__).resolve().parents[1]; S=Z.parent; T=S.parent/'step1'; R=S.parents[1]; K=Z/'Training_step2_revision_kit'
P=S/'.runtime/release_step2/readback/Training/step2'; Q=T/'.runtime/release_step1/readback/Training/step1'
A=Z/'audit'
def git(p,*cmd):return subprocess.check_output(['git','--no-optional-locks',*cmd],cwd=p)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(p,a):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(a[0]));w.writeheader();w.writerows(a)
def scan():
 computed={}; entries=[];diff=[]
 def check(p,label,key,expected,bytes_n=None):
  p=p.resolve()
  assert p.is_relative_to(R.parent) and not p.is_relative_to(Z)
  if p not in computed:computed[p]=sha(p) if p.is_file() else ''
  v=computed[p]; ok=v==expected and (bytes_n is None or p.stat().st_size==int(bytes_n))
  if not ok:diff.append((label,key))
  entries.append(dict(layer=label,locator=key,sha256=v,bytes=p.stat().st_size if v else None,match=ok))
 for label,base,idx in [('Step2',S,'reproducibility/outputs.csv'),('Step1',T,'reproducibility/outputs.csv'),('Step2_public',P,'PUBLIC_MANIFEST.csv'),('Step1_public',Q,'PUBLIC_MANIFEST.csv'),('cache',S,'reproducibility/cache.csv'),('upstream',R,'Training/step2/reproducibility/upstream.csv')]:
  for i,x in enumerate(rows(base/idx),1):
   name=x['path']
   check(base/name,label,f'{idx}#{i}' if label in ['cache','upstream'] else name,x['sha256'],x['bytes'])
  check(base/idx,'indices',label,sha(base/idx))
 for x in rows(P/'PUBLIC_SCOPE.csv'):
  check(S/x['path'],'local_bridge',x['path'],x['local_sha256'])
 for p in (P,Q):check(p/'test.txt','placeholder',p.name,sha(p/'test.txt'))
 for f,v in json.loads((S/'reproducibility/final.json').read_text())['SHA256'].items():check(S/'reproducibility'/f,'seal',f,v)
 assert not diff, (len(diff),diff[:8])
 assert sha(P/'PUBLIC_MANIFEST.csv')=='69ca127c1f48d52a70567247b087b6e4bc3aa3197e3614ad30742231d60fe5e7'
 for b,s in [(P,S),(Q,T)]:
  for x in rows(b/'PUBLIC_MANIFEST.csv'):
   if x['local_sha256']:assert computed.get((s/x['path']).resolve())==x['local_sha256'],x['path']
 return entries,len(computed)
def stamp():
 status=git(R,'status','--porcelain=v1','-uall','-z','--','.',':(exclude)Training/step2/revision')
 o=dict(at=datetime.datetime.now().astimezone().isoformat(),head=git(R,'rev-parse','HEAD').decode().strip(),branch=git(R,'branch','--show-current').decode().strip(),step2_public=git(P,'rev-parse','HEAD').decode().strip(),step1_public=git(Q,'rev-parse','HEAD').decode().strip(),status_records=status.count(b'\0'),status_sha256=hashlib.sha256(status).hexdigest(),status_summary=dict(Counter(x[:2].decode(errors='replace') for x in status.split(b'\0') if x)),python=platform.python_version(),system=platform.platform(),dependencies={x:importlib.metadata.version(x) for x in ['pandas','numpy','matplotlib','pillow']},protocol=sha(A/'protocol.md'),kit_manifest=sha(K/'SHA256SUMS'),archive='341be829abab461e11008daa443c185afb6f8eb56e31fa91755a298b4597d20b')
 assert o['step2_public']=='978734189a949dd1f5b8818704c35c9ecef48bfe' and o['step1_public']=='09b2bb1a6c5bd3a1495b25a99770a3e05ea7d87f'
 print(o,flush=True)
 return o
def main(mode):
 o=stamp()
 if mode=='start':
  assert not (A/'start.json').exists()
  (A/'start.json').write_text(json.dumps(o,indent=2),encoding='utf8')
 else:
  start=json.loads((A/'start.json').read_text())
  assert all(start[k]==v for k,v in o.items() if k not in ('at','dependencies','python','system')), 'historical state changed'
 a,n=scan()
 print(n,'unique baseline paths, records',Counter(x['layer'] for x in a),flush=True)
 if mode=='start':
  save(A/'inputs.csv',a)
  save(A/'scope.csv',rows(P/'PUBLIC_SCOPE.csv'))
  (A/'original_acceptance.csv').write_bytes((S/'audit/acceptance.csv').read_bytes())
 else:
  orig=rows(A/'inputs.csv')
  assert len(a)==len(orig) and all(str(y[k])==x[k] for x,y in zip(orig,a) for k in x)
  print('inputs, historical status and protocol unchanged')
  if mode=='end':
   o.update(unique_paths=n,validated_rows=len(a),inputs_equal=True,status_equal=True)
   (A/'end.json').write_text(json.dumps(o,indent=2),encoding='utf8')
if __name__=='__main__':main(sys.argv[1])
