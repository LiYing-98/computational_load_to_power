"""Offline full rerun. Choose an entirely new folder name under .runtime."""
from base import *
import re,platform,time,importlib.metadata as im
def extras():
 patterns=['Training/step4/revision/registry/parameters.csv','Training/step2/results/components.csv','Training/step2/survey/x09_inventory.csv','Training/step2/.runtime/survey/X09_zip','Training/step1/.runtime/node/blobs/*','Training/step1/node/*.csv','Training/step1/survey/rrze_directory.csv','Training/step1/.runtime/survey/S06_zip','Training/step1/.runtime/survey/S06_tail','Training/step1/.runtime/survey/S07_trace_*','Node/step3/.runtime/hwrev/N03.pdf','Node/step3/evidence/field/raw/*','Node/step3/evidence/host_raw/epa.json','Node/step5/.runtime/raw/cooling','Node/step5/.runtime/raw/*.parquet','Node/step5/revision/orfeo/mask/sampling.csv','Node/step5/cooling/hosts.csv']
 files=[p for pat in patterns for p in R.glob(pat) if p.is_file()]
 files+=[T/'step2/.runtime/node/obj'/a['object'] for a in rows(B/'audit/mlperf_logs.csv')]
 result={}
 for p in sorted(set(files)):
  with p.open('rb') as f:result[p.relative_to(R).as_posix()]=hashlib.file_digest(f,'sha256').hexdigest()
 return result
def run():
 assert len(sys.argv)>=2 and re.fullmatch('[a-zA-Z0-9_-]+',sys.argv[1]) and O==B
 folder=B/'.runtime'/sys.argv[1];stage=sys.argv[2] if len(sys.argv)>2 else 'full'
 assert stage in ['full','first','last']
 exe=Path(os.environ.get('STEP6_PDF',Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'))
 env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',STEP6_OUT=str(folder),STEP6_KIT=str(K),MPLCONFIGDIR=str(folder/'.runtime/mpl'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0')
 for v in ['STEP5_OUT','REV_OUT','REV_BASE','STEP5_KIT','PYTHONPATH']:env.pop(v,None)
 if stage!='last':
  folder.mkdir(parents=True,exist_ok=False)
  log=dict(start=now(),empty=True,extra_before=extras(),python=sys.version,os=platform.platform(),packages={n:im.version(n) for n in ('pandas','pyarrow','matplotlib','numpy','tzdata')},runs=[])
 else:log=load(folder/'.log.json');assert log.get('first_ok') and 'finished' not in log
 def step(name,*args):
  cmd=[str(exe if name in ('papers','paper_verify') else sys.executable),'-B',str(B/'src'/(name+'.py')),*args]
  t=time.monotonic();s=now();print(name,*args,flush=True)
  z=subprocess.run(cmd,cwd=B,env=env,capture_output=True,encoding='utf8',errors='replace')
  log['runs'].append(dict(start=s,cmd=cmd,program_sha256=sha(cmd[2]),seconds=round(time.monotonic()-t,3),exit=z.returncode,stdout=z.stdout,stderr=z.stderr))
  save(folder/'.log.json',log)
  if z.returncode:print(z.stdout[-400:],z.stderr[-1000:]);raise SystemExit(z.returncode)
 if stage!='last':
  step('base','start')
  for n in ['papers','evidence','additional','examples','annual']:step(n)
  log['first_ok']=True;save(folder/'.log.json',log)
 if stage!='first':
  for n in ['sources','exposure','figures','dynamics','means','post','clock_test','paper_verify','eagle_verify','event_verify','timing_fig','alt_verify','adjudicate']:step(n)
  step('base','finish')
  step('compare',str(folder))
  assert extras()==log['extra_before'];log['extra_after_match']=True
  log['finished']=now();save(folder/'.log.json',log)
  print('PASS',folder)
if __name__=='__main__':run()
