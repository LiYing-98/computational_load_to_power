"""Publish nothing. Build a new local archive; verify full restored tree in an empty directory."""
from pathlib import Path
import zipfile,json,os,sys,time,hashlib,subprocess,tempfile,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
from restore import digest,restore,extract
N=Path(__file__).resolve().parents[1];HERE=N/'review'
def save(p,x):p.write_text(json.dumps(x,indent=1,ensure_ascii=False)+'\n','utf8')
def collect():
    vals={}
    for f in sorted(N.rglob('*')):
        rel=f.relative_to(N)
        if rel.parts[0]=='local' or any(k in rel.parts for k in ('__pycache__','.pytest_cache')):continue
        if rel.parts[0]=='review' and rel.as_posix() not in ['review/package.py','review/restore.py','review/offline.py']:continue
        if rel.as_posix()=='index.json' or not f.is_file():continue
        if f.is_symlink() or f.suffix in ('.joblib','.exe','.pkl','.pyc','.dll','.part'):raise ValueError(rel)
        vals[rel.as_posix()]=digest(f)
    return vals
def main():
    out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE
    if out!=HERE and not out.is_relative_to(N/'local'):raise ValueError('new local directory only')
    if out!=HERE:out.mkdir(exist_ok=False,parents=True);shutil.copyfile(HERE/'restore.py',out/'restore.py')
    z=out/'JointPower_step2_review.zip'
    if z.exists():raise FileExistsError(z)
    vals=collect()
    if (N/'index.json').is_file():
        if vals!=json.loads((N/'index.json').read_bytes()):raise ValueError('files changed since issue')
    else:save(N/'index.json',vals)
    with zipfile.ZipFile(z,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as archive:
        for k in [*vals,'index.json']:
            archive.write(N/k,k)
    checksum=digest(z);files=z.stat().st_size;vol=[]
    with z.open('rb') as f:
        while blob:=f.read(78*1024**2):
            i=len(vol)+1
            p=out/(z.name+f'.{i:03d}')
            with p.open('xb') as chunk:chunk.write(blob)
            vol.append(dict(index=i,name=p.name,bytes=len(blob),sha256=digest(p)))
    save(out/'parts.json',dict(file=z.name,sha256=checksum,bytes=files,parts=vol))
    (out/'SHA256SUMS.txt').write_text(''.join(digest(f)+'  '+f.name+'\n' for f in [z,*[out/a['name'] for a in vol],out/'parts.json',out/'restore.py']),'utf8')
    td=N/'local'/('readback_'+str(time.time_ns()))
    check=restore(out,td/'recovered.zip')
    work=td/'fresh'
    checked=extract(check,work)
    sub=[]
    for cmd in [['verify.py','--files'],['verify.py','C/base','D/base'],['tests/choices_check.py'],['tests/hosts_check.py'],['JointPower_step2_执行包/verify_kit.py']]:
        pr=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',*cmd],cwd=work,check=True,capture_output=True)
        sub.append(dict(args=cmd,exit=pr.returncode,stdout=hashlib.sha256(pr.stdout).hexdigest()))
    prior=N/'local/offline_first'
    common=0
    if prior.exists():
        for k,v in vals.items():
            if (prior/k).is_file() and (k.startswith(('results/','tests/','src/')) or k in ('verify.py','review/offline.py')):
                if digest(prior/k)!=v:raise ValueError('independent run changed '+k)
                common+=1
    receipt=dict(status='PASS',frozen=False,archive=z.name,bytes=files,sha256=checksum,parts=len(vol),lossless_reassembled=True,
        members=checked+1,checked=checked,index_sha256=digest(work/'index.json'),fresh_path=True,smoke=sub,offline_same_files=common,
        full_offline='audit/delivery/independent.json',source_models_included=False)
    save(out/'receipt.json',receipt);print(checked,files,checksum)
if __name__=='__main__':main()
