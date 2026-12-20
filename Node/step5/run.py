"""Repeat deterministic reconstruction, never acquire, update approvals or alter the registration."""
from pathlib import Path
import os,sys,platform,importlib.metadata as md
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from common5 import *
def run():
 if not __debug__ or sys.argv[1:]!=['--replay']:raise SystemExit('python -B -X utf8 run.py --replay')
 log=[]
 env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONHASHSEED='0')
 def go(*cmd):
  print(' '.join(cmd),flush=True);z=subprocess.run([sys.executable,'-B','-X','utf8',*cmd],cwd=R,env=env,capture_output=True,encoding='utf8')
  if z.returncode:print(z.stdout[-450:],z.stderr[-1400:]);raise SystemExit(z.returncode)
  log.append(dict(command='python -B -X utf8 '+' '.join(cmd),exit_code=z.returncode,stdout=z.stdout[-470:].strip(),stderr=re.sub(r'in [0-9.]+s','in <elapsed>s',z.stderr[-340:]).strip()))
 for name in ('history','base','control','blackwell','cooling','extra','trace5_compute','compressed','orfeo','drift','combine','catalog','bridge','fig'):
  go('src/'+name+(''if name.startswith('trace')else '5')+'.py')
 go('measurement_plan/design.py')
 go('lookup.py','--input','examples/planning_cases.csv','--output','results/planning_answers.csv')
 go('lookup.py','--json',json.dumps({k:v for k,v in read('examples/planning_cases.csv')[16].items()if v and k not in ('case_id','review_note')},separators=(',',':')),'--output','results/single.csv')
 go('-m','unittest','discover','-s','tests')
 go('src/history5.py','--check');go('src/compressed5.py','--check');go('src/trace5_compute.py','--verify')
 save('reproducibility/runtime.json',dict(python=platform.python_version(),os=platform.system(),release=platform.release(),libraries={k:md.version(k)for k in ['numpy','pandas','pyarrow','matplotlib','PyMuPDF','beautifulsoup4','Pillow']},font='Microsoft YaHei, Windows',cached_inputs=True))
 out('reproducibility/commands.csv',log)
 files={p.relative_to(R).as_posix():sha(p)for d in ['audit','history','inputs','evidence','parameters','validation','orfeo','compressed','extra','trace','cooling','measurement_plan','results','figures','tests','scope']for p in sorted((R/d).rglob('*'))if p.is_file() and p.suffix in ('.csv','.json','.svg','.png')and p.name not in ('first_history.json','final_history.json','start.json')}
 target=R/'reproducibility/replay_current.json';prior=R/'reproducibility/replay_previous.json'
 if target.exists():save(prior,json.loads(target.read_bytes()))
 save(target,files)
 if prior.exists():
  old=json.loads(prior.read_bytes())
  diff=sorted(k for k in files.keys()|old.keys()if files.get(k)!=old.get(k))
  receipt=dict(previous=len(old),current=len(files),diff=diff,identical=not diff,previous_sha=sha(prior),current_sha=sha(target))
  save('reproducibility/determinism.json',receipt);print(receipt);assert not diff
 print('steps',len(log),'files',len(files))
if __name__=='__main__':run()
