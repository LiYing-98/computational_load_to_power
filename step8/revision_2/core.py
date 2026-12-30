"""Local paths, immutable inventory and isolated files for the Step8 engineering revision."""
import os
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
REPO=ROOT.parent
E=HERE/'evidence'
LEVELS=('L0','L0A','L1','L2','L3','L4')
F='F_50745942c01f83988fbb2ce1'
D='D_62534407d65413d5'
C='C_10ef066be4c4fe7c'
EX=D+'__L3__random_forest__G-perGPU'
FIT=HERE/'model'/F
N='x_hardware_num_gpus'
os.environ.setdefault("MPLCONFIGDIR", str(HERE/".runtime/mpl"))
sys.dont_write_bytecode=True


def utc():
    return datetime.now(timezone.utc).isoformat()


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(p):
    with p.open('rb') as h:
        return hashlib.file_digest(h,'sha256').hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def save(p,v):
    check(p.resolve().is_relative_to(HERE),'out of scope')
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.writing')
    tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    tmp.replace(p)


def git(*args):
    return subprocess.check_output(['git','--no-optional-locks','-c','core.quotepath=false',*args],cwd=REPO).decode('utf8')


def original_inventory():
    paths=[]
    for base,dirs,files in os.walk(ROOT,onerror=lambda err: (_ for _ in ()).throw(err)):
        if Path(base)==ROOT:
            dirs[:]=[d for d in dirs if d not in ('revision_2','.runtime')]
        paths.extend(Path(base)/f for f in files)
    def pair(p):
        return p.relative_to(ROOT).as_posix(),sha(p)
    with ThreadPoolExecutor(8) as pool:
        return dict(pool.map(pair,sorted(paths)))


def status():
    lines=git('status','--porcelain=v1','-unormal','--','.',':(exclude)step8/revision_2').splitlines()
    return dict(branch=git('branch','--show-current').strip(),head=git('rev-parse','HEAD').strip(),
                entries=len(lines),sha256=hashlib.sha256('\n'.join(lines).encode()).hexdigest(),
                step8=[v for v in lines if v[3:].startswith('step8/')])


def baseline():
    path=E/'original_sha256.json'
    check(not path.exists(),'keep original inventory')
    save(E/'working_before.json',status())
    files=original_inventory()
    save(path,files)
    print('original Step8 files except .runtime and revision_2',len(files),flush=True)


if __name__=='__main__':
    baseline()
