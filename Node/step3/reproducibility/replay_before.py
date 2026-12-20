"""Recreate both original regression receipts with the verified, isolated release."""
from pathlib import Path
import tempfile,subprocess,sys,csv,hashlib,shutil
R=Path(__file__).resolve().parents[1]
B=R/'reproducibility/baseline'
with (B/'public_manifest.csv').open(encoding='utf-8-sig',newline='')as f:
    old={r['path']:r['sha256'] for r in csv.DictReader(f)}
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    src=B/'original'
    paths={p.relative_to(src).as_posix():p for p in src.rglob('*')if p.is_file() and '__pycache__' not in p.parts}
    for name in ['scope/targets_v1.csv','scope/scope_v1.csv','evidence/seed_review.csv','inputs/node2/analysis_parameters.csv']:
        paths[name]=R/name
    for name,p in paths.items():
        assert hashlib.sha256(p.read_bytes()).hexdigest()==old[name],name
        (root/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,root/name)
    for name in ('tests/b_revision.py','tests/lookup_revision.py','reproducibility/baseline/public_manifest.csv'):
        (root/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(R/name,root/name)
    (root/'validation').mkdir(exist_ok=True)
    for cmd in (['tests/b_revision.py','--record-before'],['tests/lookup_revision.py','--capture-base',str(root)]):
        subprocess.run([sys.executable,'-B','-X','utf8',*cmd],cwd=root,check=True,capture_output=False)
    for name in ('reproducibility/baseline/b_before.csv','validation/lookup_revision_before.json'):
        assert (root/name).read_bytes()==(R/name).read_bytes(),name
print('PASS baseline: original release reproduced 19 + 49 responses byte for byte')
