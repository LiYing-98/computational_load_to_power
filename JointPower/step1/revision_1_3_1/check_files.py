"""Offline inventory. Run against the directory containing this script."""
from pathlib import Path,PurePosixPath
import hashlib,sys,zipfile
def check(folder):
    n=folder.resolve()
    index=(n/'SHA256SUMS.txt').read_text('utf8').splitlines()
    inventory={}
    for line in index:
        digest,k=line.split('  ',1)
        p=(n/k).resolve()
        if not p.is_relative_to(n) or p==n or k in inventory or not p.is_file(): raise ValueError(k)
        with p.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
        if digest!=actual: raise ValueError(k)
        inventory[k]=digest
    print('Verified SHA256',len(index),'entries')
    if not index: raise ValueError('empty inventory')
    return inventory
if __name__=='__main__': check(Path(__file__).resolve().parent)
