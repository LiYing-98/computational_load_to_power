"""Use run_case(folder, out, branch=False). The default is the continuous model.
All calls run in a clean child interpreter. An existing destination is never reused.
"""
from pathlib import Path
import sys, subprocess, os, argparse, json, time
if __package__:
    from .inventory import N,ROOT,write,js,local
else:
    from inventory import N,ROOT,write,js,local
def fresh(out):
    path=local(out)
    i=1
    candidate=path
    while candidate.exists():
        i+=1
        candidate=path.with_name(path.name+'_'+str(i).zfill(2))
    return candidate
def invoke(folder,out,branch=False,legacy=False,batch=False):
    src=Path(folder).resolve()
    dst=fresh(out)
    if not src.is_dir():raise FileNotFoundError(src)
    if any(dst.is_relative_to(src/d) for d in ('business','site','expected')):raise ValueError('output overlaps input')
    cmd=[sys.executable,'-I','-B','-X','utf8',str(N/'worker.py'),'batch' if batch else 'single',str(src),str(dst),
         'legacy' if legacy else 'current','branch' if branch else 'chain']
    start=time.perf_counter()
    p=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding='utf-8',errors='replace')
    dst.mkdir(parents=True,exist_ok=True)
    write(dst/'command.json',dict(argv=cmd,exit_code=p.returncode,elapsed_s=time.perf_counter()-start,stdout=p.stdout,stderr=p.stderr))
    if p.returncode:
        refusal=dst/'rejection.json'
        if not refusal.exists():
            write(refusal,dict(status='blocked',stage='worker',reason=p.stderr[-1800:] or 'worker failed'))
        raise ValueError(str(dst)+' '+js(refusal)['reason'])
    return dst
def run_case(folder,out,branch=False,*,legacy=False):
    """Return the summary plus the actual result path. Missing power stays null."""
    dst=invoke(folder,out,branch,legacy)
    return {**js(dst/'summary.json'),'output_dir':str(dst)}
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder')
    cli.add_argument('--out',required=True)
    cli.add_argument('--legacy',action='store_true')
    modes=cli.add_mutually_exclusive_group()
    modes.add_argument('--inference-only',action='store_true')
    modes.add_argument('--batch',action='store_true')
    a=cli.parse_args()
    if a.batch:
        dst=invoke(a.folder,a.out,legacy=a.legacy,batch=True)
        print(js(dst/'command.json')['stdout'],dst)
    else:
        print(json.dumps(run_case(a.folder,a.out,a.inference_only,legacy=a.legacy),ensure_ascii=False))
if __name__=='__main__':main()
