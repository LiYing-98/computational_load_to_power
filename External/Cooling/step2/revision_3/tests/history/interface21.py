"""Real application calls for 16 interface fixtures and offset/cut regressions."""
import json,sys
from copy import deepcopy
from pathlib import Path

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src"))
import cooling21,settings21,hashlib
assert Path(cooling21.__file__).resolve().parent==Path(__file__).resolve().parents[2]/"src"
print(settings21.VERSION, "src/cooling21.py", hashlib.sha256(Path(cooling21.__file__).read_bytes()).hexdigest())

from datetime import timedelta
from cooling21 import step, initial, Config, simulate
from years21 import read,save,table,readrows,annual
from bridge21 import batch


def driver(c,t=0,dt=5,**kw):
    x=dict(start=(c.t0+timedelta(seconds=t)).isoformat(),duration_s=dt,T_out_C=35,
           solar_W_m2=0,source="hot_constant",it_kW=500,site_id=c.site,boundary="site_IT_AC_input")
    x.update(kw)
    return x


def fixture(c,site=None,wcap=None,acap=None,state=None):
    x=driver(c)
    w={k:x[k] for k in ("start","duration_s","T_out_C","solar_W_m2","source")}
    i={k:x[k] for k in ("site_id","start","duration_s","it_kW","boundary")}
    i["evidence"]="QA"
    a=dict(start=x["start"],duration_s=5)
    if wcap is not None:
        w.update(available_kW=wcap)
    if acap is not None:
        a.update(available_kW=acap)
    meta=dict(site_id=c.site,thermal_id=c.case,timezone=c.offset,formal=False)
    meta.update(site or {})
    row,st=next(batch(meta,[w],[i],c,driver(c,5)["start"],[a],state))
    return dict(row,next_state=st)


def offsets(root,key,cfg,count=1,cap=None,it=500):
    c=Config(cfg,"fixed")
    series=[driver(c,3600*i,3600,it_kW=it if i==count-1 else 500) for i in range(count)]
    if cap is not None:
        series[-1].update(available_kW=cap)
    path=root/key
    annual(c,series,path)
    hours=readrows(path/"hourly.csv")
    quarters=readrows(path/"quarter.csv")
    summary=read(path/"summary.json")
    q=next((a for a in quarters[-4:] if a["first_out_s"]!=""),None)
    h=float(hours[-1]["first_out_s"]) if hours[-1]["first_out_s"] else None
    result=dict(hour_s=h)
    entry=None
    if count>1:
        # All previous hours held at the same balanced point. Reconstruct and
        # verify the incoming full state including time via the continuous path.
        for x in series[:-1]:
            entry=step(entry,x,{},3600,c)["next_state"]
    y=step(entry,series[-1],{},3600,c)
    save(path/"direct.json",dict(entry=entry,response=y))
    if q:
        result.update(quarter_s=float(q["first_out_s"]),direct_s=y["first_out_s"],
                      year_relative_s=summary["first_out_s"]-(count-1)*3600)
    assert (h is None and y["first_out_s"] is None) or (h is not None and abs(h-y["first_out_s"])<1e-6)
    assert all(abs(float(hours[-1][k])-y[k])<1e-6 for k in
               ("E_cool_kWh","T1_C","T_min_C","T_max_C","out_band_s"))
    return result


def main(run):
    path=run/"interface"
    path.mkdir()
    cfg=read(run/"qa_year/annual_case.json")
    c=Config(cfg)
    res,errors={},{}
    for name,x in [("normal",driver(c)),("step_off",driver(c,available_kW=0)),("missing",driver(c,T_out_C=None))]:
        res[name]=step(None,x,{},5,c)
    seed=dict(T_C=24.25,Q_prev_kW=24)
    state=initial(c,c.t0.isoformat(),24.25,24,"DX",True)
    for name,kw in (("weather_off",dict(wcap=0)),("action_off",dict(acap=0)),("both_off",dict(wcap=0,acap=700)),
                    ("state_explicit",dict(state=state)),("site_seed",dict(site=dict(initial=seed))),
                    ("thermal_conflict",dict(site=dict(thermal_id="UNREGISTERED")))):
        try:
            res[name]=fixture(c,**kw)
        except ValueError as e:
            errors[name]=res[name]=dict(rejected=True,reason=str(e))
    for name,kw in [("control900",dict(dt_s=900,initial_C=25.5)),("refine900",dict(refine_dt_s=900)),
                    ("window900",dict(initial_C=25.5))]:
        spec=deepcopy(cfg)
        spec["control"].update(kw)
        try:
            res[name]=step(None,driver(c,dt=900),{},900,Config(spec))
        except ValueError as e:
            errors[name]=res[name]=dict(rejected=True,reason=str(e))
    save(path/"exceptions.json",errors)
    for key in ("third","zero","none","second"):
        spec=deepcopy(cfg)
        args={}
        if key=="zero":
            spec["control"]["initial_C"]=26.1
        if key=="third":
            args=dict(cap=490)
        if key=="second":
            spec["dx"]["available_cooling_kW"]=600
            args=dict(count=8760,it=620)
        res[key]=offsets(path,key,spec,**args)
    save(run/"interfaces_actual.json",res)
    fourth=offsets(path,"fourth",cfg,cap=497)
    assert 2700<fourth["hour_s"]<3600
    spec=deepcopy(cfg)
    spec["start"]="2026-01-31T23:00:00+08:00"
    cross=offsets(path,"cross",spec,count=2,cap=490)
    save(path/"more_offsets.json",dict(fourth=fourth,cross_midnight_month=cross))


if __name__=="__main__":
    main(Path(sys.argv[1]))
