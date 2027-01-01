"""Full live entry including the documented, single-field diagnostic clarification."""
from pathlib import Path
import sys,time,shutil,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rec_data import *
import rec_run as harness

def confirm(R):
    assert (R/'logs/terminal.json').exists()
    base=R/'terminal.config'
    initial=readobs(R/'obs/terminal.json.gz')['actions']['terminal.config']
    assert snap(base)==initial['pre']==initial['post']
    ref=A/'clarification.json'
    assert sha(ref)==(A/'clarification.sha256').read_text().strip()
    script=Path(__file__)
    x=dict(implementation=implementation(),script=sha(script),clarification=sha(ref),plan=sha(A/'plan.json'),items={})
    obs={}
    for label,expected in [('negative',1),('positive',0)]:
        target=R/('repeat_'+label);shutil.copytree(base,target)
        cfg=R/('confirm_'+label);cfg.mkdir()
        for k in ('hosts_C','site_C','C'):shutil.copyfile(N/'configs'/(k+'.json'),cfg/(k+'.json'))
        hardware=cfg/'hosts_C.json'
        if label=='negative':
            new=read(hardware);new['limit_W']=650;save(hardware,new)
        before=snap(target)
        loc=target.relative_to(N).as_posix()
        cmd=['-B','-X','utf8','run.py','resume','--config',(cfg/'C.json').relative_to(N).as_posix(),
            '--hours','1','--cuts','450','--run',RUN,'--out',loc,'--checkpoint',loc+'/checkpoints/3600.json']
        t=time.time_ns()
        z=subprocess.Popen([sys.executable,*cmd],cwd=N,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8')
        info=harness.observe(z)
        out,err=z.communicate(timeout=360)
        e=time.time_ns()
        x['items'][label]=dict(command=['python',*cmd],cwd='.',stdout=harness.clean(out),stderr=harness.clean(err),
                               start_ns=t,end_ns=e,elapsed_s=(e-t)/1e9,pid=z.pid,launcher_pid=os.getpid(),returncode=z.returncode)
        obs[label]=dict(worker=info,config={p.name:encode(p) for p in cfg.glob('*.json')},pre=before,post=snap(target,True))
        print(label,z.returncode,round((e-t)/1e9,3),flush=True)
    obsfile=R/'obs/confirm.json.gz';writeobs(obsfile,obs);x['observation']=fp(obsfile)
    save(R/'logs/confirm.json',x)

def stage(R):
    subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','tests/rec_check.py','--stage',R.name],cwd=N,check=True)
    atomic(A/'confirm.json.gz',(R/'obs/confirm.json.gz').read_bytes())
    L.mkdir(exist_ok=True,parents=True)
    atomic(L/'confirm.json',(R/'logs/confirm.json').read_bytes())
    harness.publish()

if __name__=='__main__':
    assert __debug__
    harness.cases=locked()['cases'];harness.impl=implementation()
    if len(sys.argv)==1:
        R=harness.R=N/'local/rec'/str(time.time_ns())
        R.mkdir(parents=True)
        print('staging',R.name,flush=True)
        harness.schedule();confirm(R);stage(R)
    else:
        assert sys.argv[1].isdigit()
        R=harness.R=N/'local/rec'/sys.argv[1]
        {'confirm':confirm,'publish':stage}[sys.argv[2]](R)

