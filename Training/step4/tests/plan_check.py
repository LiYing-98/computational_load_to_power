"""Independent checks of fixed fixtures and conditional scenarios."""
import argparse, math, sys
from copy import deepcopy
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from plan_generate import read,write,dump,load,registry,generate,aggregate,curve,rows_of_curve
from plan_evaluate import evaluate
from plan import HERE,toy,resource,validate_resource,phase_plan

checks=[]
def check(task,case,metric,unit,expected,actual,method,evidence='results/plan/fixtures.csv',tol=1e-8,note=''):
    if isinstance(expected,str):
        diff=int(expected!=actual)
        tol=0
    else:
        diff=abs(actual-expected)
    checks.append(dict(check_id=f'PLAN{len(checks)+1:04}',task=task,case_id=case,scope='synthetic' if task=='T08' else 'conditional',
                       metric=metric,unit=unit,expected=expected,actual=actual,abs_diff=diff,tolerance=tol,method=method,evidence=evidence,
                       status='PASS' if diff<=tol else 'FAIL',note=note))
def rejection(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return 'accepted'

def by_second(c,d):
    watt=np.zeros(c['duration_s'])
    running=np.zeros_like(watt)
    for g in c['groups']:
        left=g['start_s']
        number=len(g['cards'])
        if g['mode']=='ongoing':
            z=d['pulse']
            for t in range(left,c['duration_s']):
                j=(t-left+g['phase_s'])%(z['high_s']+z['low_s'])
                watt[t]+=number*z['high_W_card' if j<z['high_s'] else 'low_W_card']
        else:
            z=d['startup']
            stop=left+z[g['mode']+'_s']
            watt[left:stop]+=z['start_W_card']*number
            watt[stop:]+=z['body_W_card']*number
        running[left:]+=number
    return watt+(c['installed']-running)*d['idle_W_card']

def synthetic(out):
    data=load(HERE/'plans/plans.json')
    toy_cases={c['id']:c for c in data['toy_cases']}
    windows=[]
    for case,c in toy_cases.items():
        p,m=toy(data,c)
        sched,events,_=generate(p,m)
        arr=aggregate(events,c['installed'])
        independent=by_second(c,data)
        for step in (1,60,900,3600):
            rows=list(rows_of_curve(arr,step,p))
            err=[]
            for r in rows:
                a,b=int(r['start_s']),int(r['end_s'])
                pred=r['mean_W']
                second=independent[a:b].mean()
                windows.append(dict(case=case,scale_s=step,start_s=a,end_s=b,actual_W=pred,independent_W=second,
                                    diff_W=pred-second,kWh=r['total_kWh'],tail=r['partial']))
                err.append(abs(pred-second))
            check('T08',case,'max_window_'+str(step),'W',0,max(err),'原题逐秒重算后按实际窗长加权')
            check('T08',case,'integral_'+str(step),'kWh',c['expected']['total_kWh'],math.fsum(z['total_kWh'] for z in rows),'原题总电量',tol=1e-10)
            truth=c['expected']
            if step==900:
                require=len(truth['means_900s_W'])
                check('T08',case,'n_900','count',require,len(rows),'保留残窗',tol=0)
                for j,(r,v) in enumerate(zip(rows,truth['means_900s_W'])):
                    check('T08',case,'q'+str(j+1),'W',v,r['mean_W'],'原题刻钟值')
            if step==1:
                check('T08',case,'max','W',truth['max_1s_W'],max(r['mean_W'] for r in rows),'原题上峰')
                check('T08',case,'min','W',truth['min_1s_W'],min(r['mean_W'] for r in rows),'原题下谷')
                for k,col in [('active','active'),('idle','other')]:
                    check('T08',case,k,'kWh',truth[k+'_kWh'],math.fsum(r[col+'_kWh'] for r in rows),'分状态求和',tol=1e-10)
    write(out/'results/plan/fixtures.csv',windows)
    spec=data['schedule_only']
    cards=[]
    for h in spec['horizons']:
        p=resource(spec,h['repeat_schedule_days'],'none','resource')
        _,e,_=generate(p,{})
        arr=aggregate(e,p['installed'])
        edge,v,u=curve(arr,900)
        label='resource'+str(h['hours'])
        ev='results/plan/resource_only.csv'
        ch=sum(v[:,0])/3600
        cards.append(dict(hours=h['hours'],windows=len(v),card_h=ch,unknown_card_h=sum(v[:,3:6].sum(axis=1))/3600,kWh=None,
                          peak_running=max(v[:,0])/900,minimum_running=min(v[:,0])/900,reason='无给定功率参数'))
        check('T08',label,'running','card_h',h['active_card_h'],ch,'总资源卡时按独占组拆分',ev)
        check('T08',label,'unknown','card_h',h['hours']*spec['installed'],cards[-1]['unknown_card_h'],'缺参数卡时',ev)
        check('T08',label,'windows','count',h['n_900s'],len(v),'实际生成窗数',ev,0)
    write(out/'results/plan/resource_only.csv',cards)
    for err in data['must_reject']:
        is_resource=err['base']=='schedule_only'
        case=deepcopy(spec if is_resource else toy_cases[err['base']])
        node=case
        for k in err['path'][:-1]:
            node=node[k]
        node[err['path'][-1]]=err['value']
        result=rejection(lambda: validate_resource(case) if is_resource else generate(*toy(data,case)))
        check('T08',err['id'],'reject','code',err['error'],result,'原题逐字段替换','plans/plans.json')
    p,m=toy(data,toy_cases['cold'])
    for patch,value,expected in [('start_s',0,'zero_d'),('loss_Wh',1e6,'startup_negative')]:
        z=deepcopy(m)
        z['cold']['p'][patch]=value
        check('T08',patch,'reject','code',expected,rejection(lambda:generate(p,z)),'非法启动','tests/plan_check.py')
    q=deepcopy(p)
    q['groups'].append(dict(q['groups'][0],id='again',start_s=1000))
    check('T08','overlap','reject','code','duplicate',rejection(lambda:generate(q,m)),'时段交叠','tests/plan_check.py')
    z=next(rows_of_curve(aggregate(generate(p,{})[1],4),0,p))
    check('T08','no_param','missing_total','bool',1,int(z['total_kWh'] is None),'缺功率留空','tests/plan_check.py')
    check('T08','no_param','unknown','card_h',4*(1800-840)/3600,z['unknown_card_h'],'只对已知空闲功率积分','tests/plan_check.py')
    e=generate(p,m)[1]
    obs=[dict(group_key='g1',domain='group',start_s=x,end_s=y,left_W=left,right_W=right,valid=ok)
         for x,y,left,right,ok in [(840,900,0,1000,1),(900,960,None,None,0),(960,1800,1500,2500,1)]]
    win,score=evaluate(e,obs,'g1')
    z=score[-1]
    check('T08','masked','valid','s',900,z['valid_s'],'左闭右开，掩掉60秒','tests/plan_check.py')
    check('T08','masked','bias','W',0,z['bias_W'],'线性端点与常值段梯形同积分','tests/plan_check.py')
    check('T08','masked','eligible_900','count',0,score[1]['n'],'分钟覆盖不合格与首窗残窗剔除','tests/plan_check.py')
    a=deepcopy(p)
    a['duration_s']=1801.5
    a['groups'][0]['start_s']=839.25
    z=next(rows_of_curve(aggregate(generate(a,m)[1],4),0,a))
    check('T08','decimal','fractional','kWh',(839.25*200+120*500+(1801.5-959.25)*2000)/3600000,z['total_kWh'],'小数秒交叠','tests/plan_check.py',1e-10)
    s=deepcopy(m)
    s['cold']['p'].update(high_s=10,low_s=10,high_W=600,low_W=400,stage_W=500)
    a['groups'][0]['phase_s']=0
    e=generate(a,s)[1]
    check('T08','joint','startup_cycle','kWh',120*500/3600000,sum(r['group_kWh'] for r in e if r['stage'].startswith('startup')),'两态叠启动，按交集扣一次','tests/plan_check.py',1e-10)


def empirical(out,repo):
    path=out/'results/plan'
    models=registry(out/'registry/parameters.csv')
    summary=read(out/'results/pool.csv')
    pool={(r['scenario_id'],int(r['seed'])):r for r in summary}
    schedules=read(out/'plans/schedule.csv')
    metrics=read(path/'metrics.csv')
    evo='plans/schedule.csv'
    ev='results/pool.csv'
    lev=read(repo/'Training/step3/revision/results/scale/levels.csv')
    ids=[r['run_id'] for r in lev if r['source']=='S01' and r['task']=='LoRA' and r['scope']=='head' and r['active_cards']=='16']
    edges=[r for r in read(repo/'Training/step3/results/edges.csv') if r['run_id'] in ids and r['omit']=='head' and r['scope']=='all']
    assert len(ids)==len(edges)==5
    card_body=sum(float(r['replacement_W']) for r in edges)/20
    card_loss=sum(float(r['error_kWh'])*1000 for r in edges)/20
    d=sum(float(r['overlap_s']) for r in edges)/5
    for case,duration,restarts,gap in [('demo',1,1,0),('continuous',24,1,0),('restart',24,6,0),('reserve',24,6,1500)]:
        # Arithmetic uses the independent historical edge report (rounded values).
        hours=duration-gap/3600
        expected=16*(card_body*hours-restarts*card_loss)/1000
        z=pool[case,2412]
        check('T07',case,'active','kWh',expected,float(z['active_kWh']),'原版去首边界表独立积分，按计划扣单次亏电',ev,1e-7)
        check('T07',case,'active','card_h',16*hours,float(z['running_card_h']),'组数和停机秒数手算',ev)
        check('T07',case,'unknown','card_h',16*gap/3600,float(z['unknown_card_h']),'只扣换批预留时间',ev)
        check('T07',case,'calendar','s',duration*3600,float(z['end_s']),'计划长度',ev)
        check('T07',case,'known_mean','W',expected*1000/duration,float(z['known_W']),'交叠分项电量除计划时长',ev,1e-6)
    events=read(path/'events.csv')
    start=[r for r in events if r['scenario_id']=='demo' and r['stage']=='startup+base']
    check('T05','demo','starter','W',16*(card_body-3600*card_loss/d),float(start[0]['group_W']),'原版边界作业等权，先按同一计量域还原','results/plan/events.csv',1e-6)
    check('T05','demo','starter','s',d,float(start[0]['end_s']),'首段秒数独立重估','results/plan/events.csv',1e-8)
    # Recompute running power and energy from level table without registry or prediction functions.
    def mean(n,b='all'):
        z=[r for r in lev if r['source']=='S01' and int(r['active_cards'])==n and r['scope']=='full' and (b=='all' or r['task']==b)]
        return math.fsum(float(r['group_W'])/n for r in z)/len(z)
    for tier in ['B0','B1']:
        case=tier+'_365d'
        b='all' if tier=='B0' else 'LoRA'
        expected=896*8760*mean(16,b)/1000+(4*12*365*mean(4)/1000 if tier=='B0' else 0)
        z=pool[case,2412]
        check('T07',case,'duration','s',31536000,float(z['end_s']),'日历秒数',ev)
        check('T07',case,'known','kWh',expected,float(z['known_kWh']),'独立读取scale/levels，不调用候选库',ev,1e-5)
        check('T07',case,'unknown','card_h',893520+(17520 if tier=='B1' else 0),float(z['unknown_card_h']),'总卡时减已覆盖卡时',ev)
        check('T07',case,'missing_total','bool',1,int(all(z[k]=='' for k in ('total_kWh','mean_W','peak_W'))),'保留空值，禁止全池冒认',ev)
        check('T07',case,'known_power','W',expected*1000/8760,float(z['known_W']),'已知项等效平均',ev,1e-6)
        arrays=[]
        for step in [900,3600]:
            f=f'{case}_{step}.csv'
            curves=read(path/f)
            pv=f'results/plan/{f}'
            check('T07',case,'windows_'+str(step),'count',31536000//step,len(curves),'完整日历窗',pv,0)
            check('T07',case,'calendar_'+str(step),'s',0,max(abs(float(r['start_s'])-i*step)+abs(float(r['end_s'])-(i+1)*step) for i,r in enumerate(curves)),'首尾及无跳时',pv)
            exposure=np.array([float(r['running_card_h']) for r in curves])
            check('T07',case,'active_'+str(step),'card_h',7866480,float(exposure.sum()),'稽核全年运行卡时',pv)
            check('T07',case,'balance_'+str(step),'count',0,sum(not(0<=float(r['running_card_h'])<=float(r['allocated_card_h'])<=float(r['installed_card_h'])) for r in curves),'逐窗卡时次序',pv,0)
            arrays.append(np.array([float(r['known_kWh']) for r in curves]))
            check('T07',case,'known_'+str(step),'kWh',expected,math.fsum(arrays[-1]),'全年自然窗分项加总',pv,1e-5)
        check('T07',case,'nesting','kWh',0,float(max(abs(arrays[0].reshape(-1,4).sum(axis=1)-arrays[1]))),'刻钟四联复核小时',pv,1e-7)
    # Random phase. Independently integrate a rectangular train analytically using completed cycles.
    first=next(r for r in read(repo/'Training/step3/revision/results/episodes.csv') if r['episode_id']=='N10742981:long60:01')
    outside=next(r for r in read(repo/'Training/step3/revision/results/stage/regions.csv') if r['run_id']=='N10742981' and r['scheme']=='partition')
    q=lambda k:float(first[k])
    dur,T=q('valid_s'),q('T_s')
    high=(q('stage_W')*dur-q('L_s')*q('PL_W'))/(dur-q('L_s'))/4
    low=q('PL_W')/4
    width=T*(1-q('L_s')/dur)
    after=float(outside['outside_W'])
    def integral(t):
        return math.floor(t/T)*width+min(width,t%T)
    ref=[]
    for z in summary:
        if z['plan_id']!='phase':
            continue
        seed=int(z['seed'])
        case=z['scenario_id']
        gs=[r for r in schedules if r['scenario_id']==case and int(r['seed'])==seed]
        labels=[float(r['phase_at_entry_s']) for r in gs]
        assert len(labels)==8
        def energy(t):
            high_s=math.fsum(integral(min(dur,t)+a)-integral(a) for a in labels)
            return 16*(high_s*(high-low)+8*min(t,dur)*low+8*max(0,t-dur)*after)
        e=energy(3600)/3600000
        peak=max((energy(j+900)-energy(j))/900 for j in range(0,3600,900))
        ref.append(dict(scenario_id=case,seed=seed,phase_s=' '.join(map(str,labels)),expected_kWh=e,actual_kWh=z['total_kWh'],expected_peak_W=peak,actual_peak_W=z['peak_W']))
    write(path/'analytical.csv',ref)
    proof='results/plan/analytical.csv'
    for unit,field,tol in [('kWh','kWh',1e-7),('W','peak_W',1e-5)]:
        check('T07','phase_67','max_error_'+field,unit,0,max(abs(r['expected_'+field]-float(r['actual_'+field])) for r in ref),'完整周期加余时闭式积分，独立重建高态',proof,tol)
    z=pool['random',2412]
    check('T07','phase_2412','length','s',3600,float(z['end_s'])-float(z['start_s']),'外生时域',proof)
    check('T07','phase_2412','hours','card_h',128,float(z['running_card_h']),'八个16卡组',proof)
    refrow=next(r for r in ref if r['scenario_id']=='random')
    check('T07','phase_2412','energy','kWh',refrow['expected_kWh'],float(z['total_kWh']),'完整周期加余时',proof,1e-7)
    check('T07','phase_2412','mean','W',refrow['expected_kWh']*1000,float(z['mean_W']),'独立闭式积分',proof,1e-5)
    # Conservation over the complete set of plan records, with missing components separated.
    residual=[]
    for z in summary:
        key=(z['scenario_id'],z['seed'])
        gs=[r for r in schedules if (r['scenario_id'],r['seed'])==key]
        mh=math.fsum((float(r['end_s'])-float(r['start_s']))*int(r['running_cards']) for r in gs)/3600
        power=math.fsum(float(r['group_kWh']) for r in gs if r['group_kWh'])
        residual.append(dict(scenario_id=key[0],seed=key[1],running_h_diff=mh-float(z['running_card_h']),known_kWh_diff=power-float(z['known_kWh'] or 0)))
    write(path/'closure.csv',residual)
    check('T07','all','group_energy','kWh',0,max(abs(r['known_kWh_diff']) for r in residual),'逐组直接积分与统一时钟和比较','results/plan/closure.csv',1e-5)
    check('T07','all','running','card_h',0,max(abs(r['running_h_diff']) for r in residual),'逐组运行卡时与资源池比较','results/plan/closure.csv')
    check('T07','all','windows_energy','kWh',0,max(float(r['closure_kWh']) for r in metrics),'统一窗对事件积分','results/plan/metrics.csv',1e-5)
    # Split computation with JSON state readback. All joins compare pointwise powers on common support.
    for case,cuts in [('resume',[600,713.25,1500]),('demo',[83.5,901]),('regroup',[86400,172820,432003])]:
        plan=load(out/f'plans/{case}.json')
        seed=plan.get('seed',2412)
        once=aggregate(generate(plan,models,seed)[1],plan['installed'])
        cursor=None
        seq=[]
        for cut in cuts+[plan['duration_s']]:
            _,seg,cursor=generate(plan,models,seed,cursor,cut)
            if cut==600:
                stored=load(out/'plans/state.json')
                check('T05','resume','snapshot','bool',1,int(stored==cursor),'JSON恢复相位、计划余量和随机抽样','plans/state.json')
                cursor=stored
            seq+=seg
        joined=aggregate(seq,plan['installed'])
        times=np.union1d(once[:,0],joined[:,0])
        x=once[np.searchsorted(once[:,0],times,'right')-1,2:]
        y=joined[np.searchsorted(joined[:,0],times,'right')-1,2:]
        check('T05',case,'stream_power','W',0,float(np.max(abs(x[:,6:]-y[:,6:]))),'跨边界同支撑逐段复查',f'plans/{case}.json')
        check('T05',case,'stream_cards','cards',0,float(np.max(abs(x[:,:6]-y[:,:6]))),'运行、空闲、未估状态复查',f'plans/{case}.json',0)
    p=load(out/'plans/resume.json')
    check('T05','resume','reject_new_seed','code','resume_mismatch',rejection(lambda:generate(p,models,2413,load(out/'plans/state.json'))),'续接不允许重新抽样','plans/state.json')
    zero=load(out/'plans/B0_1d.json')
    s1=generate(zero,models)[1]
    for g in zero['groups']:
        g['business']='unused_target_label'
    check('T07','B0','swap_label','bool',1,int(generate(zero,models)[1]==s1),'计划业务标签替换，分组与曲线不变','plans/B0_1d.json')
    # Additional check for already measured aggregate units.
    m=deepcopy(models)
    p=load(out/'plans/demo.json')
    key=p['groups'][0]['registry_id']
    m[key]['domain']='group'
    for field in ('base_W','loss_Wh'):
        m[key]['p'][field]*=16
    z=next(rows_of_curve(aggregate(generate(p,m)[1],16),0,p))
    check('T07','group_domain','energy','kWh',float(pool['demo',2412]['total_kWh']),z['total_kWh'],'整组域不再乘卡数','plans/demo.json')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--repo',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    args=cli.parse_args()
    synthetic(args.out)
    empirical(args.out,args.repo)
    write(args.out/'audit/check_plan.csv',checks)
    bad=[r for r in checks if r['status']!='PASS']
    print('checks',len(checks),'failed',len(bad))
    if bad:
        raise ValueError(bad[:5])

