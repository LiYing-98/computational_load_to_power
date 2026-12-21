"""Rebuild with stdlib only from a new source directory. Does not touch upstream."""
from pathlib import Path
from datetime import datetime
import hashlib, json, sys, csv, shutil, subprocess, zipfile
ROOT=Path(__file__).resolve().parents[1]
PIN='453e5e762987a34a37af79832bf75e0d11f75d07c8f1d5cd99414a2e31b1e9b9'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fresh():
    base=ROOT/'.runtime'/('clean_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    base.mkdir(parents=True,exist_ok=False)
    for d in ('examples','tests','src'):shutil.copytree(ROOT/d,base/d,ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(ROOT/'run.py',base/'run.py')
    z=ROOT/'reproducibility/cluster_step1_kit.zip'
    if sha(z)!=PIN:raise ValueError('kit identity')
    with zipfile.ZipFile(z) as f:f.extractall(base/'external')
    kit='external/cluster_step1_kit'
    records=[]
    def call(*args):
        cmd=['-B','-S','-X','utf8',*args]
        child=subprocess.run([sys.executable,*cmd],cwd=base,capture_output=True,encoding='utf8')
        records.append(dict(argv=['python',*cmd],exit=child.returncode,stdout=child.stdout,stderr=child.stderr))
        (base/'commands.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
        if child.returncode:raise RuntimeError(child.stderr[-800:])
    call('-m','src.study')
    call('src/history.py','--snapshot-only','--out','.')
    call('-m','tests.random_check','--out','audit/random.json')
    call('-I',kit+'/tools/run_suite.py','--runner','run.py','--out','audit/suite_03')
    call('-I',kit+'/tools/verify.py','--actual','audit/suite_03')
    for ex in ['new_plan','V12','P13']:
        call('run.py','single','--input','examples/'+ex+'.json')
    files=[p for p in (base/'results').glob('*')]+[base/'audit/random.json']+[p for p in (base/'audit/suite_03').glob('*') if p.is_file()]
    comparison=[]
    for p in sorted(files):
        name=p.relative_to(base).as_posix()
        comparison.append(dict(path=name,fresh=sha(p),delivered=sha(ROOT/name),equal=sha(p)==sha(ROOT/name)))
    result=dict(interpreter=sys.version,count=len(files),passed=sum(r['equal'] for r in comparison),
        commands=records,comparison=comparison)
    (base/'rebuild.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(base.relative_to(ROOT).as_posix(),len(files),result['passed'])
    if result['passed']!=len(files):
        print([r['path']for r in comparison if not r['equal']]);raise SystemExit(1)

if __name__=='__main__':fresh()
