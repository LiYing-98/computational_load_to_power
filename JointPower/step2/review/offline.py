"""No weights, original repository or third-party import needed. Requires Python 3.12."""
from pathlib import Path
import subprocess,sys,json,hashlib,time,concurrent.futures,os
N=Path(__file__).resolve().parents[1]
def run(task):
    t=time.perf_counter()
    proc=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',*task],cwd=N,capture_output=True,encoding='utf8')
    if proc.returncode:raise RuntimeError(str(task)+' '+proc.stderr[-700:])
    print('PASS',' '.join(task),flush=True,file=sys.stderr)
    return dict(command=task,exit=proc.returncode,stdout_sha256=hashlib.sha256(proc.stdout.encode('utf8')).hexdigest(),elapsed_s=time.perf_counter()-t)
def main():
    tasks=[['verify.py',c+'/'+v] for v in ['base','low','high','restart'] for c in 'AB']
    tasks+=[['verify.py','C/base','D/base'],['tests/choices_check.py'],['tests/hosts_check.py'],['tests/plant_check.py','--audit','audit/plant'],['tests/business_offline.py'],['tests/stress_check.py'],['JointPower_step2_执行包/verify_kit.py']]
    if (N/'index.json').exists():tasks.insert(0,['verify.py','--files'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5,os.cpu_count() or 1)) as pool:
        x=list(pool.map(run,tasks))
    print(json.dumps(dict(status='PASS',weights=False,tests=x),indent=1))
if __name__=='__main__':main()

