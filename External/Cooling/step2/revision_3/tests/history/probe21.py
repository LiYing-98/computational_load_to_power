"""Adapters for the package. No imports from the checkers."""
import csv, gzip, json, sys
from datetime import timedelta
from copy import deepcopy
from pathlib import Path

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src"))
import cooling21,settings21,hashlib
assert Path(cooling21.__file__).resolve().parent==Path(__file__).resolve().parents[2]/"src"
print(settings21.VERSION, "src/cooling21.py", hashlib.sha256(Path(cooling21.__file__).read_bytes()).hexdigest())

from settings21 import FreeCooling, PHYSICS, Config, VERSION
from cooling21 import step
from years21 import read, save, table


def physical(root):
    raw = read(root/"physics_inputs.json")
    rows, records = [], []
    for p in raw["cases"]:
        f = dict(room_domain_C=[20,30], outside_domain_C=[-10,25], Q_limit_kWth=p["fc_limit_kWth"],
                 **{k:p[k] for k in (*PHYSICS,"Vmax_m3_h","cp_kJ_kgK") if k in p})
        model=FreeCooling(f)
        output=model.device(p["T_in_C"],p["T_out_C"],p["shared_kWth"],p["available_kWth"],p["Q_act_kWth"])
        records.append(dict(input=p,parameters=model.audit,output=output))
        rows.append(dict(id=p["id"],**output))
    save(root/"physics_raw.json",records)
    save(root/"physics_actual.json",dict(schema=raw["schema"],implementation=VERSION+" settings21.FreeCooling.device",results=rows))


def analyse(events, end):
    changes=[a for a in events if a["switched"]]
    points=[0]+[a["time_s"] for a in changes]+[end]
    dwell=[b-a for a,b in zip(points,points[1:])]
    for i,a in enumerate(changes):
        a.update(prior_dwell_s=dwell[i],following_dwell_s=dwell[i+1])
    counts={str(secs):sum(x<=secs for x in dwell[1:-1]) for secs in [300,900,3600]}
    return dict(switches=len(changes),protection_events=sum(a["protection"] for a in events),
                ordinary=sum(1 for a in changes if not a["protection"]),
                exit_FC=sum(a["mode"]=="DX" for a in changes),shortest_s=min(dwell),
                reverse_within_s=counts,durations_s=dwell)


def switching(root):
    raw=read(root/"switch_inputs.json")
    cfg=read(root/"qa_year/annual_case.json")
    physical=raw["fc_physical"]
    cfg["fc"].update({k:physical[k] for k in PHYSICS},Q_limit_kWth=physical["limit_kWth"])
    cfg.update(start=raw["start"],initial_preference=raw["initial_mode"])
    cfg["control"].update(dt_s=raw["control_s"],initial_C=raw["T0_C"],normal_target_C=raw["target_C"])
    assert raw["started"] is False
    actual,report,events_all={}, {}, []
    cases=deepcopy(raw["cases"])
    for policy in ("fixed","capacity"):
        for margin in (0,1,2,3):
            cases[policy+"_cross_H"+str(margin)]=dict(cases[policy+"_temp_edge"],entry_margin_K=margin)
            cases[policy+"_ramp_H"+str(margin)]=dict(cases[policy+"_load_edge"],entry_margin_K=margin)
    with gzip.open(root/"switch_trace.csv.gz","xt",encoding="utf8",newline="") as stream:
        w=None
        for name,p in cases.items():
            spec=deepcopy(cfg)
            kind=p["strategy"]
            for k in spec["strategies"][kind]:
                spec["strategies"][kind][k]=p[k]
            c=Config(spec,kind)
            state=None
            records,events=[],[]
            dt=raw["duration_s"]
            for i,(to,it) in enumerate(zip(p["T_out_C"],p["it_kW"],strict=True)):
                x=dict(site_id=c.site,boundary=cfg["it_boundary"],start=(c.t0+timedelta(seconds=i*dt)).isoformat(),
                       duration_s=dt,source="switching",it_kW=it,T_out_C=to,solar_W_m2=raw["solar_W_m2"])
                y=step(state,x,{},dt,c)
                state=y["next_state"]
                assert state, (name,i,y["reason"])
                for a in y["segments"]:
                    row=dict(case=name,i=i,time_s=i*dt+a["start_s"],time=(c.t0+timedelta(seconds=i*dt+a["start_s"])).isoformat(),
                             it_kW=it,**a)
                    if w is None:
                        w=csv.DictWriter(stream,fieldnames=list(row))
                        w.writeheader()
                    w.writerow(row)
                    if a["event"] or a["protection"]:
                        events.append(row)
                z=y["segments"][0]
                records.append(dict(i=i,T_out_C=to,it_kW=it,protective_entry=y["protections"],
                     Q_req_kW=z["Q_req_kW"],Q_FC_max_kW=z["Q_FC_max_kW"],
                     **{k:y[k] for k in ("complete","valid_s","mode_end","T1_C","switches")}))
            if name in raw["cases"]:
                actual[name]=records
            report[name]=dict(analyse(events,len(records)*dt),uid=c.uid,strategy=kind,setup=spec["strategies"][kind],
                              final_state=state)
            events_all.extend(events)
    save(root/"switch_actual.json",actual)
    save(root/"switch_report.json",report)
    table(root/"switch_events.csv",events_all,list(events_all[0])+["prior_dwell_s","following_dwell_s"])


if __name__=="__main__":
    path=Path(sys.argv[1])
    physical(path)
    switching(path)
