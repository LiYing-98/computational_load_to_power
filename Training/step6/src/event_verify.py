"""Eagle wall-clock diagnostic on five 301 hosts only, never used to retime any label."""
from __future__ import annotations
import collections
import bisect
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

from base import B,O,rows,table,load
from eagle_verify import HOSTS,ROOT,CHUNK,MONTHS,digest,sec

AUX=(b'cpu_idle',b'gpu0_temp',b'gpu1_temp',b'gpu0_mem_util',b'gpu1_mem_util')
OFFSETS={'as_Z':0,'Denver_local':6*3600}
MARGINS=(300,900)


def parents():
    subset=[v for v in rows(O/'audit/sources/jobs.csv') if v['host'] in HOSTS]
    assert len(subset)==25 and all(sec(r['end_utc'])<sec('2022-11-06T07:00:00Z') for r in subset)
    return subset


def windows(jobs,h):
    return sorted({sec(j[k])-shift for j in jobs if j['host']==h
                   for k in ('start_utc','end_utc') for shift in OFFSETS.values()})


def _aux(params):
    h,times=params
    src=ROOT/('ganglia_'+h+'.zip')
    meta=load(src.with_suffix('.json'))
    assert digest(src)==meta['sha256']
    p=src.with_suffix('.event.csv')
    index=p.with_suffix('.json')
    lock=hashlib.sha256(json.dumps([times,[x.decode() for x in AUX],1100,meta['sha256']]).encode()).hexdigest()
    if index.exists() and p.exists():
        info=load(index)
        if info['lock']==lock and info['cache']==digest(p):
            return info
    mins={dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime('%Y-%m-%dT%H:%M').encode()
          for center in times for t in range(center-1100,center+1160,60)}
    dates={m[:10] for m in mins}
    count=collections.Counter()
    with zipfile.ZipFile(src) as z,p.open('w',encoding='ascii',newline='') as f:
        [member]=z.namelist()
        wr=csv.writer(f,lineterminator='\n')
        wr.writerow(['z','channel','value'])
        with z.open(member) as fd:
            assert fd.readline().strip()==b'__time,dv,mt,vl'
            carry=b''
            while chunk:=fd.read(CHUNK):
                data,_,carry=(carry+chunk).rpartition(b'\n')
                if not any(m in data for m in MONTHS):
                    continue
                for line in data.splitlines():
                    if line[:10] not in dates or line[:16] not in mins:
                        continue
                    zt,device,ch,val=line.split(b',')
                    if ch not in AUX:
                        continue
                    assert device==h.encode() and math.isfinite(float(val))
                    wr.writerow([zt.decode(),ch.decode(),val.decode()])
                    count[ch.decode()]+=1
            assert not carry.strip()
    info=dict(host=h,lock=lock,cache=digest(p),archive=meta['sha256'],count=dict(count))
    index.write_text(json.dumps(info,indent=2),encoding='utf-8')
    print(h,sum(count.values()),flush=True)
    return info


def auxdata(jobs):
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        aux=list(pool.map(_aux,[(h,windows(jobs,h)) for h in HOSTS]))
    table('audit/events_sources.csv',[dict(host=x['host'],archive_sha256=x['archive'],
          cache_sha256=x['cache'],selection_key=x['lock'],**{k.decode():x['count'].get(k.decode(),0)
          for k in AUX}) for x in aux])


FIELDS={
    'N':(('N',),'W',1),
    'G':(('0','1'),'W',1),
    'cpu_idle':(('cpu_idle',),'reported points',1),
    'gpu_temp':(('gpu0_temp','gpu1_temp'),'reported temperature',2),
    'gpu_mem_util':(('gpu0_mem_util','gpu1_mem_util'),'reported points',2),
}


def timetable(jobs):
    import pandas as pd
    from sources import member
    assign=collections.defaultdict(list)
    for month in (9,10,11):
        fields=['job_id','nodelist','start_time_tz','end_time_tz','nodes_used']
        batch=member(month).read(columns=fields).to_pandas()
        for f in ('start_time_tz','end_time_tz'):
            batch[f]=pd.to_datetime(batch[f],utc=True)
        live=batch.loc[batch.nodes_used.gt(0)&batch.end_time_tz.gt(batch.start_time_tz)].explode('nodelist')
        for q in live.loc[live.nodelist.isin(HOSTS)].itertuples():
            assign[q.nodelist].append((str(q.job_id),int(q.start_time_tz.timestamp()),int(q.end_time_tz.timestamp())))
    for r in jobs:
        assert (r['job'],sec(r['start_utc']),sec(r['end_utc'])) in assign[r['host']]
    return assign


def observed(h,centers):
    minute={dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime('%Y-%m-%dT%H:%M')
            for center in centers for t in range(center-1100,center+1160,60)}
    streams=collections.defaultdict(dict)
    for name in ('ilo-power_'+h+'.sel','ganglia_'+h+'.sel','ganglia_'+h+'.event'):
        p=ROOT/(name+'.csv')
        if name.endswith('.sel'):
            assert digest(p)==load(p.with_suffix('.index.json'))['filtered']
        with p.open(encoding='ascii',newline='') as f:
            it=csv.reader(f)
            next(it)
            for z,metric,value in it:
                if z[:16] not in minute:
                    continue
                stamp=sec(z)
                v=float(value)
                if streams[metric].setdefault(stamp,v)!=v:
                    streams[metric][stamp]=None
    seconds=collections.defaultdict(dict)
    for k,readings in streams.items():
        times=sorted(readings)
        for a,b in zip(times,times[1:]):
            x=readings[a]
            if x is not None and b-a<=120:
                seconds[k].update(dict.fromkeys(range(a,b),x))
    out={}
    for metric,(keys,unit,div) in FIELDS.items():
        valid=set.intersection(*(set(seconds[k]) for k in keys))
        out[metric]={t:sum(seconds[k][t] for k in keys)/div for t in valid}
    return out


def sample(data,a,b):
    values=[data[t] for t in range(a,b) if t in data]
    return len(values),statistics.fmean(values) if len(values)*20>=19*(b-a) else None


def analyze(jobs):
    slots=timetable(jobs)
    events=[]
    for h in HOSTS:
        streams=observed(h,windows(jobs,h))
        for job in jobs:
            if job['host']!=h:
                continue
            j=job['job']
            for edge,sign in [('start',1),('end',-1)]:
                event=sec(job[edge+'_utc'])
                for width in MARGINS:
                    before_jobs={k for k,a,b in slots[h] if k!=j and a<event and b>event-width}
                    after_jobs={k for k,a,b in slots[h] if k!=j and a<event+width and b>event}
                    isolated=not before_jobs and not after_jobs and job['ok']=='1'
                    for metric,series in streams.items():
                        readings=[]
                        for clock,shift in OFFSETS.items():
                            t=event-shift
                            pre,a=sample(series,t-width,t)
                            post,b=sample(series,t,t+width)
                            # Sign always describes inside allocation minus outside allocation.
                            level=sign*(b-a) if a is not None and b is not None else None
                            readings.append(dict(host=h,job=j,edge=edge,width_s=width,metric=metric,
                                mapping=clock,unit=FIELDS[metric][1],state=job['state'],parent_ok=job['ok'],
                                other_before=len(before_jobs),other_after=len(after_jobs),isolated=int(isolated),
                                valid_before_s=pre,valid_after_s=post,before=a,after=b,in_minus_out=level))
                        paired=int(all(m['in_minus_out'] is not None for m in readings))
                        events.extend(dict(r,paired=paired) for r in readings)
    table('audit/events.csv',events)
    return events


def summarize(events):
    stats=[]
    for edge,width,metric in itertools.product(('start','end'),MARGINS,FIELDS):
        group=[r for r in events if (r['edge'],r['width_s'],r['metric'])==(edge,width,metric)]
        for scope in ('all','isolated'):
            data=[r for r in group if r['paired'] and (scope=='all' or r['isolated'])]
            for clock in OFFSETS:
                match=[r for r in data if r['mapping']==clock]
                obs=[r['in_minus_out'] for r in match]
                def avg(values):
                    return statistics.fmean(values) if values else None
                stats.append(dict(edge=edge,width_s=width,metric=metric,scope=scope,mapping=clock,
                    unit=FIELDS[metric][1],n_events=len(obs),n_hosts=len({r['host'] for r in match}),
                    before_mean=avg([r['before'] for r in match]),after_mean=avg([r['after'] for r in match]),
                    delta_mean=avg(obs),delta_median=statistics.median(obs) if obs else None,
                    positive=sum(v>0 for v in obs),negative=sum(v<0 for v in obs),zero=obs.count(0)))
    table('audit/events_summary.csv',stats)
    print('event windows',len(events),'summary',len(stats))
    for item in stats:
        if item['width_s']==900 and item['scope']=='isolated':
            print(*(item[k] for k in ('edge','metric','mapping','n_events','delta_mean','delta_median','positive')))


def power_records(h):
    streams=collections.defaultdict(list)
    for kind in ('ilo-power','ganglia'):
        p=ROOT/(kind+'_'+h+'.sel.csv')
        assert digest(p)==load(p.with_suffix('.index.json'))['filtered']
        with p.open(encoding='ascii',newline='') as f:
            reader=csv.reader(f)
            next(reader)
            for z,ch,w in reader:
                streams[ch].append((sec(z),w))
    return {k:sorted(v) for k,v in streams.items()}


def posthoc():
    """Paired full-quarter sensitivity only. Recut both mappings from continuous 301 streams."""
    from eagle_verify import candidates,prefixes,WIN
    import numpy as np
    jobs,chosen=candidates(O/'audit/sources/jobs.csv')
    prior={(int(r['row_id']),int(r['i'])):float(r['B_W'])
           for r in rows(O/'results/diagnostic/q900.csv')
           if float(r['duration_s'])==900 and float(r['valid_s'])==900}
    detail=[]
    used=[]
    for h in HOSTS:
        work=[j for j in chosen if jobs[j]['host']==h]
        if not work:
            continue
        raw=power_records(h)
        for j in work:
            p=jobs[j]
            start,end=sec(p['start_utc']),sec(p['end_utc'])
            def cut(gshift):
                for ch,items in raw.items():
                    offset=21600 if ch=='N' else gshift
                    lo=bisect.bisect_left(items,(start-offset,))
                    hi=bisect.bisect_left(items,(end-offset,))
                    for i,w in items[lo:hi]:
                        yield j,h,dt.datetime.fromtimestamp(i+offset,dt.timezone.utc).isoformat(),ch,w
            both=prefixes(p,cut(21600),collections.Counter())
            mixed=prefixes(p,cut(0),collections.Counter())
            counts=collections.Counter()
            for a,b,rid in chosen[j]:
                for i in range((b-a)//WIN):
                    t=a+i*WIN
                    counts['scheduled']+=1
                    d,n,g=map(int,both(t+WIN)-both(t))
                    e,m,f=map(int,mixed(t+WIN)-mixed(t))
                    counts['both_Denver']+=int(d==WIN)
                    counts['G_as_Z']+=int(e==WIN)
                    if d!=WIN or e!=WIN:
                        continue
                    assert n==m
                    counts['paired']+=1
                    old=(n-g)/WIN
                    other=(m-f)/WIN
                    check=prior.get((rid,i))
                    detail.append(dict(host=h,job=j,row_id=rid,i=i,both_Denver_W=old,G_as_Z_W=other,
                                       delta_W=other-old,primary_abs_diff_W=abs(old-check) if check is not None else None))
            used.append(dict(host=h,job=j,n_runs=len(chosen[j]),scheduled=counts['scheduled'],
                             both_Denver=counts['both_Denver'],G_as_Z=counts['G_as_Z'],paired=counts['paired']))
    table('audit/events_posthoc.csv',detail)
    table('audit/events_posthoc_support.csv',used)
    total=[]
    for h in ['all',*sorted({d['host'] for d in used})]:
        part=[r for r in detail if h=='all' or r['host']==h]
        src=[r for r in used if h=='all' or r['host']==h]
        if not part:
            continue
        check=[r['primary_abs_diff_W'] for r in part if r['primary_abs_diff_W'] is not None]
        stats=dict(host=h,n_jobs=len(src),jobs_paired=len({r['job'] for r in part}),
                   runs_paired=len({r['row_id'] for r in part}),
                   **{k:sum(d[k] for d in src) for k in ('scheduled','both_Denver','G_as_Z','paired')},
                   matched_primary=len(check),max_primary_abs_W=max(check,default=None))
        assert len(part)==stats['paired']
        for tag in ('both_Denver','G_as_Z','delta'):
            values=np.array([r[tag+'_W'] for r in part],dtype=float)
            consecutive=[abs(values[i]-values[i-1]) for i in range(1,len(part)) if
                         part[i]['row_id']==part[i-1]['row_id'] and part[i]['i']==part[i-1]['i']+1]
            stats.update(adjacent_pairs=len(consecutive))
            stats.update({tag+'_'+key:val for key,val in dict(negative=int((values<0).sum()),
               min_W=float(np.min(values)),p10_W=float(np.quantile(values,.1)),
               median_W=float(np.median(values)),p90_W=float(np.quantile(values,.9)),
               max_W=float(np.max(values)),mean_W=float(np.mean(values)),mean_abs_W=float(np.mean(abs(values))),
               step_mean_abs_W=statistics.fmean(consecutive) if consecutive else None,
               step_median_abs_W=statistics.median(consecutive) if consecutive else None).items()})
        total.append(stats)
    table('audit/events_posthoc_totals.csv',total)
    print('sensitivity',total[0],flush=True)


if __name__=='__main__':
    jobs=parents()
    auxdata(jobs)
    if sys.argv[1:]!=['cache']:
        summarize(analyze(jobs))
        posthoc()
