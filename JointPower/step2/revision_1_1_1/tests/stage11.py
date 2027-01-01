"""Run before the summary and stage writes. Always recompute from primary evidence."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from semantic import *
import corecheck
G=A/'gate11.json'
def gate(record,partial):
    # Ordering is intentional. On a CPU contradiction give the responsible field, not an indirect hash failure.
    window_test('summary',N/'results/C/compat750/summary.json')
    need((D/'user_cases.json').is_file(),'missing audit/core/user_cases.json')
    core=corecheck.fourway()
    need(exact(read(D/'check.json'),core),'core.check stale aggregate')
    stable111.require_bytes(D/'check.json',stable111.encode(core))
    sec=read(D/'change3.json')['segments']
    need([(e['training']['row']['job_id'],e['training']['age_s'],e['overlap_s']) for e in sec]==[('C1',108076,1),('C2',0,2)],'C query change3 owner/age')
    d=N/'results/C/compat750'
    need(read(A/'core/order.json')['cache_hit'] is False,'cache order')
    need(read(A/'state/proof.json')['interior']==dict(age=108076,window_s=76,phase_us=1000000),'state checkpoint interior')
    z=read(A/'partial_windows.json')['cases']
    need(z['unknown_count']['hour']['it_kWh'] is None and z['unknown_count']['hour']['it_valid_s']==0,'partial unknown was completed')
    need(critical('J03',A/'choices/check.json')>0,'choices')
    s=read(N/'results/A/compat750/summary.json')
    close(s['center_kWh'],135018525.84682357,'A annual center',1e-6)
    need(s['quarters']==35040 and s['cooling_satisfied'] is True and s['unmet_s']==0,'A annual cooling')
    p=read(P/'previous.json.gz')
    counts={};ids=set();hashes={}
    for name,source in [('biz','biz/binding.json'),('host','host/check.json'),('core','core/check.json')]:
        path=A/source
        rows0=read(path)['cases']
        need(type(rows0) is list and rows0,name+' empty case table')
        for case in rows0:
            i=case['criterion']+'/'+name+'.'+case['id']
            need(i not in ids,'duplicate '+i)
            checked(i,case,p[i]);ids.add(i)
        counts[name]=len(rows0);hashes[source]=sha(path)
    target={i for i in p if '/core.' in i or '/host.' in i or ('/biz.' in i and str(p[i]['entry']).endswith('biz_binding.py'))}
    need(ids==target,'missing stage IDs '+str(sorted(ids^target)[:4]))
    now=dict(scope='upstream observations only',cases=len(ids),counts=counts,negative=sum(p[i]['negative'] for i in ids),digests=hashes,plan=H)
    if G.exists():
        need(exact(read(G),now),'stage aggregate counts or evidence drift')
        stable111.require_bytes(G,stable111.encode(now))
    else:need(partial and record,'missing stage summary')
    if partial and record:stable111.save_text(G,json.dumps(now,ensure_ascii=False,indent=1),'utf8')
    return now
