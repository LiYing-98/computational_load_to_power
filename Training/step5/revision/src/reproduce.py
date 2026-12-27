"""Non-destructive reproduction. Direct all regenerated products into a new, empty child of .runtime."""
import os,sys,tempfile,subprocess,json,datetime,platform,importlib.metadata
from pathlib import Path
from guard import B,P,S,K,O,sha,save
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def execute():
 assert O==B and __debug__ and sys.version_info[:2]==(3,12)
 d=B/'.runtime';d.mkdir(exist_ok=True)
 fresh=Path(tempfile.mkdtemp(dir=d,prefix='rep_')).resolve()
 assert not list(fresh.iterdir()) and d==fresh.parent
 print(fresh,flush=True)
 env=dict(os.environ,REV_OUT=str(fresh),REV_BASE=str(P),REV_LOCAL=str(S),STEP5_KIT=str(K),
          PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(fresh/'.runtime/mpl'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1')
 env.pop('STEP5_OUT',None);env.pop('PYTHONOPTIMIZE',None)
 src=sorted([*B.glob('src/*.py'),*B.glob('tests/*.py'),B/'registry/candidates.csv',B/'audit/protocol.md'])
 def digests():return {p.relative_to(B).as_posix():sha(p) for p in src}
 stamp=digests();rec=dict(empty_at_start=True,output=str(fresh.relative_to(B)),cwd=str(B),interpreter=sys.executable,
    python=sys.version,system=platform.platform(),versions={m:importlib.metadata.version(m) for m in ('matplotlib','numpy')},inputs=stamp,
    start=now(),environment={k:env[k] for k in 'REV_LOCAL REV_BASE STEP5_KIT REV_OUT PYTHONUTF8 PYTHONDONTWRITEBYTECODE MPLCONFIGDIR GIT_OPTIONAL_LOCKS GIT_NO_LAZY_FETCH'.split()},
    STEP5_OUT=None,assertions=__debug__,commands=[])
 log=fresh/'reproducibility/commands.json'
 save(log,rec)
 for line in ['src/guard.py start','src/select_policy.py','src/score_revision.py','src/groups.py','src/check_adapter.py','src/catalog.py','src/demo.py','src/figures.py','tests/independent.py','tests/interface.py','src/guard.py finish']:
  cmd=[sys.executable,'-B',*line.split()]
  t=now();res=subprocess.run(cmd,cwd=B,capture_output=True,env=env,timeout=1200)
  rec['commands'].append(dict(argv=cmd,start=t,end=now(),exit_code=res.returncode,stdout=res.stdout.decode(),stderr=res.stderr.decode()))
  save(log,rec)
  print(line,res.returncode,res.stdout.decode().strip()[-135:],flush=True)
  if res.returncode:raise RuntimeError(res.stderr.decode()[-1400:])
 rec.update(end=now(),same_programs=(stamp==digests()))
 save(log,rec);assert rec['same_programs'],'source edited during replay'
 from verify_replay import compare
 compare(fresh)
if __name__=='__main__':execute()
