"""Rebuild plan experiments. Generator and evaluator have separate inputs and entry points."""
from __future__ import annotations
from pathlib import Path
import argparse, hashlib, math, shutil
from collections import defaultdict
import numpy as np
from plan_generate import (J,read,write,dump,load,require,registry,generate,aggregate,curve,rows_of_curve,span,digest)

HERE=Path(__file__).resolve().parents[1]
ORIGIN='2027-01-01T00:00:00+08:00'
DEFAULT_SEED=2412
def group(key,first,n,reg,tier,business,start=0,end=None,mode='ongoing',**kw):
    return dict(id=key,cards=list(range(first,first+n)),start_s=start,registry_id=reg,
                tier=tier,business=business,mode=mode,**({'end_s':end} if end is not None else {}),**kw)

def base(plan_id,case,n,seconds,groups,note,**kw):
    return dict(id=plan_id,scenario=case,gpu='H100',origin=ORIGIN,duration_s=seconds,installed=n,
                assumption=note,groups=groups,**kw)

def toy(data,c):
    """Translate only planning fields of the supplied problem, no expected result access."""
    models={}
    groups=[]
    for i,g in enumerate(c['groups']):
        mode=g['mode']
        if mode=='ongoing':
            q=data['pulse']
            mean=(q['high_W_card']*q['high_s']+q['low_W_card']*q['low_s'])/(q['high_s']+q['low_s'])
            p=dict(base_W=mean,high_W=q['high_W_card'],low_W=q['low_W_card'],
                   stage_W=mean,high_s=q['high_s'],low_s=q['low_s'])
            require(g['start_s']==0,'ongoing_at_origin')
        else:
            q=data['startup']
            d=q[mode+'_s']
            p=dict(base_W=q['body_W_card'],start_s=d,loss_Wh=(q['body_W_card']-q['start_W_card'])*d/3600)
        models[mode]=dict(gpu=data['hardware'],cards=len(g['cards']),tier='toy',business='',domain='card_share',p=p)
        groups.append(dict(**g,id=f'g{i+1}',registry_id=mode,tier='toy'))
    plan=base('toy',c['id'],c['installed'],c['duration_s'],groups,'独立算术样例，合成数值',other_W_card=data['idle_W_card'])
    plan.update(gpu=data['hardware'],origin=data['origin'])
    return plan,models

def validate_resource(spec):
    now=0
    for r in spec['periods']:
        require(all(type(x) is int and x>=0 for x in r.values()),'nonnegative_integer')
        require(now==r['from_s']<r['to_s']<=86400,'coverage')
        require(r['idle']+r['running']==spec['installed'],'balance')
        require((r['full_groups'],r['extra_group_cards'])==divmod(r['running'],spec['group_size']),'groups')
        now=r['to_s']
    require(now==86400,'coverage')

def resource(spec,days,tier,case,size=16,skip4=False,measure='full'):
    """The named resource fixture is periodic. Coalesce persistent groups across all dates."""
    validate_resource(spec)
    require(24*days>0 and 896%size==0,'size')
    if tier=='B1':
        business='LoRA'
        def key(n):
            return f'S01_LoRA_{n}_{measure}'
        note='16 卡 LoRA，4 卡无同业务参数。' if not skip4 else '16 卡 LoRA，只允整组。'
    elif tier=='B0':
        business=''
        def key(n):
            return f'S01_B0_{n}_{measure}'
        note=f'仅硬件与编组，{size} 卡主体组。4 卡历史单一业务。'
    else:
        business=''
        def key(n):
            return ''
        note='原题仅核对资源，未给功率参数。'
    periods=spec['periods']
    running=[r['running'] if not skip4 else (r['running']//16)*16 for r in periods]
    keep=min(running)
    require(keep%size==0,'persistent_groups')
    groups=[group(f'base{i:03}',i*size,size,key(size),tier,business) for i in range(keep//size)]
    for day in range(days):
        for j,(r,total) in enumerate(zip(periods,running)):
            if total>keep:
                count=total-keep
                groups.append(group(f'add{day:03}_{j}',keep,count,key(count),tier,business,
                                    day*86400+r['from_s'],day*86400+r['to_s'],'proxy'))
    p=base('capacity',case,spec['installed'],days*86400,groups,note+'全时接续，年龄未知，新增组按给定水平接入，空闲待补。',scales_s=[900,3600])
    if tier=='none':
        p['gpu']='unspecified'
    return p

def calendar():
    reg='S01_LoRA_16_headless'
    groups=[group('g1',0,16,reg,'B1','LoRA',mode='enter')]
    yield base('entry','demo',16,3600,groups,'单组外生入场，启动一次，任务量未知。',scales_s=[1,60,900,3600])
    for change in ['continuous','restart','reserve']:
        groups=[]
        if change=='continuous':
            groups=[group('g1',0,16,reg,'B1','LoRA',mode='enter')]
        else:
            for i in range(6):
                left=14400*i
                delay=300 if change=='reserve' and i else 0
                if delay:
                    groups.append(group(f'r{i}',0,16,'','B1','',left,left+delay,'reserved'))
                groups.append(group(f'g{i+1}',0,16,reg,'B1','LoRA',left+delay,left+14400,'enter'))
        yield base('turnover',change,16,86400,groups,'0时入场，分别连续、每4小时换批、换批预留5分钟已分配未执行。')
    groups=[group('persistent',0,16,reg,'B1','LoRA'),
            group('initial',16,16,reg,'B1','LoRA',0,48*3600,'enter'),
            group('pause',16,16,'','B1','',48*3600,48*3600+900,'reserved'),
            group('split_A',16,8,'S01_LoRA_8_headless','B1','LoRA',48*3600+900,120*3600,'enter'),
            group('split_B',24,8,'S01_LoRA_8_headless','B1','LoRA',48*3600+900,120*3600,'enter'),
            group('joined',16,16,reg,'B1','LoRA',120*3600,None,'enter')]
    yield base('week','regroup',40,168*3600,groups,'持续组跨日，另一组退出后预留15分钟，拆两组再合并。均为新入场，无任务完工推断。')
    for n in (8,16,32,64):
        for b in ('B0','LoRA','SD'):
            key=f'S01_{b}_{n}_full'
            gs=[group('g1',0,n,key,'B0' if b=='B0' else 'B1','' if b=='B0' else b)]
            yield base('contrast',f'{b}_{n}',n,3600,gs,'相同外部1小时，同档全窗标定。')
    for reg in ('pulse_now','pulse_later','pulse_level','pulse_aged'):
        gs=[group('g1',0,16,'S01_SD_16_'+('pulse_now' if reg=='pulse_aged' else reg),'B1','SD',
                  phase_s=0,age_s=600 if reg=='pulse_aged' else 0)]
        yield base('order',reg,16,3600,gs,'扩散长谷密集段立即出现、推迟15分钟或已进行600秒，对照同周期均值平台。')

def phase_plan(models,case,seed):
    key='S01_SD_16_pulse_now'
    p=models[key]['p']
    period=p['high_s']+p['low_s']
    groups=[]
    for i in range(8):
        phase={'aligned':0,'partial':(i%2)*period/2,'spread':i*period/8,'random':'random'}[case]
        groups.append(group(f'joint{i}',i*16,16,key,'B1','SD',phase_s=phase,
                           sync_group={'aligned':'all','partial':str(i%2)}.get(case,str(i))))
    return base('phase',case,8*16,3600,groups,'同一历史阶段联合参数，8组各16卡，全时运行，密集段共同开场，其后回普通平台。',seed=seed,scales_s=[1,60,900,3600])


def fit_registry(repo,out):
    h=repo/'Training/step3/revision/results'
    jobs=[r for r in read(h/'jobs.csv') if r['source']=='S01' and r['hardware']=='H100' and r['quality']=='full']
    require(len(jobs)==46,'S01_count')
    params=[]
    def add(key,model,tier,business,n,stage,name,value,sample,ids,method,note,ev):
        unit='s' if name.endswith('_s') else 'Wh/card' if name.endswith('_Wh') else 'W/card'
        params.append(dict(registry_id=key,split_id='candidate_all_S01_v1',model_id=model,tier=tier,gpu='H100',cards=n,
                           business=business,domain='card_share',expression=model,stage=stage,parameter=name,value=value,unit=unit,
                           lower=min(sample) if sample else None,upper=max(sample) if sample else None,role=method,
                           source_scope='S01 | node4_mean / 4',n_groups=len(ids),assumption=note,fallback='留空，列缺参数卡时',
                           evidence='../step3/revision/results/'+ev,run_ids=' '.join(ids)))
    for n in (4,8,16,32,64):
        for b in ('B0','LoRA','SD'):
            rows=[r for r in jobs if int(r['active_cards'])==n and (b=='B0' or r['task']==b)]
            if not rows:
                continue
            for level in ('full','headless'):
                key=f'S01_{b}_{n}_{level}'
                rowspec={'base_W':('per_card_'+level+'_W',1)}
                if level=='headless':
                    rowspec.update(start_s=('head_valley_s',1),loss_Wh=('head_deficit_Wh4',4))
                for name,(field,divisor) in rowspec.items():
                    sample=[float(r[field])/divisor for r in rows]
                    add(key,'F' if level=='full' else 'H/S','B0' if b=='B0' else 'B1','' if b=='B0' else b,n,
                        'base' if name=='base_W' else 'entry',name,math.fsum(sample)/len(sample),sample,[r['run_id'] for r in rows],
                        '同档逐作业等权，界为样本极值',('全窗水平已含历史首段影响' if level=='full' else '仅去首，已运行取基值，入场叠矩形损失')+
                        ('。仅扩散样本' if n==4 else ''),'jobs.csv')
    ep=next(r for r in read(h/'episodes.csv') if r['episode_id']=='N10742981:long60:01')
    require(ep['qualifies_3']=='True','pulse_support')
    outside=next(r for r in read(h/'stage/regions.csv') if r['run_id']=='N10742981' and r['scheme']=='partition')
    x=lambda k:float(ep[k])
    T=x('T_s')
    # Transition is included in high. Use exact original weighted mean for the composite state.
    hi=x('H_s')+x('X_s')
    lo=x('L_s')
    high=(x('PH_W')*x('H_s')+x('PX_W')*x('X_s'))/hi/4
    low=x('PL_W')/4
    mid=(high*hi+low*lo)/(hi+lo)
    require(abs(mid-x('card_W'))<1e-7,'stage_mean')
    for variant in ('pulse_now','pulse_later','pulse_level'):
        start=900 if variant=='pulse_later' else 0
        fields=dict(base_W=float(outside['outside_W']),stage_at_s=start,stage_length_s=x('valid_s'),stage_W=mid,
                    high_s=T*hi/(hi+lo),low_s=T*lo/(hi+lo),high_W=mid if variant=='pulse_level' else high,low_W=mid if variant=='pulse_level' else low)
        for name,value in fields.items():
            add(f'S01_SD_16_{variant}','stage' if variant=='pulse_level' else 'stage+pulse','B1','SD',16,
                'outside' if name=='base_W' else 'dense',name,value,[],['N10742981'],'外部情景' if name=='stage_at_s' else '首段联合等效',
                'long60:01 有截断与缺口。过渡并入高态，以有效时长设定情景长度，事后可辨仅作压力试算。',
                'stage/regions.csv' if name=='base_W' else 'episodes.csv')
    write(out/'registry/parameters.csv',params)
    return registry(out/'registry/parameters.csv')

def make_plan_summary(plan,seed,arr,step,full):
    assert np.all(arr[:,2]>=0)
    total=next(rows_of_curve(arr,0,plan))
    ref=dict(plan_id=plan['id'],scenario_id=plan['scenario'],seed=seed)
    complete=total['total_kWh'] is not None
    result=dict(**ref,**total,peak_W=None,peak_scale_s=None,assumption=plan['assumption'],
                limits='情景，无精度含义' if complete else '有未估卡时，整池量留空，分项另列。')
    rows=[]
    ldc=[]
    for k in step:
        e,v,u=curve(arr,k)
        d=np.diff(e)
        # Declared examples start at midnight and use equal complete bins, except explicit toy tails.
        w=v[:,6:].sum(axis=1)/d
        eligible=abs(d-k)<1e-6
        scope='total' if complete else 'known_components'
        if total['known_kWh'] is None:
            scope='none'
        n_ok=int(eligible.sum())
        stats=dict(peak_W=None,minimum_W=None,q05_W=None,q50_W=None,q95_W=None,ramp_W=None,peak_at_s=None,mean_W=None)
        if scope!='none' and n_ok:
            values=w[eligible]
            index=int(np.argmax(values))
            quantiles=np.quantile(values,[.05,.50,.95])
            delta=abs(np.diff(w))[eligible[:-1]&eligible[1:]]
            stats.update(peak_W=max(values),minimum_W=min(values),q05_W=quantiles[0],q50_W=quantiles[1],q95_W=quantiles[2],
                         ramp_W=max(delta) if len(delta) else None,peak_at_s=e[:-1][eligible][index],mean_W=values.mean())
            if k==900 and complete:
                result.update(peak_W=stats['peak_W'],peak_scale_s=k)
            if ('capacity'==plan['id'] and k==900) or ('phase'==plan['id'] and k==1 and full):
                unique,freq=np.unique(np.round(values,4),return_counts=True)
                accum=0
                for p,m in zip(unique[::-1],freq[::-1]):
                    ldc.append(dict(**ref,scope=scope,scale_s=k,from_s=accum,to_s=accum+m*k,mean_W=p))
                    accum+=m*k
        rows.append(dict(**ref,scale_s=k,scope=scope,full_windows=n_ok,partial_windows=len(w)-n_ok,**stats,
                         known_kWh=total['known_kWh'],total_kWh=total['total_kWh'],
                         closure_kWh=abs(math.fsum(v[:,6:].sum(axis=1))/3600000-(total['known_kWh'] or 0))))
    return result,rows,ldc

def rebuild(repo,out):
    final=out/'results/plan'
    final.mkdir(parents=True,exist_ok=True)
    fixtures=HERE/'plans/plans.json'
    if fixtures.resolve()!=(out/'plans/plans.json').resolve():
        (out/'plans').mkdir(parents=True,exist_ok=True)
        shutil.copyfile(fixtures,out/'plans/plans.json')
    data=load(fixtures)
    models=fit_registry(repo,out)
    spec=data['schedule_only']
    plans=list(calendar())
    for days in [1,365]:
        for tier in ['B1','B0','none']:
            plans.append(resource(spec,days,tier,f'{tier}_{days}d'))
    for size in [8,32]:
        plans.append(resource(spec,1,'B0',f'B0_size{size}',size=size))
    plans.append(resource(spec,365,'B1','B1_896',skip4=True))
    plans.append(resource(spec,365,'B1','B1_ongoing',measure='headless'))
    plans.extend(phase_plan(models,case,DEFAULT_SEED) for case in ('aligned','partial','spread'))
    plans.extend(phase_plan(models,'random',s) for s in range(DEFAULT_SEED,DEFAULT_SEED+64))
    schedules=[]
    pools=[]
    summaries=[]
    ldc=[]
    runs=[]
    events_out=[]
    toy_events=[]
    short=[]
    for c in data['toy_cases']:
        p,m=toy(data,c)
        sched,events,state=generate(p,m)
        toy_events.extend(events)
        schedules.extend(sched)
        arr=aggregate(events,p['installed'])
        total,met,dist=make_plan_summary(p,DEFAULT_SEED,arr,[1,60,900,3600],True)
        pools.append(total)
        summaries.extend(met)
    for p in plans:
        case=p['scenario']
        seed=p.get('seed',DEFAULT_SEED)
        scenario=p['id']
        keep=seed==DEFAULT_SEED
        if keep:
            dump(out/f'plans/{case}.json',p)
        schedule,events,state=generate(p,models,seed)
        arr=aggregate(events,p['installed'])
        schedules.extend(schedule)
        large=p['duration_s']>7*86400
        scales=p.get('scales_s',[1,60,900,3600] if p['duration_s']==3600 else [60,900,3600])
        total,met,dist=make_plan_summary(p,seed,arr,scales,keep)
        summaries.extend(met)
        pools.append(total)
        ldc.extend(dist)
        rec=dict(plan_id=scenario,scenario_id=case,seed=seed,plan=f'plans/{case}.json',groups=len(schedule),
                 events=len(events),plan_library_seed_sha256=state['identity'],event_sha256=digest(events),events_saved=keep)
        if keep:
            events_out.extend(events)
            if large and case in ('B0_365d','B1_365d'):
                for k in [900,3600]:
                    write(final/f'{case}_{k}.csv',rows_of_curve(arr,k,p))
            if not large:
                for k in scales:
                    for row in rows_of_curve(arr,k,p):
                        short.append(dict(plan_id=scenario,scenario_id=case,seed=seed,**row))
        runs.append(rec)
    write(out/'plans/schedule.csv',schedules)
    write(out/'results/pool.csv',pools)
    write(final/'metrics.csv',summaries)
    write(final/'duration.csv',ldc)
    write(final/'runs.csv',runs)
    annual=[]
    for case in ('B0_365d','B1_365d'):
        monthly=defaultdict(list)
        for r in read(final/f'{case}_3600.csv'):
            monthly[r['local_start'][:7]].append(r)
        monthly['2027']=[r for g in monthly.values() for r in g]
        for month,items in monthly.items():
            row=dict(scenario_id=case,calendar=month,hours=len(items))
            for k in ['installed_card_h','allocated_card_h','running_card_h','unknown_card_h','active_unknown_h','other_unknown_h','active_kWh','known_kWh','total_kWh']:
                row[k]=math.fsum(float(r[k]) for r in items) if all(r[k] for r in items) else None
            annual.append(row)
    write(final/'annual.csv',annual)
    write(final/'events.csv',events_out)
    write(final/'toy_events.csv',toy_events)
    write(final/'curves.csv',short)
    # User-facing evaluator example. The observation is synthetic and is never read by generate().
    samples=[(0,200,1400,1500,1),(200,240,1500,9000,1),(240,901,9000,9800,1),(901,904,None,None,0),
             (904,1800,9800,10000,1),(1800,3600,10000,9100,1)]
    write(out/'plans/synthetic_observed.csv',[dict(group_key='g1',domain='group',start_s=a,end_s=b,left_W=l,right_W=r,valid=z,
                                                  note='合成线性观测，用于检验接口，不得报告为实测精度') for a,b,l,r,z in samples])
    sensitivity=[]
    for step in [1,60,900,3600]:
        sub=[r for r in summaries if r['scenario_id']=='random' and r['scale_s']==step]
        for field in ('total_kWh','peak_W','q95_W','ramp_W'):
            if sub[0][field] is None:
                continue
            z=np.array([r[field] for r in sub])
            for n in (8,16,32,64):
                vals=z[:n]
                sensitivity.append(dict(scale_s=step,metric=field,n=n,minimum=min(vals),mean=vals.mean(),median=np.median(vals),
                                        maximum=max(vals),sd=np.std(vals,ddof=1),delta_vs64=vals.mean()-z.mean(),
                                        first_half_minus_second=vals[:n//2].mean()-vals[n//2:].mean()))
    write(final/'phase_stability.csv',sensitivity)
    # Save a split-state example with a running phase and a real month change.
    month=load(out/'plans/random.json')
    month['origin']='2027-01-31T23:50:00+08:00'
    month['scenario']='resume'
    dump(out/'plans/resume.json',month)
    _,_,cursor=generate(month,models,DEFAULT_SEED,until_s=600)
    dump(out/'plans/state.json',cursor)
    print('OK scenarios',len(pools),'registry IDs',len(models),'schedule rows',len(schedules),'phase trials',64,flush=True)
    from plan_graph import draw
    draw(out,short,ldc,summaries,pools)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    args=ap.parse_args()
    rebuild(args.repo.resolve(),args.out.resolve())

