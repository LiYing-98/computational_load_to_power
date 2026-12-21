"""Atomically replace the versioned inventory only. Requires the initial or explicit current inventory digest."""
from pathlib import Path
import argparse,csv,sys,os,tempfile
V=Path(__file__).resolve().parent;R=V.parent;D=R/'reproducibility'
sys.path.insert(0,str(D))
import review
PIN='97f513e05b0a472b990560408894d6b2159ef4fcfa2fa51fe47c006b1d2f8088'
ALLOWED={'README.md','audit/engine.md','src/engine6.py','src/anchor6.py','src/physical6.py',
         'reproducibility/README.md','reproducibility/rebuild.py','tests/test_planning6.py','tests/test_engine6.py'}
def seal(expected):
    if not __debug__:raise ValueError('do not run with -O')
    base=V/'manifest60.csv';mf=D/'manifest.csv'
    assert review.sha(base)==PIN and review.sha(mf)==expected
    before={x['path']:x for x in review.rows(base)}
    files=review.inventory();assert len(before)==139 and set(before)<=files.keys()
    roles=review.rows(V/'acceptance.csv');assert len(roles)==17 and all(x['status']=='DONE' for x in roles)
    for r in roles:
        for e in r['evidence'].split('|'):
            p=(V/e).resolve();assert p.is_relative_to(R) and p.is_file() and p.stat().st_size>0,p
    assert review.sha(R/'test.txt')==review.read(V/'baseline.json')['test_sha256']
    actual=[];changes=set();record={x['path']:x for x in review.rows(V/'changes.csv')}
    for k,f in sorted(files.items()):
        assert not f.is_symlink() and f.resolve().is_relative_to(R)
        sha=review.sha(f)
        if k in before:
            if sha!=before[k]['sha256']:
                changes.add(k)
                assert k in ALLOWED and record[k]['sha256_new']==sha and record[k]['sha256_old']==before[k]['sha256'],k
        elif k!='test.txt':
            assert k.startswith('revision_6_1/') and f.suffix in {'.md','.py','.csv','.json','.jsonl','.png','.log'},k
        actual.append(dict(path=k,bytes=str(f.stat().st_size),sha256=sha))
    assert changes==ALLOWED
    for r in review.rows(V/'compare.csv'):assert review.sha(V/r['path'])==r['first_sha256']==r['repeat_sha256']
    cache=R/'.runtime';cache.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8-sig',newline='',suffix='.csv',dir=cache,delete=False)as out:
        candidate=Path(out.name)
        w=csv.DictWriter(out,fieldnames=['path','bytes','sha256'],lineterminator='\n')
        w.writeheader();w.writerows(actual);out.flush();os.fsync(out.fileno())
    assert review.rows(candidate)==actual and review.sha(mf)==expected and set(review.inventory())==set(files)
    for r in actual:assert review.sha(files[r['path']])==r['sha256']
    os.replace(candidate,mf)
    print('sealed',len(actual),'changed',len(changes),'added',len(actual)-len(before),'sha256',review.sha(mf))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--expected-current',default=PIN)
    seal(parser.parse_args().expected_current)
