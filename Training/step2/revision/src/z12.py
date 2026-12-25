"""Z01/Z02 + Z08, S01. Only the original interval, mask, job, dip and node details are inputs."""
import argparse
import csv
import hashlib
import math
import statistics as st
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent/'nlr'
RULES = ('relative', 'fixed')
JOINS = {'strict':0, 'gap021':210000, 'gap050':500000}
SPLITS = ('absolute','fraction')
REGIONS = ('head','middle','tail')
SECOND = 1_000_000_000
INPUTS = ['jobs','intervals','dips','mask','nodes']


def need(test, message):
    if not test:
        raise ValueError(message)


def close(x, y, tol, message):
    need(abs(x-float(y)) <= tol, f'{message} {x} != {y}')


def ticks(s):
    return round(float(s)*SECOND)


def us(t):
    return round(t/1000)


def avg(values):
    v=[x for x in values if x is not None]
    return st.mean(v) if v else None


def read(key):
    with (SOURCE/(key+'.csv')).open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def fingerprint():
    return {k:hashlib.sha256((SOURCE/(k+'.csv')).read_bytes()).hexdigest() for k in INPUTS}


def group(seq,*names):
    result=defaultdict(list)
    for r in seq:
        result[tuple(r[n] for n in names)].append(r)
    return result


class Tables:
    def __init__(self,out):
        self.root=(Path(out)/'results/z12').resolve()
        need(self.root.is_relative_to(ROOT), 'output must stay in revision')
        self.root.mkdir(parents=True,exist_ok=True)
        self.files={}
        self.writers={}
        self.rows=defaultdict(list)

    def add(self,key,record):
        if key not in self.files:
            f=self.files[key]=(self.root/(key+'.csv')).open('w',encoding='utf-8',newline='')
            writer=self.writers[key]=csv.DictWriter(f,fieldnames=list(record),lineterminator='\n')
            writer.writeheader()
        self.writers[key].writerow({k:format(v,'.15g') if isinstance(v,float) else v for k,v in record.items()})
        if key not in ('events','event_map'):
            self.rows[key].append(record)

    def close(self):
        for f in self.files.values():
            f.close()


@dataclass(frozen=True)
class Piece:
    id: str
    start: int
    end: int
    energy: float
    left: bool
    right: bool
    block: int

    @property
    def length(self):
        return self.end-self.start


def slices(span, split):
    if split=='absolute':
        if span < 360*SECOND:
            return None
        return (0,300*SECOND,span-60*SECOND,span)
    need(split=='fraction','unknown split')
    return (0,round(span/10),round(span*9/10),span)


def cut(start,end,edges):
    return tuple(max(0,min(right,end)-max(left,start)) for left,right in zip(edges,edges[1:]))


def position(pieces, edges, valid):
    lengths=[sum(a) for a in zip(*(cut(p.start,p.end,edges) for p in pieces))] if pieces else [0]*3
    exposure=[sum(a) for a in zip(*(cut(a,b,edges) for a,b in valid))]
    total=sum(lengths)
    need(total == sum(p.length for p in pieces), 'elapsed time not conserved at cuts')
    result=dict(deep_s=total/SECOND)
    for name,low,seen in zip(REGIONS,lengths,exposure):
        need(low<=seen,'exposure')
        result.update({name+'_s':low/SECOND, name+'_share':low/total if total else None,
                       name+'_valid_s':seen/SECOND, name+'_rate':low/seen if seen else None})
    return result


def clusters(pieces, gaps, max_us):
    # Inputs already partitioned by job, rule and mask. No threshold on time alone.
    result=[]
    for p in pieces:
        if result:
            prev=result[-1][-1]
            need(p.start>=prev.end,'overlapping pieces')
            key=(us(prev.end),us(p.start))
            if (0 < key[1]-key[0] <= max_us and key in gaps and prev.right and p.left
                    and p.block==prev.block+2):
                result[-1].append(p)
                continue
        result.append([p])
    return result


def timing(events, region=None):
    # Regions select events by actual overlap. Intervals use original, unclipped start/end.
    chosen=[]
    internal=[]
    for i,e in enumerate(events):
        a,b=e[0].start,e[-1].end
        if region:
            l,h=region
            if not any(min(p.end,h)>max(p.start,l) for p in e):
                continue
            if a>=l and b<=h:
                internal.append(i)
        else:
            internal.append(i)
        chosen.append(i)
    def stats(indices, clean):
        gaps=[]
        starts=[]
        for i,j in zip(indices,indices[1:]):
            e,f=events[i],events[j]
            if clean and (j!=i+1 or e[0].block!=f[-1].block or e[0].left or f[-1].right):
                continue
            starts.append((f[0].start-e[0].start)/SECOND)
            gaps.append((f[0].start-e[-1].end)/SECOND)
        return len(gaps),st.median(starts) if starts else None,st.median(gaps) if gaps else None
    n,ds,dg=stats(chosen,False)
    m,cs,cg=stats(internal,True)
    durations=[sum(p.length for p in events[i]) for i in chosen]
    longest=chosen[durations.index(max(durations))] if durations else None
    e=events[longest] if longest is not None else []
    return dict(events=len(chosen),contained=len(internal),crossing=len(chosen)-len(internal),
        censored=sum(events[i][0].left or events[i][-1].right for i in chosen),
        longest_s=max(durations)/SECOND if durations else None,longest_i=longest,
        longest_censored=e[0].left or e[-1].right if e else None,
        longest_touches_cut=any(p.left or p.right for p in e) if e else None,
        pairs=n,start_gap_s=ds,end_to_start_s=dg,clean_pairs=m,clean_start_gap_s=cs,clean_end_to_start_s=cg)


def emit_events(db,info,pieces,gaps,join,base,locations):
    candidates=clusters(pieces,gaps,JOINS[join])
    before=sum(p.length for p in pieces)
    before_e=math.fsum(p.energy for p in pieces)
    after=missing=0
    energies=[]
    full=timing(candidates)
    previous=None
    for i,e in enumerate(candidates):
        a,b=e[0],e[-1]
        eid=f"{a.id}.{join}"
        duration=sum(p.length for p in e)
        en=math.fsum(p.energy for p in e)
        loss=b.end-a.start-duration
        after+=duration
        missing+=loss
        energies.append(en)
        for j,p in enumerate(e):
            prev=e[j-1] if j else previous
            gap=(p.start-prev.end) if prev else None
            exact=(us(prev.end),us(p.start)) in gaps if prev else False
            db.add('event_map',dict(event_id=eid,segment_id=p.id,run_id=info['run_id'],rule=info['rule'],
                mask_id=info['mask_id'],join=join,block=p.block,start_s=p.start/SECOND,end_s=p.end/SECOND,
                valid_s=p.length/SECOND,energy_kWh=p.energy,left_cut=p.left,right_cut=p.right,
                prev_segment_gap_s=gap/SECOND if gap is not None else None,whole_missing=exact,joined=bool(j)))
        record=dict(**info,join=join,event_id=eid,ordinal=i,first_id=a.id,last_id=b.id,segments=len(e),
                    start_s=a.start/SECOND,end_s=b.end/SECOND,span_s=(b.end-a.start)/SECOND,missing_s=loss/SECOND,
                    valid_s=duration/SECOND,energy_kWh=en,mean_W=en*3.6e6*SECOND/duration,
                    left_cut=a.left,right_cut=b.right,is_longest=i==full['longest_i'],
                    start_gap_s=(a.start-previous_start)/SECOND if previous else None,
                    end_to_start_s=(a.start-previous.end)/SECOND if previous else None,
                    same_valid_block=previous.block==a.block if previous else None)
        for split in SPLITS:
            edge=locations.get(split)
            part=sum(cut(p.start,p.end,edge)[1] for p in e) if edge else 0
            record[split+'_middle_s']=part/SECOND if edge else None
            record[split+'_cross']=bool(part and (a.start<edge[1] or b.end>edge[2])) if edge else None
        db.add('events',record)
        previous=b
        previous_start=a.start
    energy_delta=math.fsum(energies)-before_e
    need(after==before and abs(energy_delta)<=1e-12,'invalid gap merge')
    db.add('conservation',dict(**info,join=join,fragments=len(pieces),events=len(candidates),
           gaps_joined=len(pieces)-len(candidates),unfilled_gap_s=missing/SECOND,before_s=before/SECOND,
           after_s=after/SECOND,before_kWh=before_e,after_kWh=math.fsum(energies),
           delta_s=(after-before)/SECOND,delta_kWh=energy_delta,longest_delta_s=full['longest_s']-base if pieces else None))
    for split,edge in locations.items():
        mid=timing(candidates,(edge[1],edge[2]))
        inside=[sum(cut(p.start,p.end,edge)[1] for p in e) for e in candidates]
        db.add('event_jobs',dict(**info,join=join,split=split,deep_s=before/SECOND,
            middle_max_inside_s=max(inside)/SECOND if any(inside) else None,
            **full,**{'middle_'+k:v for k,v in mid.items()}))


def check_job(db,job,mask,dips,items):
    run=job['run_id']
    span=ticks(job['span_s'])
    valid=ticks(job['valid_s'])
    base=dict(run_id=run,task=job['task'],n=int(job['n']),gpu_count=int(job['n'])*4,mask_id=job['mask_id'])
    need(job['eligible']=='True' and ticks(job['start_s'])==0 and ticks(job['end_s'])==span,'full job')
    blocks={}
    gaps=set()
    support=[]
    t=0
    for i,r in enumerate(mask):
        x,y=ticks(r['start_s']),ticks(r['end_s'])
        need(i==int(r['block']) and x==t and y>x and r['mask_id']==job['mask_id'],'mask blocks')
        close((y-x)/SECOND,r['seconds'],1e-7,'mask seconds')
        if r['valid']=='True':
            support.append((x,y))
            blocks[x,y]=i
        else:
            need(r['valid']=='False','mask value')
            gaps.add((us(x),us(y)))
        t=y
    need(t==span and sum(y-x for x,y in support)==valid,'mask coverage')
    for rule in RULES:
        low,high=(1400,2240) if rule=='fixed' else (.5*float(job['p50_W']),.9*float(job['p50_W']))
        info=dict(**base,rule=rule,threshold_W=low)
        available={}
        first=last=0
        k=0
        pieces=[]
        bands=defaultdict(list)
        for r in items[run,rule]:
            a,b=ticks(r['start_s']),ticks(r['end_s'])
            if k<len(support) and a==support[k][0]:
                first,last=support[k]
                t=first
            need(first<=a==t<b<=last,'interval coverage')
            close((b-a)/SECOND,r['valid_s'],1e-7,'interval precision')
            energy=float(r['energy_kWh'])
            power=energy*3.6e6/float(r['valid_s'])
            close(power,r['mean_W'],1e-5,'interval W')
            label='deep' if power<low else ('transition' if power<high else 'high')
            need(label==r['label'],'threshold disagrees with interval')
            bands[label].append((float(r['valid_s']),energy))
            if label=='deep':
                original=dips.pop(r['interval_id'])
                need(original['run_id']==run and original['rule_id']==rule and
                    ticks(original['start_s'])==a and ticks(original['end_s'])==b,'dip link')
                close(low,original['threshold_W'],1e-5,'threshold')
                close(energy,original['energy_kWh'],1e-12,'dip energy')
                close((b-a)/SECOND,original['duration_s'],1e-7,'dip length')
                need((a==first)==(r['left_censored']=='True') and (b==last)==(r['right_censored']=='True')
                     and (a==first or b==last)==(original['censored']=='True'),'censor mismatch')
                pieces.append(Piece(r['interval_id'],a,b,energy,a==first,b==last,blocks[first,last]))
            t=b
            if b==last:
                k+=1
        need(k==len(support),'incomplete partition')
        for label in ('deep','transition','high'):
            rows=bands[label]
            seconds=math.fsum(x for x,_ in rows)
            e=math.fsum(x for _,x in rows)
            db.add('state_jobs',dict(**info,state=label,window_s=valid/SECOND,valid_s=seconds,
                energy_kWh=e,mean_W=e*3.6e6/seconds if seconds else None,
                time_share=seconds*SECOND/valid,contribution_W=e*3.6e6*SECOND/valid))
        close(sum(x['time_share'] for x in db.rows['state_jobs'][-3:]),1,1e-9,'state time')
        close(sum(x['contribution_W'] for x in db.rows['state_jobs'][-3:]),job['mean_W'],1e-5,'state power')
        for split in SPLITS:
            edges=slices(span,split)
            if not edges:
                db.add('short',dict(**info,split=split,span_s=span/SECOND))
                continue
            available[split]=edges
            db.add('locations',dict(**info,split=split,span_s=span/SECOND,valid_s=valid/SECOND,
                   head_end_s=edges[1]/SECOND,tail_start_s=edges[2]/SECOND,
                   **position(pieces,edges,support)))
        longest=max((p.length for p in pieces),default=0)/SECOND
        for join in JOINS:
            emit_events(db,info,pieces,gaps,join,longest,available)


def strata(records, *keys):
    for (task,*key),rows in group(records,'task',*keys).items():
        for n,part in [(('all',),rows),*sorted(group(rows,'gpu_count').items())]:
            yield dict(task=task,gpu_count=n[0],jobs=len(part),**dict(zip(keys,key))),part


def summaries(db):
    for info,rows in strata(db.rows['locations'],'rule','split'):
        total=math.fsum(r['deep_s'] for r in rows)
        g=dict(**info,zero_jobs=sum(not r['deep_s'] for r in rows),deep_s=total/len(rows),
               deep_min_s=min(r['deep_s'] for r in rows),deep_max_s=max(r['deep_s'] for r in rows),
               total_deep_s=total,valid_s=avg(r['valid_s'] for r in rows),
               deep_over_valid=avg(r['deep_s']/r['valid_s'] for r in rows))
        for label in REGIONS:
            for end in ('_s','_share','_rate'):
                g[label+end]=avg(r[label+end] for r in rows)
            g[label+'_pooled_share']=math.fsum(r[label+'_s'] for r in rows)/total if total else None
            g[label+'_nonzero_jobs']=sum(r[label+'_s']>0 for r in rows)
        db.add('position_groups',g)
    for info,rows in strata(db.rows['event_jobs'],'rule','split','join'):
        g=dict(info)
        for prefix in ('','middle_'):
            for name in ('events','longest_s','start_gap_s','end_to_start_s','clean_start_gap_s','clean_end_to_start_s'):
                g[prefix+name]=avg(r[prefix+name] for r in rows)
            for name in ('events','crossing','censored','pairs','clean_pairs','longest_censored','longest_touches_cut'):
                g[prefix+name+'_total']=sum((r[prefix+name] or 0) for r in rows)
            g[prefix+'short_jobs']=sum(r[prefix+'events']<2 for r in rows)
            g[prefix+'interval_jobs']=sum(r[prefix+'pairs']>0 for r in rows)
            g[prefix+'clean_jobs']=sum(r[prefix+'clean_pairs']>0 for r in rows)
            g[prefix+'longest_jobs']=sum(r[prefix+'events']>0 for r in rows)
            g[prefix+'longest_max_s']=max((r[prefix+'longest_s'] for r in rows if r[prefix+'events']),default=None)
        g['middle_max_inside_s']=avg(r['middle_max_inside_s'] for r in rows)
        db.add('event_groups',g)


def effects(db,jobs):
    by=group(db.rows['state_jobs'],'run_id','rule')
    configs=group(jobs.values(),'task','n')
    for task,ns in [('LoRA',[2,4,8,16]),('SD',[1,2,4,8,16])]:
        for rule in RULES:
            for split in (2,3):
                labels=['deep','other'] if split==2 else ['deep','transition','high']
                for mode in ('job','seconds'):
                    values={}
                    for n in ns:
                        f=defaultdict(float)
                        fp=defaultdict(float)
                        den=energy=0.
                        rows=configs[task,str(n)]
                        for r in rows:
                            w=1 if mode=='job' else float(r['valid_s'])
                            den+=w
                            energy+=w*float(r['mean_W'])
                            for x in by[r['run_id'],rule]:
                                state='other' if split==2 and x['state']!='deep' else x['state']
                                f[state]+=w*x['time_share']
                                fp[state]+=w*x['contribution_W']
                        values[n]=({k:f[k]/den for k in labels},{k:fp[k]/den for k in labels},energy/den,len(rows))
                    from itertools import combinations
                    for n,m in combinations(ns,2):
                        f,a,left,k0=values[n]
                        g,b,right,k1=values[m]
                        info=dict(task=task,rule=rule,bands=split,weighting=mode,left_n=n,right_n=m,
                                  left_gpu_count=4*n,right_gpu_count=4*m,left_jobs=k0,right_jobs=k1)
                        levels=shares=unshared=0
                        for state in labels:
                            x,y=f[state],g[state]
                            p,q=a[state]/x if x else None,b[state]/y if y else None
                            common=bool(x and y)
                            level=(q-p)*(x+y)*.5 if common else 0.
                            share=(y-x)*(p+q)*.5 if common else 0.
                            extra=0. if common else b[state]-a[state]
                            levels+=level
                            shares+=share
                            unshared+=extra
                            db.add('decomposition',dict(**info,state=state,f0=x,f1=y,P0_W=p,P1_W=q,
                                fP0_W=a[state],fP1_W=b[state],power_effect_W=level,
                                time_effect_W=share,undivided_W=extra,net_W=b[state]-a[state]))
                        delta=right-left
                        err=delta-levels-shares-unshared
                        close(err,0,1e-5,'closure')
                        db.add('closure',dict(**info,left_W=left,right_W=right,delta_W=delta,
                              sum_power_effect_W=levels,sum_time_effect_W=shares,
                              sum_undivided_W=unshared,residual_W=err))
    pos=[x for x in db.rows['locations'] if x['split']=='absolute']
    for (task,rule),rows in group(pos,'task','rule').items():
        for a in [x for x in rows if x['n']==2]:
            for b in [x for x in rows if x['n']==16]:
                db.add('cross',dict(task=task,rule=rule,left=a['run_id'],right=b['run_id'],
                       delta_s=b['deep_s']-a['deep_s'],delta_share=b['deep_s']/b['valid_s']-a['deep_s']/a['valid_s'],
                       mean_delta_W=float(jobs[b['run_id']]['mean_W'])-float(jobs[a['run_id']]['mean_W'])))


def host_check(db,jobs):
    items=[]
    for r in read('nodes'):
        if r['position']!='full':
            continue
        run=r['run_id']
        j=jobs[run]
        close(float(r['valid_s']),j['valid_s'],1e-6,'common CPU window')
        need(r['mask_id']==j['mask_id'],'CPU mask')
        power=float(r['proxy_kWh'])*3.6e6/float(j['valid_s'])
        close(power,r['proxy_W'],1e-5,'node proxy')
        items.append(dict(task=j['task'],run_id=run,host_id=r['host_id'],gpu_count=4*int(j['n']),
                          C_W=power,G4_W=float(r['G4_W'])))
    seen=group(items,'host_id')
    for (host,),rows in seen.items():
        need(len(rows)==len({r['run_id'] for r in rows}),'duplicate host per job')
        proxy=[r['C_W'] for r in rows]
        db.add('cpu_hosts',dict(host_id=host,jobs=len(rows),configs=len({(r['task'],r['gpu_count']) for r in rows}),
            mean_W=avg(proxy),min_W=min(proxy),max_W=max(proxy),range_W=max(proxy)-min(proxy),
            members='|'.join(r['run_id'] for r in rows)))
    for (run,),rows in group(items,'run_id').items():
        j=jobs[run]
        n=int(j['n'])
        need(len(rows)==n,'host count')
        c=[r['C_W'] for r in rows]
        g=[r['G4_W'] for r in rows]
        close(avg(c),j['proxy_W'],1e-5,'job proxy')
        close(avg(g),j['mean_W'],1e-5,'job GPU')
        high=max(rows,key=lambda r:r['C_W'])
        low=min(rows,key=lambda r:r['C_W'])
        db.add('cpu_jobs',dict(run_id=run,task=j['task'],gpu_count=4*n,hosts=n,min_host_id=low['host_id'],
                max_host_id=high['host_id'],max_host_jobs=len(seen[high['host_id'],]),min_W=min(c),max_W=max(c),
                mean_W=avg(c),range_W=max(c)-min(c),G4_range_W=max(g)-min(g)))
        for x in rows:
            db.add('cpu_observations',dict(**x,host_jobs=len(seen[x['host_id'],]),
                   delta_to_job_W=x['C_W']-avg(c),C_vs_median_W=x['C_W']-st.median(c),
                   G4_vs_median_W=x['G4_W']-st.median(g),is_max=x['C_W']==max(c)))
    for key,rows in strata(db.rows['cpu_jobs']):
        c=[r['mean_W'] for r in rows]
        ids={r['run_id'] for r in rows}
        counts=Counter(r['host_id'] for r in items if r['run_id'] in ids)
        by_job={run:{r['host_id']:r['C_W'] for r in items if r['run_id']==run} for run in sorted(ids)}
        common=set.intersection(*(set(h) for h in by_job.values()))
        # Leave one identifier out as an influence diagnostic for every participating host.
        for host in sorted(counts):
            support=[[p for h,p in values.items() if h!=host] for values in by_job.values()]
            ranges=[max(x)-min(x) for x in support if x]
            db.add('cpu_leave_one',dict(**key,host_id=host,appears=counts[host],common=host in common,
                     jobs_remaining=len(ranges),before_median_W=st.median(r['range_W'] for r in rows),
                     sensitivity_median_W=st.median(ranges) if ranges else None))
        db.add('cpu_groups',dict(**key,observations=sum(counts.values()),hosts=len(counts),common=len(common),
          reused_within=sum(k>1 for k in counts.values()),max_repeats=max(counts.values()),
          job_median_W=st.median(c),job_min_W=min(c),job_max_W=max(c),
          range_median_W=st.median(r['range_W'] for r in rows),range_max_W=max(r['range_W'] for r in rows)))


def run(out):
    before=fingerprint()
    jobs={r['run_id']:r for r in read('jobs') if r['window_kind']=='full'}
    need(len(jobs)==46 and sum(j['task']=='LoRA' for j in jobs.values())==21,'S01 population')
    masks=group(read('mask'),'run_id')
    dips={}
    for r in read('dips'):
        need(r['dip_id'] not in dips,'duplicate dip')
        dips[r['dip_id']]=r
    buckets=defaultdict(list)
    db=Tables(out)
    try:
        # Process one complete sorted run at a time to bound memory.
        import itertools
        visited=set()
        for run_id,seq in itertools.groupby(read('intervals'),lambda x:x['run_id']):
            need(run_id not in visited,'unsorted job records')
            visited.add(run_id)
            buckets.clear()
            for r in seq:
                if r['layer']=='power':
                    buckets[run_id,r['rule_id']].append(r)
            check_job(db,jobs[run_id],masks[run_id,],dips,buckets)
        need(visited==set(jobs) and not dips,'unmatched records')
        summaries(db)
        effects(db,jobs)
        host_check(db,jobs)
        need(fingerprint()==before,'upstream changed')
        for name,digest in before.items():
            db.add('inputs',dict(path='Training/step2/nlr/'+name+'.csv',sha256=digest))
    finally:
        db.close()
    (db.root/'report.md').write_text(REPORT,encoding='utf-8')
    print('Z01 Z02 Z08',len(jobs),'jobs',len(db.rows['conservation']),'conservation checks')


REPORT = """# S01 深谷与规模差异复核　Z01、Z02 及 Z08

## 判断

21 个 LoRA 作业的深谷集中在共同观测起点后 300 秒内。**首 300 秒占全部深谷的 92.99%，但这 300 秒内的有效时间有 85.96% 属于深谷。** 两个百分数的分母分别是作业累计深谷秒数与首段有效秒数，均先逐作业计算，再等权平均。没有逐作业应用事件，无法确定这段的实际活动。64 卡的最长严格片段明显短于 8 卡，但仅合记两段之间的短缺测，差异方向就会改变。不能把片段缩短归因于扩容。

**证据边界**　使用原 Training/step2/nlr 的公开派生明细，见 [输入摘要](inputs.csv)。取全部 46 个合格共同观测全窗，21 个 LoRA、25 个扩散。沿用原协议的三倍间隔和 95% 覆盖条件。时间轴从各作业所有必要流最晚起点计，跨机仅条件性对齐。所有 GPU 功率指跨节点均摊的每节点四卡合计。CPU 仅指原两路顶层 RAPL 代理。原始遥测不在本次重积分范围。数据来自 DOE/NLR/ALLIANCE 的 Kestrel，见[出处及完整声明](../../Training_step2_revision_kit/reference/NLR_NOTICE.md)。

## Z01　同一批低谷按两种时间边界观察

按全窗时间加权中位的一半划相对线，固定线为 1,400 W，严格小于才计为深谷。观测跨度 T 含缺口，时段划分使用 T，低谷只累加有效秒数。下表按作业等权，单位秒。固定时长切分的中段为 [300, T−60)，比例切分的中段为 [0.1T, 0.9T)。

|对象|判据|切分|首段|中段|末段|累计|
|---|---|---|---:|---:|---:|---:|
|LoRA|相对|首 300、末 60|256.53|2.30|17.24|276.07|
|LoRA|相对|首末各一成|236.42|22.34|17.31|276.07|
|LoRA|固定|首 300、末 60|257.48|3.25|17.38|278.11|
|扩散|相对|首 300、末 60|135.28|826.06|34.12|995.46|
|扩散|相对|首末各一成|184.93|681.45|129.08|995.46|

LoRA 相对线首段占比按汇总秒数相除为 92.92%，固定线按作业等权为 92.67%。相对线各作业首段占最低 87.40%。8 卡相对线中段从 7.67 秒变为 7.84 秒，64 卡从 58.38 秒变为 0.91 秒，后一差异主要来自短作业的一成边界更靠前。按绝对边界，21 个作业中 13 个中段无谷，14 个中段不足两个事件。固定线下这两项分别为 10 和 13 个。未见短于 360 秒或全窗零谷的作业。[作业明细](locations.csv) 与 [配置汇总](position_groups.csv) 均保留两套分母。

## Z02　缺口怎样改变最长片段

严格定义遇缺即断。候选定义只合记同一作业、同一阈值、同一掩码内的相邻片段，要求间隙两端与单个完整无效块两端按微秒一致，且不长于指定限值。缺口不计有效时间与电量，候选跨度包括缺口。下表为相对线各作业最长有效秒数的组均值。

|卡数|作业|严格|≤0.21 秒|≤0.50 秒|
|---:|---:|---:|---:|---:|
|8|5|149.57|252.54|252.54|
|16|5|104.53|245.27|245.27|
|32|6|66.21|250.89|250.89|
|64|5|64.26|255.66|257.71|

LoRA 的 257 个相对线片段分别归为 119 和 118 个候选事件。严格最长均被观测边界或缺口截断，0.50 秒规则下 21 个作业的最长候选均从时刻零开始，左侧仍截断。N10742842 有 21 段，严格最长 49.294 秒，两档合记均为 4 件。最长候选含 17 段，横跨 288.909 秒，去除 16 个缺口共 3.204 秒，实际有效 285.706 秒。合记只能描述观测边界敏感性。276 项前后核对中，有效时间差为零，电量差绝对值最大低于 2×10⁻¹⁷ kWh。

**重复与节律**　按绝对边界，相对线下的 37 个 LoRA 中段片段在两种合记后数量均不变。要求相邻两件完整落入中段、各自未截断且同处一块连续有效区间，余 7 个作业共 17 对，其中 8 卡占 14 对，64 卡无可用对。作业内先算起点间距中位数，7 个作业等权平均为 7.31 秒，前件末至后件初的相同统计为 5.55 秒。该支持不足以确认普遍周期。扩散相对线中段 11,097 个严格片段，0.50 秒规则下 10,867 个候选，其中 6 个跨界，25 个作业均有完整可比对，共 9,575 对。按同样口径两项为 14.51 和 12.35 秒，支持反复出现，未验证特定周期或应用原因。候选合记不改变 Z03 的严格长谷判据。

## Z08　分解与反例

8 卡到 64 卡的全窗每节点功率差以 64 卡减 8 卡计算。下表单位 W，各作业等权，分别使用 LoRA 5 对 5 次、扩散 6 对 4 次。合并过渡和高位得到两档。三档高位下界分别为全窗中位的 90% 和 2,240 W。

|任务|阈值|档数|时间占比项|状态内水平项|总差|
|---|---|---:|---:|---:|---:|
|LoRA|相对|2|−170.10|−51.46|−221.56|
|LoRA|相对|3|−163.16|−58.40|−221.56|
|LoRA|固定|2|−169.77|−51.79|−221.56|
|LoRA|固定|3|−286.10|+64.54|−221.56|
|扩散|相对|2|−269.28|−323.95|−593.23|
|扩散|相对|3|−236.02|−357.21|−593.23|
|扩散|固定|2|−268.07|−325.16|−593.23|
|扩散|固定|3|−712.91|+119.68|−593.23|

各组先按相同权重分别平均状态占时 f 与贡献 fP，再以两者之比恢复状态功率 P。时间项为两组 P 均值乘 f 差，水平项为两组 f 均值乘 P 差，未共有状态只记净贡献。LoRA 相对线深谷占时从 5.33% 增至 13.78%，同时每作业有效秒均值从 5,410.67 降至 2,040.60。深谷累计时长从 288.14 到 281.20 秒，端点交叉的 25 对中有 17 对缩短、8 对增加。扩散从 1,023.55 到 372.46 秒，24 对全缩短。两任务所有交叉对的深谷占时均增加。交叉组合复用同一作业。原报告 Q3 记录 LoRA 每副本微批量与累积各为 1，名义全局批量随规模从 8 增至 64，实际成功更新和等效完成量不明。保留均值与算术分解。原报告中最长连续谷变短的描述限于严格片段，现有数据无法将片段变化直接归因于扩容，也不能把分解项用作独立系数。

**CPU 主机复用**　299 机次、62 个主机代号，45 个代号出现多次。N10742981 的四机代理范围 238.83–304.63 W，极差 65.80 W，同窗各机四卡合计的极差 13.56 W。代理最高的代号跨 4 种配置出现 9 次，9 次均为本作业最高，较同作业各机中位高 26.17–61.17 W。64 卡 LoRA 的 80 机次仅 17 个代号，15 个在该组全部 5 个作业中重复。组内作业代理均值跨 254.21–256.00 W，逐作业各机极差中位为 34.79 W。作为补充敏感性分析，对每个代号轮流计算暂不计入它时的极差，轮至上述最高代号时为 15.11 W，主表保留全部观测。无法仅据此识别物理独占、后台负载或完整 CPU 封装功率。H02、H03 仍受阻。

## 表与字段

所有表在本目录。时间 s、功率 W、电量 kWh、占比 0–1。run_id 为作业键，n 为节点数，gpu_count 为 4n，all 汇总同任务全部规模。rule 取 relative 或 fixed，split 取 absolute 或 fraction，join 取 strict、gap021、gap050。空值表示无可估分母、无事件或无可用配对。0 表示观测为零。输入路径以研究仓库为根。

- locations 每作业、阈值、切分一行。span 含缺口，valid 排除缺口，head、middle、tail 按左闭右开边界裁开。share 除以作业总深谷时间，rate 除以该段有效时间。position_groups 按任务及卡数作业等权，另列 pooled_share 汇总秒数比，deep_over_valid 为逐作业全窗深谷占时的均值。短于 360 秒的绝对切分另列 short，有命中才生成。
- event_map 每片段、合记规则一行。segment_id 回连原 dip_id 与 interval_id，block 回连 mask_id 下的掩码块。whole_missing 标记与前一段之间是否恰为一个完整缺口，joined 标记实际合记。events 每事件一行，ordinal 从零开始。left_cut、right_cut 为接触缺口或窗口边界，same_valid_block 指前件末段与本件首段所在有效块相同。两种 middle_s 仅计落在中段的有效秒，cross 标记与中段相交且跨界。conservation 按作业、阈值和合记规则比对前后累计，longest_delta 相对于严格片段。
- event_jobs 每作业、规则、切分一行。全窗值随两种切分重复，不能相加。middle 前缀只取有中段有效时间的事件，contained 要求完整落入。longest 为所选事件最长有效秒，等长取最早，longest_i 对应 ordinal。middle_max_inside 只计裁入中段的部分。censored 数外端截断件，touches_cut 包括内部缺口。start_gap 为两件起点之差，end_to_start 为后一件起点减前一件终点，均用原边界，作业内取中位数。clean 为排除截断、跨界和缺口的相邻对。event_groups 按任务及卡数等权平均有值的作业，total 为直接计数，short_jobs 为不足两件的作业，interval_jobs、clean_jobs、longest_jobs 是对应统计分母。
- state_jobs 每作业、阈值、三档状态一行。decomposition 按任务内规模对、阈值、档数、权重列各状态，0 和 1 是低、高卡数组。closure 求和并给出 residual。weighting 取 job 等权或 seconds 作业有效秒权。cross 是 8 与 64 卡的作业交叉明细。
- cpu_observations 每作业每机一行，C 为代理，G4 为该机四卡，vs_median 为相对同作业各机中位的差。cpu_hosts 与 cpu_jobs 分别按代号和作业汇总。cpu_groups 按任务与卡数统计，common 数全部作业共有的代号。cpu_leave_one 每组每代号一行，暂不计该代号后仍有主机记录的作业数为 jobs_remaining。

在修订目录运行 python -B src/z12.py --out . 后再运行 python -B tests/z12.py --out .。后者以累计时间函数、缺口两端对应的片段连接、交叉占时公式独立核验，再对照原报告与审查表，见[复核记录](../../audit/check_z12.csv)。审查材料只供对照。
"""
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',default='.')
    run(p.parse_args().out)
