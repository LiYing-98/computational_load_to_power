"""Run REC in isolated folders. Only publish a result independently verified in the staging area."""
import sys,time,os,subprocess,shutil,psutil,json,threading,concurrent.futures
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rec_data import *
from log111_identity import observe,check_launch

def clean(s):
    for p,v in [(N.parents[2],'ROOT'),(Path.home(),'HOME')]:
        for val in (str(p),p.as_posix(),str(p).replace('\\','\\\\')):s=s.replace(val,v)
    return s

def run(job):
    stage=R.relative_to(N).as_posix()
    cli=job.startswith('cli_')
    trip=job.startswith('trip_')
    kill=trip and TRIPS[job[5:]][3]=='kill'
    obs=R/'obs'/(job+'.json.gz')
    expect={r['process_exit'] for r in cases.values() if r['entry']==job}
    assert len(expect)==1
    if cli:
        bad=job.startswith('cli_negative_')
        name=job.split('_')[-1]
        d=R/('cli_'+name)
        if not bad:shutil.copytree(R/name,d)
        tip=3600 if bad else TRIPS[name][2]
        out=d.relative_to(N).as_posix()
        pre=snap(d)
        args=['run.py','resume','--checkpoint',out+'/checkpoints/'+str(tip)+'.json','--config','C','--hours','1',
              '--cuts','450','--run',RUN,'--out',out]
    else:args=['tests/rec_worker.py',job,stage]
    env=os.environ.copy()
    env.update({k:'1' for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','PYTHONUTF8','PYTHONDONTWRITEBYTECODE')})
    cmd=[sys.executable,'-B','-X','utf8',*args]
    start=time.time_ns()
    p=subprocess.Popen(cmd,cwd=N,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT if kill else subprocess.PIPE,text=True,encoding='utf8',errors='replace')
    owned=observe(p) if cli else None
    stdout='';target=None
    if kill:
        for ln in p.stdout:
            stdout+=ln
            if ln.strip()=='KILL_NOW:'+job[5:]:
                actual=readobs(obs)
                assert actual['job']==job and actual['events'][-1]==list(TRIPS[job[5:]][:2])
                worker=actual['pid']
                # The Windows venv executable may spawn a child interpreter.
                assert worker==p.pid or worker in [x.pid for x in psutil.Process(p.pid).children(recursive=True)]
                target=psutil.Process(worker)
                assert 'tests/rec_worker.py' in target.cmdline() and stage in target.cmdline()
                if os.name=='nt':
                    # os.kill(pid,1) has special console-group semantics on Windows.
                    import ctypes
                    api=ctypes.WinDLL('kernel32',use_last_error=True)
                    api.OpenProcess.restype=ctypes.c_void_p
                    h=ctypes.c_void_p(api.OpenProcess(1,0,worker))
                    if not h:raise ctypes.WinError(ctypes.get_last_error())
                    try:
                        if not api.TerminateProcess(h,1):raise ctypes.WinError(ctypes.get_last_error())
                    finally:api.CloseHandle(h)
                else:target.terminate()
                target=worker
                break
    out,err=p.communicate(timeout=1200)
    end=time.time_ns()
    if cli and p.returncode in expect:
        cid=name+('.cli_bad' if bad else '.cli')
        record=parse((err if bad else out).splitlines()[-1])
        attempt=dict(action='resume',ok=not bad,start=start,end=end)
        if bad:attempt.update(reason=record['reason'],type=record['error'])
        else:attempt.update(value=record)
        it=dict(case=cid,run_id=runid(d),output=d.name,pre=pre,attempt=attempt)
        it.update({'post' if bad else 'snap':snap(d,not bad)})
        writeobs(obs,dict(job=job,implementation=implementation(),time=end,**owned,interpreter=sys.version.split()[0],events=[],actions={cid:it}))
    log=dict(job=job,command=['python',*cmd[1:]],cwd='.',start_ns=start,end_ns=end,elapsed_s=(end-start)/1e9,
             launcher_pid=os.getpid(),pid=p.pid,worker_pid=readobs(obs)['pid'] if obs.exists() else None,killed_pid=target,returncode=p.returncode,
             stderr_to_stdout=kill,stdout=clean(stdout+out),stderr=clean(err or ''),
             implementation=impl,plan=sha(A/'plan.json'),observation=fp(obs) if obs.exists() else None)
    if obs.exists():check_launch(readobs(obs),p.pid,os.getpid())
    save(R/'logs'/(job+'.json'),log)
    print(job,p.returncode,round(log['elapsed_s'],2),flush=True)
    if p.returncode not in expect or not obs.exists() or (kill and target is None):
        print(log['stdout'][-700:],log['stderr'][-1400:],flush=True)
        raise RuntimeError('process failure '+job)
def schedule():
    run('setup')
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(run,j) for j in [*('trip_'+name for name in TRIPS),'matrix_live','matrix_pending','matrix_closed','terminal','edge']]
        for f in jobs:f.result()
        # The unsealed specimens are still intact. CLI trials are exact copies.
        def cli(k):
            run('cli_'+k);run('cli_negative_'+k)
        list(pool.map(cli,CLI))
    run('recover')
def publish():
    assert impl==implementation()
    for root,dst,suffix in [(R/'obs',A,'.json.gz'),(R/'logs',L,'.json')]:
        dst.mkdir(parents=True,exist_ok=True)
        for j in sorted({r['entry'] for r in cases.values()}):
            f=root/(j+suffix)
            atomic(dst/f.name,f.read_bytes())
    subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','tests/rec_check.py','--record'],cwd=N,check=True)
if __name__=='__main__':
    assert __debug__
    cases=locked()['cases'];impl=implementation()
    R=N/'local/rec'/str(time.time_ns())
    if len(sys.argv)>1:
        assert sys.argv[1].isdigit()
        R=N/'local/rec'/sys.argv[1]
    print('staging',R.name,flush=True)
    if len(sys.argv)==1:
        R.mkdir(parents=True,exist_ok=False)
        schedule()
    elif sys.argv[2:]!=['publish']:
        for j in sys.argv[2:]:run(j)
        sys.exit(0)
    subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','tests/rec_check.py','--stage',R.name],cwd=N,check=True)
    publish()



