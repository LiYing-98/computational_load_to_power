"""Archive the existing reviewed evidence and validate the unpacked standard-library replay."""
import sys,json,hashlib,zipfile,tempfile,subprocess,re
from pathlib import Path
from check_files import check
N=Path(__file__).resolve().parent
Z=N/'JointPower_step1_revision_1_3_review.zip'
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
if __name__=='__main__':
    assert __debug__ and json.loads((N/'acceptance.json').read_text('utf8'))['status']=='PASS'
    files=sorted(p for p in N.rglob('*') if p.is_file() and 'local' not in p.relative_to(N).parts and
                 '__pycache__' not in p.parts and p not in [Z,N/'SHA256SUMS.txt',N/'package_receipt.json'])
    for p in files:
        assert p.suffix.lower() in ('.py','.md','.txt','.csv','.json','.jsonl','.gz','.svg','.gitattributes'),p
        if p.suffix!='.gz':
            assert not re.search(rb'(?i)(?:(?<![a-z])[a-z]:[\\/]|C[P]ECC)',p.read_bytes().replace(b'http://www.w3.org/2000/svg',b'')),p
        assert not p.is_symlink()
    hashes={p.relative_to(N).as_posix():sha(p) for p in files}
    manifest=''.join(f'{v}  {k}\n' for k,v in hashes.items()).encode()
    with zipfile.ZipFile(Z,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for k in hashes: z.write(N/k,k)
        z.writestr('SHA256SUMS.txt',manifest)
    with tempfile.TemporaryDirectory(dir=N/'local',prefix='zip_test_') as tmp:
        with zipfile.ZipFile(Z) as z:
            assert z.testzip() is None and len(set(z.namelist()))==len(z.namelist())==len(files)+1
            z.extractall(tmp)
        assert check(Path(tmp))==hashes
        replay=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','independent.py'],cwd=tmp,
                              capture_output=True,encoding='utf8')
        if replay.returncode: raise RuntimeError(replay.stderr)
        result=json.loads(replay.stdout.splitlines()[-1])
        assert result['status']=='PASS' and result==json.loads((N/'evidence/joint/check.json').read_text('utf8'))
    receipt=dict(status='PASS',unpacked_replay='python -I -S -B -X utf8 independent.py',weights_loaded=False,
                 files=len(hashes),bytes=Z.stat().st_size,sha256=sha(Z),
                 manifest_sha256=hashlib.sha256(manifest).hexdigest(),independent=result['counts'])
    r=N/'package_receipt.json'
    r.write_text(json.dumps(receipt,indent=2)+'\n','utf8')
    (N/'SHA256SUMS.txt').write_bytes(manifest+f'{sha(Z)}  {Z.name}\n{sha(r)}  {r.name}\n'.encode())
    check(N)
    print(json.dumps(receipt))


