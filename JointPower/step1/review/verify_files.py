"""Verify every listed file against the package manifest, from any cwd."""
from pathlib import Path
import hashlib,json
def verify(base):
    root=Path(base).resolve()
    paths=set()
    for record in (root/'SHA256SUMS.txt').read_text('utf8').splitlines():
        expected,name=record.split('  ',1)
        p=(root/name).resolve()
        if name in paths or not p.is_relative_to(root) or p.relative_to(root).as_posix()!=name:raise ValueError(name)
        with p.open('rb') as handle:actual=hashlib.file_digest(handle,'sha256').hexdigest()
        if actual!=expected:raise ValueError('checksum mismatch '+name)
        paths.add(name)
    required={'report.pdf','report.md','README.md','review/check_chain.py','study.py','results/run_01/evidence.csv','results/run_02/evidence.csv'}
    if not required<=paths:raise ValueError('missing manifest entries')
    return dict(ok=True,listed=len(paths),scope='Package SHA-256. Fresh output directories ignored.')
if __name__=='__main__':
    print(json.dumps(verify(Path(__file__).resolve().parents[1])))
