"""Independent arithmetic from published inputs plus negative tests of the revised APIs."""
import argparse, math, json, sys
from pathlib import Path
from copy import deepcopy
from fractions import Fraction
from statistics import mean
import numpy as np
V=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(V/'src'))
from plan_generate import read,load,write,generate,registry
from plan_evaluate import evaluate

checks=[]
def check(protocol,key,actual,expected,unit,tol,why,path,old=None,task='R01'):
    if expected is None or actual is None or isinstance(expected,str):
        diff=int(actual!=expected)
    else:
        diff=abs(actual-expected)
    checks.append(dict(check_id=f'R01_{len(checks)+1:03d}',task=task,scope='annual' if task=='R05' else 'planning',
        protocol=protocol,keys=key,baseline_value=old,revised_value=actual,independent_value=expected,units=unit,tolerance=tol,
        difference=diff,result='PASS' if diff<=tol else 'FAIL',explanation=why,evidence=path))

def answer_checks(folder):
    answers=load(folder/'fixtures/fixture_actual.json')
    inputs=load(V/'tests/fixtures/cases.json')
    for key,case in inputs.items():
        def walk(name,actual,expect):
            if isinstance(expect,dict):
                assert actual.keys()==expect.keys()
                for k,x in expect.items():
                    walk(name+'.'+k,actual[k],x)
            elif isinstance(expect,list):
                assert len(expect)==len(actual)
                for i,x in enumerate(expect):
                    walk(name+f'[{i}]',actual[i],x)
            else:
                if isinstance(expect,str) and '/' in expect:
                    expect=float(Fraction(expect))
                unit='kWh' if '_kWh' in name else 'W' if '_W' in name else 's' if '_s' in name else 'result'
                tol={'W':1e-7,'kWh':1e-10}.get(unit,0)
                note='独立题包有理数验算和原型实际返回，空值比较亦要求一致'
                check('new_fixtures',name,actual,expect,unit,tol,note,'results/r01/fixtures/fixture_actual.json')
        walk(key,answers[key],case['expected'])
    z=read(folder/'legacy/results.csv')
    assert len(z)==96
    for ident in ('sync','stagger','cold','warm','tail','duplicate_card','unknown_card','bad_phase','start_after_end','lost_remainder','double_count','gap'):
        sub=[x for x in z if x['case_id']==ident]
        assert sub
        check('legacy',ident,sum(r['status']=='PASS' for r in sub),len(sub),'checks',0,
              '调用修订版后与原题逐秒路径或拒绝码比对','results/r01/legacy/results.csv')
    check('legacy','all',sum(r['status']=='PASS' for r in z),96,'checks',0,'保存原适配与独立参照，全部重新运行','results/r01/legacy/results.csv')

def expected_values(base):
    rows=read(base/'registry/parameters.csv')
    key='S01_LoRA_16_headless'
    v={r['parameter']:float(r['value']) for r in rows if r['registry_id']==key}
    # Direct event integral expressed as a single antiderivative, without event simulation.
    def J(t):
        return 16*(v['base_W']*t-3600*v['loss_Wh']*min(t/v['start_s'],1))
    return J,v['start_s']

def reserve(base,folder):
    J,d=expected_values(base)
    original=load(base/'plans/reserve.json')
    active=[(g['start_s'],g['end_s']) for g in original['groups'] if g['mode']!='reserved']
    tab=read(folder/'reserve.csv')
    met=read(folder/'metrics.csv')
    ref=[]
    for step in (60,900,3600):
        current=[r for r in tab if int(r['scale_s'])==step]
        score=next(r for r in met if r['scenario']=='reserve' and int(r['scale_s'])==step)
        watts=[]
        old=[]
        delta=[]
        old_delta=[]
        last=None
        energy=0
        support=0
        gaps=[]
        for i,r in enumerate(current):
            a,b=i*step,(i+1)*step
            assert float(r['start_s'])==a and float(r['end_s'])==b
            energy_J=0.
            ss=0
            for left,right in active:
                x,y=max(a,left),min(b,right)
                if x<y:
                    ss+=y-x
                    energy_J+=J(y-left)-J(x-left)
            support+=ss
            energy+=energy_J/3600000
            full=ss==step
            w=energy_J/step if full else None
            if full:
                watts.append(w)
            if last is not None and full:
                delta.append(abs(w-last))
            old.append(energy_J/step)
            if i:
                old_delta.append(abs(old[-1]-old[-2]))
            assert (r['revised_input_W']=='')==(not full)
            assert (r['revised_delta_W']=='')==(not full or last is None)
            assert float(r['known_support_s'])==ss
            if full:
                gaps.append(abs(float(r['revised_input_W'])-w))
            ref.append(dict(scale_s=step,start_s=a,end_s=b,supported_s=ss,known_kWh=energy_J/3600000 if ss else None,
                            eligible_W=w,adjacent_W=abs(w-last) if full and last is not None else None,
                            former_W=old[-1],former_delta_W=old_delta[-1] if i else None))
            last=w
        pairs=[('known_bins',len(watts),'count','old_full_windows'),('known_adjacent_pairs',len(delta),'count',None),
               ('supported_s',support,'s',None),('known_kWh',energy,'kWh','old_known_kWh'),
               ('known_min_W',min(watts),'W','old_minimum_W'),('known_max_W',max(watts),'W','old_peak_W'),
               ('known_ramp_W',max(delta),'W','old_ramp_W'),('known_mean_W',mean(watts),'W','old_mean_W'),
               ('old_minimum_W',min(old),'W',None),('old_ramp_W',max(old_delta),'W',None)]
        for name,value,u,k in pairs:
            check('reserve',f'{step}.{name}',float(score[name]),value,u,1e-5 if u=='W' else 1e-9,
                  '直接由计划交叠秒和启动亏电原函数复算，旧口径另核','results/r01/independent.csv',score[k] if k else None)
        check('reserve',f'{step}.all_windows',max(gaps),0,'W',1e-5,'每个合格窗与独立积分对照最大差','results/r01/independent.csv')
    write(folder/'independent.csv',ref)

def clock(base,folder):
    J,d=expected_values(base)
    windows=read(folder/'aligned_windows.csv')
    ref='results/r01/aligned_windows.csv'
    for mode,end in [('calendar',600),('relative',900)]:
        q=[r for r in windows if r['clock']==mode and r['scale_s']=='900' and r['shift_s']=='0' and r['min_coverage']=='0.95']
        x=q[0]
        check('alignment',mode+'.width',float(x['end_s']),end,'s',0,'入场锚点至首个窗沿',ref)
        check('alignment',mode+'.first_W',float(x['predicted_W']),J(end)/end,'W',1e-5,'启动原函数除以可见秒',ref,
              read(folder/'old_score/windows.csv')[60]['predicted_W'])
        check('alignment',mode+'.eligible',sum(r['eligible']=='True' for r in q),3 if end==600 else 4,'windows',0,
            '残窗不入主分，缺3秒的整分钟满足95%',ref)
        check('alignment',mode+'.intersection',sum(float(r['valid_s']) for r in q),3597,'s',0,'残窗计入支持，缺口仅扣一次',ref)
        check('alignment',mode+'.energy',sum(float(r['predicted_kWh']) for r in q),(J(3600)-J(904)+J(901))/3600000,'kWh',1e-9,
              '全程减实测缺口，不按卡数重复扣',ref)
    former=read(folder/'old_aged/pool_900.csv')[0]
    replay=read(folder.parent/'r01_replay.csv')
    for name,mode in [('midnight','direct'),('midnight','part2'),('independent','age60'),('mature','ongoing'),('unknown_age','ongoing')]:
        r=next(r for r in replay if r['test_id']==name and r['mode']==mode)
        age=360 if mode=='ongoing' else 60
        energy=J(age+900)-J(age)
        for k,value,unit,tol,old in [('mean_W',energy/900,'W',1e-5,'mean_W'),('energy_kWh',energy/3600000,'kWh',1e-9,'total_kWh')]:
            check('startup',name+'.'+mode+'.'+k,float(r[k]),value,unit,tol,'已知年龄仅扣剩余启动，未知年龄按显式在运情景',
                  'results/r01_replay.csv',former[old] if mode=='age60' else None)
    snap=load(folder/'continuation/midnight_part1.json')
    check('startup','remaining',snap['live'][0]['start_remaining_s'],d-60,'s',1e-9,'跨月切点剩余长度','results/r01/continuation/midnight_part1.json')
    for r in read(folder/'blocks.csv'):
        flags=r['same_final_state']==r['same_random_phase']=='True' and float(r['max_status_gap'])==0 and float(r['max_W_gap'])<1e-8
        check('blocks',r['case']+'.state',int(flags),1,'bool',0,'同计划完整生成与跨界续算，事件分割并集上逐段核对状态和功率','results/r01/blocks.csv')
        for k,l,u in [('continued_known_kWh','direct_known_kWh','kWh'),('continued_card_h','running_card_h','card_h')]:
            check('blocks',r['case']+'.'+k,float(r[k]),float(r[l]),u,1e-9,'完整生成与独立分块相加','results/r01/blocks.csv')
    # Test meaningful changes in metadata and explicit legacy fallback.
    interval=read(folder/'offgrid_events.csv')
    obs=read(folder.parent.parent/'plans/offgrid_observed.csv')
    tests=[('timezone',dict(timezone='+09:00'),'calendar','reject_clock'),
           ('equal_utc',dict(clock_origin='2026-12-31T16:05:00+00:00',timezone='+00:00'),'calendar','ok'),
           ('legacy_relative',dict(clock_origin='',plan_id='',timezone=''),'relative','ok'),
           ('legacy_calendar',dict(clock_origin='',plan_id='',timezone=''),'calendar','missing_clock_or_plan'),
           ('implicit_relative',dict(clock_origin='',plan_id='',timezone=''),None,'explicit_clock_required'),
           ('wrong_plan_relative',dict(plan_id='elsewhere'),'relative','reject_plan'),
           ('wrong_age_origin',dict(clock_origin='2027-01-01T00:06:00+08:00'),'relative','reject_clock')]
    decisions=[]
    for key,change,mode,expect in tests:
        try:
            evaluate(interval,[dict(r,**change) for r in obs],'g1',clock=mode)
            z='ok'
        except ValueError as e:
            z=str(e)
        decisions.append(dict(name=key,change=json.dumps(change),clock=mode,actual=z,expected=expect))
        check('metadata',key,z,expect,'code',0,'锚点、时区、身份先核对再评分','results/r01/metadata.csv')
    write(folder/'metadata.csv',decisions)


def all_plans(base,folder):
    roll=read(folder/'pool.csv')
    runs=read(folder/'runs.csv')
    check('replay','n',len(runs),len(read(base/'results/pool.csv')),'cases',0,'每个原日程与种子均重放，含五个旧手算例','results/r01/runs.csv')
    check('replay','event_digest',sum(r['old_schedule_equal']=='True' for r in runs),len(read(base/'results/plan/runs.csv')),'cases',0,
          '逐情景剔除新元数据后对旧事件全部字段验摘要','results/r01/runs.csv')
    for k in ('installed_card_h','allocated_card_h','running_card_h','unknown_card_h','known_kWh','total_kWh'):
        gaps=[]
        for r in roll:
            prior=r['old_'+k]
            if not prior:
                assert r[k]==''
            else:
                gaps.append(abs(float(r[k])-float(prior)))
        check('replay',k,max(gaps),0,'max_abs',1e-9,'全表逐行对照，空值须同为空','results/r01/pool.csv')
    for f,col,expected in [('half_timed','known_supported_W',480),('half_timed','known_W',240),
                           ('half_timed','known_support_s',30),('zero','known_supported_W',0)]:
        r=load(folder/(f+'.json'))['rows'][0]
        check('partial',f+'.'+col,r[col],expected,'s' if col.endswith('_s') else 'W',0,
              '30秒有支持与明确零值分开','results/r01/'+f+'.json')
    for f,col,expected in [('card_switch','known_ramp_W',None),('card_switch','coverage_ramp_W',500),('zero','known_ramp_W',0),
                           ('half_timed','known_bins',1),('half_timed','known_kWh',28800/3600000)]:
        x=load(folder/(f+'.json'))['summary']
        check('partial',f+'.'+col,x[col],expected,'value',1e-10,'同数量更换卡号只报覆盖差，缺项不当零','results/r01/'+f+'.json')
    ldc=read(folder/'duration.csv')
    for step,count in [(60,1415),(900,91),(3600,19)]:
        subset=[r for r in ldc if r['scenario']=='reserve' and int(r['scale_s'])==step]
        check('duration',str(step),sum(float(r['to_s'])-float(r['from_s']) for r in subset),step*count,'s',0,'持续曲线长度只含合格窗','results/r01/duration.csv')
    # Startup duration edge cases and unknown fields are exercised against the real entry.
    p=load(base/'plans/demo.json')
    models=registry(base/'registry/parameters.csv')
    reg=p['groups'][0]['registry_id']
    refstate=load(folder/'continuation/midnight_part1.json')
    mid=load(folder.parent.parent/'plans/midnight.json')
    evidence=[]
    for name,trial,seed,cursor,expected in [
        ('different_plan',dict(mid,id='wrong'),2412,refstate,'resume_mismatch'),
        ('different_seed',mid,2413,refstate,'resume_mismatch'),
        ('broken_cursor',mid,2412,dict(refstate,next_s=61),'resume_corrupt')]:
        try:
            generate(trial,models,seed,cursor)
            code='not_rejected'
        except ValueError as exc:
            code=str(exc)
        evidence.append(dict(case=name,plan_id=trial['id'],seed=seed,next_s=cursor['next_s'],actual=code,expected=expected))
        check('state_reject',name,code,expected,'code',0,'原计划不变方可恢复，游标与保存位置须一致','results/r01/state_conflicts.csv')
    write(folder/'state_conflicts.csv',evidence)
    guard=[]
    for name,d,e,mode,expected in [('zero',0,0,'enter','base'),('no_d',0,1,'enter','zero_d'),('missing_d',None,1,'enter','no_start_params_use_proxy_explicitly'),
        ('missing_e',45,None,'enter','no_start_params_use_proxy_explicitly'),('negative',1,100,'enter','startup_negative'),
        ('age_zero',240,35,'ongoing','startup+base'),('age_mature',240,35,'ongoing','base')]:
        lib=deepcopy(models)
        q=deepcopy(p)
        q['groups'][0]['mode']=mode
        if mode=='ongoing':
            q['groups'][0]['age_s']=0 if name=='age_zero' else 240
        target=lib[reg]['p']
        for field,value in [('start_s',d),('loss_Wh',e)]:
            if value is None:
                target.pop(field)
            else:
                target[field]=value
        try:
            z=generate(q,lib)[1][0]['stage']
        except ValueError as er:
            z=str(er)
        guard.append(dict(case=name,d=d,e=e,mode=mode,actual=z,expected=expected))
        check('guards',name,z,expected,'code',0,'显式首段边界，缺少必要参数则拒绝','results/r01/guards.csv')
    write(folder/'guards.csv',guard)

def annual(base,folder):
    lib=read(base/'registry/parameters.csv')
    v={r['registry_id']:float(r['value']) for r in lib if r['parameter']=='base_W'}
    historical=read(base/'results/plan/annual.csv')
    year=read(folder/'annual.csv')
    for tier in ('B0','B1'):
        code=tier+'_365d'
        base_W=896*v['S01_'+('B0' if tier=='B0' else 'LoRA')+'_16_full']
        midday=4*v['S01_B0_4_full'] if tier=='B0' else 0.
        expected=365*12*(2*base_W+midday)/1000
        past=next(x for x in historical if x['scenario_id']==code and x['calendar']=='2027')
        arrays={}
        for step in (900,3600):
            yr=next(r for r in year if r['scenario']==code and r['calendar']=='2027' and int(r['scale_s'])==step)
            path=f'{code}_{step}.csv'
            for col,want,unit,tol in [('hours',8760,'h',0),('windows',365*86400//step,'count',0),('installed_card_h',8760000,'card_h',0),
                ('allocated_card_h',365*12*(896+900),'card_h',0),('running_card_h',365*12*(896+900),'card_h',0),
                ('other_unknown_h',365*12*(104+100),'card_h',0),('active_unknown_h',0 if tier=='B0' else 4*365*12,'card_h',0),
                ('unknown_card_h',893520 if tier=='B0' else 911040,'card_h',0),('known_kWh',expected,'kWh',1e-5),
                ('total_kWh',None,'kWh',0)]:
                check('annual',f'{tier}.{step}.{col}',float(yr[col]) if yr[col] else None,want,unit,tol,
                      '全年独立按日间及夜间卡数乘单组标定均值计算','results/r01/annual.csv',past.get(col),'R05')
            revised=read(folder/path)
            original=read(base/'results/plan'/path)
            assert len(revised)==len(original)==31536000//step
            arrays[step]=np.array([float(r['known_kWh']) for r in revised])
            energy=[]
            delta=[]
            jump=[]
            for j,(r,former) in enumerate(zip(revised,original)):
                assert r['local_start']==former['local_start'] and float(r['start_s'])==j*step
                assert float(r['end_s'])==(j+1)*step and r['mean_W']=='' and r['total_kWh']==''
                for k in ['installed_card_h','allocated_card_h','running_card_h','unknown_card_h','active_unknown_h','other_unknown_h']:
                    assert float(r[k])==float(former[k])
                daytime=28800<=(j*step)%86400<72000
                diff=(base_W+midday*int(daytime))*step/3600000-arrays[step][j]
                energy.append(abs(diff))
                delta.append(abs(arrays[step][j]-float(former['known_kWh'])))
                if r['coverage_delta_W']:
                    jump.append(float(r['coverage_delta_W']))
            check('annual',code+f'.{step}.all',max(energy),0,'kWh',1e-9,'逐窗按当地时刻和两种负荷水平计算最大差','results/r01/'+path,max(delta),'R05')
            check('annual',code+f'.{step}.switches',len(jump),730 if tier=='B0' else 0,'count',0,'仅B0的4卡有标定，每天进退各一次','results/r01/'+path,None,'R05')
        check('annual',code+'.hourly',max(abs(arrays[900].reshape(-1,4).sum(axis=1)-arrays[3600])),0,'kWh',1e-9,
              '每自然小时与连续四刻钟逐一对账','results/r01/annual.csv',None,'R05')

def run(repo,out):
    checks.clear()
    base=repo/'Training/step4'
    folder=out/'results/r01'
    answer_checks(folder)
    reserve(base,folder)
    clock(base,folder)
    all_plans(base,folder)
    annual(base,folder)
    write(out/'audit/r01_rechecks.csv',checks)
    bad=[r for r in checks if r['result']!='PASS']
    print(len(checks),'R01 + annual checks,',len(bad),'failed')
    if bad:
        raise ValueError(bad[:3])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    run(a.repo.resolve(),a.out.resolve())

