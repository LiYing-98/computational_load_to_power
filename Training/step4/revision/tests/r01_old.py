"""Independent checks of fixed fixtures and conditional scenarios."""
import argparse, math, sys
from copy import deepcopy
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from plan_generate import read,write,dump,load,registry,generate,aggregate,curve,rows_of_curve
from plan_evaluate import evaluate
from plan_legacy import toy,resource,validate_resource

checks=[]
def check(task,case,metric,unit,expected,actual,method,evidence='results/r01/legacy/fixtures.csv',tol=1e-8,note=''):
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

def synthetic(out,HERE):
    checks.clear()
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
    write(out/'results/r01/legacy/fixtures.csv',windows)
    spec=data['schedule_only']
    cards=[]
    for h in spec['horizons']:
        p=resource(spec,h['repeat_schedule_days'],'none','resource')
        _,e,_=generate(p,{})
        arr=aggregate(e,p['installed'])
        edge,v,u=curve(arr,900)
        label='resource'+str(h['hours'])
        ev='results/r01/legacy/resource_only.csv'
        ch=sum(v[:,0])/3600
        cards.append(dict(hours=h['hours'],windows=len(v),card_h=ch,unknown_card_h=sum(v[:,3:6].sum(axis=1))/3600,kWh=None,
                          peak_running=max(v[:,0])/900,minimum_running=min(v[:,0])/900,reason='无给定功率参数'))
        check('T08',label,'running','card_h',h['active_card_h'],ch,'总资源卡时按独占组拆分',ev)
        check('T08',label,'unknown','card_h',h['hours']*spec['installed'],cards[-1]['unknown_card_h'],'缺参数卡时',ev)
        check('T08',label,'windows','count',h['n_900s'],len(v),'实际生成窗数',ev,0)
    write(out/'results/r01/legacy/resource_only.csv',cards)
    for err in data['must_reject']:
        is_resource=err['base']=='schedule_only'
        case=deepcopy(spec if is_resource else toy_cases[err['base']])
        node=case
        for k in err['path'][:-1]:
            node=node[k]
        node[err['path'][-1]]=err['value']
        result=rejection(lambda: validate_resource(case) if is_resource else generate(*toy(data,case)))
        check('T08',err['id'],'reject','code',err['error'],result,'原题逐字段替换','../plans/plans.json')
    p,m=toy(data,toy_cases['cold'])
    for patch,value,expected in [('start_s',0,'zero_d'),('loss_Wh',1e6,'startup_negative')]:
        z=deepcopy(m)
        z['cold']['p'][patch]=value
        check('T08',patch,'reject','code',expected,rejection(lambda:generate(p,z)),'非法启动','tests/r01_old.py')
    q=deepcopy(p)
    q['groups'].append(dict(q['groups'][0],id='again',start_s=1000))
    check('T08','overlap','reject','code','duplicate',rejection(lambda:generate(q,m)),'时段交叠','tests/r01_old.py')
    z=next(rows_of_curve(aggregate(generate(p,{})[1],4),0,p))
    check('T08','no_param','missing_total','bool',1,int(z['total_kWh'] is None),'缺功率留空','tests/r01_old.py')
    check('T08','no_param','unknown','card_h',4*(1800-840)/3600,z['unknown_card_h'],'只对已知空闲功率积分','tests/r01_old.py')
    e=generate(p,m)[1]
    obs=[dict(group_key='g1',domain='group',start_s=x,end_s=y,left_W=left,right_W=right,valid=ok)
         for x,y,left,right,ok in [(840,900,0,1000,1),(900,960,None,None,0),(960,1800,1500,2500,1)]]
    win,score=evaluate(e,obs,'g1',clock='relative')
    z=score[-1]
    check('T08','masked','valid','s',900,z['valid_s'],'左闭右开，掩掉60秒','tests/r01_old.py')
    check('T08','masked','bias','W',0,z['bias_W'],'线性端点与常值段梯形同积分','tests/r01_old.py')
    check('T08','masked','eligible_900','count',0,score[1]['n'],'分钟覆盖不合格与首窗残窗剔除','tests/r01_old.py')
    a=deepcopy(p)
    a['duration_s']=1801.5
    a['groups'][0]['start_s']=839.25
    z=next(rows_of_curve(aggregate(generate(a,m)[1],4),0,a))
    check('T08','decimal','fractional','kWh',(839.25*200+120*500+(1801.5-959.25)*2000)/3600000,z['total_kWh'],'小数秒交叠','tests/r01_old.py',1e-10)
    s=deepcopy(m)
    s['cold']['p'].update(high_s=10,low_s=10,high_W=600,low_W=400,stage_W=500)
    a['groups'][0]['phase_s']=0
    e=generate(a,s)[1]
    check('T08','joint','startup_cycle','kWh',120*500/3600000,sum(r['group_kWh'] for r in e if r['stage'].startswith('startup')),'两态叠启动，按交集扣一次','tests/r01_old.py',1e-10)



    write(out/'results/r01/legacy/results.csv',checks)
    if not all(c['status']=='PASS' for c in checks):
        raise ValueError('legacy regression failed')
    print('PASS',len(checks),'new calls on retained fixtures',flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--repo',type=Path,required=True)
    x=a.parse_args()
    synthetic(x.out,x.repo/'Training/step4')
