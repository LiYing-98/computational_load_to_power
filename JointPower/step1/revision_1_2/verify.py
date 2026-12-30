"""One-command weighted reproduction. Never overwrite the official evidence or historical runs."""
import argparse,hashlib,json,subprocess,sys,csv
from pathlib import Path
from datetime import datetime
from run_study import N,ROOT,PY,execute
from baseline import inv,sha,git
def data(p): return json.loads(p.read_text('utf-8-sig'))
def save(p,x):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2)+'\n','utf8')
def inventory():
    b=data(N/'evidence/before.json')
    state=inv()
    compare={k:(b['files'].get(k),state.get(k)) for k in sorted(set(state)|set(b['files'])) if state.get(k)!=b['files'].get(k)}
    source=data(N/'task/acceptance/source_manifest.json')
    mismatches={k:dict(published=v,local=state.get(k)) for k,v in source['files'].items() if state.get(k)!=v}
    gitdata=git('status','--porcelain','--','.',':(exclude)JointPower/step1/revision_1_2')
    status=hashlib.sha256(gitdata).hexdigest()
    return dict(baseline_count=len(state),before_sha256=sha(N/'evidence/before.json'),
                changed=compare,commit=git('rev-parse','HEAD').decode().strip(),
                prior_status_identical=status==b['status_sha'],current_status_sha256=status,
                source_files=len(source['files']),snapshot=source['commit'],source_differences=mismatches,
                status='PASS' if not compare and all(k.endswith('/README.md') for k in mismatches) else 'REVIEW')
def checks(out):
    rel=out.relative_to(ROOT).as_posix()
    for tag in [['--record'],[]]:
        cp=subprocess.run(PY+['JointPower/step1/revision_1_2/independent.py','--out',rel,*tag],cwd=ROOT,
                            capture_output=True,text=True,encoding='utf8')
        if cp.returncode: raise RuntimeError(cp.stderr[-1500:])
        (out/'evidence/logs'/('record.txt' if tag else 'offline.txt')).write_text(cp.stdout.replace(str(ROOT),'<ROOT>'),'utf8')
    for path in ['facility','gpu','legacy','train','joint']:
        q=data(out/f'evidence/{path}/check.json')
        assert all(v['status']=='PASS' for v in (q.values() if path=='gpu' else [q]))
    assert data(out/'evidence/negative.json')['status']=='PASS'
    for k in ['endpoint','gpu','training','native']:
        assert json.loads((out/f'evidence/logs/external_{k}.txt').read_text('utf8').split('\n',1)[1].rsplit('exit ',1)[0])['pass']
def manifest(p):
    return {x.relative_to(p).as_posix():sha(x) for x in sorted(p.rglob('*')) if x.is_file() and '__pycache__' not in x.parts}
def compare(a,b):
    aa=manifest(a)
    bb=manifest(b)
    diff={k:[aa.get(k),bb.get(k)] for k in sorted(set(aa)|set(bb)) if aa.get(k)!=bb.get(k)}
    return dict(files=len(aa),different=diff,status='PASS' if not diff else 'FAIL',hashes=aa)
def reproduce(target):
    assert __debug__ and target.is_relative_to(N/'local') and not target.exists()
    subprocess.run(PY+[str(N/'check_files.py')],cwd=ROOT,check=True)
    pre=inventory()
    if pre['status']!='PASS': raise ValueError('local upstream changed; inspect before invoking weights')
    execute(target)
    checks(target)
    expected=data(N/'evidence/repeat.json')['hashes']
    actual=manifest(target)
    changes={k:[expected.get(k),actual.get(k)] for k in set(actual)|set(expected) if actual.get(k)!=expected.get(k)}
    post=inventory()
    save(target/'verification.json',dict(changed=changes,baseline=post,files=len(actual)))
    assert post['status']=='PASS' and not changes,(len(changes),list(changes)[:10])
    print('PASS: new live run, offline checks, identical files',len(actual))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path)
    arg=p.parse_args()
    reproduce((arg.out or N/'local'/datetime.now().strftime('rerun_%Y%m%d_%H%M%S')).resolve())

