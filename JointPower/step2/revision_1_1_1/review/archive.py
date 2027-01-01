"""Never pack scratch, installed weights, raw workload or the archive into itself."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
_sys.path.insert(0,str(Path(__file__).resolve().parent))
import hashlib,json,gzip,sys,time,os,re,zipfile,subprocess,shutil
N=Path(__file__).resolve().parents[1];D=N/'review';A=N/'audit/delivery';A.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,data):stable111.save_text(p,json.dumps(data,ensure_ascii=False,indent=1),'utf8')
def files():
    for p in sorted(path for child in N.iterdir() if child.name!='local' for path in (child.rglob('*') if child.is_dir() else [child])):
        key=p.relative_to(N)
        if key.parts[0] in ('local','.git','.pytest_cache') or '__pycache__' in key.parts or not p.is_file():continue
        if (key.parts[0]=='review' and p.suffix not in ('.py','.md')) or key.as_posix()=='manifest.json':continue
        assert not p.is_symlink() and (key.as_posix() in ('JointPower_step2_revision_1_1_执行包.zip','JointPower_step2_revision_1_1_1_执行包.zip') or p.suffix.lower() not in ('.joblib','.bin','.pkl','.idx','.zip','.tmp','.pyc')),key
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
            if p.name=='serialization_index111.csv':continue
            if final:clean(p)
            name=p.relative_to(N).as_posix()
            idx[name]=dict(bytes=p.stat().st_size,sha256=sha(p))
            z.write(p,name)
        if final:
            from registry111 import registry,NAME
            registry(idx,True)
            p=N/NAME;idx[NAME]=dict(bytes=p.stat().st_size,sha256=sha(p))
            z.write(p,NAME)
        summary=dict(stage='delivery' if final else 'preflight',version='JointPower-step2-revision-1.1.1',formal=False,frozen=False,baseline='9282fc52f11964b6955548bb4627a0cd47eab30e',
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
def run(env,args,cwd,want=0):
    cmd=[sys.executable,*args]
    script=Path(next(x for x in args if x.endswith('.py')))
    script=script if script.is_absolute() else cwd/script
    def safe(s):
        for src,key in [(cwd,'NEW' if cwd==N else 'UNPACKED'),(N,'NEW'),(Path.home(),'HOME')]:
            for rep in (str(src).replace(chr(92),chr(92)*2),str(src),src.as_posix()):s=s.replace(rep,key)
        return s
    h=sha(script);interpreter=sha(Path(sys.executable))
    t=time.time_ns()
    with subprocess.Popen(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:out,err=p.communicate()
    end=time.time_ns()
    if p.returncode!=want:raise RuntimeError(str(p.returncode)+' '+err.decode('utf8')[-2200:]+' '+out.decode('utf8')[-300:])
    assert h==sha(script) and interpreter==sha(Path(sys.executable))
    return dict(command=['python',*[safe(i).replace(chr(92),'/') for i in args]],cwd=safe(str(cwd)),pid=p.pid,launcher_pid=os.getpid(),start_ns=t,end_ns=end,script_sha256=h,interpreter_sha256=interpreter,exit=p.returncode,elapsed=(end-t)*1e-9,version=sys.version.split()[0],stdout=safe(out.decode('utf8')),stderr=safe(err.decode('utf8')))
def main():
    final='--final' in sys.argv
    stage=N/'local'/('readback_'+str(time.time_ns()));stage.mkdir(parents=True)
    root=stage/'unpacked'
    dest=D/'JointPower_step2_revision_1_1_1_review.zip' if final else stage/'preflight.zip'
    if dest.exists():
        assert dest.is_file() and dest.parent==D
        dest.rename(stage/'earlier.zip')
    n=package(dest,final);print('zip',n,dest.stat().st_size,stage.name,flush=True)
    assert n==extract(dest,root)
    # Force the real read-only transport gate to reject a same-size modification before any arithmetic.
    f=root/'audit/core/user.json';raw=f.read_bytes()
    opts0=[] if final else ['--preflight']
    try:
        f.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        bad=run(os.environ.copy(),['-I','-S','-B','-X','utf8','review/offline.py','--integrity',*opts0],root,1)
        assert 'manifest mismatch audit/core/user.json' in bad['stderr']
        damage=dict(exit=bad['exit'],where='audit/core/user.json',observed=bad['stderr'].splitlines()[-1],changed=sha(f),invocation=bad)
    finally:f.write_bytes(raw)
    assert sha(f)==read(root/'manifest.json')['files']['audit/core/user.json']['sha256']
    check=run(os.environ.copy(),['-I','-S','-B','-X','utf8','review/offline.py','--integrity',*opts0],root)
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
        save(D/'offline_receipt.json',dict(**data,elapsed=job['elapsed'],exit=job['exit'],invocation=job))
        info.update(offline=sha(D/'offline_receipt.json'),tests=len(data['commands']),archive=dest.name)
        assert n==extract(dest,stage/'postcheck') and all(sha(root/k)==v['sha256'] for k,v in read(N/'manifest.json')['files'].items())
        info.update(after_readonly='unchanged',protected=sha(N/'audit/protect/after.json'))
        save(D/'receipt.json',info)
        stable111.save_text(D/'SHA256SUMS.txt',''.join(sha(p)+'  '+p.name+'\n' for p in [dest,D/'receipt.json',D/'offline_receipt.json']),'utf8')
    else:save(A/'preflight.json',info)
    print('PASS',n,sha(dest),flush=True)
if __name__=='__main__':main()
