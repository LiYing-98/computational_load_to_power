"""Read-only checks of the public revision. Run with python -B review.py."""
from pathlib import Path
import csv, hashlib, json, math, collections
D=Path(__file__).resolve().parent
def rows(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def near(a,b):
    assert math.isclose(float(a),float(b),rel_tol=1e-12,abs_tol=1e-9),(a,b)
def main():
    if not __debug__: raise RuntimeError('Enable assertions')
    manifest=rows('PUBLIC_MANIFEST.csv')
    ref={r['path']:r for r in manifest}
    assert len(ref)==len(manifest)
    for name,r in ref.items():
        f=(D/name).resolve()
        assert f.is_relative_to(D)
        data=f.read_bytes()
        assert len(data)==int(r['bytes']) and hashlib.sha256(data).hexdigest()==r['sha256'],name
    local=rows('reproducibility/files.csv')
    assert len(local)==134 and sum(bool(x['local_sha256']) for x in manifest)==135
    for r in local:
        m=ref[r['path']]
        assert m['local_sha256']==r['sha256'] and m['local_bytes']==r['bytes']
    assert ref['reproducibility/files.csv']['sha256']=='03e5ce52578af7f1ccd6b0e5d3c58ec534c05be0e619a847672429f09d57659e'
    for r in rows('reproducibility/replay.csv'):
        assert r['outcome']=='PASS' and ref[r['file']]['local_sha256']==r['reference_sha256']
    reg=rows('tests/regression.csv')
    assert len(reg)==173 and all(z['status']=='PASS' for z in reg)
    assert {z['case_id'] for z in reg if z['suite']=='scope' and z['baseline']!=z['revised']}=={'S03','S09','S10','S16','D01','D02'}
    assert len(rows('audit/platform/folds.csv'))==368
    assert any(z['id']=='T06' and z['status']=='BLOCKED' for z in rows('audit/unresolved.csv'))
    win=rows('results/windows.csv')
    by=collections.defaultdict(dict)
    for r in win:
        k=(r['scheme'],r['view'],r['run_id'],r['start_s'])
        assert r['policy'] not in by[k]
        by[k][r['policy']]=r
        s,h=float(r['valid_s']),float(r['used_head_s'])
        assert 0<=h<=min(s,300)
        x=float(r['run_W'])
        if r['head_W']: x=(x*(s-h)+h*float(r['head_W']))/s
        near(x,r['predicted_W'])
        near(x-float(r['observed_W']),r['error_W'])
    for group in by.values():
        assert set(group)=={'C1','C3B300','LoRA_only'}
        for k in ('fold','business','support_sha256','valid_s','end_s','node_count','observed_W'):
            assert len({r[k] for r in group.values()})==1
        a=group['LoRA_only']
        b=group['C3B300' if a['business']=='LoRA' else 'C1']
        for k in ('requested','executed','params_id','branch','predicted_W'): assert a[k]==b[k]
    metrics=rows('results/metrics.csv')
    assert len(win)==3750 and len(metrics)==108
    seen=set()
    for r in metrics:
        key=tuple(r[f] for f in ('scheme','view','policy','business','period'))
        assert key not in seen
        seen.add(key)
        jobs=collections.defaultdict(list)
        for z in win:
            if (z['scheme'],z['view'],z['policy'])!=key[:3] or key[3] not in ('ALL',z['business']): continue
            if key[4] not in ('q15','first' if float(z['start_s'])==0 else 'later'): continue
            jobs[z['run_id']].append((float(z['valid_s']),int(z['node_count']),float(z['error_W'])))
        allrows=[q for sub in jobs.values() for q in sub]
        def jobavg(fn):
            return math.fsum(math.fsum(fn(e)*s for s,n,e in a)/math.fsum(s for s,n,e in a) for a in jobs.values())/len(jobs)
        def weighted(fn):
            return math.fsum(fn(s,n,e) for s,n,e in allrows)
        s=weighted(lambda s,n,e:s)
        ns=weighted(lambda s,n,e:n*s)
        abs_j=weighted(lambda s,n,e:n*s*abs(e))
        assert len(jobs)==int(r['jobs']) and len(allrows)==int(r['windows'])
        near(s,r['valid_s']);near(ns/3600,r['node_h'])
        near(jobavg(abs),r['MAE_job_W']);near(jobavg(float),r['bias_job_W'])
        near(weighted(lambda s,n,e:s*abs(e))/s,r['MAE_time_W']);near(abs_j/ns,r['MAE_node_time_W'])
        near(weighted(lambda s,n,e:n*s*e)/3600000,r['net_group_kWh']);near(abs_j/3600000,r['abs_group_kWh'])
    print(json.dumps(dict(status='PASS',files_including_manifest=len(manifest)+1,original_deliverables=len(local)+1,regression_records=len(reg),window_rows=len(win),metrics=len(metrics),T06='BLOCKED')))
if __name__=='__main__': main()
