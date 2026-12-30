"""Verify the supplied pack, optionally compare selected 1.3 baseline inputs without writing."""
from pathlib import Path
import argparse, hashlib,json,sys
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--repo',type=Path)
a=p.parse_args()
pack=Path(__file__).resolve().parents[1]
bad=[]; seen=set()
def sha(data):return hashlib.sha256(data).hexdigest()
for line in (pack/'SHA256SUMS.txt').read_text('utf-8-sig').splitlines():
    h,n=line.split('  ',1)
    f=pack/n
    if n in seen or not f.resolve().is_relative_to(pack) or not f.is_file() or sha(f.read_bytes())!=h:
        bad.append(n)
    seen.add(n)
out=dict(pack_files=len(seen),missing_or_changed=bad)
if not seen or bad:
    print(json.dumps(out,ensure_ascii=False));sys.exit(1)
if a.repo:
    data=json.loads((pack/'reference/baseline.json').read_bytes())
    root=a.repo/data['relative_to']
    lf=[]; mismatch=[]
    for n,h in data['files'].items():
        f=root/n
        if not f.is_file():
            mismatch.append(n);continue
        b=f.read_bytes()
        if sha(b)==h['sha256']:continue
        if sha(b.replace(b'\r\n',b'\n'))==h['lf_sha256']:lf.append(n)
        else:mismatch.append(n)
    out.update(baseline_checked=len(data['files']),line_endings_only=lf,needs_mapping=mismatch)
print(json.dumps(out,ensure_ascii=False,indent=2))
sys.exit(2 if out.get('needs_mapping') else 0)

