"""Offline integrity and published-table checks. Run with Python 3.12, assertions enabled."""
from pathlib import Path
import hashlib, json, csv, math, statistics
from collections import Counter
B = Path(__file__).resolve().parent

def rows(name):
    with (B/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def doc(name):
    return json.loads((B/name).read_bytes())

def manifest(name):
    t = rows(name)
    names = {v['path'] for v in t}
    assert len(names)==len(t)
    for v in t:
        p = (B/v['path']).resolve()
        assert p.is_relative_to(B) and p.is_file()
        d = p.read_bytes()
        assert len(d)==int(v['bytes']) and hashlib.sha256(d).hexdigest()==v['sha256'],v['path']
    return names

def verify():
    a = manifest('reproducibility/files.csv')
    b = manifest('PUBLIC_MANIFEST.csv')
    assert len(a)==218 and b==a|{'reproducibility/files.csv','GITHUB_REVIEW_GUIDE.md','review.py'}
    states = {v['task']:v['status'] for v in rows('audit/acceptance.csv')}
    assert states=={'R0'+str(i):('BLOCKED' if i in (3,4) else 'PASS') for i in range(7)}
    assert Counter(v['status'] for v in rows('audit/rechecks.csv'))=={'PASS':94}
    for mode,x,y in [('before',5,8),('after',10,18)]:
        for suite,n in [('hours',x),('interfaces',y)]:
            t=doc(f'tests/{mode}/{suite}.json')
            assert t['passed']==sum(v['status']=='PASS' for v in t['cases'])==n
    assert doc('tests/planning_check.json')['stdout']['checks']==9
    assert doc('tests/planning_check.json')['stdout']['status']=='PASS'
    q=rows('results/eagle/paired900.csv')
    d={(v['row_id'],int(v['i'])):float(v['Z'])-float(v['L']) for v in q}
    assert len(d)==len(q)==34599 and len(set(v['job'] for v in q))==288
    neg=[sum(float(v[k])<0 for v in q) for k in ('L','Z')]
    assert neg==[35,0]
    h={ (r,i//4):statistics.fmean(d[r,i+k] for k in range(4))
        for r,i in d if i%4==0 and all((r,i+k) in d for k in range(4)) }
    hourly=rows('results/eagle/paired3600.csv')
    assert len(h)==len(hourly)==4938
    for v in hourly:
        assert abs(h[v['row_id'],int(v['i'])]-float(v['delta']))<1e-7
    mae=statistics.fmean(map(abs,d.values()))
    assert abs(mae-22.6754597264)<1e-7
    same=rows('results/eagle/same_time.csv')
    for rec in same:
        if rec['scope'] in ('hour_q','full_h'):
            assert abs(float(rec['net_kWh'])-math.fsum(h.values())/1000)<1e-7
    values=rows('results/papers/levels.csv')
    llm=[float(v['N'])-float(v['G']) for v in values if v['state']=='LLM_QLoRA']
    assert len(values)==23 and len(llm)==10 and (max(llm)-min(llm))/2==584
    t=doc('results/measurement/coverage.json')
    assert t['matched_N_job_q']==t['matched_N_host_q']==0
    c=rows('results/candidates.csv')
    assert len(c)==21 and all(v['approved']=='false' and not v['value'] for v in c)
    print(json.dumps(dict(status='PASS',original_files=len(a)+1,public_files=len(b)+1,task_status=states,
        quarters=len(q),negative=neg,hours=len(h),mean_abs_change_W=mae,LLM_B_lower_bound_W=584,
        host_quarters_with_N=t['matched_N_host_q'],new_approved_values=0),ensure_ascii=False))
if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions.')
    verify()
