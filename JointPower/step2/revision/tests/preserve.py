from pathlib import Path
import hashlib,os,sys,json,platform,psutil,shutil,subprocess,importlib.metadata as md,time
N=Path(__file__).resolve().parents[1];O=N.parent;R=N.parents[2];A=N/'audit/protect';A.mkdir(exist_ok=True)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(n,x):(A/n).write_text(json.dumps(x,ensure_ascii=False,indent=1),'utf8')
def git(*a):return subprocess.check_output(['git','--no-optional-locks',*a],cwd=R)
def main():
    old=json.loads((O/'audit/baseline/before.json').read_bytes())['files']
    paths=set(old)
    for folder in ['JointPower/step1','JointPower/step2','Workload/step2','External','step8/revision_2','step8_exp_1_2/revision_2','Training/step7']:
        for d,dirs,files in os.walk(R/folder):
            d=Path(d)
            dirs[:]=[n for n in dirs if d/n!=N and n not in ('.venv','.git','__pycache__')]
            paths.update((d/f).relative_to(R).as_posix() for f in files)
    s=git('status','--porcelain','--','.',':(exclude)JointPower/step2/revision')
    meta=dict(status=hashlib.sha256(s).hexdigest(),head=git('rev-parse','HEAD').decode().strip(),python=platform.python_version(),packages={a.metadata['Name']:a.version for a in md.distributions()},cpu=platform.processor(),threads=os.cpu_count(),RAM=psutil.virtual_memory().total,available=psutil.virtual_memory().available,free=shutil.disk_usage(N).free)
    print(len(paths),meta['free'],flush=True)
    x={k:sha(R/k) if (R/k).is_file() else None for k in sorted(paths)}
    before=A/'before.json'
    if not before.exists():
        save('before.json',dict(meta=meta,files=x))
        fixed=R.parent/'.runtime/jp2_publish_myaxenua'
        saved=json.loads((fixed/'commit.json').read_bytes())
        assert saved['commit']=='0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c'
        diff={k:x.get(k) for k in saved['files'] if x[k]!=sha(fixed/'readback'/k)}
        origin={k:[v,x.get(k)] for k,v in old.items() if x.get(k)!=v}
        save('baseline.json',dict(commit=saved['commit'],published=len(saved['files']),differences=diff,prior_changes=origin,missing=[k for k,v in x.items() if v is None],files=len(x)))
        print('fixed',len(diff),'prior',len(origin),list(origin)[:4])
        assert not diff
    else:
        z=json.loads(before.read_bytes());pre=z['files']
        result=dict(files=len(x),changed=[k for k in set(x)|set(pre) if pre.get(k)!=x.get(k)],changed_meta=[k for k in ['head','status','packages','python'] if z['meta'][k]!=meta[k]])
        save('after.json',result);print(result);assert not result['changed'] and not result['changed_meta']
if __name__=='__main__':main()
