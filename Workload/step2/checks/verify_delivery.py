"""Verify the archived Step2 files without rerunning or writing any outputs."""
import csv,hashlib
from pathlib import Path

root=Path(__file__).resolve().parents[1]
def verify():
    index=root/'audit/delivery.csv'
    seen=set()
    total=0
    with index.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            p=(root/row['file']).resolve()
            if p in seen or not p.is_relative_to(root) or p==index:
                raise ValueError(row['file'])
            seen.add(p)
            with p.open('rb') as source:
                value=hashlib.file_digest(source,'sha256').hexdigest()
            if value!=row['sha256'] or p.stat().st_size!=int(row['bytes']):
                raise ValueError('file changed: '+row['file'])
            total+=p.stat().st_size
    if not seen:raise ValueError('empty archive')
    print('OK',len(seen),'files',total,'bytes')
if __name__=='__main__':verify()
