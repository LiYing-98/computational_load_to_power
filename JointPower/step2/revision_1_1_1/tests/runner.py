"""Logged isolated command runner with bounded, relative paths."""
from pathlib import Path
import subprocess,sys,os,time,json,hashlib,platform,datetime
N=Path(__file__).resolve().parents[1];R=N.parent.parent.parent;O=N.parent;K=N/'JointPower_step2_revision_执行包';A=N/'audit';L=N/'logs'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
sys.path.insert(0,str(N/'tests'))
from stable111 import atomic,load_json,encode
def read(p):return load_json(p)
def save(p,z):p.parent.mkdir(exist_ok=True,parents=True);atomic(p,encode(z))
def rel(p):return str(p).replace(str(R).replace(chr(92),chr(92)*2),'ROOT').replace(str(R).replace('\\','/'),'ROOT').replace(str(R),'ROOT').replace(str(Path.home()),'HOME').replace('\\','/')
def diagnostic(p):
    for original,token in [(str(R),'ROOT'),(str(Path.home()),'HOME')]:
        for path in (original.replace(chr(92),chr(92)*2),original,original.replace(chr(92),'/')):
            p=p.replace(path,token)
    return p.strip()
def call(label,script,*args,offline=False,ok=True,cwd=N):
    script=Path(script).resolve()
    cmd=[sys.executable,*(['-I','-S'] if offline else []),'-B','-X','utf8',str(script),*map(str,args)]
    binary=sha(Path(sys.executable));script_hash=sha(script)
    print(label,flush=True)
    start_ns=time.time_ns();t=time.perf_counter()
    env=dict(os.environ,TMP=str(N/'local'),TEMP=str(N/'local'),TMPDIR=str(N/'local'),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    pr=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    stdout,stderr=pr.communicate()
    z=dict(start_ns=start_ns,end_ns=time.time_ns(),command=['python',*map(rel,cmd[1:])],cwd=rel(cwd),version=platform.python_version(),script_sha256=sha(script),time=datetime.datetime.now().astimezone().isoformat(),pid=pr.pid,elapsed=time.perf_counter()-t,exit=pr.returncode,stdout=diagnostic(stdout.decode('utf8','replace')).strip(),stderr=diagnostic(stderr.decode('utf8','replace')).strip())
    if z['script_sha256']!=script_hash or binary!=sha(Path(sys.executable)):raise RuntimeError(label+' executable drift')
    z.update(interpreter_sha256=binary,launcher_pid=os.getpid())
    path=L/(label+'.json')
    if path.exists():save(L/'history'/(label+'_'+str(time.time_ns())+'.json'),read(path))
    save(path,z)
    if ok and pr.returncode:raise RuntimeError(label+str(z)[-720:])
    return z
def baseline():
    call('kit',K/'verify_kit.py',offline=True)
    call('partial_self',K/'controls/check_partial.py','--self-test',offline=True)
    for c in 'CDAB':
        call('inputs_'+c,K/'prior/step2_task/controls/check_inputs.py','--case',c,'--source',R/'Workload/step2/results'/read(O/'configs'/(c+'.json'))['scenario_id'],offline=True)
    call('prior_trace',K/'prior/energy/trace_guard.py',R,offline=True)
    call('prior_matrix',K/'prior/energy/matrix_guard.py',O,offline=True,cwd=N/'local')
    call('baseline_arithmetic',K/'controls/check_runs.py','--original',O,'--baseline-test',offline=True)
    f=O.parent/'step1/revision_1_3_2'
    for script in ('check_files','independent'):call('jp132_'+script,f/(script+'.py'),offline=True,cwd=R)
    call('jp132_live',f/'task/run_checks.py','--phase','target','--repo','.', '--actual',f/'results','--out',A/'baseline/external',cwd=R)
if __name__=='__main__':baseline()
