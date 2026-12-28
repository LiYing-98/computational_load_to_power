"""Run the entire T06 suite through the public CLI from empty working directories."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
import argparse,hashlib,subprocess,sys,json,os

def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def version(entry):
    d=entry.parent.parent
    return {p.relative_to(d).as_posix():digest(p)
            for sub in ('prototype','parameters')
            for p in sorted((d/sub).rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
def run(path,dest,entry):
    case=path.stem
    with TemporaryDirectory(dir=dest) as work:
        cmd=[sys.executable,'-B',str(entry),'-','--out',str(dest/case),'--case-id',case]
        sub=subprocess.run(cmd,cwd=work,input=path.read_bytes(),capture_output=True,
                           env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1'))
    reply=dest/(case+'.reply.json')
    reply.write_bytes(sub.stdout)
    if sub.stderr:(dest/(case+'.err.txt')).write_bytes(sub.stderr)
    sub.check_returncode()
    response=json.loads(sub.stdout)
    if response.get('approved') is not False or response.get('verified') is not False:
        raise ValueError('Bad flags: '+case)
    outputs={p.name:digest(p) for p in sorted((dest/case).glob('*.csv'))}
    print(case,response['status'],response.get('reason',''),len(outputs),flush=True)
    return case,dict(request_sha256=digest(path),reply_sha256=digest(reply),exports_sha256=outputs)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--entry',type=Path,required=True)
    cli.add_argument('--examples',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--workers',type=int,default=2)
    opt=cli.parse_args()
    paths=sorted(opt.examples.resolve().glob('*.json'))
    if len(paths)!=21:raise ValueError('Expected 21 plans')
    dest=opt.out.resolve()
    entry=opt.entry.resolve()
    dest.mkdir(parents=True)
    files=version(entry)
    def invoke(path):return run(path,dest,entry)
    with ThreadPoolExecutor(max_workers=opt.workers) as pool:
        index={}
        for group in ([p for p in paths if p.stem.startswith('constant_')],
                      [p for p in paths if not p.stem.startswith('constant_')]):
            index.update(pool.map(invoke,group))
    if files!=version(entry):raise ValueError('Prototype or parameters changed during this run')
    record=dict(execution='python -B prototype/run.py - --out <out>/<case> --case-id <case>',
                python=sys.version.split()[0],inputs='examples/calendar/*.json',files_sha256=files,cases=index)
    with (dest/'cal_run.json').open('x',encoding='utf8',newline='\n')as f:
        json.dump(record,f,ensure_ascii=False,indent=2);f.write('\n')
