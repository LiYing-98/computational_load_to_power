"""Never pack scratch, installed weights, raw workload or the archive into itself."""
from pathlib import Path
import hashlib,json,gzip,sys,time,os,re,zipfile,subprocess,shutil
N=Path(__file__).resolve().parents[1];D=N/'review';A=N/'audit/delivery';A.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
def files():
    for p in sorted(path for child in N.iterdir() if child.name!='local' for path in (child.rglob('*') if child.is_dir() else [child])):
        key=p.relative_to(N)
        if key.parts[0] in ('local','.git','.pytest_cache') or '__pycache__' in key.parts or not p.is_file():continue
        if (key.parts[0]=='review' and p.suffix not in ('.py','.md')) or key.as_posix()=='manifest.json':continue
        assert not p.is_symlink() and (key.as_posix()=='JointPower_step2_revision_1_1_执行包.zip' or p.suffix.lower() not in ('.joblib','.bin','.pkl','.idx','.zip','.tmp','.pyc')),key
        yield p
def clean(p):
    if p.suffix not in ('.json','.csv','.txt','.log','.md','.py','.gz','.html'):return
    with (gzip.open(p,'rb') if p.suffix=='.gz' else p.open('rb')) as f:
        last=b''
        while z:=f.read(1024*1024):
            v=last+z
            if (b'D:' in v or b'd:' in v or b'C:' in v or b'c:' in v) and re.search(rb'(?i)(?:C:[/\\]+Users|D:[/\\]+(?:Agent|my_work))[/\\]+',v):raise ValueError('absolute local path: '+str(p.relative_to(N)))
            last=z[-26:]
def package(target,final):
    idx={}
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
        for p in files():
            if final:clean(p)
            name=p.relative_to(N).as_posix()
            idx[name]=dict(bytes=p.stat().st_size,sha256=sha(p))
            z.write(p,name)
        summary=dict(version='JointPower-step2-revision-1.1',formal=False,frozen=False,baseline='ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60',
            self='manifest.json outside file list, ZIP and external receipt outside payload',files=idx)
        if final:save(N/'manifest.json',summary)
        z.writestr('manifest.json',json.dumps(summary,ensure_ascii=False,indent=1).encode())
    return len(idx)
def extract(src,dest):
    dest=dest.resolve()
    dest.mkdir(exist_ok=False,parents=True)
    with zipfile.ZipFile(src) as z:
        names=z.namelist()
        assert all((dest/k).resolve().is_relative_to(dest) for k in names)
        assert len(names)==len(set(names))
        z.extractall(dest)
    idx=read(dest/'manifest.json')['files']
    assert set(names)==set(idx)|{'manifest.json'}
    for k,v in idx.items():assert (dest/k).stat().st_size==v['bytes'] and sha(dest/k)==v['sha256'],k
    return len(idx)
def run(env,args,cwd):
    t=time.perf_counter();p=subprocess.run([sys.executable,*args],cwd=cwd,env=env,encoding='utf8',capture_output=True)
    if p.returncode:raise RuntimeError(str(p.returncode)+' '+p.stderr[-850:]+' '+p.stdout[-280:])
    return dict(exit=p.returncode,elapsed=time.perf_counter()-t,version=sys.version.split()[0],stdout=p.stdout,stderr=p.stderr)
def main():
    final='--final' in sys.argv
    stage=N/'local'/('readback_'+str(time.time_ns()));stage.mkdir(parents=True)
    root=stage/'unpacked'
    dest=D/'JointPower_step2_revision_1_1_review.zip' if final else stage/'preflight.zip'
    if dest.exists():
        assert dest.is_file() and dest.parent==D
        dest.rename(stage/'earlier.zip')
    n=package(dest,final);print('zip',n,dest.stat().st_size,stage.name,flush=True)
    assert n==extract(dest,root)
    # Force the real read-only transport gate to reject a same-size modification before any arithmetic.
    f=root/'audit/core/user.json';raw=f.read_bytes()
    try:
        f.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        bad=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','review/offline.py','--integrity'],cwd=root,capture_output=True,encoding='utf8')
        assert bad.returncode==1 and 'manifest mismatch audit/core/user.json' in bad.stderr
        damage=dict(exit=bad.returncode,where='audit/core/user.json',observed=bad.stderr.splitlines()[-1],changed=sha(f))
    finally:f.write_bytes(raw)
    assert sha(f)==read(root/'manifest.json')['files']['audit/core/user.json']['sha256']
    check=run(os.environ.copy(),['-I','-S','-B','-X','utf8','review/offline.py','--integrity'],root)
    opts=dict(os.environ,OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    rec=run(opts,['-B','-X','utf8',str(N/'tests/check_queries.py'),'extract',str(root),str(stage/'recovered')],N)
    x=json.loads(rec['stdout'].splitlines()[-1])
    assert x['resume']['status']=='PASS' and set(x['queried'])==set('ABCD')
    print('queries and resume passed',flush=True)
    info=dict(status='PASS',manifest_negative=True,negative=damage,repaired=check,records=n,bytes=dest.stat().st_size,sha256=sha(dest),index=sha(root/'manifest.json'),
          frozen=False,formal=False,recovered=True,command='python -B -X utf8 tests/check_queries.py extract UNPACKED FRESH_OUT',real_project=True,live=rec,**x)
    if final:
        job=run(opts,['-I','-S','-B','-X','utf8','review/offline.py'],root)
        data=json.loads(job['stdout'].split('\n',1)[1])
        assert data['status']=='PASS' and data['mode']=='full' and all(r['exit']==0 for r in data['commands'])
        save(D/'offline_receipt.json',dict(**data,elapsed=job['elapsed'],exit=job['exit']))
        info.update(offline=sha(D/'offline_receipt.json'),tests=len(data['commands']),archive=dest.name)
        save(D/'receipt.json',info)
        (D/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in [dest,D/'receipt.json',D/'offline_receipt.json']),'utf8')
    else:save(A/'preflight.json',info)
    print('PASS',n,sha(dest),flush=True)
if __name__=='__main__':main()
