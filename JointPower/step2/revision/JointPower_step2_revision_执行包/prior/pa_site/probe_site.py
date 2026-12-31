"""Run with python -B probe_site.py /path/to/repo > site_checks.json.
Read-only. The test uses the original JP2 plant.site, plant.weather, plant.initial,
plant.bind, JP132 facility and External solvers. Server power is the published C
first event, NOT recomputed. A few explicitly labeled controls replace weather or
pass nonempty actions at facility level, which the annual caller does not expose.
"""
import csv,sys,json,gzip,math,tempfile
from copy import deepcopy
from pathlib import Path
if not __debug__: raise RuntimeError("Assertions are required")
repo=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(repo))
from JointPower.step2.src import plant
jp=repo/'JointPower/step2'
with gzip.open(jp/'results/C/base/segments.csv.gz','rt',encoding='utf-8-sig') as f:
    event=next(csv.DictReader(f))
start,end=event['start'],event['end']
base=plant.site('C')
server=float(event['server_kW'])
dt=int(event['duration_s'])
tests={}
def run(name,mods=None,*,action=None,T=None):
    obj=deepcopy(base)
    for k,v in (mods or {}).items():
        path=k.split('.');u=obj
        for key in path[:-1]:u=u[int(key) if isinstance(u,list) else key]
        if v=='DELETE':del u[path[-1]]
        else:u[path[-1]]=v
    detail=tests[name]={'edits':mods or {},'extra_facility_action':action or {},'override_T_C':T}
    try:
        with tempfile.TemporaryDirectory()as temp:
            src=Path(temp)/'trial.json'
            src.write_text(json.dumps(obj),encoding='utf-8')
            obj=plant.site(src)
        state=plant.initial(obj,start)
        cfg=plant.validate(obj,start)
        wx=plant.weather(obj,start,end)[0]
        if T is not None:wx['T_out_C']=T
        y=plant.bind(obj,start)(obj,start,dt,server,wx,action or {},state)
        z=y['thermal']
        keys=('shared_kW','it_kW','aux_kW','cooling_kW','loss_kW','center_kW','T0_C','T1_C','mode_end','valid_s','center_valid_s','unmet_s','reason')
        detail['status']='returned'
        detail['physical']={k:y[k] for k in keys}
        detail['driver']=dict(start=wx['start'],source=wx['source'],T_out_C=wx['T_out_C'],effective_mode=z.get('control_mode'),initial=({k:state[k]for k in ('T_C','Q_prev_kW','mode','started')} if state else None),DX_COP_floor_C=cfg.cop_min_outdoor_C,fc_cap_reentry_fraction=cfg.cap_reentry_fraction,DX_capacity_kW=cfg.dx,FC_capacity_kW=cfg.fc if math.isfinite(cfg.fc) else None,control_us=cfg.control_us)
        detail['uid']=cfg.uid
        if name!='original':
            detail['same_numeric_window_as_original']=detail['physical']==tests['original']['physical']
            detail['same_uid_as_original']=cfg.uid==tests['original']['uid']
    except Exception as e:
        detail.update(status='rejected',reason=type(e).__name__+': '+str(e))
    return detail
run('original')
assert abs(tests['original']['physical']['center_kW']-float(event['center_kW']))<1e-12
unchanged={'spec.control.initial_C':25.,'spec.control.q_initial':3.,'spec.control_mode':'C','spec.weather_source':'alternative_external','spec.start':'2027-01-02T00:00:00+08:00','spec.control.hold_s':1,'spec.control.recovery_tol_K':-10,'spec.control.recovery_tol_kWe':-10,'spec.control.refine_dt_s':1,'spec.room.light_W_m2_typo':99,'spec.control.dt_s_typo':7,'spec.unknown_field':2026,'aux_kW_typo':123,'spec.strategy':'capacity','spec.control.cap_kW':0.1}
for k,v in unchanged.items():
    a=run(k,{k:v})
    assert a.get('same_numeric_window_as_original'),(k,a)
for k,v in {'initial.T_C':25.,'spec.control.normal_target_C':25.,'eta_IT':.90,'eta_nonIT':.90,'aux_kW':1.226,'plan.groups.network.0.count':2,'spec.fc.dp_eq_Pa':900,'spec.fc.enabled':False,'spec.control.ramp_kWth_s':0.1,'spec.control.dt_s':1,'spec.room.light_W_m2':1.,'spec.room.it_heat_fraction':.9,'conditioned_zones':2,'spec.dx.part_load_factor':.8,'spec.dx.cop_min_outdoor_C':'DELETE','spec.strategies.fixed.cap_reentry_fraction':'DELETE','spec.dx.n_enabled':8,'spec.dx.n_enabled_typo':7,'aux_kW':1.226}.items():
    run(k,{k:v})
run('initial_Q',{'initial.started':True,'initial.Q_prev_kW':32.0})
run('initial_missing',{'initial':None})
run('area_input_only',{'aux_kW':None,'area_m2':42,'q_W_m2':10})
run('area_input_while_fixed',{'area_m2':42,'q_W_m2':10})
run('external_total',{'plan':{'total_kW':1.9}})
run('external_custom',{'plan.groups.network':[{'id':'manual','count':2,'unit_W':500}]})
run('manual_action',action={'control_mode':'B','cap_kW':.1})
run('mild_fixed',T=17)
run('mild_capacity',{'strategy':'capacity'},T=17)
run('dx_floor10',{'spec.fc.enabled':False},T=2)
run('dx_floor15',{'spec.fc.enabled':False,'spec.dx.cop_min_outdoor_C':'DELETE'},T=2)
run('dx_manual15',{'spec.fc.enabled':False,'spec.dx.cop_min_outdoor_C':15},T=2)
run('warm_dx',T=35)
run('warm_more_dx',{'spec.dx.n_enabled':8},T=35)
run('warm_dx_power',{'spec.dx.p_rated_per_unit_kW':3},T=35)
x=plant.site('B')
pairs={i:plant.mapping(x,'2040-02-29T12:00:00+08:00','2040-02-29T13:00:00+08:00',leap=i)[0] for i in ['mean','feb28']}
with tempfile.TemporaryDirectory()as d:
    p=Path(d)/'changed_weather.csv'
    # A one-byte formatting change is sufficient for the fixed source digest check.
    p.write_bytes(plant.SOURCE.read_bytes()+b'\n')
    try:plant._source(p)
    except ValueError as e: rejection=str(e)
    else:raise ValueError("Expected pinned-source rejection")
summary=dict(source_commit='0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c',scope=__doc__,start=start,duration_s=dt,server_kW=server,n=len(tests),tests=tests,alternative_file_rejected=rejection,leap_comparison=pairs)
print(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
