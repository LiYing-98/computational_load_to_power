"""Run production annual CLI in separate interpreters. Preserve every attempt."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import sys,hashlib,json,subprocess,os
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
A=Path('../revision')
data=A/'runs/03/qa_year'
suffix=sys.argv[1] if len(sys.argv)>1 else ''
if suffix and not suffix.isalnum():raise ValueError("suffix")
logs=Path('runs/annual_logs'+suffix)
logs.mkdir(parents=True)
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,obj):
 with p.open('x',encoding='utf8') as f:json.dump(obj,f,indent=2,ensure_ascii=False)
def source():
 return {p.as_posix():sha(p) for k in ['src','configs'] for p in sorted(Path(k).rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
orig=source()
save(logs/'inputs.json',dict(python=sys.version,source=orig,inputs={p.as_posix():sha(p) for p in [*sorted(data.rglob('*')),A/'data/C.json'] if p.is_file()}))
def run(task):
 g,policy=task
 folder=Path('runs/year'+suffix)/g if g!='winter' else Path('runs/winter'+suffix)
 config={'B':None,'C':A/'data/C.json','winter':Path('configs/C_winter.json')}[g]
 cmd=['-B','-X','utf8','src/years21.py','--data',data.as_posix(),'--out',folder.as_posix(),'--strategy',policy]
 if config:cmd+=['--config',config.as_posix()]
 for flag in ('annual','restart'):
  if flag=='restart' and g=='winter':continue
  if flag=='restart':cmd.append('--restart')
  key='_'.join([g,policy,flag])
  assert source()==orig
  p=subprocess.run([sys.executable,*cmd],encoding='utf8',capture_output=True)
  save(logs/(key+'.json'),dict(command=['python',*cmd],exit=p.returncode,stdout=p.stdout,stderr=p.stderr.replace(str(ROOT),'.'),source_unchanged=source()==orig))
  print(key,p.returncode,p.stdout[:120],p.stderr[-290:],flush=True)
  p.check_returncode()
  assert source()==orig
 return g+'/'+policy
with ThreadPoolExecutor(max_workers=6) as pool:
 ok=list(pool.map(run,[(g,s) for g in ('B','C','winter') for s in ('fixed','capacity')]))
save(logs/'completed.json',dict(ok=ok,source=orig))
