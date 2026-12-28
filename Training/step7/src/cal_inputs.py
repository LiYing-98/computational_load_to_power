"""T06 predeclared external schedules. No measured labels or runtime code are used."""
from datetime import date,timedelta
from pathlib import Path
from copy import deepcopy
import argparse, calendar, json

def plan(names, duration, budget, date0='2028-01-03', start=0):
    return dict(op='series',platform='Kestrel_EPYC9554x2_H100x4',inventory=names,midnight_date=date0,
                utc_offset_min=480,start_s=start,end_s=start+duration,budget_W=budget,reserve_W=0,
                jobs=[],deployments=[])

def hosts(n):
    return ['h'+str(i+1) for i in range(n)]

def job(plan,name,cfg,start,end,servers,mode='F',rep=None):
    assert int(cfg.split('-')[1])==len(set(servers))==len(servers)
    assert plan['start_s']<=start<end<=plan['end_s']
    scenario=dict(model='M0',basis='合成条件，每台在运时另加含电源损耗的同代理域差额，不推库存空闲耗电',
                  cpu_domain='RAPL_top0+2_proxy',Rp_W=200)
    rec=dict(job=name,configuration=cfg,start_s=start,end_s=end,gpu_mode=mode,
             cpu_mode='C3B300' if mode=='S' else 'C1',scenario=scenario)
    if mode!='F':rec['age_s']=0
    if rep:rec['representative']=rep
    plan['jobs'].append(rec)
    for host in servers:
        plan['deployments'].append(dict(job=name,host=host,start_s=start,end_s=end,
                                       state='active',exclusive=True,active=[0,1,2,3]))

def schedules():
    for service,qty,perjob in [('SD',2,2),('SD',2,1),('SD',8,8),('SD',8,4),('LoRA',8,8),('LoRA',8,4)]:
        req=plan(hosts(qty),2700,30000)
        for k in range(0,qty,perjob):
            job(req,'job'+str(1+k//perjob),f'{service}-{perjob:02d}',0,2700,req['inventory'][k:k+perjob])
        yield f'layout_{service}_{qty*4}cards_{qty//perjob}jobs',req
    for delay in [0,1800,3900]:
        req=plan(hosts(4),10800,11500)
        for case,start,ids in [('A',150,hosts(2)),('B',150+delay,['h3','h4'])]:
            job(req,case,'SD-02',start,start+3900,ids,'blocks','N10742977')
        yield 'shift_'+str(delay),req
    mixed=plan(hosts(6),10800,13500)
    job(mixed,'A','SD-01',150,7200,['h1'])
    job(mixed,'B','LoRA-04',3660,9240,hosts(5)[1:],'S')
    yield 'mixed',mixed
    for kind in ['duplicate','conflict','missing','partial']:
        p=deepcopy(mixed);items=p['deployments']
        if kind=='duplicate':items.append(dict(items[-1]))
        if kind=='conflict':items[-1]['host']='h1'
        if kind=='missing':items.pop()
        if kind=='partial':items[-1]['active']=[0,1,2]
        yield 'mixed_'+kind,p
    for kind in ['base','move','reversed','gap']:
        p=plan(hosts(5),1400.5,11900,'2027-12-31',86325.25)
        job(p,'NY','LoRA-04',p['start_s'],p['end_s'],hosts(4),'S')
        if kind!='base':
            end=p['start_s']+160
            mapping=p['deployments'];mapping[-1]['end_s']=end
            mapping.append(dict(mapping[-1],host='h5',start_s=end+(100 if kind=='gap' else 0),end_s=p['end_s']))
            if kind in ('reversed','gap'):mapping.reverse()
        yield 'newyear_'+kind,p
    for year in (2027,2028):
        p=plan(hosts(1),(365+calendar.isleap(year))*86400,3000,f'{year}-01-01')
        job(p,'annual','SD-01',0,p['end_s'],hosts(1))
        yield f'constant_{year}',p
    p=plan(hosts(6),366*86400,13500,'2028-01-01')
    for i in range(366):
        t=86400*i;day=date(2028,1,1)+timedelta(days=i)
        if day.weekday()<5:
            job(p,f'W{i:03d}','SD-01',t+8*3600+450,t+15*3600+42*60+45,['h1'])
        if day.weekday() in (1,3):
            job(p,f'L{i:03d}','LoRA-04',t+13*3600+43*60+45,t+17*3600+75,hosts(5)[1:])
        if day.weekday()>=5:
            job(p,f'E{i:03d}','SD-02',t+9*3600+255,t+11*3600+615,['h1','h2'])
    yield 'mixed_2028',p

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True,help='New example directory')
    dest=ap.parse_args().out.resolve()
    dest.mkdir(parents=True)
    for key,p in schedules():
        (dest/(key+'.json')).write_bytes((json.dumps(p,ensure_ascii=False,separators=(',',':'))+'\n').encode())
        print(key,len(p['jobs']),len(p['deployments']))
