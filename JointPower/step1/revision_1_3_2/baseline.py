"""Protect the previous editions and all local dependencies. Read only."""
from pathlib import Path
import hashlib,subprocess,platform,importlib.metadata,sys,json,collections,os
N=Path(__file__).resolve().parent
R=N.parents[2]
BASE=N.with_name('revision_1_3_1')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1)+'\n','utf8')
def git(*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=R)
def manifest(folder):
    return {f:h for h,f in (x.split('  ',1) for x in (folder/'SHA256SUMS.txt').read_text('utf8').splitlines())}
def collect():
    task=manifest(N/'task')
    assert len(task)==16 and all(sha(N/'task'/k)==v for k,v in task.items())
    b=read(N/'task/reference/baseline_files.json')
    old=manifest(BASE)
    paths={R/f for f in read(BASE/'evidence/before.json')['files']}
    paths.update(BASE/f for f in b['sha256_CRLF_normalized_to_LF'])
    for d in (BASE,R/'step8/01_data/01_source_snapshot/step3/data/static_models',R/'step8/01_data/01_source_snapshot/method_evidence',R/'step8/01_data/06_manifests',R/'step8/scripts'):
        paths.update(p for p in d.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.add(R/'step3/scripts/reconstruct_planned_workload.py')
    files={p.relative_to(R).as_posix():sha(p) if p.is_file() else None for p in sorted(paths)}
    assert all(files[(BASE/k).relative_to(R).as_posix()]==v for k,v in old.items())
    differences=[k for k,h in b['sha256_CRLF_normalized_to_LF'].items() if hashlib.sha256((BASE/k).read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=h]
    assert sha(next(BASE.glob('*_review.zip')))==b['archive_sha256'] and not differences
    gitdata=git('status','--porcelain','--','.',':(exclude)JointPower/step1/revision_1_3_2')
    if not (N/'evidence/before.json').exists():
        lookup=R.parent/'.runtime/jp131_pub_20261230_212339'
        remote=lookup/'readback'/b['directory']
        keys=sorted(p.relative_to(remote).as_posix() for p in remote.rglob('*') if p.is_file() and (BASE/p.relative_to(remote)).is_file())
        diag={k:dict(local=sha(BASE/k),published=sha(remote/k) if (remote/k).is_file() else None,reference=b['sha256_CRLF_normalized_to_LF'].get(k)) for k in keys}
        save(N/'evidence/public_mapping.json',dict(commit=b['commit'],readback=read(lookup/'remote_verified.json')['target'],files=diag))
        assert all(k['local']==k['published'] for k in diag.values())
    return dict(executable=Path(sys.executable).relative_to(R).as_posix(),platform=platform.platform(),head=git('rev-parse','HEAD').decode().strip(),target=b['commit'],python=platform.python_version(),
        packages={p.metadata['Name']:p.version for p in importlib.metadata.distributions()},
        old_manifest=len(old),task_manifest=len(task),source_compare=len(b['sha256_CRLF_normalized_to_LF']),source_diff=differences,
        git_counts=dict(collections.Counter(x[:2].decode() for x in gitdata.splitlines())),status_sha=hashlib.sha256(gitdata).hexdigest(),files=files)
def check(old,new):
    diff=sorted(k for k in old['files'].keys()|new['files'].keys() if old['files'].get(k)!=new['files'].get(k))
    summary=dict(compared=len(old['files']),different=diff,missing=[k for k,v in new['files'].items() if v is None],
         git_status_same=old['status_sha']==new['status_sha'],head_same=old['head']==new['head'],
         environment_same=old['packages']==new['packages'] and old['python']==new['python'],
         current_status=new['status_sha'],source_diff=new['source_diff'])
    print(summary,flush=True)
    return summary
if __name__=='__main__':
    p=N/'evidence/before.json'
    state=collect()
    print({k:v for k,v in state.items() if k not in ('files','packages')},len(state['files']),flush=True)
    if not p.exists():save(p,state)
    else:
        status=check(read(p),state)
        if '--close' in sys.argv:save(N/'evidence/preservation.json',status)
        assert not status['different'] and not status['missing']
