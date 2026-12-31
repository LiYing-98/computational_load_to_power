"""Integrity and checker self-test using the Python standard library."""
import sys,subprocess,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
checks=root/'SHA256SUMS.txt'
seen=set()
for line in checks.read_text(encoding='utf-8').splitlines():
    h,name=line.split('  ',1)
    file=(root/name).resolve()
    if name in seen or not file.is_relative_to(root) or not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=h:
        raise ValueError('File integrity failure: '+name)
    seen.add(name)
required={f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file() and
          f!=checks and '__pycache__' not in f.parts and f.name not in ('.DS_Store','desktop.ini','Thumbs.db')}
if seen!=required: raise ValueError('Missing or unexpected files: '+repr(sorted(seen^required)))
print('PASS: integrity of',len(seen),'files.',flush=True)
subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(root/'controls/selftest.py')],check=True)
