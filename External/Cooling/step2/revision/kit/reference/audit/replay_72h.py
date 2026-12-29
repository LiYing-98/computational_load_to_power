"""Reconstruct the delivered 72h test using its own exported IT components, not any power weights. Invoke with step2 folder and JointPower_年度接口联调包_v1.0.zip."""
import sys, math, json, csv
from pathlib import Path
from zipfile import ZipFile
from datetime import datetime,timedelta
cool=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(cool))
from run import read
from cooling2 import Config,initial,step
z=ZipFile(sys.argv[2])
def contents(name):
    return z.read("fixtures/continuous_72h/"+name).decode("utf-8-sig")
def rows(name):
    return list(csv.DictReader(contents(name).splitlines()))
site=json.loads(contents("site/site.json"))
summary=json.loads(contents("expected/summary.json"))
weather=rows("site/weather.csv")
windows=rows("expected/windows_15min.csv")
job,=rows("business/training_jobs.csv")
train0,train1=map(datetime.fromisoformat,[job["start"],job["end"]])
spec=read(cool/'data/year_2026_01/annual_case.json')
spec.update(site_id=site['site_id'],start=summary['start'],end_exclusive=summary['end'])
def replay(policy,cold=False,restart=False):
    c=Config(spec,policy)
    seed=site['initial']
    s=initial(c,spec['start'],seed['T_C'],seed['Q_prev_kW'],'DX',True)
    errors=[]
    n=0
    total=0.
    first_out=None
    for i,r in enumerate(windows):
        t=datetime.fromisoformat(r['start'])
        w=weather[i//4]
        if restart and i and i%96==0:s=json.loads(json.dumps(s,allow_nan=False))
        u=t+timedelta(seconds=900)
        edges=sorted(set([t,u]+[a for a in [train0,train1] if t<a<u]))
        demand=0.
        energy=0.
        for a,b in zip(edges,edges[1:]):
            dt=(b-a).total_seconds()
            if len(edges)==2: P=float(r['it_kW'])
            else:
                base=math.fsum(float(r[k+'_kW']) for k in ["infer_gpu","infer_cpu","infer_residual","shared","nonrun_gpu"])
                if train0<=a<train1:
                    add=math.fsum(float(r[k+'_kWh']) for k in ["train_gpu","train_cp","train_rp"])*3600/dt
                else:add=float(r["idle_kWh"])*3600/dt
                P=base+add
            demand+=P*dt/3600
            x=dict(start=a.isoformat(),duration_s=dt,site_id=site["site_id"],it_kW=P,boundary=spec["it_boundary"],
                   source=w['source'] if not cold else 'counterfactual_synthetic_constant_minus10',T_out_C=float(w["T_out_C"]) if not cold else -10.,solar_W_m2=float(w["solar_W_m2"]) if not cold else 0.)
            y=step(s,x,{},dt,c)
            n+=1
            if y['first_out_s'] is not None and first_out is None:first_out=(a+timedelta(seconds=y['first_out_s'])).isoformat()
            if not y['complete']:
                return dict(variant="counterfactual -10C zero solar",policy=policy,first_out=first_out,stop=(a+timedelta(seconds=y['stop_s'])).isoformat(),stop_reason=y['reason'],last_temperature=y['T1_C'])
            energy+=y["cooling_kWh"]
            s=y['next_state']
        total+=energy
        errors.append([abs(demand-float(r["it_kWh"])), abs(energy-float(r["cooling_kWh"])),abs(s["T_C"]-float(r["T_end_C"])),abs(s["Q_prev_kW"]-float(r["Q_prev_end_kWth"]))])
    return dict(policy=policy,segments=n,windows=len(errors),E_cool_kWh=total,max_error_it_energy_cooling_energy_T_Q=[max(v) for v in zip(*errors)])
for policy in ['fixed','capacity']:
    ref=replay(policy)
    assert ref==replay(policy,restart=True)
    print(json.dumps(dict(ref,matched_with_daily_restart=True)))
    print(json.dumps(replay(policy,True)))
