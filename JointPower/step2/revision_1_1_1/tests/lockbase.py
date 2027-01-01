from pathlib import Path
import sys,json,hashlib,shutil,subprocess,platform,importlib.metadata as im,psutil,os,gzip
N=Path(__file__).resolve().parents[1];R=N.parents[2];B=N.parent/'revision_1_1';K=N/'JointPower_step2_revision_1_1_1_执行包';A=N/'audit/protect';A.mkdir(exist_ok=True)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,s):p.write_bytes(json.dumps(s,ensure_ascii=False,indent=1).encode())
def git(p,*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=p)
def protect():
    from time import time
    t=time()
    old=read(B/'audit/protect/before.json')['files']
    files=set(old)
    for path,dirs,names in os.walk(B):
        dirs[:]=[a for a in dirs if a not in ('local','__pycache__')]
        files.update((Path(path)/k).relative_to(R).as_posix() for k in names)
    files.update(p.relative_to(R).as_posix() for p in K.rglob('*') if p.is_file())
    state=git(R,'status','--porcelain','-z','--','.',':(exclude)JointPower/step2/revision_1_1_1')
    meta=dict(head=git(R,'rev-parse','HEAD').decode().strip(),tree=hashlib.sha256(state).hexdigest(),platform=platform.platform(),cpu=platform.processor(),threads=os.cpu_count(),RAM=psutil.virtual_memory().total,python=platform.python_version(),packages={x.metadata['Name']:x.version for x in im.distributions()})
    print('protected',len(files),meta['head'],flush=True)
    vals={k:sha(R/k) if (R/k).is_file() else None for k in sorted(files)}
    change=[k for k,v in old.items() if vals.get(k)!=v]
    data=dict(files=vals,meta=meta,changed_since_base=change,seconds=time()-t,free=shutil.disk_usage(N).free,available=psutil.virtual_memory().available)
    if not (A/'before.json').exists():
        save(A/'before.json',data)
        (A/'status.bin.gz').write_bytes(gzip.compress(state,mtime=0))
        print('original changes',len(change),change[:8]);return
    pre=read(A/'before.json')
    diff=dict(files=len(vals),changed=[k for k in set(pre['files'])|set(vals) if pre['files'].get(k)!=vals.get(k)],changed_meta=[k for k in meta if pre['meta'][k]!=meta[k]])
    print(diff);assert not diff['changed'] and not diff['changed_meta']
    if not (A/'after.json').exists():save(A/'after.json',diff)
    else:assert read(A/'after.json')==diff
if __name__=='__main__':protect()
