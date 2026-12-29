"""Step1 inference generation. Never consumes expected values or website output tables."""
from collections import deque
from datetime import datetime, timedelta
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
import math
import numpy as np
from .common import read_json, save, dump, load

def dec(q):
    return D(q.numerator)/D(q.denominator) if isinstance(q,F) else D(q)

def layout(cfg, base):
    unit=base["nodes_per_SU"]*cfg["node_capacity_kw"]+cfg["public_it_peak_kva"]*cfg["public_it_power_factor"]
    count=int(cfg["it_capacity_mw"]*1000//unit)
    total=count*base["nodes_per_SU"]
    trained=round(cfg["training_share"]*total)
    return dict(unit_budget_kW=unit,su_count=count,total_nodes=total,training_nodes=trained,
                inference_nodes=total-trained,nodes_per_SU=base["nodes_per_SU"],
                gpu_per_node=base['gpu_per_node'],installed_budget_MW=unit*count/1000)

def rates(rows,limit):
    result=[]
    for r in rows:
        rate=D(3600)*r['completed_requests']/r['power_window_s']
        result.append({**{k:r[k] for k in ('concurrency','completed_requests','power_window_s','mean_e2el_s','p95_e2el_s')},
                       'request_per_instance_h':rate,'eligible':r['mean_e2el_s']<=limit})
    chosen=max((r for r in result if r["eligible"]),key=lambda r:r['request_per_instance_h'])
    for r in result:
        r['selected']=r is chosen
    return chosen,result

def weeks(rows,starts):
    matrix=np.full((len(starts),168),-1,dtype=np.int64)
    for r in rows:
        d,w,idx,day,h,c=map(int,[r[k] for k in ('source_week_start_day','week_hour_index','source_hour_index',
                                               'source_day','source_hour','conversation_arrivals')])
        i=starts.index(d)
        if not (0<=w<168 and idx==d*24+w==day*24+h and 0<=h<24 and c>=0 and matrix[i,w]==-1):
            raise ValueError(f'invalid source key or count {r}')
        matrix[i,w]=c
    if np.any(matrix<0):
        raise ValueError('source week missing hour')
    return matrix

def annual(matrix,seed,cut=48,length=8760):
    # Peak is evaluated on all 168 hours of the selected source week, before slicing.
    picks=np.random.Generator(np.random.PCG64(seed)).integers(0,len(matrix),size=math.ceil((cut+length)/168))
    z=matrix[picks].reshape(-1)[cut:cut+length]
    peaks=matrix.max(axis=1)[picks].repeat(168)[cut:cut+length]
    return picks,z,peaks

def ratio(c,p,alpha):
    if p==0:
        if c!=0:
            raise ValueError("zero peak with positive count")
        return F(0)
    return F(alpha)*int(c)/int(p)

def queue(online, batch, deadline=24):
    """Exact integer clock and work units. One pool-hour = den ticks."""
    if batch<0 or deadline<1 or any(x<0 for x in online):
        raise ValueError("negative demand or invalid deadline")
    den=math.lcm(batch.denominator,*{x.denominator for x in online})
    add=int(batch*den)
    fifo=deque()
    q=0
    rows=[]
    ledger=[]
    for t,x in enumerate(online):
        begin=q
        due=0
        while fifo and t-fifo[0][0]>=deadline:
            old,amount=fifo.popleft()
            q-=amount
            due+=amount
            ledger.append((old,t,'expired',amount))
        if add:
            fifo.append([t,add])
            q+=add
        demand=int(x*den)
        done=min(den,demand)
        used=weight=maxage=0
        while fifo and used<den-done:
            first=fifo[0]
            take=min(first[1],den-done-used)
            used+=take
            weight+=take*(t-first[0])
            maxage=max(maxage,t-first[0])
            ledger.append((first[0],t,'served',take))
            first[1]-=take
            q-=take
            if not first[1]:
                fifo.popleft()
        rows.append((begin,add,demand,done,demand-done,used,due,q,weight,maxage))
    ledger.extend((old,len(online),'carry',a) for old,a in fifo)
    return den,rows,ledger

def batch_rate(target,online):
    b=F(target)-sum(online,F(0))/len(online)
    if b<0:
        raise ValueError("inference target lower than online volume")
    return b

def distribution(sid,category,x,den,cut=48):
    n=len(x)
    vals=np.array([v/den for v in x])
    changes=np.diff(vals)
    boundaries=[i for i in range(1,n) if (i+cut)%168==0]
    jumps=[abs(x[i]-x[i-1]) for i in boundaries]
    return dict(scenario=sid,series=category,mean=D(sum(x))/(den*n),minimum=D(min(x))/den,maximum=D(max(x))/den,
        zero_h=x.count(0),low_h=sum(0<10*v<den for v in x),full_h=x.count(den),
        at_90pct_h=sum(10*v==9*den for v in x),at_max_h=x.count(max(x)),
        p05=np.quantile(vals,.05),p50=np.quantile(vals,.5),p95=np.quantile(vals,.95),sd=vals.std(),
        mean_abs_hourly_change=float(abs(changes).mean()),week_breaks=len(jumps),
        mean_abs_week_jump=D(sum(jumps))/(den*len(jumps)),max_abs_week_jump=D(max(jumps))/den)

def simulate(folder, sid, online, beta, n, cap, clock, deadline, stats, hist):
    den,rows,ledger=queue(online,beta,deadline)
    web=sid=='web'
    unit="requests" if web else "instance_h"
    def scale(ticks):
        return (D(ticks)*cap)/den if ticks else D(0)
    def trace():
        for h,(start,add,arr,done,lost,served,expire,end,wait,maxwait) in enumerate(rows):
            total=done+served
            r=dict(hour_index=h,time_beijing=clock[h],unit=unit,capacity=cap,queue_start=scale(start),
                online_arrivals=scale(arr),online_served=scale(done),online_unserved=scale(lost),batch_arrivals=scale(add),
                batch_served=scale(served),batch_expired=scale(expire),queue_end=scale(end),wait_work_h=scale(wait),max_wait_h=maxwait,
                rho_online_demand=D(arr)/den,rho_online_exec=D(done)/den,rho_batch_exec=D(served)/den,
                rho_exec=D(total)/den,remaining_fraction=D(den-total)/den)
            if web:
                r['active_instances']=(total*n+den-1)//den
            yield r
    save(folder/'hourly.csv',trace())
    save(folder/'batch_ledger.csv',(
        dict(arrival_hour=i,event_hour=j,event=kind,age_h=j-i,work=scale(a),unit=unit,ticks=a)
        for i,j,kind,a in ledger),['arrival_hour','event_hour','event','age_h','work','unit','ticks'])
    demand=[r[2] for r in rows]
    executed=[r[3]+r[5] for r in rows]
    for category,x in [('online',demand),('total',executed)]:
        stats.append(distribution(sid,category,x,den))
        buckets=[0]*12
        for v in x:
            buckets[0 if v==0 else 11 if v==den else 1+10*v//den]+=1
        for k,c in enumerate(buckets):
            label=['0','(0,10%)']+[f'[{i*10}%,{(i+1)*10}%)' for i in range(1,10)]+['100%']
            hist.append(dict(scenario=sid,series=category,bin=label[k],hours=c))
    sums=list(map(sum,zip(*rows)))
    qmax=max(r[7] for r in rows)
    peak=next(i for i,r in enumerate(rows) if r[7]==qmax)
    active=sum((v*n+den-1)//den for v in executed) if web else None
    summary=dict(scenario=sid,unit=unit,instances=n,ticks_per_pool_h=den,pool_capacity=cap,
        beta=dec(beta),online=scale(sums[3]),unserved=scale(sums[4]),batch_arrivals=scale(sums[1]),batch=scale(sums[5]),
        expired=scale(sums[6]),end=scale(rows[-1][7]),expired_share=D(sums[6])/sums[1] if sums[1] else None,
        max_queue=scale(qmax),first_peak=clock[peak] if qmax else '',backlog_h=sum(r[7]>0 for r in rows),
        backlog_gt_1e_9_h=sum(scale(r[7])>D('1e-9') for r in rows),
        mean_wait_h=D(sums[8])/sums[5] if sums[5] else None,max_wait_h=max(r[9] for r in rows) if sums[5] else None,
        avg_exec_ratio=D(sum(executed))/(den*len(rows)),active_instance_h=active,
        active_share=D(active)/(n*len(rows)) if web else None,
        low_online_to_ge10_h=sum(0<10*x<den and 10*y>=den for x,y in zip(demand,executed)),
        zero_online_to_positive_h=sum(x==0 and y>0 for x,y in zip(demand,executed)),
        full_from_backlog_h=sum(y==den and x+int(beta*den)<den for x,y in zip(demand,executed)))
    save(folder/'examples.csv',(dict(example=l,**r) for l,r in zip(['first','first_max_queue','last'],
        [next(trace()),next(r for r in trace() if r['hour_index']==peak),list(trace())[-1]])))
    return summary

def generate(bundle,out,override_seed=None):
    with localcontext() as ctx:
        ctx.prec=38
        return build(bundle,out,override_seed)

def build(bundle,out,override_seed):
    protocol=read_json(bundle/'experiment.json')
    c=protocol['inference']
    cfg=read_json(bundle/'case_50mw/config.json')
    base=read_json(bundle/'inputs/reference_case.json')
    year=cfg['year']
    origin=datetime(year,1,1)
    hours=(datetime(year+1,1,1)-origin).days*24
    cut=origin.weekday()*24
    if hours!=protocol['calendar']['hours'] or c['initial_queue']!=0 or c['reservation']!=0:
        raise ValueError("Step1 applies to one normal year, empty initial queue, no reservation")
    if cfg['online_peak_fraction']!=c['alpha'] or cfg['batch_deadline_hours']!=c['deadline_h'] or set(cfg['inference_month_factors'])!={1}:
        raise ValueError('paired experiment requires the reference alpha, deadline and unit monthly factors')
    seed=cfg['inference_seed'] if override_seed is None else override_seed
    clock=[str(origin+timedelta(hours=h)) for h in range(hours)]
    ref=out/'results/reference'
    target=out/'results/proposed'
    capacity=layout(cfg,base)
    instances=capacity['inference_nodes']//base['nodes_per_instance']
    chosen,rr=rates(read_json(bundle/'inputs/glm53_performance.json')['rows'],cfg['mean_response_limit_s'])
    pool=instances*chosen['request_per_instance_h']
    save(ref/'capacity_benchmark.csv',rr)
    dump(ref/'capacity.json',dict(**capacity,selected_concurrency=chosen['concurrency'],
        capacity_requests_per_instance_h=chosen['request_per_instance_h'],pool_capacity_requests_h=pool))
    starts=sorted(c['source_week_start_days'])
    a=weeks(load(bundle/'inputs/burst_weeks.csv'),starts)
    save(target/'source_weeks.csv',[dict(start_day=i,total=r.sum(),peak=r.max(),min_count=r.min(),zeros=int((r==0).sum()),
        mean=r.mean(),peak_mean=r.max()/r.mean() if r.mean() else None,peak_hour=r.argmax(),
        **{f'corr_day{j}':np.corrcoef(r,b)[0,1] if r.max()!=r.min() and b.max()!=b.min() else None for j,b in zip(starts,a)})
        for i,r in zip(starts,a)])
    save(target/'source_curve.csv',(dict(start_day=i,hour=h,count=int(v),relative=dec(ratio(v,r.max(),1)))
        for i,r in zip(starts,a) for h,v in enumerate(r)))
    picks,z,p=annual(a,seed,cut,hours)
    alpha=c['alpha']
    if z.max()<=0:
        raise ValueError('zero annual weight')
    glob=[ratio(x,z.max(),alpha) for x in z]
    weekly=[ratio(x,y,alpha) for x,y in zip(z,p)]
    path=[]
    for j,i in enumerate(picks):
        offset=j*168-cut
        left=max(0,offset)
        right=min(hours,offset+168)
        path.append(dict(block=j,draw_index=i,start_day=starts[i],monday=str(origin+timedelta(hours=offset)),
            begin=left,end_exclusive=right,hours=right-left,week_peak=a[i].max(),retained_peak=z[left:right].max(),
            zero_week=int(a[i].max()==0),weekly_rho_max=dec(max(weekly[left:right]))))
    save(target/'week_draws.csv',path)
    trace=[]
    for h,x in enumerate(z):
        j,w=divmod(h+cut,168)
        d=starts[picks[j]]
        trace.append(dict(hour_index=h,time_beijing=clock[h],block=j,start_day=d,week_hour=w,source_hour_index=d*24+w,
            count=x,global_peak=z.max(),week_peak=p[h],rho_global=dec(glob[h]),rho_weekly=dec(weekly[h])))
    save(target/'trace.csv',trace)
    save(target/'week_jumps.csv',[dict(hour_index=i,time=clock[i],source_before=trace[i-1]['start_day'],
        source_after=trace[i]['start_day'],global_delta=dec(glob[i]-glob[i-1]),weekly_delta=dec(weekly[i]-weekly[i-1]))
        for i in range(168-cut,hours,168)])
    paired=[]
    for k in range(c['paired_seed_start'],c['paired_seed_end_inclusive']+1):
        ids,x,y=annual(a,k,cut,hours)
        g=float(alpha)*x.mean()/x.max()
        w=float(alpha)*np.divide(x,y,out=np.zeros(len(x)),where=y!=0).mean()
        paired.append(dict(seed=k,global_mean=g,weekly_mean=w,difference=w-g,start_days=' '.join(str(starts[i]) for i in ids)))
    save(target/'paired.csv',paired)
    save(target/'paired_quantiles.csv',[dict(metric=k,**dict(zip(['p05','p50','p95'],
        np.quantile([r[k] for r in paired],[.05,.5,.95],method='linear')))) for k in ('global_mean','weekly_mean','difference')])
    stats, hist, totals=[],[],[]
    wb=batch_rate(cfg['inference_demand_fraction'],glob)
    totals.append(simulate(ref,'web',glob,wb,instances,pool,clock,c['deadline_h'],stats,hist))
    for spec in c['scenarios']:
        if spec['id']=='web':
            continue
        values=spec['beta'] if isinstance(spec['beta'],list) else [spec['beta']]
        for b in values:
            name=('global' if spec['normalize']=='annual_peak' else 'weekly')+f"_b{int(100*b):02d}_n{spec['n']}"
            totals.append(simulate(target/name,name,glob if name.startswith('global') else weekly,F(b),spec['n'],D(spec['n']),
                                   clock,c['deadline_h'],stats,hist))
    save(ref/'summary.csv',totals[:1])
    save(target/'summary.csv',totals[1:])
    save(target/'distributions.csv',stats)
    save(target/'histogram.csv',hist)
    return totals
