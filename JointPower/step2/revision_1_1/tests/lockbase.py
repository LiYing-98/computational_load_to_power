from pathlib import Path
import sys,json,hashlib,shutil,subprocess,platform,importlib.metadata as im,psutil,os,gzip
N=Path(__file__).resolve().parents[1];R=N.parents[2];B=N.parent/'revision';K=N/'JointPower_step2_revision_1_1_执行包';A=N/'audit/protect';A.mkdir(exist_ok=True)
W=R.parent/'.runtime/jp2rev_pub_87945b812b/readback'
commit='ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,s):p.write_bytes(json.dumps(s,ensure_ascii=False,indent=1).encode())
def git(p,*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=p)
def base():
    p=B/'manifest.json';expect='8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
    assert git(W,'rev-parse','HEAD').decode().strip()==commit
    d=W/B.relative_to(R);assert sha(d/'manifest.json')==sha(p)==expect
    files=read(p)['files'];assert len(files)==1711
    for k,x in files.items():assert sha(B/k)==sha(d/k)==x['sha256'],k
    for k in ['review/receipt.json','review/offline_receipt.json','review/SHA256SUMS.txt']:assert sha(B/k)==sha(d/k)
    for k in ['PUBLICATION.md','README.md','audit/logbook.md','reports/issues.md','acceptance_matrix.csv']:
        assert (d/k).read_text('utf-8-sig')
    assert len(read(d/'audit/tests.json'))==len(read(B/'audit/test_plan.json'))==2163
    save(A/'anchor.json',dict(commit=commit,files=len(files),manifest=expect,publication=sha(d/'PUBLICATION.md'),zip=sha(B/'review/JointPower_step2_revision_review.zip'),extra='local monolithic archive, publication-specific transport and test.txt exist separately'))
    print('anchor',len(files),flush=True)
def protect():
    from time import time
    t=time()
    old=read(B/'audit/protect/before.json')['files']
    files=set(old)
    for path,dirs,names in os.walk(B):
        dirs[:]=[a for a in dirs if a not in ('local','__pycache__')]
        files.update((Path(path)/k).relative_to(R).as_posix() for k in names)
    files.update(p.relative_to(R).as_posix() for p in K.rglob('*') if p.is_file())
    state=git(R,'status','--porcelain','-z','--','.',':(exclude)JointPower/step2/revision_1_1')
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
if __name__=='__main__':
    if '--anchor' in sys.argv:base()
    else:protect()

