"""Independent hourly solution of the prescribed synthetic year only, no imports from the simulator.
Usage: python -B annual_review.py /path/to/External/Cooling/step2 > annual.json
"""
import csv, sys, math, json
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
from math import sin, cos, pi, fsum
src=Path(sys.argv[1])
def table(rel):
    with (src/rel).open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)
origin=datetime.fromisoformat("2026-01-01T00:00:00+08:00")
drivers=[]
for i in range(8760):
    d,h=divmod(i,24)
    c=cos((h-15)*pi/12)
    p=450+50*c
    t=15+19*cos(2*pi*(d-200)/365)+4*c
    solar=600*max(0,sin(pi*(h-6)/12))
    load=p+4+1.185*(t-24)+0.02*solar
    drivers.append((p,t,solar,load))
loads=[i[-1] for i in drivers]
max_jump=max(abs(a-b) for a,b in zip(loads,loads[1:]))
assert min(loads)>0 and max(loads)<800 and max_jump<=30*5
def solve(policy,K=75,a=1.5,h=1,H=2):
    prior=None;out=[]
    for i,(p,t,solar,q) in enumerate(drivers):
        f=min(800,K*max(0,24-t)) if -10<=t<=25 else 0
        dx=15<=t<=45
        if policy=='fixed':
            want=(t<17+h if prior=='FC' and h else t<=17-h)
        else:
            want=(prior=='FC' or K*(24-t-H)>=q)
        fc=f>=q and (want or not dx)
        assert fc or dx
        mode='FC' if fc else 'DX'
        eff=a*(24-t) if fc else 132/(t-2)
        change=prior is not None and prior!=mode
        out.append((mode,q/eff,eff,int(change),int((prior!=mode) and fc and not want)))
        prior=mode
    return out
def summary(rows):
    idx=[i for i,r in enumerate(rows) if r[3]]
    boundaries=[0]+idx+[len(rows)]
    fc=[i for i,r in enumerate(rows) if r[0]=='FC']
    return dict(E_kWh=fsum(r[1] for r in rows),FC_h=len(fc),FC_elec=fsum(rows[i][1] for i in fc),
        FC_heat=fsum(loads[i] for i in fc),max_FC_temp_C=max(drivers[i][1] for i in fc),
        FC_COP_above_30_h=sum(rows[i][2]>30 for i in fc),FC_COP_above_40_h=sum(rows[i][2]>40 for i in fc),
        switches=len(idx),protections=sum(x[4] for x in rows),max_daily=max(Counter(i//24 for i in idx).values()),
        min_duration_h=min(y-x for x,y in zip(boundaries,boundaries[1:])),peak_kW=max(x[1] for x in rows))
results={}
trajectories={}
for policy in ['fixed','capacity']:
    rows=solve(policy);trajectories[policy]=rows
    s=summary(rows)
    max_p=max_t=max_q=0.;count=0
    for i,r in enumerate(table('results/'+policy+'/hourly.csv')):
        mode,P,cop,change,protect=rows[i]
        assert r['start']==(origin+timedelta(hours=i)).isoformat()
        assert r['mode_end']==mode and r['complete']=='True' and float(r['valid_s'])==3600
        assert int(r['switches'])==change and float(r['protections'])==protect
        max_p=max(max_p,abs(float(r['E_cool_kWh'])-P))
        max_t=max(max_t,abs(float(r['T1_C'])-24))
        max_q=max(max_q,abs(float(r['Q_cool_kWh'])-loads[i]))
        count+=1
    assert count==8760 and max(max_p,max_t,max_q)<1e-6
    results[policy]={**s,'hours':count,'max_P_error_kW':max_p,'max_Q_error_kW':max_q,'max_T_error_K':max_t}
a,b=trajectories.values()
da=fsum(x[1]-y[1] for x,y in zip(a,b) if x[0]=='DX' and y[0]=='FC')
db=fsum(x[1]-y[1] for x,y in zip(a,b) if x[0]=='FC' and y[0]=='DX')
xdx=fsum((x[1] if x[0]=='DX' else 0)-(y[1] if y[0]=='DX' else 0) for x,y in zip(a,b))
fcd=fsum((y[1] if y[0]=='FC' else 0)-(x[1] if x[0]=='FC' else 0) for x,y in zip(a,b))
results['change']={'fixed_to_capacity':dict(Counter(x[0]+'_'+y[0] for x,y in zip(a,b))),
 'fixed_minus_capacity_kWh':da+db,'dx_to_fc_gain':da,'fc_to_dx_gain':db,'relative_pct':(da+db)/results['fixed']['E_kWh']*100,
 'a_threshold':1.5*fcd/xdx,'shift_in_DX':xdx,'shift_in_FC':fcd}
results['load']={'max_jump_kWth':max_jump,'min_kWth':min(loads),'max_kWth':max(loads),'annual_kWhth':fsum(loads),
 'it_kWh':fsum(t[0] for t in drivers),'passive_signed_kWhth':fsum((t[1]-24)*1.185 for t in drivers),'solar_gain_kWhth':fsum(t[2]*0.02 for t in drivers),'internal_kWhth':4*8760}
results['sensitivity']=[]
for r in table('results/sensitivity/cases.csv'):
    z=summary(solve(r['strategy'],*[float(r[k]) for k in ['K','a','h','H']]))
    error=z['E_kWh']-float(r['annual_kWh'])
    assert abs(error)<1e-6 and all(float(r[k])==z[k] for k in ('FC_h','switches','protections'))
    results['sensitivity'].append(dict(strategy=r['strategy'],factor=r['factor'],value=r['value'],error_kWh=error,**z))
assert len(results['sensitivity'])==14
print(json.dumps(results,ensure_ascii=False,indent=2))
