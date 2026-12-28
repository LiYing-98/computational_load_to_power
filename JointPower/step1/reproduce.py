"""Recompute out of place. Verification stays in separate processes."""
from pathlib import Path
from datetime import datetime,timezone
import subprocess, os, sys, argparse, json, time

STEP=Path(__file__).resolve().parent
KIT=STEP/'sources/execution/JointPower_step1'
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--original',action='store_true',help='Reserved for initial preparation under step1')
    opt=ap.parse_args()
    root=opt.root.resolve()
    out=opt.out.resolve()
    if opt.original:
        if out!=STEP: raise ValueError('initial output must be STEP')
    else:
        out.mkdir(parents=True,exist_ok=False)
    log=out/'review'
    log.mkdir(exist_ok=True)
    data=KIT/'data'
    flags=['--root',root,'--data',data]
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',JOINTPOWER_ROOT=str(root),JOINTPOWER_DATA=str(data))
    def launch(key,*args):
        cmd=[str(v) for v in [sys.executable,'-B','-X','utf8',*args]]
        t=time.monotonic()
        rec=dict(cmd=cmd,cwd=str(STEP),utc=datetime.now(timezone.utc).isoformat())
        with (log/(key+'.txt')).open('xb') as fp:
            proc=subprocess.run(cmd,stdout=fp,stderr=subprocess.STDOUT,cwd=STEP,env=env)
        rec.update(exit_code=proc.returncode,elapsed_s=time.monotonic()-t)
        with (log/'execution.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
        print(key,proc.returncode,round(rec['elapsed_s'],2),'s',flush=True)
        if proc.returncode:raise RuntimeError((log/(key+'.txt')).read_text('utf8')[-1600:])
    launch('selfcheck',KIT/'check_kit.py','--out',log/'kit_batch.json')
    launch('example','example.py',*flags,'--out',out/'audit/example_batch')
    launch('tests','-m','unittest','discover','-s','tests','-v')
    a,b=[out/'results'/k for k in ('run_01','run_02')]
    for directory in (a,b):launch(directory.name,'study.py',*flags,'--out',directory)
    launch('acceptance',KIT/'accept_results.py','--run',a,'--repeat',b,'--out',log/'accept_01.json')
if __name__=='__main__':main()
