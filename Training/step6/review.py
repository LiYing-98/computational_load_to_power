"""Verify the public Step6 subset offline. Run with Python 3.10+ and assertions enabled."""
import csv, hashlib, json, statistics
from decimal import Decimal as D
from pathlib import Path
root=Path(__file__).resolve().parent
def rows(p):
    with (root/p).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def obj(p):
    return json.loads((root/p).read_bytes())
def sha(data):
    return hashlib.sha256(data).hexdigest()
def verify():
    if not __debug__:
        raise ValueError('Assertions required, do not use -O')
    original='reproducibility/files.csv'
    raw=list(rows(original))
    sources={r['path']:r['sha256'] for r in raw}
    sources[original]=sha((root/original).read_bytes())
    assert len(sources)==202 and sources[original]=='62f414c40f70c008df61d344dc1b89e2ff7d7f80db6661895f69edad4f46d2f4'
    listing=list(rows('PUBLIC_MANIFEST.csv'))
    assert len(listing)==204 and {r['path'] for r in listing}==set(sources)|{'GITHUB_REVIEW_GUIDE.md','review.py'}
    for r in listing:
        name=r['path']
        p=(root/name).resolve()
        assert p.is_relative_to(root) and p.is_file(),name
        b=p.read_bytes()
        assert len(b)==int(r['bytes']) and sha(b)==r['sha256'],name
        assert sources.get(name,'')==r['local_sha256'],name
        if r['kind']=='original':
            assert sources[name]==r['sha256'],name
        elif r['kind']=='public_alias':
            assert name in ['reproducibility/'+k+'.json' for k in ['acceptance','run','preflight']]
            json.loads(b)
        elif r['kind']=='review_navigation':
            assert name=='README.md' and sha(b[-int(r['local_bytes']):])==sources[name]
        else:
            assert name in {'GITHUB_REVIEW_GUIDE.md','review.py'}
    replay=list(rows('reproducibility/replay.csv'))
    assert len(replay)==152 and all(r['status']=='PASS' and (r['artifact'] in {'audit/begin.json','audit/end.json'} or r['hash_or_difference']==sources[r['artifact']]) for r in replay)
    tasks={r['task']:r['status'] for r in rows('audit/acceptance.csv')}
    assert tasks==obj('reproducibility/acceptance.json')['tasks']
    assert {k for k,v in tasks.items() if v=='BLOCKED'}=={'T04','T05','T06'}
    disabled=list(rows('registry/parameters.csv'))
    assert len(disabled)==15 and all(not r['value'] and r['status']=='disabled' for r in disabled)
    for f in ('results/windows.csv','results/metrics.csv','results/predictions.csv','audit/splits.csv'):
        assert not list(rows(f))
    data=list(rows('results/published.csv'))
    assert len(data)==23
    for r in data:
        g=sum(map(D,r['gpu_values_or_total'].split('|')))
        b=D(r['source_N_W'])-g
        assert g==D(r['G_total_W']) and b==D(r['B_mean_gap_W'])
        if r['source_C_W']:
            assert b-D(r['source_C_W'])==D(r['R_mean_gap_W'])
    estimates=list(rows('results/means/loo.csv'))
    assert len(estimates)==64
    for r in estimates:
        group=[D(v['B_mean_gap_W']) for v in data if v['group']==r['group'] and v['condition']!=r['condition'] and (v['host']==r['host'])==(r['regime']=='same_host')]
        calc=statistics.mean if r['model']=='mean' else statistics.median
        assert len(group)==int(r['n']) and abs(calc(group)-D(r['prediction_W']))<D('1e-8')
    supported=negative=0
    for r in rows('results/diagnostic/q900.csv'):
        ok=float(r['duration_s'])==900 and float(r['valid_s'])>=855
        assert str(ok)==r['covered']
        if ok:
            supported+=1
            negative+=float(r['B_W'])<0
    assert (supported,negative)==(39441,36)
    delta=[];neg=[0,0];seen=set()
    for r in rows('results/diagnostic/alternative.csv'):
        key=(r['row_id'],r['i'])
        assert key not in seen
        seen.add(key)
        a,b=map(float,(r['B_W'],r['B_W_Z']))
        assert abs(b-a-float(r['change_W']))<1e-7
        neg[0]+=a<0;neg[1]+=b<0
        delta.append(abs(b-a))
    mean=statistics.mean(delta);p95=statistics.quantiles(delta,n=100,method='inclusive')[94]
    assert len(delta)==34599 and neg==[35,0]
    ref=next(rows('results/diagnostic/clock_test.csv'))
    for k,x in [('mean_abs_W',mean),('p95_abs_W',p95),('max_abs_W',max(delta))]:
        assert abs(float(ref[k])-x)<1e-7
    annual=obj('tests/annual/summary.json')
    assert [annual[k] for k in ('before','after','comparisons','regression','order','changed_responses')]==[4,8,6,173,320,0]
    assert annual['omission_detected'] and annual['cli_passed'] and annual['unchanged_original']
    cases=obj('tests/interfaces.json')
    assert cases['differences']==0 and cases['synthetic_cases']==14
    print(json.dumps(dict(status='PASS',public_files=len(listing)+1,local_artifacts=len(sources),synthetic_cases=14,
         annual_passed=8,diagnostic_quarters=supported,paired_quarters=len(delta),negative=neg,
         mean_abs_change_W=mean,p95_abs_change_W=p95,formal_windows=0,new_parameters=0,tasks=tasks),indent=2))
if __name__=='__main__':
    verify()
