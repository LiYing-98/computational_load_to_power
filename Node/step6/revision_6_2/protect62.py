"""Read-only file identity check. Uses the original local upstream inventory, not inference."""
from pathlib import Path
import csv, hashlib, json, os
from concurrent.futures import ThreadPoolExecutor

V=Path(__file__).resolve().parent
R=V.parent
ROOT=R.parents[1]
PIN='d6f0e58ac5f38b1db6c31e59ea58a81b367c0b4290bc337cddc3f096c9c55faf'

def sha(p):
    with p.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()

def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def audit():
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    ref=V/'manifest61.csv'
    assert sha(ref)==PIN
    files=rows(ref)
    changes=[r['path'] for r in files if sha(R/r['path'])!=r['sha256']]
    assert len(files)==269 and set(changes)<={'src/engine6.py','README.md','audit/engine.md'},changes
    old=json.loads((R/'audit/frozen_after.json').read_bytes())
    archive=R/'.runtime/upstream.json'
    assert sha(archive)==old['baseline_digest']
    baseline=json.loads(archive.read_bytes())
    paths=[]
    for top in old['folders']:
        for par,children,names in os.walk(ROOT/top):
            children[:]=[s for s in children if s not in old['excluded'] and not (Path(par)/s).is_symlink()]
            paths.extend((Path(par)/s).relative_to(ROOT).as_posix() for s in names if not (Path(par)/s).is_symlink())
    assert set(paths)==baseline.keys()
    with ThreadPoolExecutor(6) as workers:
        actual=dict(zip(paths,workers.map(lambda k:sha(ROOT/k),paths)))
    assert actual==baseline
    sources=rows(R/'audit/sources.csv')
    pins=rows(R/'audit/pinned_inputs.csv')
    public=rows(R.parent/'step5/reproducibility/public_manifest.csv')
    for x in sources+pins:
        path=x['path']
        assert (actual.get(path) or sha(ROOT/path))==x['sha256'],path
    for x in public:
        assert actual['Node/step5/'+x['path']]==x['sha256']
    return dict(status='PASS',manifest61=PIN,original=len(files),changed=changes,upstream=len(actual),
                upstream_manifest=sha(archive),sources=len(sources),pinned=len(pins),step5_public=len(public))

if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False))
