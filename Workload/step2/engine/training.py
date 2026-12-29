"""Whole-job sampling, strict FIFO and half-open resource accounting. No power models."""
from __future__ import annotations
import csv
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_CEILING
from heapq import heapify, heappop, heappush
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd


def _load_step1():
    path = Path(__file__).resolve().parents[2] / 'step1/src/sampling.py'
    spec = importlib.util.spec_from_file_location('wl_step1_sampling',path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert(ok, field):
    if not ok:
        raise ValueError('training.'+field)


def _int(v):
    return type(v) is int


def _positive(v):
    return _int(v) and v>0


def _decimal(x,field):
    _assert(type(x) in (Decimal,int,float),field+' must be numeric')
    d=Decimal(str(x))
    _assert(d.is_finite() and d>=0,field+' must be finite and nonnegative')
    return d


def _save_json(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8')


def _csv(path,rows,names):
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=names,extrasaction='ignore',lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def _read(source):
    data=pd.read_csv(source,dtype={'job_id':str})
    for field in ('library_index','job_id','state','node_num','gpu_num','submit_time','duration'):
        _assert(field in data and not data[field].isna().any(),'source.'+field)
    # Keep canonical integral Seren IDs in their original JSON type. In a textual
    # namespace (including zero-padded identifiers), keep every ID verbatim.
    if data.job_id.str.fullmatch(r'0|[1-9][0-9]{0,17}').all():
        data['job_id']=data.job_id.astype('int64')
    for field in ('library_index','job_id'):
        _assert(data[field].is_unique,'source.'+field+' duplicate')
    for field in ('library_index','node_num','gpu_num','duration'):
        v=data[field]
        _assert(pd.api.types.is_integer_dtype(v.dtype) and (v>=int(field!='library_index')).all(),
                'source.'+field+' integer range')
    _assert(not (data.gpu_num%data.node_num).any(),'source.gpu_num not divisible by source.node_num')
    _assert(not (data.state.astype(str).str.strip()=='').any(),'source.state empty')
    data=data.sort_values('library_index').reset_index(drop=True)
    ts=pd.to_datetime(data.submit_time,errors='raise')
    _assert(ts.dt.tz is not None and all(t.utcoffset()==timedelta(hours=8) for t in ts),
            'source.submit_time requires Beijing time')
    return data,(ts.dt.weekday*24+ts.dt.hour).to_numpy(dtype='int64')


_CORE=('job_id','submit','gpu_num','source_nodes','source_gpus_per_node','runtime_s')
_PROVENANCE=('period_key','draw_no','library_index','source_job_id','state','source_csv_line',
             'source_slot','target_hour','minute','source_runtime_s')


def _parse_state(state,boundary,host_ids,g):
    if state=='empty':
        return []
    root='initial_state_at_first_period'
    _assert(isinstance(state,dict) and set(state)=={'running','queued'},root+' requires running and queued')
    occupied=set()
    parsed=[]
    for key in ('running','queued'):
        _assert(type(state[key]) is list,root+'.'+key)
        for i,raw in enumerate(state[key]):
            pos=f'{root}.{key}[{i}]'
            req=set(_CORE)|({'hosts','start'} if key=='running' else set())
            optional=set(_PROVENANCE)|{'elapsed_s','remaining_s'}
            _assert(type(raw) is dict and req<=raw.keys() and set(raw)<=req|optional,pos+' fields')
            j=dict(raw)
            _assert(isinstance(j['job_id'],str) and j['job_id'].strip(),pos+'.job_id')
            for k in ('gpu_num','source_nodes','source_gpus_per_node','runtime_s'):
                _assert(_positive(j[k]),pos+'.'+k)
            _assert(j['gpu_num']==j['source_nodes']*j['source_gpus_per_node'],pos+'.source_nodes')
            _assert(_int(j['submit']) and j['submit']<0,pos+'.submit')
            need=(j['gpu_num']+g-1)//g
            _assert(need<=len(host_ids),pos+'.gpu_num exceeds pool')
            elapsed=0
            if key=='running':
                _assert(_int(j['start']) and j['submit']<=j['start']<0<j['start']+j['runtime_s'],pos+'.start')
                elapsed=-j['start']
                hosts=j['hosts']
                _assert(type(hosts) is list and len(hosts)==need and all(isinstance(h,str) for h in hosts)
                        and len(set(hosts))==need and set(hosts)<=set(host_ids)
                        and occupied.isdisjoint(hosts),pos+'.hosts conflict')
                occupied.update(hosts)
                j['start']+=boundary
            for field,value in [('elapsed_s',elapsed),('remaining_s',j['runtime_s']-elapsed)]:
                if field in j:
                    _assert(_int(j[field]) and j.pop(field)==value,pos+'.'+field)
            j['submit']+=boundary
            j['from_initial']=True
            parsed.append(j)
    return parsed


def schedule(jobs,host_ids,g,boundary=0,initial='empty'):
    """Seconds are on one axis. A snapshot uses times relative to boundary.
    Initial queues preserve input order for exact ties. Next starts may lie after report end.
    """
    _assert(_positive(g),'gpu_per_host')
    _assert(all(type(x) is str and x.strip() for x in host_ids) and len(host_ids)==len(set(host_ids)),'host_ids')
    initial_jobs=_parse_state(initial,boundary,host_ids,g)
    fixed=[j for j in initial_jobs if 'start' in j]
    waiting=[j for j in initial_jobs if 'start' not in j]
    for row in jobs:
        _assert(_int(row['submit']) and row['submit']>=boundary and _positive(row['runtime_s'])
                and _positive(row['gpu_num']),'jobs.submit/runtime_s/gpu_num')
        waiting.append(dict(row,from_initial=False))
    # Stable sorting preserves incoming order on ties when no draw number was supplied.
    waiting.sort(key=lambda j:(j['submit'],0 if j['from_initial'] else j.get('draw_no',0)))
    alljobs=fixed+waiting
    _assert(len({j['job_id'] for j in alljobs})==len(alljobs),'job_id duplicate')
    index={name:i for i,name in enumerate(host_ids)}
    busy=[]
    ordered={}
    for i,j in enumerate(alljobs):
        need=(j['gpu_num']+g-1)//g
        j.update(needed_hosts=need,unused_gpus=need*g-j['gpu_num'],reason='',status='accepted')
        if i<len(fixed):
            j.update(end=j['start']+j['runtime_s'],wait_s=j['start']-j['submit'])
            ids=[index[h] for h in j['hosts']]
            heappush(busy,(j['end'],i,ids))
            ordered.update(dict.fromkeys(ids))
    free=[h for h in range(len(host_ids)) if h not in ordered]
    heapify(free)
    now=boundary
    for seq,j in enumerate(waiting,len(fixed)):
        need=j['needed_hosts']
        if need>len(host_ids):
            j.update(status='rejected',reason='exceeds_empty_pool',start=None,end=None,hosts=[],wait_s=None)
            continue
        now=max(now,j['submit'])
        while True:
            while busy and busy[0][0]<=now:
                for h in heappop(busy)[2]:
                    heappush(free,h)
            if len(free)>=need:
                break
            now=busy[0][0]
        chosen=[heappop(free) for _ in range(need)]
        j.update(start=now,end=now+j['runtime_s'],wait_s=now-j['submit'],hosts=[host_ids[h] for h in chosen])
        heappush(busy,(j['end'],seq,chosen))
    return alljobs


def snapshot(records,t):
    """Immediately before new starts and submissions at t. Ends at t already released."""
    state={'running':[],'queued':[]}
    for j in records:
        if j['status']=='rejected' or j['submit']>=t or j['end']<=t:
            continue
        row={k:j[k] for k in _CORE+_PROVENANCE if k in j}
        row['submit']-=t
        elapsed=max(0,t-j['start'])
        row.update(elapsed_s=elapsed,remaining_s=j['runtime_s']-elapsed)
        if elapsed:
            state['running'].append(dict(row,start=j['start']-t,hosts=list(j['hosts'])))
        else:
            state['queued'].append(row)
    return state


def fifo_example():
    demo=[dict(job_id=k,submit=submit*60,gpu_num=hosts,runtime_s=minutes*60,
               source_nodes=hosts,source_gpus_per_node=1)
          for k,submit,hosts,minutes in [('A',0,3,120),('B',10,2,60),('D',15,5,15),('C',20,1,30)]]
    return {r['job_id']:r for r in schedule(demo,['T1','T2','T3','T4'],1)}


def _plan(config,n,g,origin,hours,source,folder):
    _assert(config.get('scheduler')=='strict_fifo','scheduler')
    _assert(config.get('whole_host_exclusive') is True,'whole_host_exclusive')
    _assert(config.get('gpu_count_policy')=='preserve_total_cards','gpu_count_policy')
    keys=config['period_keys']
    offsets=config['offsets_in_target_year_lengths']
    _assert(type(keys) is list and keys and all(_int(k) and k>=0 for k in keys)
            and len(keys)==len(set(keys)),'period_keys must be distinct nonnegative integers')
    _assert(type(offsets) is list and all(_int(x) for x in offsets)
            and offsets==list(range(1-len(keys),1)),'offsets_in_target_year_lengths must be consecutive through zero')
    seed=config['training_seed']
    _assert(_int(seed) and seed>=0,'training_seed')
    factors=config['month_factors']
    _assert(type(factors) is list and len(factors)==12,'month_factors requires 12 entries')
    months=[_decimal(x,'month_factors') for x in factors]
    if config['target_mode']=='submitted_node_time_fraction':
        _assert('target_node_hours' not in config and 'target_fraction' in config,'target_fraction conflict')
        rate=_decimal(config['target_fraction'],'target_fraction')
        _assert(rate<=1,'target_fraction must be at most one')
        target=rate*hours*3600*n
        positive=rate>0
    else:
        _assert(config['target_mode']=='submitted_node_hours','target_mode')
        _assert('target_fraction' not in config and 'target_node_hours' in config,'target_node_hours conflict')
        target=_decimal(config['target_node_hours'],'target_node_hours')*3600
        positive=target>0
    _assert(not positive or n>0,'positive target with empty training pool')
    sampler=_load_step1()
    data,source_slots=_read(source)
    groups=[np.flatnonzero(source_slots==slot) for slot in range(168)]
    grid=pd.date_range(origin,periods=hours,freq='h')
    slots=(grid.weekday*24+grid.hour).to_numpy(dtype='int64')
    raw_counts=np.bincount(source_slots,minlength=168)
    scales=np.asarray(months,dtype='float64')[grid.month-1]
    weights=raw_counts[slots]*scales
    _assert(np.isfinite(weights).all() and (not positive or weights.max()>0),'month_factors yield invalid or zero weights')
    probability=sampler._law(weights)[0] if positive or weights.max()>0 else np.zeros(hours)
    _csv(folder/'weights.csv',(dict(hour_index=h,source_slot=int(slots[h]),history_count=int(raw_counts[slots[h]]),
         month_factor=scales[h],weight=weights[h],probability=probability[h]) for h in range(hours)),
         ['hour_index','source_slot','history_count','month_factor','weight','probability'])
    raw=data.to_dict(orient='records')
    node_s=np.array([((x['gpu_num']+g-1)//g)*x['duration'] for x in raw],dtype='int64')
    periods=[]
    jobs=[]
    dropped=[]
    for key,off in zip(keys,offsets,strict=True):
        before=full=draws=kept=0
        keep=None
        if positive:
            h,j,m=sampler._draw([seed,key],weights,slots,groups,node_s,target=int(target.to_integral_value(rounding=ROUND_CEILING)))
            draws=len(h)
            full=sum(int(x) for x in node_s[j])
            before=full-int(node_s[j[-1]])
            keep=sampler._keep(before,full,target)
            kept=draws-int(not keep)
            for k in range(draws):
                r=raw[j[k]]
                row=dict(job_id=f'T{origin.year}-{key}-{k+1:07d}',period_key=key,draw_no=k+1,
                         library_index=r['library_index'],source_job_id=r['job_id'],state=r['state'],
                         source_csv_line=r.get('original_csv_line'),source_slot=int(slots[h[k]]),
                         target_hour=int(h[k]),minute=int(m[k]),submit=(int(h[k])+hours*off)*3600+int(m[k])*60,
                         gpu_num=r['gpu_num'],source_nodes=r['node_num'],source_gpus_per_node=r['gpu_num']//r['node_num'],
                         runtime_s=r['duration'],source_runtime_s=r['duration'])
                (jobs if k<kept else dropped).append(row)
        chosen=full if keep else before
        periods.append(dict(period_key=key,offset_h=off*hours,training_seed=seed,draws=draws,retained=kept,
                           target_node_s=target,before_node_s=before,after_node_s=full,keep_last=keep,
                           before_deviation_s=before-target,after_deviation_s=full-target,
                           chosen_node_s=chosen,deviation_s=chosen-target))
    _csv(folder/'periods.csv',periods,list(periods[0]))
    _csv(folder/'not_retained.csv',dropped,list(_CORE+_PROVENANCE))
    return jobs,target,offsets[0]*hours*3600


def _quantity(rows,field):
    return sum(r[field]*r['runtime_s'] for r in rows)


def _book(folder,records,origin,hours,n,g,target):
    t=hours*3600
    opening=snapshot(records,0)
    closing=snapshot(records,t)
    _save_json(folder/'start_state.json',opening)
    _save_json(folder/'end_state.json',closing)
    hourly=[dict(hour_index=h,hour_start=(origin+timedelta(hours=h)).isoformat(),
                 active_node_s=0,active_gpu_s=0,unused_gpu_s=0,active_jobs=0,
                 submitted_jobs=0,submitted_node_s=0,submitted_gpu_s=0,
                 rejected_jobs=0,rejected_node_s=0,rejected_gpu_s=0,
                 started_jobs=0,completed_jobs=0,queue_end_jobs=0) for h in range(hours)]
    queue_delta=[0]*(hours+1)
    active=[]
    submitted=[]
    post=[]
    for r in records:
        r['year_node_s']=r['year_gpu_s']=0
        if 0<=r['submit']<t:
            submitted.append(r)
            bucket=hourly[r['submit']//3600]
            for label in (['submitted','rejected'] if r['status']=='rejected' else ['submitted']):
                bucket[label+'_jobs']+=1
                bucket[label+'_node_s']+=r['needed_hosts']*r['runtime_s']
                bucket[label+'_gpu_s']+=r['gpu_num']*r['runtime_s']
        if r['status']=='rejected':
            continue
        a,b=r['start'],r['end']
        if a>=t:
            post.append(r)
        if 0<=a<t:
            hourly[a//3600]['started_jobs']+=1
        # Completion at the right edge closes that hour's balance.
        if 0<b<=t:
            hourly[(b-1)//3600]['completed_jobs']+=1
        if a>0:
            queue_delta[max(0,r['submit']//3600)]+=1
            queue_delta[min(hours,a//3600)]-=1
        if a<t and b>0:
            active.append(r)
            dur=min(b,t)-max(a,0)
            r['year_node_s']=dur*r['needed_hosts']
            r['year_gpu_s']=dur*r['gpu_num']
    active.sort(key=lambda r:(r['start'],r['submit']))
    with (folder/'running_by_hour.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['hour_index','job_id','overlap_start_s','overlap_end_s','active_s','active_node_s','active_gpu_s','unused_gpu_s'])
        for r in active:
            left,right=max(r['start'],0),min(r['end'],t)
            for h in range(left//3600,(right-1)//3600+1):
                a,b=max(h*3600,left),min((h+1)*3600,right)
                dur=b-a
                nodes,gpu,unused=dur*r['needed_hosts'],dur*r['gpu_num'],dur*r['unused_gpus']
                cell=hourly[h]
                cell['active_jobs']+=1
                cell['active_node_s']+=nodes
                cell['active_gpu_s']+=gpu
                cell['unused_gpu_s']+=unused
                writer.writerow((h,r['job_id'],a,b,dur,nodes,gpu,unused))
    queue=0
    for h,cell in enumerate(hourly):
        queue+=queue_delta[h]
        cell['queue_end_jobs']=queue
        if not (0<=cell['active_node_s']<=3600*n and cell['active_gpu_s']+cell['unused_gpu_s']==g*cell['active_node_s']
                and queue>=0):
            raise AssertionError(f'training hourly capacity {h}')
    _csv(folder/'hourly.csv',hourly,list(hourly[0]))
    fields=list(_CORE+_PROVENANCE)+['from_initial','needed_hosts','unused_gpus','status','reason','start','end','wait_s',
                                    'hosts','year_node_s','year_gpu_s']
    def rows(items):
        for r in items:
            yield dict(r,hosts=json.dumps(r['hosts'],ensure_ascii=False,separators=(',',':')))
    _csv(folder/'ledger.csv',rows(records),fields)
    _csv(folder/'after_year.csv',rows(post),fields)
    accepted=[j for j in submitted if j['status']=='accepted']
    denied=[j for j in submitted if j['status']=='rejected']
    waits=[j['wait_s'] for j in accepted]
    summary=dict(training_hosts=n,gpus_per_host=g,hours=hours,
                 target_node_s=int(target) if target==int(target) else float(target),target_node_s_exact=str(target),
                 capacity_node_s=n*t,capacity_gpu_s=n*t*g,retained=len(submitted),submitted_jobs=len(submitted),
                 accepted_jobs=len(accepted),rejected_jobs=len(denied),unstarted_year_end=sum(j['start']>=t for j in accepted),
                 positive_wait_count=sum(w>0 for w in waits),over_24h_count=sum(w>86400 for w in waits),
                 wait_mean_s=sum(waits)/len(waits) if waits else None,
                 wait_median_s=float(np.median(waits)) if waits else None,
                 wait_p95_s=float(np.quantile(waits,0.95,method='linear')) if waits else None,
                 wait_max_s=max(waits,default=None),active_job_count=len(active),annual_wait_denominator=len(waits),
                 opening_running_jobs=len(opening['running']),opening_queue_jobs=len(opening['queued']),
                 closing_running_jobs=len(closing['running']),closing_queue_jobs=len(closing['queued']))
    for unit,field in [('node','needed_hosts'),('gpu','gpu_num')]:
        def left(state):
            return sum(j['remaining_s']*(j['gpu_num'] if unit=='gpu' else (j['gpu_num']+g-1)//g)
                       for j in state['running']+state['queued'])
        vals=dict(start_left=left(opening),submitted=_quantity(submitted,field),accepted=_quantity(accepted,field),
                  rejected=_quantity(denied,field),executed=sum(x['active_'+unit+'_s'] for x in hourly),end_left=left(closing))
        vals['balance_error']=vals['start_left']+vals['submitted']-vals['rejected']-vals['executed']-vals['end_left']
        if vals['balance_error'] or vals['accepted']+vals['rejected']!=vals['submitted']:
            raise AssertionError('training '+unit+'-second balance')
        for label,v in vals.items():
            summary[label+'_'+unit+'_s']=v
    if queue!=summary['closing_queue_jobs']:
        raise AssertionError('training queue at year end')
    summary['unused_gpu_s']=summary['executed_node_s']*g-summary['executed_gpu_s']
    summary['target_deviation_node_s']=float(summary['submitted_node_s']-target)
    for label in ['target','submitted','accepted','executed']:
        summary[label+'_fraction']=summary[label+'_node_s']/(n*t) if n else None
    _save_json(folder/'summary.json',summary)
    return active,hourly,summary


def generate(cfg:dict,source:Path,out:Path,host_ids:list[str],g:int,origin:datetime,hours:int):
    """Produce one period's ledger plus its preceding history, independent of site budgets."""
    _assert(_positive(hours) and _positive(g),'hours and g must be positive integers')
    _assert(origin.utcoffset()==timedelta(hours=8) and origin.minute==origin.second==origin.microsecond==0,
            'origin must be on a Beijing hour boundary')
    folder=Path(out)/'training'
    folder.mkdir(parents=True,exist_ok=True)
    c=cfg['training']
    rows,target,boundary=_plan(c,len(host_ids),g,origin,hours,source,folder)
    records=schedule(rows,host_ids,g,boundary,c['initial_state_at_first_period'])
    del rows
    return _book(folder,records,origin,hours,len(host_ids),g,target)


