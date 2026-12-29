"""Compare independent runs again, including raw receipts, without loading models."""
from pathlib import Path
import sys,argparse,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory import N,js,rows,table,sha,local,write,files
def compare(repeat,out):
    repeat=repeat.resolve()
    out=local(out)
    out.mkdir(parents=True,exist_ok=False)
    tested=[]
    def test(p,removed=None):
        key=p.relative_to(N)
        q=repeat/key
        exact=sha(p)==sha(q)
        ok=exact
        if removed:
            def load(f):
                objects=rows(f) if f.suffix=='.csv' else [js(f)]
                return [{k:v for k,v in obj.items() if k not in removed} for obj in objects]
            ok=load(p)==load(q)
        tested.append(dict(file=key.as_posix(),byte_identical=exact,ignored='|'.join(removed or ()),match=ok))
    for k in ['legacy','new_A','new_B']:
        base=N/'results'/k
        for p in files(base):
            if p.name=='command.json':continue
            removed={'integration.json':['process_id'],'runs.csv':['process_id','elapsed_s']}.get(p.name)
            test(p,removed)
    for p in files(N/'cases'):test(p)
    for p in files(N/'evidence/probes'):
        if p.suffix in ['.csv','.jsonl']:test(p)
    for name in ['scenario_changes','scenarios','inference_changes','method_coverage','mixed_probe_links','layer_coverage','windows_15min_changes','hourly_changes','segments_changes']:
        test(N/'evidence/reconciliation'/(name+'.csv'))
    for name in ['summary.json','entry_checks.csv','calls/scientific/effective_load.csv']:
        test(N/'evidence/entry'/name)
    for name in ['before.csv','after.csv','registered.csv','git_comparison.csv']:test(N/'evidence/upstream'/name)
    for folder in (N,repeat):
        a=js(folder/'evidence/acceptance.json')
        assert a['status']=='PASS' and len(a['gates'])==5 and set(a['gates'].values())=={'PASS'}
    steps=js(repeat/'evidence/steps.json')
    assert all(v==0 for v in steps.values()) and len(steps)>=13
    table(out/'repeat.csv',tested)
    summary=dict(status='PASS' if all(r['match'] for r in tested) else 'FAIL',count=len(tested),
                exact=sum(r['byte_identical'] for r in tested),mismatches=[r['file'] for r in tested if not r['match']],
                comparison=repeat.relative_to(N).as_posix(),stages=steps)
    print(summary)
    write(out/'summary.json',summary)
    return int(summary['status']!='PASS')
if __name__=='__main__':
    assert __debug__
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repeat',type=Path,default=N/'results/verification_01')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    raise SystemExit(compare(a.repeat,a.out))
