"""Verify the supplied read-only package. Ignore extra local results."""
from pathlib import Path
import hashlib
root=Path(__file__).resolve().parent.parent
seen=set()
for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    digest,name=line.split('  ',1)
    p=(root/name).resolve()
    if name in seen or root not in p.parents or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
        raise SystemExit('Missing, duplicate or changed: '+name)
    seen.add(name)
if not {'START_HERE.md','EXECUTION.md','checks/physics.py','checks/switching.py','checks/interfaces.py','checks/year.py'}<=seen:
    raise SystemExit('Missing package entries')
print('Manifest verified:',len(seen),'files. This does not verify the revised model.')
