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
 go('src/papers5r.py');go('src/route5r.py');go('src/exhibits5r.py')
 go('measurement_plan/design.py')
 go('lookup.py','--input','examples/planning_cases.csv','--output','results/planning_answers.csv')
 go('lookup.py','--json',json.dumps({k:v for k,v in read('examples/planning_cases.csv')[16].items()if v and k not in ('case_id','review_note')},separators=(',',':')),'--output','results/single.csv')
 go('-m','unittest','discover','-s','tests')
 go('src/history5.py','--check');go('src/compressed5.py','--check');go('src/trace5_compute.py','--verify')
 # Store the new run's receipts away from the signed 5.1 pair.
 dest='.runtime/replay52/'
 save(dest+'runtime.json',dict(python=platform.python_version(),os=platform.system(),release=platform.release(),libraries={k:md.version(k)for k in ['numpy','pandas','pyarrow','matplotlib','PyMuPDF','beautifulsoup4','Pillow']},font='Microsoft YaHei, Windows',cached_inputs=True))
 out(dest+'commands.csv',log)
 files={p.relative_to(R).as_posix():sha(p)for d in ['audit','history','inputs','evidence','parameters','validation','orfeo','compressed','extra','trace','cooling','measurement_plan','results','figures','tests','scope']for p in sorted((R/d).rglob('*'))if p.is_file() and p.suffix in ('.csv','.json','.svg','.png')and p.name not in ('first_history.json','final_history.json','start.json')}
 for base in ['revision/blackwell','revision/orfeo','revision/tests/account','revision/tests']:
  for p in sorted((R/base).glob('**/*') if base!='revision/tests' else (R/base).glob('*')):
   if not p.is_file() or p.suffix not in {'.gz','.csv','.json','.md'}:continue
   if base=='revision/tests' and (p.name.endswith('_history.json') or p.name=='start.json' or p.name.startswith(('first_','second_'))):continue
   files[p.relative_to(R).as_posix()]=sha(p)
 for k in ['analysis_drift.csv','analysis_evidence.csv','orfeo/drift.md','parameters/registry.json']:
  files[k]=sha(k)
 target=R/'reproducibility/replay_current.json';prior=R/'reproducibility/replay_previous.json'
 baseline=R/'revision/tests/original/replay_current.json'
 old=json.loads(target.read_bytes());orig=json.loads(baseline.read_bytes())
 assert files['parameters/registry.json']==json.loads((R/'revision/tests/original/worktree.json').read_bytes())['registry']
 old={k:v for k,v in old.items() if not k.startswith(('revision/tests/first_','revision/tests/second_'))}
 # Only the field dictionary changed among the 309 historical outputs.
 first=json.loads((R/'revision/tests/first_fingerprints.json').read_bytes())
 assert old==first==json.loads(prior.read_bytes()) and len(old)==309
 latest={r['path']:r['sha256'] for r in read('reproducibility/public_manifest.csv')}
 field='results/field_dictionary.csv'
 assert set(files)==set(old) and {k for k in old if latest[k]!=old[k]}=={field}
 old=dict(old);old[field]=latest[field]
 assert old=={k:latest[k] for k in files}
 prior=R/dest/'expected.json';target=R/dest/'actual.json'
 save(prior,old);save(target,files)
 diff=sorted(k for k in files.keys()|old.keys()if files.get(k)!=old.get(k))
 receipt=dict(previous=len(old),current=len(files),diff=diff,identical=not diff,previous_sha=sha(prior),current_sha=sha(target))
 save(dest+'determinism.json',receipt)
 print('compare',len(diff),diff[:10])
 assert not diff,'Version drift: inspect differing outputs before re-sealing'
 assert all(first[k]==files[k] for k in files if k!=field) and files[field]==latest[field]
 print('5.2 validation, 5.1 receipts preserved')
 print('steps',len(log),'files',len(files))
if __name__=='__main__':run()
