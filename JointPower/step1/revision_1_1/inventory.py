"""Read-only inventory. Run from revision_1_1 before and after live calls."""
from pathlib import Path
import os, csv, subprocess, json, hashlib, sys, shutil, datetime, platform, importlib.metadata
N=Path(__file__).resolve().parent
S=N.parent
J=S/'revision'
ROOT=S.parents[1]
G=ROOT/'step8_exp_1_2/revision'
VER='planning_continuous_v1'
def sha(p):
    with open(p,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def get(p):
    return Path(p).read_text(encoding='utf-8-sig')
def js(p): return json.loads(get(p))
def write(p,x):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def rows(p):
    with open(p,encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def table(p,values,fields=None):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields or list(values[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(values)
def local(p):
    p=Path(p).resolve()
    if not p.is_relative_to(N) or p==N: raise ValueError('output must be inside revision_1_1')
    return p
def files(top):
    for folder,dirs,fs in os.walk(top):
        dirs[:]=sorted(d for d in dirs if d not in {'.venv','.git','.runtime','__pycache__','.pytest_cache'} and Path(folder)/d!=N)
        for f in sorted(fs):
            if not f.endswith('.pyc'): yield Path(folder)/f
def git(*args):
    return subprocess.check_output(['git','--no-optional-locks','-C',str(ROOT),'-c','core.quotepath=false',*args]).decode('utf-8','replace').strip()
def snap(folder,phase):
    folder=local(folder)
    before=folder/'before.csv'
    target=folder/(phase+'.csv')
    if target.exists(): raise FileExistsError(target)
    pins=js(ROOT/'cluster/step1/src/live_pins.json')
    paths={x['path'] for x in rows(S/'audit/upstream_after.csv')}|set(pins)
    for top in [S,G,ROOT/'cluster/step1',ROOT/'Training/step7/revision',*(ROOT/'External'/x/'step1' for x in ['Cooling','Auxiliary','PSD','IT'])]:
        paths.update(p.relative_to(ROOT).as_posix() for p in files(top))
    records=[]
    for k in sorted(paths):
        p=ROOT/k
        records.append(dict(path=k,bytes=p.stat().st_size if p.is_file() else -1,sha256=sha(p) if p.is_file() else 'missing',pin=pins.get(k,'')))
    table(target,records)
    status=git('status','--short','-uno')
    summary=dict(time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),branch=git('branch','--show-current'),head=git('rev-parse','HEAD'),tracked_status_lines=len(status.splitlines()),status_digest=digest(status),files=len(records),bytes=sum(r['bytes'] for r in records),snapshot=sha(target),pin_count=len(pins),pin_errors=[r['path'] for r in records if r['pin'] and r['pin']!=r['sha256']],missing=[r['path'] for r in records if r['bytes']<0],python=platform.python_version(),packages={x:importlib.metadata.version(x) for x in ['scikit-learn','numpy','pandas','matplotlib','joblib','scipy']})
    if phase=='after':
        a={r['path']:r['sha256'] for r in rows(before)}
        b={r['path']:r['sha256'] for r in records}
        summary['changes']=[k for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)]
    print(summary,flush=True)
    write(target.with_suffix('.json'),summary)
    if summary.get('changes') or summary['pin_errors']: raise RuntimeError('Upstream drift, see inventory')
def baseline(dst):
    dst=local(dst)
    shutil.copytree(J/'results/batch_A',dst/'batch_A')
    (dst/'joint').mkdir()
    for name in ['acceptance.json','probes.csv']:
        shutil.copyfile(G/'evidence/joint'/name,dst/'joint'/name)
if __name__=='__main__':
    snap(N/'evidence/upstream',sys.argv[1])
    if sys.argv[1]=='before': baseline(N/'baseline')
