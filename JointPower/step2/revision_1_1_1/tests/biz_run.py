"""Rebuild business checks in sequence. Write the input audit before loading queue checks."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import os,sys,json,subprocess,time,hashlib,platform,argparse,shutil
from pathlib import Path
N=Path(__file__).resolve().parents[1]
A=N/'audit/biz'; KIT=N/'JointPower_step2_revision_执行包'
A.mkdir(exist_ok=True,parents=True)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def one(tag,script,*options,project=False):
    work=A/'process'; work.mkdir(exist_ok=True)
    stage=N/'local/biz_negative';stage.mkdir(exist_ok=True,parents=True)
    command=[*(() if project else ('-I','-S')),'-B','-X','utf8',script,*options]
    script_digest=sha(N/script)
    start_ns=time.time_ns();before=start_ns*1e-9
    child=subprocess.Popen([sys.executable,*command],cwd=N,env=dict(os.environ,TEMP=str(stage),TMP=str(stage)),
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    stdout,stderr=child.communicate()
    end_ns=time.time_ns()
    runner=subprocess.CompletedProcess(child.args,child.returncode,stdout,stderr)
    if sha(N/script)!=script_digest:raise ValueError('business worker changed '+tag)
    clean=lambda b:b.decode('utf8',errors='replace').replace(str(N.parents[2]).replace(chr(92),chr(92)*2),'ROOT').replace(str(N.parents[2]),'ROOT').replace(str(Path(sys.executable).parents[2]),'VENV')
    if not runner.returncode and tag=='old':
        obj=json.loads(runner.stdout)
        stable111.save_text(A/'old_binding.json',json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf8')
    log=dict(command=['python',*command],script_sha256=sha(N/script),cwd='REV',utc_start=before,elapsed_s=(end_ns-start_ns)*1e-9,
             start_ns=start_ns,end_ns=end_ns,pid=child.pid,launcher_pid=os.getpid(),launcher_ppid=os.getppid(),
             interpreter_sha256=sha(Path(sys.executable)),
             exit=runner.returncode,stdout=clean(runner.stdout),stderr=clean(runner.stderr),version=platform.python_version())
    prev=work/(tag+'.json')
    if prev.exists() and json.loads(prev.read_bytes())['exit']!=0:
        prev.rename(work/(tag+'.failed.'+str(time.time_ns())+'.json'))
    stable111.save_text(prev,json.dumps(log,ensure_ascii=False,indent=1),encoding='utf8')
    print(tag,log['exit'],round(log['elapsed_s'],3),flush=True)
    if runner.returncode:raise RuntimeError(log['stderr'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['inputs','binding','optional','expand','cross','all'])
    p.add_argument('--case',choices=list('ABCD'),nargs='+',default=list('CDBA'))
    a=p.parse_args()
    if a.phase in ('inputs','all'):
        one('old',KIT.name+'/prior/pa_business/audit_binding.py','../../..',project=True)
        shutil.copyfile(N.parent/'audit/business/parts.csv',A/'parts.csv')
        for key in ('index','recheck','queue','negative'):
            one(key,'tests/biz_'+key+'.py',project=(key in ('index','negative')))
    if a.phase in ('binding','all'):one('binding','tests/biz_binding.py',project=True)
    if a.phase in ('optional','all'):one('optional','tests/biz_features.py',project=True)
    if a.phase in ('expand','all'):
        for code in a.case:one('expand_'+code,'tests/biz_expand.py','--case',code,project=True)
    if a.phase in ('cross','all'):
        one('scopes','tests/biz_metered.py')
        one('offline','tests/biz_offline.py')
        one('assemble','tests/biz_check.py')

