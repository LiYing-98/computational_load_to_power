"""Comparison at the C1 and JointPower boundaries without calling a business scheduler.
Replays using only legacy IT, weather, action times and physical initial states.
"""
import argparse
from copy import deepcopy
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from cooling21 import step, initial
from settings21 import Config, VERSION
from bridge21 import map_initial, batch
from history import need, read, save, sha


def parsed(path):
    return json.loads(read(path))


def table(path):
    return list(csv.DictReader(read(path).splitlines()))


def export(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


class Compare:
    def __init__(self):
        self.values=dict(max_abs={},samples={},failures=[],first_difference=None)

    def check(self,t,k,x,y):
        d=abs(float(x)-float(y))
        v=self.values
        v["samples"][k]=v["samples"].get(k,0)+1
        if k not in v["max_abs"] or d>v["max_abs"][k]["error"]:
            v["max_abs"][k]=dict(error=d,at=t)
        if d and v["first_difference"] is None:
            v["first_difference"]=dict(start=t,field=k,observed=x,reference=y,abs=d)
        if not math.isclose(float(x),float(y),abs_tol=1e-6,rel_tol=1e-9):
            v["failures"].append(dict(start=t,field=k,observed=x,reference=y,abs=d))


def c1_abc(spec,policy,source,out):
    old=source/"C1"
    w=table(old/"data/weather.csv")
    it=table(old/"data/it_day.csv")
    schedule=parsed(old/"examples/modes.json")
    raw=table(old/"results/run_04/windows.csv")
    cfg=deepcopy(spec)
    cfg.update(fc={"enabled":False},site_id=it[0]["site"],start=it[0]["start"],
        end_exclusive=(datetime.fromisoformat(it[0]["start"])+timedelta(days=1)).isoformat())
    model=Config(cfg,policy)
    base=[]
    report={}
    for mode in ("A","B","C"):
        state=None
        comp=Compare()
        rows=[]
        actions=schedule["modes"][mode]
        prev=[a for a in raw if a["mode"]==mode]
        need(len(w)==len(it)==len(prev)==96,"incomplete day")
        for i,(m,q,ref) in enumerate(zip(w,it,prev,strict=True)):
            t=q["start"]
            need(t==m["start"]==ref["start"] and float(q["duration_s"])==float(m["duration_s"])==900 and
                 q["site"]==m["site"]==cfg["site_id"] and q["boundary"]=="AC_input","day clock/boundary")
            x=dict(site_id=cfg["site_id"],start=t,duration_s=900,boundary=cfg["it_boundary"],
                   source="step1_demo",T_out_C=float(m["T_out_C"]),solar_W_m2=float(m["solar_W_m2"]),
                   it_kW=float(q["it_kW"]))
            action={"control_mode":mode}
            if mode=="C" and schedule["pre_s"][0]<=i*900<schedule["pre_s"][1]:
                action["set_C"]=actions["pre_target_C"]
            if mode!="A" and schedule["event_s"][0]<=i*900<schedule["event_s"][1]:
                action["cap_kW"]=base[i]*(1-actions["reduce_fraction"])
            y=step(state,x,action,900,model)
            state=y["next_state"]
            need(y["complete"] and y["DX_s"]==900 and y["FC_s"]==0,"expected full DX")
            if mode=="A":
                base.append(y["segments"][0]["P_cool_kW"])
            row=dict(mode=mode,**x,set_C=action.get("set_C",24),cap_kW=action.get("cap_kW"))
            for k,kref in [("P_cool_kW","P_cool_kW"),("E_cool_kWh","E_cool_kWh"),
                           ("T1_C","T_end_C"),("T_min_C","T_min_C"),("T_max_C","T_max_C"),
                           ("Q_cool_kWh","Q_cool_kWhth")]:
                comp.check(t,k,y[k],ref[kref])
                row[k]=y[k]
                row["reference_"+k]=float(ref[kref])
            rows.append(row)
        export(out/f"DX_{policy}_{mode}.csv",rows)
        report[mode]=dict(n=len(rows),E_cool_kWh=math.fsum(v["E_cool_kWh"] for v in rows),
                          **comp.values)
    return report


def bind(spec,policy,site,begin,end):
    need(site["thermal_id"]=="DX_DAY_V1" and site["formal"] is False and
         site["conditioned_zones"]==1 and site["it_heat_fraction"]==1 and
         site["control_mode"]=="A","unsupported JP initial source")
    cfg=deepcopy(spec)
    cfg.update(site_id=site["site_id"],start=begin,end_exclusive=end)
    c=Config(cfg,policy)
    s=map_initial(c,site)
    need(s["start"]==begin and s["T_C"]==site["initial"]["T_C"] and
         s["Q_prev_kW"]==site["initial"]["Q_prev_kW"] and s["mode"]=="DX","initial mapping")
    return c,s


def forcing(site,w,t,dt,p):
    a=datetime.fromisoformat(w["start"])
    need(a<=t<t+timedelta(seconds=dt)<=a+timedelta(seconds=int(w["duration_s"])),"weather clock")
    return dict(site_id=site["site_id"],start=t.isoformat(),duration_s=dt,boundary="site_IT_AC_input",
                it_kW=p,T_out_C=float(w["T_out_C"]),solar_W_m2=float(w["solar_W_m2"]),source=w["source"])


def response(y):
    keys=("T0_C","T1_C","Q_cool_kW","P_cool_kW","E_cool_kWh","valid_s","known_cool_kWh",
          "FC_s","DX_s","switches","protections","mode_end","reason","complete","first_out_s","stop_s")
    need(y["E_cool_kWh"]==y["cooling_kWh"] and y["P_cool_kW"]==y["cooling_kW"],"alias")
    return {**{k:y[k] for k in keys},"Q_last_kW":(y["next_state"] or {}).get("Q_prev_kW")}


def batch_check(rows,inputs,model,site,weather,source_seed,detail,comp):
    # Only two-field seeds from DX_DAY_V1. Register Step2 explicitly and do not reuse the legacy identifier.
    adapted_site=dict(site,thermal_id=model.case,timezone=model.offset)
    adapted_site.pop("initial")
    adapted_site.pop("thermal_config",None)
    it=[dict(site_id=x["site_id"],boundary=x["boundary"],start=x["start"],duration_s=x["duration_s"],
             it_kW=x["it_kW"],it_kWh=x["it_kW"]*x["duration_s"]/3600,evidence=site["evidence"])
        for x in rows]
    outputs=batch(adapted_site,weather,it,model,inputs[-1]["end"],state=source_seed)
    n=0
    for (new,s),ref,baseline in zip(outputs,rows,detail,strict=True):
        t=ref["start"]
        need(t==new["start"] and new["duration_s"]==ref["duration_s"],"batch clock mismatch")
        for field in ["P_cool_kW","E_cool_kWh","valid_s","T0_C","T1_C","Q_cool_kW","known_cool_kWh","FC_s","DX_s"]:
            comp.check(t,"batch_"+field,new[field],ref[field])
        need(s==baseline and new["mode_end"]==ref["mode_end"] and
             new["switches"]==ref["switches"] and new["protections"]==ref["protections"],
             "batch state mismatch")
        n+=1
    return n


def short(name,spec,policy,source,out):
    site=parsed(source/"JP/cases"/name/"site/site.json")
    weather=table(source/"JP/cases"/name/"site/weather.csv")
    reference=table(source/"JP/results/batch_A"/name/"segments.csv")
    c,state=bind(spec,policy,site,reference[0]["start"],reference[-1]["end"])
    comp=Compare()
    rows=[]
    seed,states=state,[]
    for ref in reference:
        t=ref["start"]
        tm=datetime.fromisoformat(t)
        dt=float(ref["duration_s"])
        need((datetime.fromisoformat(ref["end"])-tm).total_seconds()==dt and ref["site_id"]==site["site_id"],
             "JP segment clock")
        w=next(row for row in weather if datetime.fromisoformat(row["start"])<=tm<
               datetime.fromisoformat(row["start"])+timedelta(seconds=int(row["duration_s"])))
        x=forcing(site,w,tm,dt,float(ref["it_kW"]))
        comp.check(t,"IT_scope_kW",x["it_kW"],math.fsum(float(ref[k]) for k in ("server_kW","shared_kW")))
        for k in ("T_out_C","solar_W_m2"):
            if ref[k]!="":
                comp.check(t,k,x[k],ref[k])
        y=step(state,x,{},dt,c)
        need(y["complete"],"short JP replay incomplete")
        state=y["next_state"]
        states.append(state)
        match=ref["cooling_kW"]!=""
        row=dict(**x,**response(y),comparable=match,original_status=ref["thermal_status"])
        for key,prior in [("P_cool_kW","cooling_kW"),("E_cool_kWh","known_cooling_kWh"),
                          ("T1_C","T_end_C"),("Q_cool_kW","Q_cool_kWth"),("Q_last_kW","Q_prev_end_kWth")]:
            row["reference_"+key]=ref[prior]
            if match:
                comp.check(t,key,row[key],ref[prior])
        rows.append(row)
    if name=="weather_gap":
        cold=[row for row in rows if row["T_out_C"]==14.99]
        need(cold and all(x["FC_s"]==x["duration_s"] for x in cold) and
             math.fsum(x["duration_s"] for x in cold)==3600,"14.99C not FC")
    else:
        need(all(x["comparable"] for x in rows),"unexpected reference gap")
    checked=batch_check(rows,reference,c,site,weather,seed,states,comp)
    export(out/f"{name}_{policy}.csv",rows)
    same=[a for a in rows if a["comparable"]]
    return dict(n=len(rows),batch_state_matches=checked,comparable=len(same),comparable_s=math.fsum(x["duration_s"] for x in same),
                comparable_kWh=math.fsum(x["E_cool_kWh"] for x in same),
                total_kWh=math.fsum(x["E_cool_kWh"] for x in rows),
                first_noncomparable=next((x["start"] for x in rows if not x["comparable"]),None),
                **{k:math.fsum(a[k] for a in rows) for k in ("valid_s","DX_s","FC_s","switches","protections")},
                **comp.values)


def load_long(file):
    with ZipFile(file) as f:
        def text(name):
            return f.read("fixtures/continuous_72h/"+name).decode("utf-8-sig")
        def rows(name):
            return list(csv.DictReader(text(name).splitlines()))
        site=json.loads(text("site/site.json"))
        summary=json.loads(text("expected/summary.json"))
        weather=rows("site/weather.csv")
        hist=rows("expected/windows_15min.csv")
        job,=rows("business/training_jobs.csv")
    start,stop=(datetime.fromisoformat(job[k]) for k in ("start","end"))
    need(len(hist)==288 and len(weather)==72,"fixture size")
    prepared=[]
    for i,ref in enumerate(hist):
        t=datetime.fromisoformat(ref["start"])
        need(t==datetime.fromisoformat(summary["start"])+timedelta(seconds=900*i) and
             ref["site_id"]==site["site_id"] and float(ref["duration_s"])==900,"fixture clock")
        u=t+timedelta(seconds=900)
        cuts=sorted({t,u} | {c for c in (start,stop) if t<c<u})
        parts=[]
        for a,b in zip(cuts,cuts[1:]):
            dt=(b-a).total_seconds()
            if len(cuts)==2:
                power=float(ref["it_kW"])
            else:
                bg=math.fsum(float(ref[k+"_kW"]) for k in ("infer_gpu","infer_cpu","infer_residual","shared","nonrun_gpu"))
                terms=("train_gpu","train_cp","train_rp") if start<=a<stop else ("idle",)
                extra=math.fsum(float(ref[k+"_kWh"]) for k in terms)*3600/dt
                power=bg+extra
            parts.append(forcing(site,weather[i//4],a,dt,power))
        prepared.append((ref,parts))
    return site,summary,prepared


def long_run(spec,policy,fixture,out,restart=False,cold=False):
    site,summary,prepared=fixture
    c,state=bind(spec,policy,site,summary["start"],summary["end"])
    rows=[]
    checks=Compare()
    windows=[]
    origin=datetime.fromisoformat(summary["start"])
    first=None
    for i,(ref,parts) in enumerate(prepared):
        if restart and i in (96,192):
            checkpoint=out/f"day{i//96+1}_{policy}.json"
            save(checkpoint,state)
            state=parsed(checkpoint)
        electricity=[]
        for x in parts:
            t=datetime.fromisoformat(x["start"])
            if cold:
                x=dict(x,source="synthetic_low_load_minus10",T_out_C=-10.0,solar_W_m2=0.)
            y=step(state,x,{},x["duration_s"],c)
            state=y["next_state"]
            if first is None and y["first_out_s"] is not None:
                first=(t-origin).total_seconds()+y["first_out_s"]
            rows.append(dict(index=i,**x,**response(y)))
            if not y["complete"]:
                stop=(t-origin).total_seconds()+y["stop_s"]
                need(cold and y["reason"]=="room_outside" and not state and
                     first is not None and first<stop and y["P_cool_kW"] is None and y["E_cool_kWh"] is None,
                     "trusted prefix semantics")
                export(out/f"cold_{policy}.csv",rows)
                return dict(first_out_s=first,stop_s=stop,reason=y["reason"],last_C=y["T1_C"],
                        known_kWh=math.fsum(row["known_cool_kWh"] for row in rows),
                        valid_s=math.fsum(row["valid_s"] for row in rows),gap_s=259200-stop,
                        coverage=stop/259200,full_kWh=None)
            electricity.append(y["cooling_kWh"])
        row=dict(start=ref["start"],it_kWh=math.fsum(a["it_kW"]*a["duration_s"]/3600 for a in parts),
                 cooling_kWh=math.fsum(electricity),T_end_C=state["T_C"],Q_prev_end_kWth=state["Q_prev_kW"])
        for k in ("it_kWh","cooling_kWh","T_end_C","Q_prev_end_kWth"):
            checks.check(ref["start"],k,row[k],ref[k])
            row["reference_"+k]=float(ref[k])
        row["state_fingerprint"]=hashlib.sha256(json.dumps(state,sort_keys=True,allow_nan=False).encode()).hexdigest()
        windows.append(row)
    need(not cold and len(rows)==290 and len(windows)==288,"JP72 segmentation")
    if not restart:
        export(out/f"long_windows_{policy}.csv",windows)
        export(out/f"long_segments_{policy}.csv",rows)
    fingerprint=hashlib.sha256(json.dumps([windows,rows],sort_keys=True,allow_nan=False).encode()).hexdigest()
    return dict(segments=len(rows),windows=len(windows),all_segment_and_window_sha256=fingerprint,
            it_kWh=math.fsum(x["it_kWh"] for x in windows),
            E_cool_kWh=math.fsum(x["cooling_kWh"] for x in windows),
            **checks.values)


def main(args):
    config=args.config.resolve()
    spec=parsed(config)
    root=args.kit.resolve()
    history=args.snapshot.resolve()
    source=history/"isolated"
    bundle=root/"reference/JP72_fixture.zip"
    out=args.out.resolve()
    need(out.is_relative_to(HERE),"choose an unused folder in this revision")
    out.mkdir(parents=True)
    import_paths={k:Path(sys.modules[k].__file__).resolve() for k in ("cooling21","settings21","bridge21","years21")}
    need(all(p.parent==HERE for p in import_paths.values()),"wrong version")
    audit=parsed(history/"versions.json")["comparisons"]
    for origin in ("C1","JP"):
        for key,entry in audit[origin]["detail"].items():
            if entry.get("used_as_input"):
                need(sha(source/origin/key)==entry["sha256"],"changed input "+key)
    results=dict(version=VERSION,python=sys.version,source_sha256={p.name:sha(p) for p in import_paths.values()},
            config_sha256=sha(config),fixture_sha256=sha(bundle),input_inventory_sha256=sha(history/"versions.json"),
            formal=False,abs_tol=1e-6,rel_tol=1e-9,passed=False)
    try:
        prepared=load_long(bundle)
        for policy in ("fixed","capacity"):
            day=c1_abc(spec,policy,source,out)
            data=results[policy]=dict(DX=day)
            for case in ("artifact","mixed","weather_gap"):
                data[case]=short(case,spec,policy,source,out)
            continuous=long_run(spec,policy,prepared,out)
            restarted=long_run(spec,policy,prepared,out,restart=True)
            need(continuous==restarted,"long replay restart mismatch")
            data["JP72"]=dict(continuous,restarts=2,full_replay_match=True)
            data["cold_JP72"]=long_run(spec,policy,prepared,out,cold=True)
            need(not any(item["failures"] for item in [*day.values(),continuous,data["artifact"],
                       data["mixed"],data["weather_gap"]]),"reference discrepancy")
            print(policy,"DX and JP passed",data["weather_gap"]["total_kWh"],
                  continuous["E_cool_kWh"],data["cold_JP72"],flush=True)
        results["passed"]=True
    finally:
        save(out/"summary.json",results)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--kit",type=Path,required=True)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--snapshot",type=Path,default=HERE/"history/01")
    p.add_argument("--out",type=Path,required=True)
    main(p.parse_args())
