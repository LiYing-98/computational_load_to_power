"""Offline clean-room numerical re-run. Writes to a new, empty folder below step5/.runtime.
Static chronological observations and publication notes are not backdated or regenerated.
"""
import argparse,sys,os,subprocess,json,time,hashlib
from pathlib import Path
from datetime import datetime
S=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',required=True,help='new, empty folder under .runtime, e.g. .runtime/replay_02')
    opt=ap.parse_args();o=(S/opt.out).resolve()
    safe=(S/'.runtime').resolve()
    if not __debug__ or not safe.is_relative_to(S) or safe not in o.parents or (o.exists() and any(o.iterdir())):ap.error('need a new empty subfolder below step5/.runtime, assertions enabled')
    o.mkdir(parents=True,exist_ok=True)
    k=Path(os.environ.get('STEP5_KIT',S.parents[2]/'.runtime/Training_step5_kit_0b228f71/Training_step5')).resolve()
    env=dict(os.environ,STEP5_OUT=str(o),STEP5_KIT=str(k),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONHASHSEED='0',OMP_NUM_THREADS='1',
        MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MPLCONFIGDIR=str(o/'.runtime/mpl'),GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1')
    records=[]
    def call(path,*args):
        start=time.monotonic();clock=datetime.now().astimezone().isoformat();print('start',path,*args,flush=True)
        f=Path(path)
        if not f.is_absolute():f=S/path
        label=path if (isinstance(path,str) and not Path(path).is_absolute()) else 'KIT/'+f.relative_to(k).as_posix()
        p=subprocess.run([sys.executable,'-B','-X','utf8',str(f),*map(str,args)],env=env,cwd=S,capture_output=True)
        r=dict(start=clock,duration_s=round(time.monotonic()-start,3),command='python -B -X utf8 '+label+' '+' '.join(str(t).replace(str(o),'OUT') for t in args),
          program_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),exit_code=p.returncode,stdout=p.stdout.decode('utf8',errors='replace').strip(),
          stderr=p.stderr.decode('utf8',errors='replace').strip())
        records.append(r)
        logs=o/'reproducibility/commands.json';logs.parent.mkdir(exist_ok=True,parents=True)
        logs.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        print('end',p.returncode,r['duration_s'],r['stdout'][-200:],r['stderr'][-450:],flush=True)
        if p.returncode:sys.exit(p.returncode)
    for m in ('inputs','catalog','groups','raw','meter','plots','shapes','details','factors','external','history','estimate'):
        call('src/'+m+'.py')
    call('tests/isolation.py')
    for m in ('score','comparisons','sensitivity','plans','figures'):call('src/'+m+'.py')
    call('tests/contracts.py')
    call(k/'examples/check.py',o/'tests/actual.json')
    call('tests/independent.py')
    call('src/shortcycle.py')
    call('tests/cycles.py')
    call('src/inputs.py','--end')
    call('src/decisions.py')
    call('tests/replay.py')
    print('Replay complete',o.name)
if __name__=='__main__':main()
