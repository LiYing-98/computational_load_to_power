"""Post-run source and published cache integrity check, standard library only."""
import sys,json,csv,hashlib,datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from review import sha,rows,read,R
def main():
    if not __debug__:raise RuntimeError('assertions required')
    src=rows(R/'audit/sources.csv')
    files={}
    for record in src+rows(R/'audit/cache_before.csv'):
        k=record['path']
        p=(R.parents[1]/k).resolve()
        assert p.is_relative_to(R.parents[1])and not p.is_relative_to(R)
        if k not in files:files[k]=sha(p)
        assert files[k]==record['sha256'],k
    a=read(R/'audit/frozen_after.json')
    b=read(R/'audit/frozen_before.json')
    assert not a['changes']and a['protocol_match']and a['git_unchanged']and a['baseline_digest']==b['baseline_digest']
    raw=rows(R/'audit/raw_inputs.csv')
    assert all(files[x['path']]==x['sha256'] for x in raw)
    cache=[r for r in raw if '/.runtime/'in r['path']]
    assert len(cache)==124
    print(json.dumps(dict(status='PASS',postcheck_time=datetime.datetime.now().astimezone().isoformat(),declared=len(src),
      raw_used=len(cache),all_bytes_checked=len(files),changes=0,baseline_files=a['count'],git_unchanged=a['git_unchanged'],protocol_match=a['protocol_match'])))
if __name__=='__main__':main()
