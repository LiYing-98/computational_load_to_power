"""Verify this read-only assignment bundle. Standard library only."""
from pathlib import Path
import hashlib, sys, csv, re, json
root=Path(__file__).resolve().parent

def need(ok, msg):
    if not ok: raise ValueError(str(msg))

def rows(rel):
    with (root/rel).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def main():
    expected={}
    for line in (root/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest,sep,rel=line.partition("  ")
        need(sep and re.fullmatch("[0-9a-f]{64}",digest) and rel and rel not in expected,"invalid entry: "+rel)
        expected[rel]=digest
    files={}
    for p in root.rglob("*"):
        need(not p.is_symlink(),"unexpected symlink: "+str(p))
        if not p.is_file() or p==root/"SHA256SUMS":continue
        if p.name==".DS_Store" or p.name=="Thumbs.db":continue
        files[p.relative_to(root).as_posix()]=p
    need(expected and files.keys()==expected.keys(),"unexpected or missing files: "+str(sorted(set(files)^set(expected))))
    for name,p in files.items():
        need(p.stat().st_size>0 and hashlib.sha256(p.read_bytes()).hexdigest()==expected[name],name)
    template=rows('templates/acceptance_template.csv')
    ids=[r['id']for r in template]
    need(len(set(ids))==len(ids)==64 and all(r['status']=='NOT_RUN'for r in template),'assignment plan')
    tracks=rows('reference/tracks.csv')
    need(len(tracks)==len({(r['case'],r['track'])for r in tracks})==16,'run list')
    print(json.dumps(dict(status="PASS",scope="assignment integrity only",files=len(files),requirements=len(ids),planned_tracks=len(tracks))))
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e)),ensure_ascii=False),file=sys.stderr);sys.exit(1)
