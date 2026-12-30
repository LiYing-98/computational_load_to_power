"""Inventory only. No model invocation or checkout."""
import json,sys,hashlib,platform,subprocess,importlib.metadata as meta
from pathlib import Path
from collections import Counter
N=Path(__file__).resolve().parent
R=N.parents[2]
def sha(p): return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=R)
def inv():
    scopes=['JointPower/step1','External/IT/step1','External/PSD/step1','External/Auxiliary/step1','External/Cooling/step2/revision_3','step8/revision_2','step8_exp_1_2/revision_2','Training/step7/revision','Training/step4/revision/registry','Training/step5/revision/registry','Training/step5/revision/src','Node/step6/src','cluster/step1/src','Workload/step2/results/C_crossday/business']
    scan={f for d in scopes for f in (R/d).rglob('*') if not f.is_relative_to(N) and f.is_file() and not set(f.parts)&{'__pycache__','.runtime','.venv'}}
    scan.update(R/f for f in json.loads((N/'task/acceptance/source_manifest.json').read_text('utf8'))['files'])
    scan.update((R/'step8'/v['relative_dir']/'full_fit/model_pipeline.joblib') for v in json.loads((R/'step8/revision_2/pins.json').read_text('utf8')).values())
    scan.update((R/'step8_exp_1_2/03_modeling').rglob('*.joblib'))
    scan.update([R/'step8_exp_1_2/03_modeling/candidate_lock.json',R/'step8/02_feature_engineering/feature_contract.json'])
    return {f.relative_to(R).as_posix():sha(f) if f.is_file() else None for f in sorted(scan)}
if __name__=='__main__':
    for line in (N/'task/SHA256SUMS.txt').read_text('utf8').splitlines():
        h,f=line.split('  ')
        assert h==sha(N/'task'/f)
    state=inv()
    gitdata=git('status','--porcelain','--','.',':(exclude)JointPower/step1/revision_1_2')
    data=dict(head=git('rev-parse','HEAD').decode().strip(),python=platform.python_version(),path=Path(sys.executable).relative_to(R).as_posix(),packages={p.metadata['Name']:p.version for p in meta.distributions()},status_sha=hashlib.sha256(gitdata).hexdigest(),git_prior=dict(Counter(x[:2].decode() for x in gitdata.splitlines())),files=state)
    base=N/'evidence/before.json'
    print(len(state),data['git_prior'],[k for k,v in state.items() if not v])
    if not base.exists():
        (N/'local/git_prior.txt').write_bytes(gitdata)
        base.write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
    else:
        old=json.loads(base.read_text('utf8'))
        diff=[k for k in set(state)|set(old['files']) if state.get(k)!=old['files'].get(k)]
        print('changed',diff[:10],'git_unchanged',data['status_sha']==old['status_sha'])
        assert not diff

