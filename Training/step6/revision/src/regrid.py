"""Read-only R03 audit from per-job meter rows. Independent interval merge and integer integration."""
from __future__ import annotations
import collections
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
from zoneinfo import ZoneInfo

B=Path(__file__).resolve().parents[1]
O=Path(os.environ.get('REVR_OUT',B)).resolve()
P=B/'.runtime/fixed/Training/step6'
D=B.parent/'.runtime/sources'
assert __debug__ and (O==B or O.is_relative_to(B/'.runtime'))
US=10**6
WIN=900*US
EPOCH=dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)
DEN=ZoneInfo('America/Denver')


def stamp(z):
    t=dt.datetime.fromisoformat(z)-EPOCH
    return (t.days*86400+t.seconds)*US+t.microseconds


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def rows(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def partitions(name,jobs,active,info):
    # Original job-local streams from Step6. No reuse of precomputed valid-second masks.
    p=D/name
    meta=next(r for r in rows(P/'audit/eagle_verify_inputs.csv') if r['file']==name)
    assert sha(p)==meta['sha256']
    count=extras=skipped=0
    seen=set()
    with p.open('r',encoding='utf-8-sig',newline='') as f:
        it=csv.reader(f)
        assert next(it)==['job','host','utc','channel','W']
        for j,items in itertools.groupby(it,key=lambda x:x[0]):
            assert j not in seen
            seen.add(j)
            job=jobs[j]
            start,end=stamp(job['start_utc']),stamp(job['end_utc'])
            by=collections.defaultdict(dict)
            for _,h,z,c,w in items:
                count+=1
                if j not in active:
                    skipped+=1
                    continue
                assert h==job['host'] and z.endswith('Z')
                t=stamp(z)
                assert start<=t<end
                v=int(w)
                if t in by[c]:
                    extras+=1
                    assert by[c][t]==v, 'Conflicting raw record. Stop for adjudication.'
                by[c][t]=v
            if j in active:
                yield j,by
    assert count==int(meta['rows']) and len(seen)==int(meta['jobs'])
    info[name]=dict(sha256=meta['sha256'],rows=count,skipped_unmapped=skipped,
                    same_time_extras=extras,conflicts=0,parents=len(seen))


def hold(values,offset=0):
    """Every interval must have two real readings. Never bridge a >120 s gap."""
    for a,b in itertools.pairwise(sorted(values)):
        if b-a<=120*US:
            yield a+offset,b+offset,values[a]


def merge(left,right,add=False):
    """Intersect two disjoint chronological lists using two moving cursors."""
    l=iter(left)
    r=iter(right)
    a=next(l,None)
    b=next(r,None)
    while a and b:
        lo=max(a[0],b[0])
        hi=min(a[1],b[1])
        if hi>lo:
            yield (lo,hi,a[2]+b[2]) if add else (lo,hi,a[2],b[2])
        x,y=a[1],b[1]
        if x<=y:
            a=next(l,None)
        if y<=x:
            b=next(r,None)


def integrate(schedule,n,g,offset):
    cards=merge(hold(g['0'],offset),hold(g['1'],offset),True)
    shared=merge(hold(n['N']),cards)
    s=next(shared,None)
    for start,stop,key in schedule:
        valid=node=gpu=0
        while s and s[0]<stop:
            u,v,N,G=s
            length=max(0,min(v,stop)-max(start,u))
            valid+=length
            node+=N*length
            gpu+=G*length
            if v>stop:
                break
            s=next(shared,None)
        assert 0<=valid<=stop-start
        yield key,(stop-start,valid,node,gpu)


def rebuild():
    jobs={r['job']:r for r in rows(P/'audit/sources/jobs.csv')}
    runs=collections.defaultdict(list)
    identifiers={}
    reasons=collections.Counter()
    for r in rows(P/'audit/exposure_keys.csv'):
        reasons[r['reason']]+=1
        if r['reason']!='sample_probe':
            continue
        j=r['job']
        p=jobs[j]
        assert p['host']==r['host'] and p['state']==r['state'] and p['ok']=='1'
        a,b=stamp(r['start_utc']),stamp(r['end_utc'])
        assert stamp(p['start_utc'])<=a<b<=stamp(p['end_utc'])
        rid=int(r['row_id'])
        assert rid not in identifiers
        identifiers[rid]=r
        runs[j].append((a,b,rid))
    assert len(identifiers)==15832 and len(runs)==312
    info={}
    L,Z={},{}
    ns=partitions('eg_n.csv',jobs,runs,info)
    gs=partitions('eg_g.csv',jobs,runs,info)
    done=set()
    for (j,n),(other,g) in itertools.zip_longest(ns,gs):
        assert j==other and set(n)=={'N'} and set(g)=={'0','1'}
        done.add(j)
        parents=sorted(runs[j])
        assert all(x[1]<=y[0] for x,y in itertools.pairwise(parents))
        # Both readings already transformed to UTC under L in Step6. Undo only the GPU
        # wall-clock conversion for Z, after checking the offset at each parent boundary.
        offsets={dt.datetime.fromisoformat(jobs[j][s]).astimezone(DEN).utcoffset()
                 for s in ('start_utc','end_utc')}
        assert offsets=={dt.timedelta(hours=-6)}
        offset=int(next(iter(offsets)).total_seconds())*US
        grid=[(t,min(t+WIN,b),(rid,i)) for a,b,rid in parents for i,t in enumerate(range(a,b,WIN))]
        L.update(integrate(grid,n,g,0))
        Z.update(integrate(grid,n,g,offset))
    assert done==set(runs) and L.keys()==Z.keys()
    return L,Z,identifiers,info,reasons


def run():
    L,Z,ids,files,reasons=rebuild()
    full={k for k,(duration,*_) in L.items() if duration==WIN}
    eligible={k for k in full if L[k][1]>=855*US}
    full_l={k for k in eligible if L[k][1]==WIN}
    paired={k for k in full_l if Z[k][1]==WIN}
    def negative(rows,keys):
        return sum(rows[k][2]<rows[k][3] for k in keys)
    d=[]
    for k in sorted(paired):
        assert L[k][2]==Z[k][2]
        d.append((L[k][3]-Z[k][3])/WIN)
    def scope(keys):
        runs={i for i,_ in keys}
        return dict(windows=len(keys),runs=len(runs),parents=len({ids[i]['job'] for i in runs}),
                    hosts=len({ids[i]['host'] for i in runs}),negative_L=negative(L,keys))
    # Open the public tables only after membership, coverage and raw sums are fixed.
    diag=P/'results/diagnostic'
    seen=set()
    worst=collections.defaultdict(float)
    def check(name,actual,expected):
        worst[name]=max(worst[name],abs(actual-float(expected)))
    for r in rows(diag/'q900.csv'):
        key=int(r['row_id']),int(r['i'])
        assert key not in seen
        seen.add(key)
        nominal,t,n,g=L[key]
        assert (key in eligible)==(r['covered']=='True')
        assert nominal==round(float(r['duration_s'])*US) and t==round(float(r['valid_s'])*US)
        if t:
            for name,actual in [('N_W',n/t),('G_W',g/t),('B_W',(n-g)/t),('B_kWh',(n-g)/3.6e12)]:
                check(name,actual,r[name])
        else:
            assert all(not r[c] for c in ('N_W','G_W','B_W','B_kWh'))
    assert seen==set(L)
    seen=set()
    for r in rows(diag/'alternative.csv'):
        k=int(r['row_id']),int(r['i'])
        assert k in paired and k not in seen
        seen.add(k)
        assert all(ids[k[0]][c]==r[c] for c in ('host','job','author_final'))
        n,g=L[k][2:]
        alt=Z[k][3]
        check('paired_L_W',(n-g)/WIN,r['B_W'])
        check('paired_Z_W',(n-alt)/WIN,r['B_W_Z'])
        check('paired_change_W',(g-alt)/WIN,r['change_W'])
    assert seen==paired and max(worst.values())<1e-8
    assert (len(eligible),negative(L,eligible),len(full_l),len(paired),negative(L,paired),negative(Z,paired))==(
        39441,36,39324,34599,35,0)
    report=dict(status='PASS',evidence='conditional diagnostic only',approved=False,
        scope='Fixed parent identity and run eligibility. Reintegrated job-local N, G0, G1 with interval cursors. No collector clock validation.',
        inputs=files,assignment_sha256={p:sha(P/p) for p in ('audit/exposure_keys.csv','audit/sources/jobs.csv')},
        eligibility=reasons,all_windows_including_tails=len(L),zero_support=sum(t[1]==0 for t in L.values()),
        complete_nominal=len(full),excluded_full_under_855s=len(full-eligible),terminal_lt900s=len(L)-len(full),
        L_eligible=scope(eligible),L_full=scope(full_l),paired=dict(**scope(paired),negative_Z=negative(Z,paired),
            signed_Z_minus_L_W=math.fsum(d)/len(d),mean_absolute_W=math.fsum(map(abs,d))/len(d)),
        compared=dict(all_window_keys_match=True,duration_and_support_us_match=True,
                      all_paired_keys_match=True,max_abs_difference=worst))
    out=O/'audit/regrid.json'
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(report))


if __name__=='__main__':
    run()
