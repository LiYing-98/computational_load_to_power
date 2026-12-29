"""Step2 v2.1.1. Adapted from v2.1.0 independent21.py. Independent 5 s replay from physical inputs, without production imports.

Supports complete B and C synthetic years. Device electricity is evaluated from
the demanded one-side airflow and joint pressure work, not by reusing model COP.
"""
import argparse
import concurrent.futures
import subprocess
import sys
import time
from collections import defaultdict
import csv
from datetime import datetime, timedelta
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform


HERE = Path(__file__).resolve().parent
BASELINE = HERE.parents[1]/"revision"
DT = 5
FIELDS = ("T0_C T1_C Q_load_kW Q_req_kW Q_act_kW Q_FC_max_kW COP P_cool_kW mode "
          "protection switched V_req_m3_s r_K Q_margin_kW previous_mode event fc_cap_lock fc_lock_set fc_lock_cleared fc_limited fc_limited_entry fc_limited_takeover").split()
EXACT = set("duration_s valid_s DX_s FC_s off_s switches protections protection switched start_s fc_cap_lock fc_lock_set fc_lock_cleared fc_limited fc_limited_entry fc_limited_takeover fc_limited_s fc_limited_entries fc_limited_takeovers fc_lock_sets fc_lock_clears unmet_s".split())
SUMS = ("E_cool_kWh Q_cool_kWh E_DX_kWh E_FC_kWh Q_DX_kWh Q_FC_kWh DX_s FC_s switches "
        "protections out_band_s valid_s shortfall_kWh heat_deficit_kWh fc_limited_s fc_limited_entries fc_limited_takeovers fc_lock_sets fc_lock_clears unmet_s").split()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def finite(x):
    require(type(x) is not bool, "Boolean number")
    x = float(x)
    require(math.isfinite(x), "Non-finite number")
    return x


def read_json(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def save_report(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


class Evidence:
    def __init__(self, strategy, scope):
        self.at = 0
        self.report = dict(ok=False, strategy=strategy, scope=scope, python=platform.python_version(),
            tolerance=dict(absolute=1e-6, relative=1e-9, exact=sorted(EXACT),
                numeric="max(1e-6, 1e-9*max(abs(x),abs(y)))",
                heat="kJ per step: compare storage and net heat. Cumulative scale: sum absolute inputs and removals (kJ)"),
            comparisons={}, max_abs={}, first_difference=None, first_difference_by_group={},
            first_failure=None, failure_samples=[], failed_comparisons=0,
            counts=dict(steps=0, compressed_rows=0, fc_steps=0, locked_steps=0,
                        lock_set=0, lock_cleared=0, fc_limited_steps=0),
            first_new_branch=None, airflow_max_m3_s=0.)
        self.heat = defaultdict(list)

    def fail(self, sample, count=1):
        r = self.report
        r["failed_comparisons"] += count
        if r["first_failure"] is None:
            r["first_failure"] = sample
        if len(r["failure_samples"]) < 20:
            r["failure_samples"].append(sample)

    def compare(self, group, t, expected, observed, n=1, scale=None):
        r = self.report
        r["comparisons"][group] = r["comparisons"].get(group, 0) + n
        maxima = r["max_abs"].setdefault(group, {})
        for k, x in expected.items():
            y = observed[k]
            tol, diff = 0., None
            if type(x) in (float, int):
                y = finite(y)
                diff = abs(x-y)
                if k not in EXACT:
                    tol = max(1e-6, 1e-9*(max(abs(x),abs(y)) if scale is None else scale))
                if k not in maxima or diff > maxima[k]["abs"]:
                    maxima[k] = dict(abs=diff, at_s=t, tolerance=tol)
                failed = diff > tol
            elif x is None:
                failed = y not in ("", None)
            else:
                failed = type(x) != type(y) or x != y
            if failed or (diff and group not in r["first_difference_by_group"]):
                sample = dict(group=group, start_s=t, field=k, independent=x,
                              observed=y, abs=diff, tolerance=tol)
                if r["first_difference"] is None:
                    r["first_difference"] = sample
                r["first_difference_by_group"].setdefault(group,sample)
                if failed:
                    self.fail(sample,n)

    def residual(self, path, t, n, c, heat, measured):
        q, output = heat["Q_load_kW"], measured["Q_act_kW"]
        stored = c*(measured["T1_C"]-measured["T0_C"])
        net = DT*(q-output)
        residual = stored-net
        self.compare("step_heat_"+path, t, {"residual_kJ":0.}, {"residual_kJ":residual}, n,
                     max(1.,DT*(abs(q)+abs(output))))
        self.heat[path].append((residual*n,abs(residual)*n,q*DT*n,output*DT*n,abs(q)*DT*n))

    def heat_report(self, capacity, initial, final, actual_end):
        totals = {}
        for path, history in self.heat.items():
            signed, absolute, incoming, removed, magnitude = (math.fsum(x) for x in zip(*history))
            stored = capacity*((final if path=="replay" else actual_end)-initial)
            balance = math.fsum([stored,removed,-incoming])
            scale = max(1.,magnitude+abs(removed))
            self.compare("cumulative_"+path,0,
                         {"residual_kJ":0., "signed_sum_kJ":0., "abs_sum_kJ":0.},
                         {"residual_kJ":balance, "signed_sum_kJ":signed,"abs_sum_kJ":absolute},
                         scale=scale)
            totals[path]=dict(max_abs_step_kJ=self.report["max_abs"]["step_heat_"+path]["residual_kJ"]["abs"],
                signed_sum_kJ=signed, abs_sum_kJ=absolute, load_kWh=incoming/3600,
                removed_kWh=removed/3600, storage_kWh=stored/3600, residual_kWh=balance/3600,
                tolerance_kWh=max(1e-6,1e-9*scale)/3600,
                residual_kJ=balance, relative_heat=abs(balance)/scale, tolerance_kJ=max(1e-6,1e-9*scale))
        self.report["heat"] = totals


def derive(cfg):
    """Direct SI conversion from raw fixture or from the six explicit engineering inputs."""
    r, dx, fc, mass, c = (cfg[k] for k in ("room","dx","fc","mass","control"))
    require(cfg["formal"] is False and mass["mode"]=="C1" and not r.get("adjacent") and
            c["dt_s"]==DT and cfg["control_mode"]=="A" and c["q_initial"]=="balanced" and
            cfg["initial_preference"]=="DX" and fc["enabled"] is True and dx["part_load_factor"]==1,
            "Outside the specified replay scope")
    area = r["length_m"]*r["width_m"]
    volume = area*r["height_m"]
    require(r["air_volume_m3"]==volume, "Air volume mismatch")
    Cv = volume*r["cp_kJ_kgK"]*r["rho_kg_m3"]
    eps,rho,cp,flow,dp,eta = (finite(fc[k]) for k in
        ("epsilon_net","rho_kg_m3","cp_J_kgK","Vmax_m3_s","dp_eq_Pa","eta_eq"))
    require(0<eps<=1 and 0<eta<=1 and min(rho,cp,flow,dp)>0, "Invalid physical value")
    if "unit_m3_s" in fc or "n_enabled" in fc:
        require(type(fc["n_enabled"]) is int and fc["n_enabled"]>0 and
                math.isclose(fc["n_enabled"]*fc["unit_m3_s"],flow,abs_tol=1e-9),
                "One-side system airflow disagrees with unit count")
    capacity_rate = eps*(rho*cp)/1000
    pressure_work = dp/(1000*eta)
    return dict(C_kJ_K=mass["k_C"]*Cv,H_air_kW_K=Cv*r["ach_per_h"]/3600,
        H_wall_roof_kW_K=sum(r[k+"_U_W_m2K"]*r[k+"_exposed_m2"] for k in ("wall","roof"))/1000,
        solar_kW_per_W_m2=r["solar_area_m2"]*r["solar_effective_fraction"]/1000,
        internal_kW=area*r["light_W_m2"]/1000+r["other_sensible_kW"],
        capacity_per_flow=capacity_rate, electric_per_flow=pressure_work,
        K_kW_K=capacity_rate*flow, a_per_K=capacity_rate/pressure_work, Vmax_m3_s=flow,
        DX_COP_r=dx["q_rated_per_unit_kW"]/dx["p_rated_per_unit_kW"],
        DX_lift_r_K=dx["t_out_rated_C"]+dx["cond_gap_K"]-dx["t_in_rated_C"]+dx["evap_gap_K"],
        DX_evap_r_K=273.15+dx["t_in_rated_C"]-dx["evap_gap_K"])


def annual_inputs(cfg,data,ev):
    weather,it = rows(data/"site/weather.csv"),rows(data/"it_hourly.csv")
    start = datetime.fromisoformat(cfg["start"])
    require(cfg["start"]=="2026-01-01T00:00:00+08:00" and
            cfg["end_exclusive"]=="2027-01-01T00:00:00+08:00" and cfg["timezone"]=="+08:00",
            "Unexpected annual clock")
    cold=0
    for h in range(8760):
        t=ev.at=h*3600
        w,p=next(weather,None),next(it,None)
        require(w and p, "Missing annual input")
        day,hour=divmod(h,24)
        clock=(start+timedelta(hours=h)).isoformat()
        phase=math.cos(math.pi*(hour-15)/12)
        power=450+50*phase
        to=15+4*phase+19*math.cos(2*math.pi*(day-200)/365)
        sun=600*max(0,math.sin(math.pi*(hour-6)/12))
        ev.compare("weather",t,dict(start=clock,duration_s=3600,T_out_C=to,
                    solar_W_m2=sun,source=cfg["weather_source"]),w)
        ev.compare("it",t,dict(start=clock,duration_s=3600,it_kW=power,it_kWh=power,
                    site_id=cfg["site_id"],boundary=cfg["it_boundary"],evidence=cfg["evidence"]),p)
        cold+=int(finite(w["T_out_C"])<15)
        for i in range(4):
            yield dict(start_s=t+900*i,duration_s=900,it_kW=finite(p["it_kW"]),
                T_out_C=finite(w["T_out_C"]),solar_W_m2=finite(w["solar_W_m2"]),
                available_kW=cfg["shared_capacity_kWth"],set_C=cfg["control"]["normal_target_C"],cap_kW=None)
    require(cold==4378 and next(it,None) is next(weather,None) is None, "Annual input QC failed")


def replay(cfg, params, drivers, strategy):
    """Integrate every 5 s before merging adjacent, exactly equal states for comparison."""
    dx,fc,ctrl=cfg["dx"],cfg["fc"],cfg["control"]
    fixed=strategy=="fixed"
    rule=cfg["strategies"][strategy]
    margin=rule["entry_margin_K"]
    fraction=finite(rule.get("cap_reentry_fraction",0.005))
    require(0 <= fraction < 1, "Invalid cap reentry fraction")
    if fixed:
        h=rule["half_band_K"]
        start_c,stop_c=rule["center_C"]-h,rule["center_C"]+h
    td,tu=dx["outside_domain_C"]
    fd,fu=fc["outside_domain_C"]
    il,iu=dx["room_domain_C"]
    fl,fh=fc["room_domain_C"]
    dx_limit=min(dx["q_rated_per_unit_kW"]*dx["n_enabled"],dx["available_cooling_kW"])
    fc_limit=fc.get("Q_limit_kWth")
    reentry=0. if fc_limit is None else fraction*fc_limit
    fc_limit=math.inf if fc_limit is None else fc_limit
    K, C = params["K_kW_K"],params["C_kJ_K"]
    conductance=params["H_air_kW_K"]+params["H_wall_roof_kW_K"]
    restore=C/ctrl["restore_tau_s"]
    slew=DT*ctrl["ramp_kWth_s"]
    dx_factor=params["DX_COP_r"]*params["DX_lift_r_K"]/params["DX_evap_r_K"]
    evap,cond=dx["evap_gap_K"],dx["cond_gap_K"]
    heat_per_flow, work=params["capacity_per_flow"],params["electric_per_flow"]
    t,ti,prev,old=0,ctrl["initial_C"],None,cfg["initial_preference"]
    started=running=lock=was_limited=False
    for row in drivers:
        span=int(row["duration_s"])
        require(int(row["start_s"])==t and span>0 and span%DT==0,f"Bad driver at {t}")
        it,to,sun,avail,target=(finite(row[k]) for k in
            ("it_kW","T_out_C","solar_W_m2","available_kW","set_C"))
        cap=math.inf if row["cap_kW"] in ("",None) else finite(row["cap_kW"])
        require(min(avail,cap,it,sun)>=0,"Negative driver")
        avail=min(avail,cfg["shared_capacity_kWth"])
        dxmax,fcmax=min(dx_limit,avail),min(fc_limit,avail)
        dx_weather=td<=to<=tu
        fc_weather=fd<=to<=fu
        initial=it*cfg["room"]["it_heat_fraction"]+params["internal_kW"]+sun*params["solar_kW_per_W_m2"]
        can_enter=not fixed or to<=start_c
        can_hold=not fixed or (to<stop_c if h else to<=stop_c)
        blocks,prior=[],None
        for tick in range(t,t+span,DT):
            delta=ti-to
            load=initial-conductance*delta
            need=max(0.,load+restore*(ti-target))
            if prev is None:
                prev=min(avail,max(load,0.))
            dx_ok=dx_weather and il<=ti<=iu and evap+cond>delta
            capacity=min(fcmax,K*delta) if fc_weather and fl<=ti<=fh and delta>0 else 0.
            reserve=delta-need/K
            prefer=can_hold if old=="FC" else can_enter and K*(delta-margin)>=need
            if lock and old=="DX" and dx_ok and dxmax>=need:
                prefer=prefer and capacity>=need+reentry
            only_limited=to<td and 0<capacity<need
            lower=max(0.,prev-slew)
            mode,cop,requested,power,actual="",None,0.,0.,0.
            if avail and (need or lower):
                if only_limited or (capacity>0 and capacity>=need and (prefer or not dx_ok or dxmax<need)):
                    mode,ceiling="FC",capacity
                    # Work per unit of airflow. This path does not divide output by a*delta.
                    heat_rate=heat_per_flow*delta
                    cop=heat_rate/work
                elif dx_ok:
                    mode,ceiling="DX",dxmax
                    cop=dx_factor*(273.15+ti-evap)/(evap+cond-delta)
                else:
                    raise ValueError(f"No valid independent path at {tick} s")
                actual=min(ceiling,prev+slew,max(lower,min(need,cap*cop)))
                if not actual:
                    mode,cop="",None
                elif mode=="FC":
                    requested=actual/heat_rate
                    power=requested*work
                else:
                    power=actual/cop
            end=ti+(load-actual)*DT/C
            if not il<=end<=iu:
                raise ValueError(f"Room outside trusted domain at {tick} s")
            changed=int(bool(mode) and started and old!=mode)
            protection=int(mode=="FC" and not only_limited and not prefer and (not running or changed))
            set_cap=running and old=="FC" and mode=="DX" and capacity>0 and fc_limit<=K*delta and fc_limit<need<=dxmax
            entry=bool(only_limited and mode=="FC" and not was_limited)
            takeover=entry and running and old=="DX"
            was_limited=bool(only_limited and mode=="FC")
            release=lock and mode=="FC"
            lock=bool((lock or set_cap) and not release)
            event=("init" if mode and not started else "resume" if mode and not running else
                   "switch" if changed else "off" if not mode and running else "")
            values=(ti,end,load,need,actual,capacity,cop,power,mode,protection,changed,
                    requested,reserve,capacity-need,old,event,int(lock),int(set_cap),int(release),int(only_limited),int(entry),int(takeover))
            if values==prior:
                blocks[-1]["repeat"]+=1
            else:
                blocks.append(dict(zip(FIELDS,values),start_s=tick,repeat=1))
                prior=values
            ti,prev,old=end,actual,mode or old
            running=bool(mode)
            started=started or running
        yield t,row,blocks
        t+=span


def read_blocks(stream,start,seconds,ev,season=None):
    """Validate contiguous integer runs. Values returned are per 5 s, not per run."""
    t=start
    result=[]
    while t<start+seconds:
        row=next(stream,None)
        require(row and finite(row["start_s"])==t, f"Trace discontinuity at {t}")
        if season:
            require(row["season"]==season and row["strategy"]==ev.report["strategy"],"Season/strategy mismatch")
        n=int(row["repeat"])
        require(n>0 and t+n*DT<=start+seconds,f"Trace ends beyond interval {start}")
        ev.compare("duration",t,dict(duration_s=n*DT),row)
        data={}
        for key in FIELDS:
            value=row[key]
            if key in ("fc_cap_lock","fc_lock_set","fc_lock_cleared","fc_limited","fc_limited_entry","fc_limited_takeover") and value in ("True","False"):
                value=int(value=="True")
            if key in ("mode","previous_mode","event"):
                data[key]=value
            elif key=="COP" and value=="":
                data[key]=None
            elif key=="V_req_m3_s" and value=="" and row["mode"]!="FC":
                data[key]=0.
            else:
                data[key]=finite(value)
        data.update(start_s=t,repeat=n,observed_out=finite(row["out_band_s"]))
        onset=outside(data,ev.band)[1]
        ev.compare("segment_clock",t,dict(first_out_s=onset,window_first_out_s=None if onset is None else t-start+onset),row)
        result.append(data)
        t+=n*DT
    return result


def outside(block,band):
    lo,hi=band
    x,y=block["T0_C"],block["T1_C"]
    seconds=DT*block["repeat"]
    if lo<=x<=hi and lo<=y<=hi:
        return 0.,None
    if x==y:
        return float(seconds),0.
    overlap=max(0.,min(hi,max(x,y))-max(lo,min(x,y)))
    duration=seconds*(1-overlap/abs(y-x))
    first=(seconds*((hi if y>hi else lo)-x)/(y-x)) if lo<=x<=hi else 0.
    return duration,first


def compare_runs(ev,ref,obs,p,band,prev):
    c=p["C_kJ_K"]
    count=ev.report["counts"]
    count["compressed_rows"]+=len(obs)
    t=ref[0]["start_s"]
    i=j=0
    while i<len(ref):
        a,b=ref[i],obs[j]
        left=a["start_s"]+DT*a["repeat"]
        right=b["start_s"]+DT*b["repeat"]
        stop=min(left,right)
        n=(stop-t)//DT
        ev.at=t
        ev.compare("steps",t,{k:a[k] for k in FIELDS},b,n)
        ev.compare("carry",t,{"T0_C":prev},b)
        if n>1:
            ev.compare("carry",t+DT,{"T0_C":b["T1_C"]},b,n-1)
        ev.residual("replay",t,n,c,a,a)
        ev.residual("segments",t,n,c,b,b)
        ev.residual("independent_load_vs_reported_removal",t,n,c,a,b)
        count["steps"]+=n
        for dst,src in (("locked_steps","fc_cap_lock"),("lock_set","fc_lock_set"),
                        ("lock_cleared","fc_lock_cleared"),("fc_limited_steps","fc_limited")):
            count[dst]+=n*b[src]
            if (a[src] or b[src]) and not ev.report["first_new_branch"]:
                ev.report["first_new_branch"]=dict(t=t,field=src,independent=a,observed=b)
        if a["mode"]=="FC":
            count["fc_steps"]+=n
            peak=max(a["V_req_m3_s"],b["V_req_m3_s"])
            if peak>p["Vmax_m3_s"]+1e-6 or min(a["V_req_m3_s"],b["V_req_m3_s"])<0:
                ev.fail(dict(group="flow_limit", start_s=t, upper=p["Vmax_m3_s"],observed=peak),n)
            ev.report["airflow_max_m3_s"]=max(ev.report["airflow_max_m3_s"],a["V_req_m3_s"])
        prev=b["T1_C"]
        i+=int(stop==left)
        j+=int(stop==right)
        t=stop
    for b in obs:
        ev.compare("outside_seconds",b["start_s"],dict(out_band_s=outside(b,band)[0]),
                   dict(out_band_s=b["observed_out"]))
    return prev


def summarize(blocks,band):
    duration=sum(DT*b["repeat"] for b in blocks)
    def energy(k,mode=None):
        return math.fsum(b[k]*b["repeat"] for b in blocks if mode is None or b["mode"]==mode)*DT/3600
    def missing(k):
        return math.fsum(max(0.,b[k]-b["Q_act_kW"])*b["repeat"] for b in blocks)*DT/3600
    temperatures=[b[k] for b in blocks for k in ("T0_C","T1_C")]
    out,first=[],None
    for b in blocks:
        seconds,onset=outside(b,band)
        out.append(seconds)
        if first is None and onset is not None:
            first=b["start_s"]-blocks[0]["start_s"]+onset
    e,q=energy("P_cool_kW"),energy("Q_act_kW")
    value=dict(duration_s=duration,valid_s=duration,P_cool_kW=e*3600/duration,
        Q_cool_kW=q*3600/duration,E_cool_kWh=e,Q_cool_kWh=q,cooling_kW=e*3600/duration,
        cooling_kWh=e,known_cool_kWh=e,
        T0_C=blocks[0]["T0_C"],T1_C=blocks[-1]["T1_C"],T_min_C=min(temperatures),
        T_max_C=max(temperatures),mode_end=blocks[-1]["mode"] or blocks[-1]["previous_mode"],
        switches=sum(b["switched"]*b["repeat"] for b in blocks),
        protections=sum(b["protection"]*b["repeat"] for b in blocks),
        out_band_s=math.fsum(out),first_out_s=first,
        shortfall_kWh=missing("Q_req_kW"),heat_deficit_kWh=missing("Q_load_kW"),
        fc_limited_s=sum(DT*b["repeat"]*b["fc_limited"] for b in blocks),
        fc_limited_entries=sum(b["repeat"]*b["fc_limited_entry"] for b in blocks),
        fc_limited_takeovers=sum(b["repeat"]*b["fc_limited_takeover"] for b in blocks),
        fc_lock_sets=sum(b["repeat"]*b["fc_lock_set"] for b in blocks),
        fc_lock_clears=sum(b["repeat"]*b["fc_lock_cleared"] for b in blocks),
        unmet_s=sum(DT*b["repeat"] for b in blocks if b["Q_req_kW"]>b["Q_act_kW"]))
    for mode in ("DX","FC"):
        value[mode+"_s"]=sum(b["repeat"]*DT for b in blocks if b["mode"]==mode)
        value["Q_"+mode+"_kWh"]=energy("Q_act_kW",mode)
        value["E_"+mode+"_kWh"]=energy("P_cool_kW",mode)
    return value


def combine(items):
    values={k:math.fsum(finite(v[k]) for v in items) for k in SUMS}
    values.update(T0_C=finite(items[0]["T0_C"]),T1_C=finite(items[-1]["T1_C"]),
        T_min_C=min(finite(v["T_min_C"]) for v in items),
        T_max_C=max(finite(v["T_max_C"]) for v in items))
    return values


def totals(items):
    total=combine(items)
    total["IT_kWh"]=math.fsum(v["duration_s"]*v["it_kW"] for v in items)/3600
    for mode in ("DX","FC","cool"):
        e=total["E_"+mode+"_kWh"]
        total["COP_"+mode]=total["Q_"+mode+"_kWh"]/e if e else None
    return total


def event_record(row):
    return {k:row[k] for k in ("start_s","previous_mode","mode","event","switched",
                                "protection","Q_req_kW","Q_FC_max_kW")}


def audit(args,ev):
    data,run=args.data,args.run
    cfgpath=args.config or data/"annual_case.json"
    cfg=read_json(cfgpath)
    strategy=ev.report["strategy"]
    p=ev.report["derived"]=derive(cfg)
    ev.report["loaded"]=dict(independent=Path(__file__).name,independent_sha256=sha(Path(__file__)),
         production_imports=sorted(k for k in sys.modules if k in ("cooling21","settings21","years21","bridge21")))
    require(not ev.report["loaded"]["production_imports"],"Unexpected production import")
    ev.report["input_sha256"]={"configuration":sha(cfgpath), "it":sha(data/"it_hourly.csv"),
                               "weather":sha(data/"site/weather.csv")}
    epoch=datetime.fromisoformat(cfg["start"])
    ev.band=band=cfg["control"]["scenario_band_C"]
    prior=initial=cfg["control"]["initial_C"]
    counts=ev.report["counts"]
    counts.update(hours=0,quarters=0,switch_log_rows=0,event_log_rows=0)
    streams={k:rows(run/f"{k}.csv") for k in ("hourly","quarter","monthly","switches","events")}
    streams["trace"]=rows(run/"segments.csv.gz")
    observed_hours,raw_hours,thermal_hours=[],[],[]
    months=defaultdict(list)
    switch_times=[]
    for start,driver,ref in replay(cfg,p,annual_inputs(cfg,data,ev),strategy):
        ev.at=start
        if start%3600==0:
            qtr,ref_h,obs_h=[],[],[]
        raw={k:driver[k] for k in ("it_kW","T_out_C","solar_W_m2")}
        obs=read_blocks(streams["trace"],start,900,ev)
        prior=compare_runs(ev,ref,obs,p,band,prior)
        for block in ref:
            if block["event"] or block["protection"]:
                t=block["start_s"]
                event=dict(event_record(block),time=(epoch+timedelta(seconds=t)).isoformat())
                ev.compare("event_log",t,event,next(streams["events"]))
                counts["event_log_rows"]+=1
                if event["switched"] or event["protection"]:
                    ev.compare("switch_log",t,event,next(streams["switches"]))
                    counts["switch_log_rows"]+=1
                if event["switched"]:
                    switch_times.append(t)
        ref_h.extend(ref)
        obs_h.extend(obs)
        q=next(streams["quarter"])
        qtr.append(q)
        ev.compare("quarter",start,dict(summarize(ref,band),**raw,
                   start=(epoch+timedelta(seconds=start)).isoformat()),q)
        ev.compare("segments_to_quarter",start,summarize(obs,band),q)
        counts["quarters"]+=1
        if start%3600==2700:
            t=start-2700
            hour=next(streams["hourly"])
            stamp=(epoch+timedelta(seconds=t)).isoformat()
            rh=dict(summarize(ref_h,band),**raw,start=stamp)
            oh=summarize(obs_h,band)
            ev.compare("hour",t,rh,hour)
            ev.compare("segments_to_hour",t,oh,hour)
            ev.compare("quarters_to_hour",t,combine(qtr),hour)
            observed_hours.append(hour)
            raw_hours.append(rh)
            thermal_hours.append(oh)
            months[stamp[:7]].append(rh)
            counts["hours"]+=1
    require((counts["hours"],counts["quarters"],counts["steps"])==(8760,35040,6307200),"Incomplete year")
    require(len(months)==12,"Incomplete monthly roll-up")
    t=0
    for key,items in months.items():
        ev.compare("month",t,dict(month=key,**totals(items)),next(streams["monthly"]))
        t+=len(items)*3600
    for label,stream in streams.items():
        require(next(stream,None) is None,"Unexpected extra "+label)
    summary=read_json(run/"summary.json")
    first=next((i*3600+v["first_out_s"] for i,v in enumerate(raw_hours) if v["first_out_s"] is not None),None)
    replayed=dict(totals(raw_hours),strategy=strategy,complete=True,formal=False,
                  first_out_s=first,stop_s=None,K=p["K_kW_K"],a=p["a_per_K"])
    ev.report["replayed"]=replayed
    ev.compare("it_total",0,dict(IT_kWh=3942000),replayed)
    ev.compare("annual",0,replayed,summary)
    ev.compare("annual_version",0,{"version":"cooling21/2.1.1"},summary)
    if ev.report["first_new_branch"]:
        ev.fail(dict(group="unexpected_annual_branch",detail=ev.report["first_new_branch"]))
    ev.compare("segments_to_annual",0,combine(thermal_hours),summary)
    ev.compare("hours_to_annual",0,combine(observed_hours),summary)
    ticks=[0]+switch_times+[31536000]
    ev.report["independent_timing"]=dict(
        shortest_s=min(b-a for a,b in zip(ticks,ticks[1:])),
        reversals_within_s={str(s):sum(b-a<=s for a,b in zip(switch_times,switch_times[1:]))
                            for s in (300,900,3600)},
        peak_hourly_kW=max(h["P_cool_kW"] for h in raw_hours),
        off_s=replayed["valid_s"]-replayed["DX_s"]-replayed["FC_s"])
    ev.compare("annual_peak",0,dict(peak_hour_kW=ev.report["independent_timing"]["peak_hourly_kW"]),summary)
    ev.heat_report(p["C_kJ_K"],initial,replayed["T1_C"],prior)
    ev.report["ok"]=not ev.report["failed_comparisons"]


def parse():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("data","run","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--config",type=Path,help="Explicit six-quantity configuration, e.g. engineering C")
    parser.add_argument("--strategy",choices=("fixed","capacity"),help="Defaults to run folder name")
    return parser.parse_args()


def main():
    args=parse()
    ev=Evidence(args.strategy or args.run.name,"Synthetic complete year, 5 s independent thermal replay")
    try:
        require(ev.report["strategy"] in ("fixed","capacity"),"Strategy missing")
        audit(args,ev)
    except (ValueError, TypeError, KeyError, OSError, csv.Error, EOFError, ArithmeticError, StopIteration) as exc:
        ev.fail(dict(group="structure",start_s=ev.at,error=f"{type(exc).__name__}: {exc}"))
    save_report(args.out,ev.report)
    print(json.dumps({k:ev.report[k] for k in ("strategy","ok","counts","first_failure")},ensure_ascii=False))
    return int(not ev.report["ok"])


def orchestrate():
    parser=argparse.ArgumentParser(description="Run annual and seasonal audits in separate new interpreters")
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--seasons-only",action="store_true",help="Smoke test of seasonal drivers before years are available")
    parser.add_argument("--workers",type=int,default=4)
    options=parser.parse_args()
    root=options.root.resolve()
    audit_root = root/"audit"
    audit_root.mkdir(parents=True)
    data=BASELINE/"runs/03/qa_year"
    jobs=[]
    def run(label,*cmd):
        t=time.perf_counter()
        process=subprocess.run([sys.executable,"-B","-X","utf8",*map(str,cmd)],
                               capture_output=True,encoding="utf-8",errors="replace",cwd=HERE.parent)
        def clean(s):
            return s.replace(str(root),"<run>").replace(str(BASELINE),"<baseline>").replace(str(HERE.parent),"<revision_2>")
        save_report(audit_root/("log_"+label+".json"), dict(exit=process.returncode,
            command=clean("python -B -X utf8 "+" ".join(map(str,cmd))),elapsed_s=time.perf_counter()-t,
            stdout=clean(process.stdout),stderr=clean(process.stderr)))
        print(label,process.returncode,flush=True)
        return process.returncode==0

    def seasons():
        return run("seasons",HERE/"seasons211.py","--root",audit_root,"--data",data) and run(
            "seasonal",HERE/"seasonal211.py","--run",audit_root/"seasons",
            "--data",data,"--out",audit_root/"seasonal.json")
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.workers) as pool:
        jobs.append(pool.submit(seasons))
        if not options.seasons_only:
            for g in ("B","C"):
                for s in ("fixed","capacity"):
                    label=g+"_"+s
                    extra=["--config",BASELINE/"data/C.json"] if g=="C" else []
                    jobs.append(pool.submit(run,label,HERE/"independent211.py","--run",root/"year"/g/s,
                            "--data",data,"--out",audit_root/(label+".json"),*extra))
        ok=all([j.result() for j in jobs])

    cases={}
    for p in sorted(audit_root.glob("[BC]_*.json")):
        cases[p.stem]=read_json(p)
    seasonal=audit_root/"seasonal.json"
    if seasonal.exists():
        cases.update(read_json(seasonal)["scenarios"])
    summary=[]
    for key,v in cases.items():
        if not v.get("heat"):
            ok=False
            continue
        c=v["counts"]
        rv=v["replayed"]
        h=v["heat"]["independent_load_vs_reported_removal"]
        summary.append(dict(case=key,ok=v["ok"],**c,**h,
            peak_hour_kW=v.get("independent_timing",{}).get("peak_hourly_kW"),
            max_abs_P_kW=v["max_abs"]["steps"]["P_cool_kW"]["abs"],
            max_abs_Q_kW=v["max_abs"]["steps"]["Q_act_kW"]["abs"],
            max_abs_T_C=v["max_abs"]["steps"]["T1_C"]["abs"],
            **{f:rv[f] for f in ("E_cool_kWh","Q_cool_kWh","T_min_C","T_max_C","switches","protections",
                "shortfall_kWh","heat_deficit_kWh","first_out_s","out_band_s","unmet_s","fc_limited_s","fc_limited_entries")}))
    if summary:
        fields=list(dict.fromkeys(k for row in summary for k in row))
        with (audit_root/"errors.csv").open("x",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields)
            w.writeheader()
            w.writerows(summary)
    ok=ok and len(summary)==(6 if options.seasons_only else 10)
    body=dict(ok=ok,annual=not options.seasons_only,scenarios=len(summary),
        steps=sum(r["steps"] for r in summary),
        max_abs_step_kJ=max((r["max_abs_step_kJ"] for r in summary),default=None),
        max_abs_P_kW=max((r["max_abs_P_kW"] for r in summary),default=None),
        first_failures={k:v.get("first_failure") for k,v in cases.items() if not v["ok"]},
        branches={k:v.get("first_new_branch") for k,v in cases.items()},
        code={k:sha(HERE/k) for k in ("independent211.py","seasons211.py","seasonal211.py")})
    save_report(audit_root/"summary.json",body)
    print("audit ok",ok,"see",audit_root.name+"/summary.json")
    return int(not ok)


if __name__=="__main__":
    raise SystemExit(orchestrate() if "--root" in sys.argv[1:] else main())
