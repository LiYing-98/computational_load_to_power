"""Build an isolated review archive. Keep delivery receipts outside the final ZIP."""
import sys,json,hashlib,zipfile,tempfile,subprocess,re,os,platform,argparse,shutil
from contextlib import contextmanager
from pathlib import Path
from check_files import check
import uuid
N=Path(__file__).resolve().parent
Z=N/'JointPower_step1_revision_1_3_2_review.zip'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def gather(trial):
    files={}
    for base in ([N,trial] if trial else [N]):
        for p in base.rglob('*'):
            if 'local' in p.relative_to(base).parts or '__pycache__' in p.parts or not p.is_file():continue
            if p in [N/'SHA256SUMS.txt',N/'package_receipt.json',Z]:continue
            assert p.suffix.lower() in ('.py','.md','.txt','.csv','.json','.jsonl','.gz','.svg','.gitattributes','.log'),p
            if p.suffix in ('.txt','.json','.csv','.md','.log','.py','.jsonl','.svg','.gz'):
                import gzip
                content=(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes()).replace(b'http://www.w3.org/2000/svg',b'')
                if p.name=='taskbook.md' or p.name.startswith('Codex_JointPower_'):
                    content=content.replace(b'D:'+bytes([92])+b'JP131',b'<PACK>').replace(b'D:'+bytes([92])+b'JP132',b'<PACK>')
                assert not re.search(rb'(?i)(?:(?<![a-z])[a-z]:[\\/]|C[P]ECC)',content),p
            name=p.relative_to(base).as_posix()
            assert not p.is_symlink() and (name not in files or sha(p)==sha(files[name])),name
            files[name]=p
    assert len(files)==len(set(k.casefold() for k in files))
    return dict(sorted(files.items()))
@contextmanager
def shallow(path):
    # A temporary Windows directory alias for a real one-component execution root.
    if os.name!='nt':
        yield path
        return
    drive=next(letter+':' for letter in 'QZYXWVUTSR' if not Path(letter+':/').exists())
    alias=Path(drive+'/')
    subprocess.run(['subst.exe',drive,str(path.parent)],check=True)
    try:
        target=alias/path.name
        assert target.samefile(path) and len(target.parents)==1
        yield target
    finally:
        if alias.exists() and alias.samefile(path.parent):
            subprocess.run(['subst.exe',drive,'/D'],check=True)
def run_review(root,label,expected):
    steps=[]
    for code in ('check_files.py','independent.py'):
        args=['-I','-S','-B','-X','utf8',code]
        y=subprocess.run([sys.executable,*args],cwd=root,capture_output=True,encoding='utf8')
        if y.returncode:raise RuntimeError(y.stderr[-2800:])
        if code=='independent.py':
            result=json.loads(y.stdout.splitlines()[-1])
            assert result==expected and result['status']=='PASS'
        steps.append(dict(cmd='python '+' '.join(args),exit_code=y.returncode,
                          stdout_sha256=hashlib.sha256(y.stdout.encode()).hexdigest(),lines=len(y.stdout.splitlines())))
    return dict(location=label,lexical_parent_count=len(root.parents),commands=steps,counts=result['counts'],status='PASS')
def main(trial=None,skip_shallow=False):
    assert __debug__
    if trial:assert trial.is_relative_to(N/'local') and (trial/'evidence/special_check.json').is_file()
    else:assert read(N/'acceptance.json')['status']=='PASS' and not read(N/'acceptance.json')['frozen']
    path=N/'local'/('portability_'+uuid.uuid4().hex[:8]+'.zip') if trial else Z
    files=gather(trial)
    hashes={k:sha(p) for k,p in files.items()}
    manifest=''.join(f'{v}  {k}\n' for k,v in hashes.items()).encode()
    if not trial and path.exists():
        previous=read(N/'package_receipt.json') if (N/'package_receipt.json').is_file() else {}
        if previous.get('status')=='PASS' and previous.get('sha256')==sha(path):
            raise FileExistsError('Already verified. Preserve the existing review package.')
        path.rename(N/'local'/('interrupted_'+uuid.uuid4().hex[:8]+'.zip'))
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for k,p in files.items():z.write(p,k)
        z.writestr('SHA256SUMS.txt',manifest)
    print('ZIP',len(files)+1,path.stat().st_size,flush=True)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and len(set(z.namelist()))==len(z.namelist())==len(files)+1
    expected=read(files['evidence/joint/check.json'])
    records=[]
    from concurrent.futures import ThreadPoolExecutor
    with tempfile.TemporaryDirectory(dir=N/'local',prefix='verify_zip_') as work:
        work=Path(work)
        # Inspect the sources before using the newly extracted copies in clean interpreter processes.
        def check_one(pair):
            label,subdir=pair
            tmp=work/subdir
            with zipfile.ZipFile(path) as z:z.extractall(tmp)
            assert check(tmp)==hashes
            if label=='shallow':
                with shallow(tmp) as alias:item=run_review(alias,label,expected)
            else:item=run_review(tmp,label,expected)
            print(label,'verified',flush=True)
            return item
        paths=[('normal','review'),('unicode_space','联合功率 独立复核'),('shallow','jp')]
        with ThreadPoolExecutor(max_workers=3) as pool:
            records=list(pool.map(check_one,paths[:2] if skip_shallow else paths))
        # Damage a copy, independently of the semantic mutations done in tests/content_faults.py.
        target=work/'review'
        bad=target/'results/simple/summary.json'
        bad.write_bytes(bad.read_bytes()+b' ')
        try:check(target)
        except ValueError as exc:assert str(exc)=='results/simple/summary.json'
        else:raise AssertionError('file tamper not detected')
    receipt=dict(status='PASS',platform=platform.system(),python=platform.python_version(),
                 kind='preflight' if trial else 'delivery',archive=path.name,weights_loaded=False,
                 verified=records,files=len(hashes),zip_entries=len(hashes)+1,bytes=path.stat().st_size,sha256=sha(path),
                 manifest_sha256=hashlib.sha256(manifest).hexdigest(),crc='PASS',damage_rejected='results/simple/summary.json',
                 simulated_sorts=['PureWindowsPath','PurePosixPath'],separate_linux_interpreter=False)
    dest=N/'evidence/delivery_trial.json' if trial else N/'package_receipt.json'
    dest.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    if not trial:
        (N/'SHA256SUMS.txt').write_bytes(manifest+f'{sha(Z)}  {Z.name}\n{sha(dest)}  {dest.name}\n'.encode())
        check(N)
    print(path.name,receipt['sha256'],len(records),'paths')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--trial',type=Path)
    p.add_argument('--normal-only',action='store_true',help='Normal and unicode-space smoke test on machines without subst')
    opt=p.parse_args()
    main(opt.trial.resolve() if opt.trial else None,opt.normal_only)

