"""Start and monitor revision_1_1_1 review/replicate.py on an isolated lab only.
Fresh jobs are always written to a new local/rebuild_* by the original program.
The host controller may be started separately from tracks_audit.py.
"""
import argparse, sys, os, time, json, subprocess, shutil, platform
from pathlib import Path
from tracks_history import REV, sha, read
def put(path,v):
    path.write_text(json.dumps(v,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')

def gated(lab,kit):
    import csv
    if (lab/'.git').exists() or not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        raise RuntimeError('LAB only. Keep all assertions enabled.')
    def rows(path):
        with (kit/'handover'/path).open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    assert sha(lab/REV/'manifest.json')=='dca87273cc2eb0c56314937f171a3bc34083e6418db50b97f4c9093ec1fe49de'
    for file,sig in read(lab/REV/'manifest.json')['files'].items():
        if file.startswith(('src/','tests/','review/','configs/')) and file.endswith(('.py','.json')):
            assert sha(lab/REV/file)==sig['sha256'],file
    deps=rows('tables/登记依赖_76.csv')
    assert len(deps)==76
    for row in deps:
        path=row['项目根目录相对路径']
        assert sha(lab/path)==row['SHA256'],path

def run(lab,kit,out,workers):
    gated(lab,kit)
    if not 1<=workers<=5:
        raise ValueError('workers must be between 1 and 5')
    out.mkdir(parents=True,exist_ok=True)
    rev=lab/REV
    prev={p.name for p in (rev/'local').glob('rebuild_*')}
    task=out/('job_'+str(time.time_ns()))
    task.mkdir()
    cmd=[sys.executable,'-B','-X','utf8','review/replicate.py']
    env=dict(os.environ,JP_WORKERS=str(workers),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
             TEMP=str(task),TMP=str(task),TMPDIR=str(task))
    env.pop('PYTHONPATH',None)
    header=dict(type='live',cwd='LAB/'+REV.as_posix(),command=['python',*cmd[1:]],JP_WORKERS=workers,
                version=platform.python_version(),script_sha256=sha(rev/cmd[-1]),interpreter_sha256=sha(Path(sys.executable)),
                start_ns=time.time_ns(),exit=None)
    put(task/'launcher.json',header)
    print(task.name,flush=True)
    with (task/'stdout.log').open('wb') as sout,(task/'stderr.log').open('wb') as serr,(task/'progress.jsonl').open('w',encoding='utf8') as f:
        p=subprocess.Popen(cmd,cwd=rev,env=env,stdout=sout,stderr=serr)
        header.update(pid=p.pid)
        start=time.monotonic(); last=''
        while True:
            try:
                p.wait(timeout=5 if not header.get('rebuild') else 20)
            except subprocess.TimeoutExpired:
                pass
            new=[d for d in (rev/'local').glob('rebuild_*') if d.name not in prev]
            frame=dict(timestamp_ns=time.time_ns(),elapsed_s=round(time.monotonic()-start,2),
                       free_bytes=shutil.disk_usage(lab).free)
            if len(new)==1:
                d=new[0]
                if not header.get('rebuild'):
                    header['rebuild']=d.name
                    put(task/'launcher.json',header)
                frame['sealed']=sorted(x.parent.relative_to(d/'results').as_posix() for x in d.glob('results/*/*/complete.json'))
                frame['progress']={}
                for x in d.glob('results/*/*'):
                    key=x.relative_to(d/'results').as_posix()
                    if key in frame['sealed']:
                        continue
                    try:
                        fptr=read(x/'committed.json')['cursor']
                    except (FileNotFoundError,KeyError,json.JSONDecodeError):
                        fptr=None
                    fseg=x/'segments.csv.gz'
                    frame['progress'][key]=[fptr,fseg.stat().st_size if fseg.exists() else None]
            line=json.dumps(frame,ensure_ascii=False)
            print(line,file=f,flush=True)
            s=str((frame.get('sealed'),tuple(frame.get('progress',{}))))
            if s!=last or p.returncode is not None:
                print(line,flush=True);last=s
            if p.returncode is not None:
                break
        header.update(end_ns=time.time_ns(),exit=p.returncode,elapsed_s=time.monotonic()-start)
        put(task/'launcher.json',header)
    print('exit',p.returncode,flush=True)
    if p.returncode:
        print((task/'stderr.log').read_text(encoding='utf8',errors='replace')[-1200:],flush=True)
    return p.returncode

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('lab','kit','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--workers',type=int,default=2)
    a=ap.parse_args()
    raise SystemExit(run(a.lab.resolve(),a.kit.resolve(),a.out.resolve(),a.workers))
