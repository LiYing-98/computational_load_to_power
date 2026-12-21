"""Only read upstream files. Compare working tree identities to the recorded pre-study inventory."""
from pathlib import Path
import sys,os,csv,hashlib,json,datetime,subprocess
from concurrent.futures import ThreadPoolExecutor
V=Path(__file__).resolve().parent;R=V.parent;ROOT=R.parents[1]
sys.path.insert(0,str(R/'reproducibility'))
from frozen import state,sha
from review import rows, read
def check():
    if not __debug__:raise RuntimeError('-O not permitted')
    old=read(R/'audit/frozen_after.json')
    base=R/'.runtime/upstream.json'
    assert sha(base)==old['baseline_digest']
    names=[]
    for base_dir in old['folders']:
        for par,sub,files in os.walk(ROOT/base_dir):
            sub[:]=[s for s in sub if s not in old['excluded'] and not (Path(par)/s).is_symlink()]
            names.extend((Path(par)/f).relative_to(ROOT).as_posix()for f in files if not (Path(par)/f).is_symlink())
    target=read(base)
    with ThreadPoolExecutor(6)as pool:
        actual=dict(zip(names,pool.map(lambda k:sha(ROOT/k),names)))
    diff=[k for k in target.keys()|actual.keys()if target.get(k)!=actual.get(k)]
    used=rows(R/'audit/sources.csv');pins=rows(R/'audit/pinned_inputs.csv')
    published=rows(R.parent/'step5/reproducibility/public_manifest.csv')
    for r in used+pins:
        k=r['path']
        assert (actual.get(k)or sha(ROOT/k))==r['sha256'],k
    for r in published:assert actual['Node/step5/'+r['path']]==r['sha256']
    assert not diff,diff[:4]
    snapshot=state();assert snapshot==read(V/'baseline.json')['git']
    print(json.dumps(dict(status='PASS',git_state=snapshot,n_files=len(target),changes=diff,used_files=len(used),pinned=len(pins),step5_public=len(published),protocol=sha(V/'protocol.md')),ensure_ascii=False))
if __name__=='__main__':check()
