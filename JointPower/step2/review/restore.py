"""Reassemble the ordered ZIP parts losslessly. Python 3.12 standard library."""
from pathlib import Path
import sys,hashlib,json,zipfile
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def restore(folder,target):
    index=json.loads((folder/'parts.json').read_bytes())
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as f:
        for i,p in enumerate(index['parts'],1):
            if p['index']!=i or Path(p['name']).name!=p['name']:raise ValueError('part order or name')
            raw=(folder/p['name']).read_bytes()
            if len(raw)!=p['bytes'] or hashlib.sha256(raw).hexdigest()!=p['sha256']:raise ValueError('part checksum '+p['name'])
            f.write(raw)
    if digest(target)!=index['sha256'] or target.stat().st_size!=index['bytes']:raise ValueError('reconstructed ZIP digest')
    return target
def extract(archive,d):
    d.mkdir(exist_ok=False,parents=True)
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or any(not (d/n).resolve().is_relative_to(d.resolve()) for n in names):raise ValueError('paths')
        z.extractall(d)
    idx=json.loads((d/'index.json').read_bytes())
    if set(names)!=set(idx)|{'index.json'}:raise ValueError('membership')
    for n,v in idx.items():
        if digest(d/n)!=v:raise ValueError(n)
    return len(idx)
if __name__=='__main__':
    home=Path(__file__).resolve().parent
    p=restore(home,Path(sys.argv[1]));print(digest(p))
    if len(sys.argv)>2:print('checked',extract(p,Path(sys.argv[2])))
