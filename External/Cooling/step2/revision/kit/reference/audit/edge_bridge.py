"""Targeted input-port probes. Run: python -B edge_bridge.py <Cooling Step2 folder>."""
from pathlib import Path
import sys,json
from datetime import datetime, timedelta
cool=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(cool))
from run import read, readrows
from bridge import batch
from cooling2 import step, initial, Config, totals
spec=read(cool/'data/year_2026_01/annual_case.json')
c=Config(spec)
site=read(cool/'examples/batch/site/site.json')
def stamp(s):
    return (c.t0+timedelta(seconds=s)).isoformat()
w=dict(start=stamp(0), duration_s=5, T_out_C=35.,solar_W_m2=0.,source=spec["weather_source"])
p=dict(start=stamp(0), duration_s=5, site_id=c.site,it_kW=500,boundary=spec["it_boundary"],evidence=spec["evidence"])
def run_bridge(site=site, w=w, p=p, acts=(), state=None):
    x,s=next(batch(site,[w],[p],c,stamp(5),actions=acts,state=state))
    return (x["T0_C"],x["cooling_kW"],x["Q_cool_kW"],x["T1_C"])
def run_step(x):
    y=step(None,x,{},5,c)
    return (y["T0_C"],y["cooling_kW"],y["Q_cool_kW"],y["T1_C"])
def check(label, fn):
    try: print(json.dumps(dict(case=label,returned=fn())))
    except Exception as e: print(json.dumps(dict(case=label,raises=repr(e))))
check("base",run_bridge)
check("step/input_available=0",lambda:run_step(dict(w,**{k:v for k,v in p.items() if k not in w},available_kW=0.)))
check("batch/CSV_weather_available=0",lambda:run_bridge(w=dict(w,available_kW=0.)))
check("batch/CSV_actions_available=0",lambda:run_bridge(acts=[dict(start=stamp(0),duration_s=5,available_kW=0.)]))
check("batch/site.initial only",lambda:run_bridge(site=dict(site,initial=dict(T_C=24.25,Q_prev_kW=24))))
check("batch/explicit state",lambda:run_bridge(state=initial(c,stamp(0),24.25,24,'DX',True)))
check("batch/other thermal ID",lambda:run_bridge(site=dict(site, thermal_id="DX_DAY_V1")))
check("batch/consistency error",lambda:run_bridge(w=dict(w,site_id="another")))
check("step/first request a year late",lambda:step(None,dict(w,start=stamp(365*86400),site_id=c.site,it_kW=500,boundary=spec["it_boundary"]),{},5,c)['complete'])
check("step/independent before start",lambda:step(initial(c,stamp(-5),24,0,"DX",True),dict(w,start=stamp(-5),site_id=c.site,it_kW=500,boundary=spec["it_boundary"]),{},5,c)['complete'])
def eventoffset():
    inp=dict(w,duration_s=3600,site_id=c.site,it_kW=500,boundary=spec["it_boundary"],available_kW=490)
    full=step(None,inp,{},3600,c)
    state=None
    segments=[]
    for j in range(4):
        y=step(state,dict(inp,start=stamp(j*900),duration_s=900),{},900,c)
        state=y['next_state']
        segments+=y["segments"]
    a=totals(segments,3600)
    return dict(complete=full['complete'],full=full['first_out_s'],hourly_as_run_py=a['first_out_s'],delta=full['first_out_s']-a['first_out_s'],T1e=full['T1_C']-a['T1_C'],power_delta=full['P_cool_kW']-a['P_cool_kW'])
check("first_out_s offset",eventoffset)
