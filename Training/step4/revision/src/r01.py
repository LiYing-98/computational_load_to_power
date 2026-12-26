"""R01 fixed plan regression. Only write into the requested output tree."""
from __future__ import annotations
import argparse, sys, math, json, subprocess
from collections import defaultdict
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import numpy as np
from plan_generate import registry,generate,aggregate,rows_of_curve,stats,duration,digest,load,read,write,dump
from plan_evaluate import evaluate
from plan_legacy import toy
V=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(V/'tests'))

def as_digest(events):
    # Remove only fields newly added to the public interchange.
    return digest([{k:v for k,v in r.items() if k not in ('timezone','clock_origin','card_ids')} for r in events])

def windows(z):
    keys='plan_id scenario seed group_key domain clock timezone origin start_s end_s width_s scale_s known_support_s measured_support_s known_card_h unknown_card_h known_kWh total_kWh known_supported_W'.split()
    r={k:z[k] for k in keys}
    r.update(total_W=z['mean_W'],is_partial=z['partial'])
    for k in 'scope eligible exclusion previous_adjacent delta_W local_start known_W running_card_h allocated_card_h installed_card_h active_unknown_h allocated_idle_unknown_h other_unknown_h active_known_kWh allocated_idle_known_kWh other_known_kWh set_code within_change coverage_delta_W'.split():
        r[k]=z[k]
    return r

def all_cases(old,lib,folder):
    for row in read(old/'results/plan/runs.csv'):
        p=load(old/row['plan'])
        yield p,lib,int(row['seed']),row
    d=load(old/'plans/plans.json')
    for case in d['toy_cases']:
        p,m=toy(d,case)
        yield p,m,2412,{}

def pool(old,lib,out):
    folder=out/'results/r01'
    oldscore={(r['scenario_id'],int(r['seed']),int(r['scale_s'])):r for r in read(old/'results/plan/metrics.csv')}
    baseline={(r['scenario_id'],int(r['seed'])):r for r in read(old/'results/pool.csv')}
    scores=[]
    totals=[]
    annual=[]
    saved=[]
    ldc=[]
    transitions=[]
    runs=[]
    for p,m,seed,row in all_cases(old,lib,folder):
        case=p['scenario']
        prior=baseline[case,seed]
        schedule,events,st=generate(p,m,seed)
        runs.append(dict(plan_id=p['id'],scenario=case,seed=seed,plan=row.get('plan','plans/plans.json'),n_groups=len(schedule),
                         n_events=len(events),event_digest=digest(events),old_schema_digest=as_digest(events),old_digest=row.get('event_sha256'),
                         old_schedule_equal=as_digest(events)==row['event_sha256'] if row else None))
        arr=aggregate(events,p['installed'])
        ref=dict(plan_id=p['id'],scenario=case,seed=seed)
        with_seed=dict(p,seed=seed)
        overall=next(rows_of_curve(arr,0,with_seed))
        top=windows(overall)
        for k in ('running_card_h','allocated_card_h','installed_card_h','unknown_card_h','known_kWh','total_kWh'):
            top['old_'+k]=prior[k]
        totals.append(top)
        if case=='reserve':
            write(folder/'reserve_events.csv',events)
        for scale in sorted(k for name,s,k in oldscore if case==name and s==seed):
            bins=list(rows_of_curve(arr,scale,with_seed))
            current=stats(bins)
            original=oldscore[case,seed,scale]
            score=dict(**ref,scale_s=scale,**current)
            for k in ['scope','full_windows','minimum_W','peak_W','q05_W','q50_W','q95_W','ramp_W','mean_W','known_kWh','total_kWh']:
                score['old_'+k]=original[k]
            scores.append(score)
            if seed==2412:
                for item in duration(bins):
                    ldc.append(dict(**ref,scope=current['scope'],scale_s=scale,from_s=item['from_s'],to_s=item['to_s'],mean_W=item['known_W']))
            if case in ('reserve','demo','regroup','restart','B0_1d','B1_1d') and scale>=60:
                saved.extend(windows(r) for r in bins)
            if case in ('B0_365d','B1_365d'):
                write(folder/f'{case}_{scale}.csv',({k:r[k] for k in ['start_s','end_s','local_start','installed_card_h','allocated_card_h','running_card_h',
                     'unknown_card_h','active_unknown_h','other_unknown_h','known_kWh','total_kWh','known_W','mean_W','known_support_s','eligible',
                     'set_code','delta_W','coverage_delta_W']} for r in bins))
                groups=defaultdict(list)
                for b in bins:
                    groups[b['local_start'][:7]].append(b)
                groups['2027']=bins
                for month,subset in groups.items():
                    entry=dict(**ref,calendar=month,scale_s=scale,windows=len(subset),hours=len(subset)*scale/3600)
                    for k in ['installed_card_h','allocated_card_h','running_card_h','unknown_card_h','active_unknown_h','other_unknown_h','known_kWh','total_kWh']:
                        entry[k]=math.fsum(v[k] for v in subset) if all(v[k] is not None for v in subset) else None
                    annual.append(entry)
            if case=='reserve':
                last=None
                for b in bins:
                    legacy=0. if b['known_W'] is None else b['known_W']
                    transitions.append(dict(scale_s=scale,start_s=b['start_s'],end_s=b['end_s'],known_support_s=b['known_support_s'],
                        old_input_W=legacy,old_delta_W=abs(legacy-last) if last is not None else None,
                        revised_input_W=b['known_supported_W'] if b['eligible'] else None,
                        revised_delta_W=b['delta_W'],known_contribution_W=b['known_W'],exclusion=b['exclusion']))
                    last=legacy
    write(folder/'pool.csv',totals)
    write(folder/'metrics.csv',scores)
    write(folder/'annual.csv',annual)
    write(folder/'duration.csv',ldc)
    write(folder/'reserve.csv',transitions)
    write(folder/'runs.csv',runs)
    return saved

def clock_cases(base,lib,out):
    root=out/'results/r01'
    p=load(base/'plans/demo.json')
    off=dict(p,scenario='offgrid',origin='2027-01-01T00:05:00+08:00')
    midnight=dict(p,scenario='midnight',origin='2027-01-31T23:59:00+08:00',duration_s=960)
    aged=dict(midnight,scenario='aged',origin='2027-02-01T00:00:00+08:00',duration_s=900,
              groups=[dict(p['groups'][0],mode='ongoing',age_s=60)])
    for plan in [off,midnight,aged]:
        dump(out/f"plans/{plan['scenario']}.json",plan)
    # Old program invoked as a separate process. It reads only frozen inputs.
    for name in ['aged','offgrid']:
        subprocess.run([sys.executable,'-B',str(base/'src/plan_generate.py'),'--plan',str(out/f'plans/{name}.json'),
                        '--registry',str(base/'registry/parameters.csv'),'--out',str(root/f'old_{name}')],check=True)
    history=read(base/'plans/synthetic_observed.csv')
    observed=[dict(r,plan_id=off['id'],clock_origin=off['origin'],timezone='+08:00') for r in history]
    write(out/'plans/offgrid_observed.csv',observed)
    subprocess.run([sys.executable,'-B',str(base/'src/plan_evaluate.py'),'--intervals',str(root/'old_offgrid/intervals.csv'),
                    '--observed',str(out/'plans/offgrid_observed.csv'),'--out',str(root/'old_score')],check=True)
    events=generate(off,lib)[1]
    write(root/'offgrid_events.csv',events)
    scores=[]
    details=[]
    for clock in ('calendar','relative'):
        for shift,cov in [(0,.95),(0,.99),(30,.95)]:
            w,z=evaluate(events,observed,'g1',shift,cov,clock)
            for r in w+z:
                r['shift_s']=shift
            details.extend(w)
            scores.extend(z)
    write(root/'aligned_windows.csv',details)
    write(root/'aligned_scores.csv',scores)
    saved=[]
    for mode in ('calendar','relative'):
        for step in (60,900,3600):
            for z in rows_of_curve(aggregate(events,16),step,off,None if mode=='calendar' else 0):
                r=windows(z)
                r['clock']=mode
                ref=next(x for x in details if x['clock']==mode and x['shift_s']==0 and x['min_coverage']==.95 and
                         x['scale_s']==step and x['start_s']==r['start_s'])
                r['measured_support_s']=ref['measured_support_s']
                saved.append(r)
    replay=[]
    segments=[]
    blocks=[]
    def replay_case(case,plan,mode,cursor=None,until=None,obj=None):
        seed=plan.get('seed',2412)
        schedules,ev,st=generate(plan,lib,seed,cursor,until)
        handle=f'{case}_{mode}'
        folder=root/'continuation'
        dump(folder/f'{handle}.json',st)
        if obj is not None:
            obj.extend(ev)
        arr=aggregate(ev,plan['installed'])
        ws=list(rows_of_curve(arr,900,plan))
        if case in ('midnight','independent','mature','unknown_age'):
            segments.extend(dict(path=handle,**row) for row in ev)
            saved.extend(dict(windows(z),scenario=handle) for z in ws)
            z=ws[-1]
        else:
            z=next(rows_of_curve(arr,0,plan))
        replay.append(dict(test_id=case,mode=mode,plan_digest=st['identity'],seed=seed,start_s=z['start_s'],end_s=z['end_s'],
            clock_origin=plan['origin'],age_s=plan['groups'][0].get('age_s'),stage_in=ev[0]['stage'],stage_out=ev[-1]['stage'],
            phase_s=json.dumps(st['phase_at_entry_s'],sort_keys=True),unknown_card_h=z['unknown_card_h'],
            initial_state=digest(cursor) if cursor else '',final_state=digest(st),mean_W=z['mean_W'],energy_kWh=z['total_kWh'],
            status='OK',reason='unknown_components' if z['total_kWh'] is None else '',evidence=f'results/r01/continuation/{handle}.json',
            running_card_h=z['running_card_h'],known_kWh=z['known_kWh'],group_intervals=len(ev),record_start_s=arr[0,0],record_end_s=arr[-1,1]))
        return load(folder/f'{handle}.json')
    for case,plan,cuts in [('midnight',midnight,[60]),('arbitrary',p,[11.343,172.22,1198.217]),
                 ('phase_month',load(base/'plans/resume.json'),[600,712.456,1217]),
                 ('reserve',load(base/'plans/reserve.json'),[14370,14423,14708,36000]),
                 ('regroup',load(base/'plans/regroup.json'),[172803,173801.6,431801])]:
        one=[]
        split=[]
        direct=replay_case(case,plan,'direct',obj=one)
        state=None
        for j,cut in enumerate(cuts+[None]):
            state=replay_case(case,plan,f'part{j+1}',state,cut,split)
        arr,joined=[aggregate(es,plan['installed']) for es in (one,split)]
        edges=np.union1d(arr[:,0],joined[:,0])
        def align(a):
            return a[np.searchsorted(a[:,0],edges,'right')-1,2:11]
        x,y=align(arr),align(joined)
        def energy(a):
            return math.fsum((r[1]-r[0])*sum(r[8:11])/3600000 for r in a)
        def card(a):
            return math.fsum((r[1]-r[0])*r[2]/3600 for r in a)
        blocks.append(dict(case=case,cuts_s=json.dumps(cuts),same_final_state=state==direct,same_random_phase=state['phase_at_entry_s']==direct['phase_at_entry_s'],
                           max_status_gap=np.max(np.abs(x[:,:6]-y[:,:6])),max_W_gap=np.max(np.abs(x[:,6:]-y[:,6:])),
                           direct_known_kWh=energy(arr),continued_known_kWh=energy(joined),running_card_h=card(arr),continued_card_h=card(joined)))
    replay_case('independent',aged,'age60')
    for case,a in [('mature',360),('unknown_age',None)]:
        pp=deepcopy(aged)
        pp['groups'][0]['age_s']=a
        replay_case(case,pp,'ongoing')
    write(root/'blocks.csv',blocks)
    write(root/'admission.csv',segments)
    write(out/'results/r01_replay.csv',replay)
    return saved


def extra(out):
    # A true supported zero, a partly known minute, a change of known physical cards at fixed count.
    rows=[]
    for name,groups in [
        ('half_timed',[(0,0,30,480.),(0,30,60,None),(0,60,120,240.)]),
        ('card_switch',[(0,0,60,100.),(0,60,120,None),(1,0,60,None),(1,60,120,600.)]),
        ('zero',[(0,0,60,0.),(0,60,120,0.)])]:
        n=max(x[0] for x in groups)+1
        p=dict(id='edge',scenario=name,origin='2027-01-01T00:00:00+08:00',gpu='toy',installed=n,duration_s=120,assumption='fixture',groups=[])
        m={}
        for i,(card,start,end,watts) in enumerate(groups):
            k=f'p{i}'
            p['groups'].append(dict(id=k,cards=[card],start_s=start,end_s=end,tier='toy',mode='ongoing',registry_id=k))
            if watts is not None:
                m[k]=dict(tier='toy',business='',gpu='toy',cards=1,domain='group',p=dict(base_W=watts))
        ev=generate(p,m)[1]
        z=list(rows_of_curve(aggregate(ev,n),60,p))
        rows.extend(windows(b) for b in z)
        dump(out/f'results/r01/{name}.json',dict(request=p,models=m,events=ev,rows=z,summary=stats(z)))
    return rows

def run(repo,out):
    import r01_fixtures,r01_old
    base=repo/'Training/step4'
    r01_fixtures.run(out)
    r01_old.synthetic(out,base)
    lib=registry(base/'registry/parameters.csv')
    saved=clock_cases(base,lib,out)
    saved.extend(extra(out))
    saved.extend(pool(base,lib,out))
    write(out/'results/r01_windows.csv',saved)
    print('R01 replayed. Detailed and diagnostic windows:',len(saved),flush=True)
    from r01_graph import draw
    draw(out)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    run(a.repo.resolve(),a.out.resolve())

