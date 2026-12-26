"""Rebuild derived data into a NEW directory, or check the reviewed artifact byte-for-byte."""
import os,sys,hashlib,csv,json,datetime,subprocess,argparse
from pathlib import Path
S=Path(__file__).resolve().parent
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def stamp():return datetime.datetime.now().astimezone().isoformat()
def write(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def verify(R,local):
 tab=read(S/'reproducibility/outputs.csv')
 bad=[r['path'] for r in tab if not (S/r['path']).is_file() or sha(S/r['path'])!=r['sha256']]
 print(len(tab),'artifacts, mismatches',bad[:25]);assert not bad
 if local:
  inp=read(S/'reproducibility/inputs.csv')
  bad=[r['project_path'] for r in inp if not (R.parent/r['project_path']).is_file() or sha(R.parent/r['project_path'])!=r['sha256']]
  print(len(inp),'protected inputs, mismatches',bad[:10]);assert not bad
 for f in ['lock','observation_lock']:
  for path,h in json.loads((S/f'audit/{f}.json').read_text(encoding='utf8'))['sha256'].items():
   if local or not path.startswith('../'):assert sha((S/'audit' if f=='lock' else S)/path)==h,path
 checks=read(S/'audit/rechecks.csv');tasks=read(S/'audit/acceptance.csv')
 assert all(i['status']=='PASS' for i in checks)
 assert sorted(i['task'] for i in tasks)==['T%02d'%i for i in range(10)]
 assert all(i['status'] in ['PASS','BLOCKED'] and (S/i['evidence']).is_file() for i in tasks)
 print('checks',len(checks),'tasks',len(tasks),'OK')
steps=['src/fit.py --lock','../step3/revision/src/raw.py','src/fit.py','tests/fit.py','src/shape.py','tests/shape.py','src/shape_fig.py','src/plan.py','tests/plan_check.py','src/mechanism.py','src/transfer.py','src/transfer.py --prior','src/analysis4.py','tests/recheck4.py','src/decide.py']
def rebuild(R,O,start):
 if S not in O.parents or '.runtime' not in O.relative_to(S).parts:raise ValueError('选择本目录 .runtime/ 下新的复现子目录')
 if start==0 and O.exists() and any(O.iterdir()):raise ValueError('复现目录应为空，保留原文件')
 O.mkdir(exist_ok=True,parents=True)
 p=O/'runlog.json';log=[] if not start else json.loads(p.read_text(encoding='utf8'))[:start]
 assert len(log)==start
 env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(O/'.runtime/mpl'),PYTHONHASHSEED='0')
 for step in steps[start:]:
  cmd=[sys.executable,'-B',*step.split(),'--repo',str(R),'--out',str(O)]
  t=stamp();print(step,t,flush=True)
  q=subprocess.run(cmd,cwd=S,env=env,capture_output=True)
  log.append(dict(start=t,finish=stamp(),command='python -B '+step+' --repo ../.. --out <OUT>',exit=q.returncode,stdout=q.stdout.decode('utf8','replace')[-2000:],stderr=q.stderr.decode('utf8','replace')[-1400:]))
  write(p,log)
  if q.returncode:print(log[-1]['stderr']);sys.exit(q.returncode)
 diff=[];n=0
 for j in sorted(O.rglob('*')):
  path=j.relative_to(O)
  if not j.is_file() or path.parts[0] not in ('results','audit','figures','plans','registry'):continue
  n+=1
  if not (S/path).is_file() or sha(j)!=sha(S/path):diff.append(path.as_posix())
 missing=[]
 for folder in ['results','figures','plans','registry']:
  missing.extend(i.relative_to(S).as_posix() for i in (S/folder).rglob('*') if i.is_file() and i.suffix!='.md' and not (O/i.relative_to(S)).is_file())
 print('compared',n,'different',diff,'absent',missing)
 write(O/'compare.json',dict(count=n,changed=diff,missing=missing))
 if diff or missing:sys.exit(1)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['rebuild','verify','verify-local']);p.add_argument('--repo',type=Path,default=Path('../..'));p.add_argument('--out',type=Path,default=Path('.runtime/replay'));p.add_argument('--start',type=int,default=0);a=p.parse_args()
 if a.mode=='rebuild':rebuild(a.repo.resolve(),a.out.resolve(),a.start)
 else:verify(a.repo.resolve(),a.mode=='verify-local')
