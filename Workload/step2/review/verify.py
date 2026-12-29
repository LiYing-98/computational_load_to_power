"""Verify the public snapshot. Optionally reassemble the exact original CSVs."""
from pathlib import Path
import argparse, csv, hashlib, tempfile
ROOT=Path(__file__).resolve().parents[1]
def need(ok,name):
    if not ok:raise ValueError(name)
def get(name):
    p=(ROOT/name).resolve()
    need(p.is_relative_to(ROOT),name)
    return p
def rows(name):
    with get(name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(p,r):
    need(p.stat().st_size==int(r["bytes"]) and digest(p)==r["sha256"],str(p))
def run(restore):
    published=rows('review/files.csv')
    for r in published:check(get(r['file']),r)
    items=rows("audit/delivery.csv")
    parts=rows("review/parts.csv")
    grouped={}
    for p in parts:grouped.setdefault(p['original'],[]).append(p)
    need(set(grouped)<=set(r["file"] for r in items),"unknown original")
    for r in items:
        name=r["file"]
        target=get(name)
        if name not in grouped:
            check(target,r)
            continue
        h=hashlib.sha256(); total=0; head=None;count=0
        if target.exists():check(target,r)
        create=restore and not target.exists()
        with tempfile.TemporaryDirectory(dir=target.parent if create else None) as tmp:
            path=Path(tmp)/'assembled.csv'
            out=path.open('xb') if create else None
            try:
                for part in grouped[name]:
                    data=get(part['part']).read_bytes()
                    need(hashlib.sha256(data).hexdigest()==part['sha256'],part['part'])
                    header,sep,body=data.partition(b'\n')
                    need(sep and body.endswith(b'\n'),part['part'])
                    if head is None:head=header
                    need(header==head and int(part['start_row'])==count+1,part['part'])
                    block=body if count else data
                    count+=body.count(b'\n')
                    need(count==int(part['end_row']),part['part'])
                    h.update(block);total+=len(block)
                    if out:out.write(block)
            finally:
                if out:out.close()
            need(total==int(r['bytes']) and h.hexdigest()==r['sha256'],name)
            if create:
                check(path,r)
                need(not target.exists(),"destination occupied")
                path.rename(target)
            print('OK',name,count,'rows')
    print('Verified',len(published),'published files and',len(items),'logical files, including',len(grouped),'split tables')
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--restore',action='store_true',help='create missing originals next to the part directories, never replace existing files')
    run(ap.parse_args().restore)
