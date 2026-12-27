"""Offline audit of NLR 301. Only filtered monthly traces stay in the private cache."""
from __future__ import annotations
import collections
import concurrent.futures
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import statistics
import sys
import zipfile

from base import B,O,load,table,rows

ROOT=B/'.runtime/eagle'
SRC=O/'.runtime/sources'
HOSTS=('r103u17','r103u21','r104u29','r105u09','r105u15')
CHUNK=4*1024*1024
MONTHS=(b'2022-09-',b'2022-10-',b'2022-11-')
CHANNELS={b'gpu0_power_usage_report':'0',b'gpu1_power_usage_report':'1'}


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def filtered(path):
    meta=load(path.with_suffix('.json'))
    host=meta['host']
    typ=meta['source']
    assert path.stem==typ+'_'+host and host in HOSTS
    assert digest(path)==meta['sha256'] and path.stat().st_size==meta['size']
    cache=path.with_suffix('.sel.csv')
    marker=cache.with_suffix('.index.json')
    if marker.exists():
        info=load(marker)
        if (info['version']==1 and info['archive']==meta['sha256'] and
            cache.exists() and info['filtered']==digest(cache)):
            return info
    target=cache.with_suffix('.part')
    count=collections.Counter()
    with zipfile.ZipFile(path) as z,target.open('w',encoding='ascii',newline='') as dest:
        [name]=z.namelist()
        assert name=='esif.hpc.eagle.'+typ+'.gpu.sixnodes_'+host+'.csv'
        writer=csv.writer(dest,lineterminator='\n')
        writer.writerow(['z','channel','W'])
        with z.open(name) as f:
            assert f.readline().strip()==(b'__time,dv,vl' if typ=='ilo-power' else b'__time,dv,mt,vl')
            carry=b''
            while chunk:=f.read(CHUNK):
                data,_,carry=(carry+chunk).rpartition(b'\n')
                if not any(m in data for m in MONTHS):
                    continue
                for ln in data.splitlines():
                    if not ln.startswith(MONTHS):
                        continue
                    if typ=='ganglia':
                        if b'_power_usage_report,' not in ln:
                            continue
                        t,h,metric,w=ln.split(b',')
                        if metric not in CHANNELS:
                            continue
                        ch=CHANNELS[metric]
                    else:
                        t,h,w=ln.split(b',')
                        ch='N'
                    assert h==host.encode() and t.endswith(b'Z') and math.isfinite(float(w))
                    writer.writerow([t.decode(),ch,w.decode()])
                    count[t[:7].decode()+'.'+ch]+=1
            assert not carry.strip()
    target.replace(cache)
    info=dict(host=host,source=typ,archive=meta['sha256'],bytes=meta['size'],version=1,
              filtered=digest(cache),selected=dict(count),url=meta['url'])
    marker.write_text(json.dumps(info,indent=2),encoding='utf-8')
    print(host,typ,sum(count.values()),flush=True)
    return info


def extract():
    archives=[ROOT/(s+'_'+h+'.zip') for h in HOSTS for s in ('ilo-power','ganglia')]
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        meta=list(pool.map(filtered,archives))
    table('audit/eagle_verify_sources.csv',[
        dict(host=m['host'],source=m['source'],url=m['url'],archive_sha256=m['archive'],
             archive_bytes=m['bytes'],selection_sha256=m['filtered'],n_selected=sum(m['selected'].values()),
             monthly_rows=json.dumps(m['selected'],sort_keys=True)) for m in meta])
    return meta


def sec(z):
    t=dt.datetime.fromisoformat(z)
    assert t.utcoffset()==dt.timedelta(0) and t.microsecond==0
    return int(t.timestamp())


def reference(name):
    with (SRC/(name+'.csv')).open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.reader(f)
        assert next(reader)==['job','host','utc','channel','W']
        yield from reader


def _mapped(h,ch,vals):
    typ='ilo-power' if ch=='N' else 'ganglia'
    path=ROOT/(typ+'_'+h+'.sel.csv')
    stream={}
    conflict=set()
    duplicates=0
    with path.open(encoding='ascii',newline='') as f:
        reader=csv.reader(f)
        assert next(reader)==['z','channel','W']
        for z,k,w in reader:
            if k!=ch:
                continue
            i=sec(z)
            v=float(w)
            if i in stream:
                duplicates+=1
                if stream[i]!=v:
                    conflict.add(i)
            stream[i]=v
    boundary=sec('2022-11-06T08:00:00Z')
    for method in ('as_Z','Denver_local'):
        diffs=[]
        covered=set()
        stamps=set()
        matches=set()
        jobs=set()
        shifts=collections.Counter()
        contested=0
        for job,i,w in vals:
            jobs.add(job)
            stamps.add(i)
            shift=(6 if i<boundary else 7) if method=='Denver_local' else 0
            shifts[shift]+=1
            # Given target UTC, subtract the Denver offset to test a local-clock reading.
            raw=i-3600*shift
            if method=='Denver_local' and boundary-3600<=i<boundary+3600:
                contested+=1
                continue
            if raw in conflict:
                contested+=1
            elif raw in stream:
                covered.add(i)
                diff=stream[raw]-w
                diffs.append(diff)
                if diff==0:
                    matches.add(job)
        yield dict(host=h,channel=ch,reference='BT1' if ch=='N' else '295',mapping=method,
                   selection_unique_t=len(stream),duplicate_301_rows=duplicates,conflict_301_t=len(conflict),
                   ref_jobs=len(jobs),ref_rows=len(vals),ref_unique_t=len(stamps),
                   shift_0_rows=shifts[0],shift_6_rows=shifts[6],shift_7_rows=shifts[7],ambiguous=contested,
                   matched_t=len(covered),matched_rows=len(diffs),unmatched_rows=len(vals)-len(diffs),
                   same_value_rows=diffs.count(0),different_rows=len(diffs)-diffs.count(0),
                   jobs_any_equal=len(matches),bias_W=statistics.fmean(diffs) if diffs else None,
                   MAE_W=statistics.fmean(map(abs,diffs)) if diffs else None,
                   max_abs_W=max(map(abs,diffs),default=None))


def align():
    selected=collections.defaultdict(list)
    files=[]
    for name in ('eg_n','eg_g'):
        seen=set()
        hosts=set()
        counter=0
        chosen=0
        for job,h,z,ch,w in reference(name):
            assert ch in (('N',) if name=='eg_n' else ('0','1'))
            hosts.add(h)
            seen.add(job)
            counter+=1
            if h in HOSTS:
                selected[h,ch].append((job,sec(z),float(w)))
                chosen+=1
        files.append(dict(file=name+'.csv',sha256=digest(SRC/(name+'.csv')),jobs=len(seen),
                          hosts=len(hosts),rows=counter,chosen_rows=chosen))
    table('audit/eagle_verify_inputs.csv',files)
    matches=[r for host in HOSTS for ch in ('N','0','1') for r in _mapped(host,ch,selected[host,ch])]
    table('audit/eagle_verify_clock.csv',matches)
    totals=[]
    for scope in ('BT1','295'):
        for clock in ('as_Z','Denver_local'):
            subset=[m for m in matches if m['reference']==scope and m['mapping']==clock]
            s={k:sum(m[k] for m in subset) for k in
               ('ref_jobs','ref_rows','ref_unique_t','matched_rows','matched_t','same_value_rows',
                'different_rows','ambiguous','shift_6_rows','shift_7_rows')}
            # Distinct parent jobs must be pooled before counting dual GPU channels.
            s['ref_jobs']=len({job for (h,ch),items in selected.items()
                               if (ch=='N')==(scope=='BT1') for job,t,v in items})
            for metric in ('bias_W','MAE_W'):
                s[metric]=math.fsum(m['matched_rows']*(m[metric] or 0) for m in subset)/s['matched_rows']
            totals.append(dict(reference=scope,mapping=clock,**s))
            print(scope,clock,s,flush=True)
    table('audit/eagle_verify_clock_total.csv',totals)
    return matches


US=1_000_000
WIN=900*US
QUALIFY=855*US


def micros(stamp):
    t=dt.datetime.fromisoformat(stamp)
    assert t.utcoffset()==dt.timedelta(0)
    return int(t.timestamp())*US+t.microsecond


def candidates(path):
    jobs={r['job']:r for r in rows(path) if r['ok']=='1'}
    chosen=collections.defaultdict(list)
    with (SRC/'bt_join.csv').open('r',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['is_gpu']!='1' or r['overlap_other_bt_runs']!='0':
                continue
            j=r['slurm_job_id']
            p=jobs.get(j)
            if not p or p['host']!=r['host_name']:
                continue
            a,b=micros(r['start_utc']),micros(r['end_utc'])
            if micros(p['start_utc'])<=a<b<=micros(p['end_utc']):
                chosen[j].append((a,b,int(r['row_id'])))
    return jobs,chosen


def batched(name):
    last=-1
    for j,group in itertools.groupby(reference(name),key=lambda row:int(row[0])):
        assert j>last
        yield str(j),list(group)
        last=j


def prefixes(job,ref,counts):
    """Independent array per integer second. Prefixes preserve fractional run edges exactly."""
    import numpy as np
    t0,t1=sec(job['start_utc']),sec(job['end_utc'])
    series=[{} for _ in range(3)]
    assert t1>t0
    for j,h,z,ch,w in ref:
        i=sec(z)-t0
        val=float(w)
        assert h==job['host'] and j==job['job'] and 0<=i<t1-t0 and math.isfinite(val)
        assert val.is_integer()
        stream=series[{'N':0,'0':1,'1':2}[ch]]
        if i in stream:
            counts['duplicates']+=1
            if stream[i]!=val and stream[i] is not None:
                stream[i]=None
                counts['conflicts']+=1
        else:
            stream[i]=int(val)
    trace=np.full((3,t1-t0),np.nan)
    for k,stream in enumerate(series):
        times=sorted(stream)
        for a,b in zip(times,times[1:]):
            if stream[a] is not None and b-a<=120:
                trace[k,a:b]=stream[a]
    valid=np.isfinite(trace).all(axis=0)
    trace[:,~valid]=0
    values=np.stack([valid,trace[0],trace[1]+trace[2]]).astype(np.int64)
    cumulative=np.zeros((3,t1+1-t0),dtype=np.int64)
    np.cumsum(values,axis=1,out=cumulative[:,1:])
    def point(t):
        seconds,extra=divmod(t-t0*US,US)
        total=cumulative[:,seconds]*US
        return total+values[:,seconds]*extra if extra else total
    return point


def recompute(jobs_file):
    jobs,selected=candidates(jobs_file)
    counts=collections.Counter(duplicates=0,conflicts=0)
    run_s={}
    windows={}
    first=None
    parents=set()
    hosts=set()
    eligible=set()
    gpu=iter(batched('eg_g'))
    jg,g=next(gpu)
    for j,n in batched('eg_n'):
        if j!=jg:
            assert j not in selected
            continue
        if j in selected:
            p=jobs[j]
            at=prefixes(p,itertools.chain(n,g),counts)
            for start,end,rid in selected[j]:
                assert rid not in run_s
                run_s[rid]=int((at(end)-at(start))[0])
                for i in range((end-start)//WIN):
                    a=start+i*WIN
                    duration,n_ws,g_ws=map(int,at(a+WIN)-at(a))
                    counts['full']+=1
                    if duration<QUALIFY:
                        continue
                    eligible.add(rid)
                    parents.add(j)
                    hosts.add(p['host'])
                    obs=(duration/US,n_ws/duration,g_ws/duration,(n_ws-g_ws)/duration)
                    windows[rid,i]=obs
                    if first is None or (start,rid,i)<first[:3]:
                        first=(start,rid,i,*obs)
        jg,g=next(gpu,(None,None))
    assert jg is None and len(run_s)==sum(map(len,selected.values()))
    counts.update(candidates=len(run_s),candidate_jobs=len(selected),
                  candidate_hosts=len({jobs[j]['host'] for j in selected}),valid_runs=sum(x>0 for x in run_s.values()),
                  eligible_runs=len(eligible),eligible_jobs=len(parents),eligible_hosts=len(hosts),
                  eligible_windows=len(windows),all_valid_s=sum(run_s.values())/US)
    print(dict(counts),first,flush=True)
    return counts,first,run_s,windows


def compare(rebuild):
    counts,first,run_s,windows=rebuild
    root=O/'results/diagnostic'
    primary={int(v['row_id']):float(v['valid_s']) for v in rows(root/'runs.csv')}
    q={}
    for v in rows(root/'q900.csv'):
        if v['covered'].lower() in ('true','1'):
            assert float(v['duration_s'])==900 and float(v['valid_s'])>=855
            k=int(v['row_id']),int(v['i'])
            assert k not in q
            q[k]=tuple(float(v[c]) for c in ('valid_s','N_W','G_W','B_W'))
    assert run_s.keys()==primary.keys() and windows.keys()==q.keys()
    _,rid,i,*vals=first
    records=[]
    def verify(metric,reference,observed,tolerance):
        diff=abs(observed-reference)
        records.append(dict(metric=metric,independent=reference,primary=observed,
                            delta_abs=diff,tolerance=tolerance,status='PASS' if diff<=tolerance else 'FAIL'))
    verify('candidate_runs',counts['candidates'],len(primary),0)
    verify('eligible_900s',counts['eligible_windows'],len(q),0)
    verify('eligible_runs',counts['eligible_runs'],len({k[0] for k in q}),0)
    verify('valid_all_s',counts['all_valid_s'],math.fsum(primary.values()),1e-5)
    verify('max_run_delta_s',0,max(abs(t/US-primary[k]) for k,t in run_s.items()),1e-6)
    for col,label in enumerate(('valid_s','N_W','G_W','B_W')):
        verify(f'row_{rid}_i_{i}_{label}',vals[col],q[rid,i][col],1e-6)
        verify('max_window_delta_'+label,0,max(abs(rec[col]-q[k][col]) for k,rec in windows.items()),1e-6)
    table('audit/eagle_verify_windows.csv',records)
    table('audit/eagle_verify_counts.csv',[dict(scope='all_candidates',**counts,first_row=rid,first_i=i)])
    assert all(r['status']=='PASS' for r in records)


if __name__=='__main__':
    action=sys.argv[1] if len(sys.argv)>1 else 'all'
    assert action in ('extract','align','probe','compare','all')
    if action in ('extract','align','all'):
        extract()
    if action in ('align','all'):
        align()
    if action in ('compare','probe','all'):
        data=recompute(O/'audit/sources/jobs.csv')
        if action!='probe':
            compare(data)
