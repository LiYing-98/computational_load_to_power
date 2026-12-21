"""Fingerprint public research artifacts. No upstream writes."""
from pathlib import Path
import csv,sys,hashlib,os,datetime,json,subprocess,platform
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata
R=Path(__file__).resolve().parents[1]
ROOT=R.parents[1]
X=R/'.runtime'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*a):
    return subprocess.check_output(['git','--no-optional-locks',*a],cwd=ROOT).rstrip(b'\r\n')
def state():
    s=git('status','-sb','--untracked-files=normal')
    return dict(head=git('rev-parse','HEAD').decode(),branch=git('branch','--show-current').decode(),status_lines=len(s.splitlines()),status_hash=hashlib.sha256(s).hexdigest(),stage=git('status','-sb','--','Node/step6').decode(),tracked=hashlib.sha256(git('diff','--no-ext-diff','--stat')).hexdigest(),staged=hashlib.sha256(git('diff','--no-ext-diff','--cached','--stat')).hexdigest())
def save(p,a):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(a,indent=2,ensure_ascii=False),encoding='utf8',newline='\n')
def now():return datetime.datetime.now().astimezone().isoformat()
skip={'.git','.runtime','.cache','.venv','venv','node_modules','__pycache__','.pytest_cache','.ipynb_checkpoints','public'}
def main():
    how=sys.argv[1];assert how in ('before','after') and __debug__
    path=X/'upstream.json';d=R/'audit'
    env=state()
    if how=='before':
        assert not path.exists() and not (d/'start.json').exists()
        deps={}
        for p in ('numpy','pandas','pyarrow','scikit-learn','joblib','matplotlib','xgboost','lightgbm','catboost','scipy','threadpoolctl','Pillow'):
            try:deps[p]=metadata.version(p)
            except metadata.PackageNotFoundError:deps[p]=None
        save(d/'start.json',dict(time=now(),python=platform.python_version(),system=platform.system(),optimization=sys.flags.optimize,versions=deps,seed=62026,protocol_sha256=sha(d/'protocol.md'),**env))
    folders=['step'+str(n) for n in range(1,9)]+['step8_exp_1','step8_exp_1_2','CPU']+['Node/step'+str(n)for n in range(1,6)]
    paths=[]
    for base in folders:
        for par,sub,files in os.walk(ROOT/base):
            sub[:]=[s for s in sub if s not in skip and not (Path(par)/s).is_symlink()]
            paths.extend((Path(par)/f).relative_to(ROOT).as_posix() for f in files if not (Path(par)/f).is_symlink())
    paths.sort()
    with ThreadPoolExecutor(6) as t: hashes=dict(zip(paths,t.map(lambda k:sha(ROOT/k),paths)))
    if how=='before':save(path,hashes)
    old=json.loads(path.read_bytes());changed=sorted(k for k in old.keys()|hashes.keys() if hashes.get(k)!=old.get(k))
    initial=json.loads((d/'start.json').read_bytes())
    stable=all(initial[k]==v for k,v in env.items())
    a=dict(time=now(),folders=folders,excluded=sorted(skip),symlinks='skip',count=len(paths),old=len(old),changes=changed,git_unchanged=stable,protocol_match=sha(d/'protocol.md')==initial['protocol_sha256'],baseline_digest=sha(path))
    save(d/('frozen_'+how+'.json'),a)
    print(how,len(paths),len(changed),stable)
    assert not changed and a['protocol_match'] and stable
if __name__=='__main__':main()
