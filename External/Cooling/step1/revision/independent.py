"""Independent audit for the declared reference case. Does not import the model or the kit.
Rebuild the complete DC cooling scan from raw site and weather rows using stored energy as state.
Use only to compare previously written study results. Never feeds the simulation.
"""
import argparse
import csv
import hashlib
import itertools
import json
import math
import platform
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

from recompute import additional, manifest

ROOT = Path(__file__).resolve().parent


def read(p):
    with p.open("r",encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def doc(p):
    return json.loads(p.read_text(encoding="utf8"),parse_float=D,parse_int=D)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def must(ok, message):
    if not ok:
        raise ValueError(message)


def definitions():
    config=doc(ROOT/"examples/day.json")
    site=read(ROOT/"data/it_day.csv")
    met=read(ROOT/"data/weather.csv")
    r=config["room"]
    a=config["plant"]
    ctrl=config["control"]
    must(config["id"]=="DX_DAY_V1" and len(site)==len(met)==96, "reference only")
    mass=r["rho_kg_m3"]*r["air_volume_m3"]*r["cp_kJ_kgK"]
    designs={}
    for m in doc(ROOT/"examples/mass.json"):
        solid=sum(x["mass_kg"]*x["cp_kJ_kgK"]*x["alpha"] for x in (m["components"] or []))
        designs[m["mode"]]=float(mass*(m["k_C"] or 1)+solid)
    ua=(r["wall_exposed_m2"]*r["wall_U_W_m2K"]+r["roof_exposed_m2"]*r["roof_U_W_m2K"])/1000
    loss=ua+mass*r["ach_per_h"]/3600
    loads=[]
    normal=ctrl["normal_target_C"]
    offset=D("273.15")-a["evap_gap_K"]
    lift=a["evap_gap_K"]+a["cond_gap_K"]
    gain=a["q_rated_per_unit_kW"]*(a["t_out_rated_C"]-a["t_in_rated_C"]+lift)
    gain/=a["p_rated_per_unit_kW"]*(normal+offset)
    for i,(x,y) in enumerate(zip(site,met)):
        must(all(x[k]==y[k] for k in ("site","series","start","duration_s")) and
             D(x["duration_s"])==900 and int(x["slot"])==i,"axis")
        it=D(x["it_kW"])
        must(abs(it-D(x["server_kW"])-D(x["shared_kW"]))<=D("1e-6") and
             abs(D(x["it_kWh"])-it/4)<=D("1e-6"),"IT conservation")
        time=D(i)/4
        outdoor=D(y["T_out_C"])
        must(abs(float(outdoor)-(31+5*math.cos(math.pi*(float(time)-15)/12)))<=5.01e-7,"weather")
        sun=D(y["solar_W_m2"])
        must(abs(float(sun)-max(0,700*math.sin(math.pi*(float(time)-6)/12)))<=5.01e-7,"irradiance")
        gain_sun=sun*r["solar_area_m2"]*r["solar_effective_fraction"]/1000
        lights=r["light_W_m2"]*r["length_m"]*r["width_m"]/1000
        nominal=it*r["it_heat_fraction"]+gain_sun+lights+r["other_sensible_kW"]+loss*(outdoor-normal)
        delta=outdoor+lift-normal
        watts=nominal*delta/(gain*(normal+offset))
        loads.append(tuple(map(float,(nominal,delta,watts))))
    return designs,loads,tuple(map(float,(normal,loss,gain,normal+offset,ctrl["restore_tau_s"],
                    ctrl["ramp_kWth_s"],a["available_cooling_kW"],*ctrl["scenario_band_C"],
                    ctrl["recovery_tol_K"],ctrl["recovery_tol_kWe"],ctrl["hold_s"])))


def independent_row(design, sequence, parameters, dt, kind, level, minutes):
    normal, conductance, gain, absolute, tau, speed, maxq, lo, hi, t_tol,p_tol,hold=parameters
    # For these two step sizes, changes between baseline loads are smaller than the physical ramp.
    # Thus feedback vanishes and the equilibrium before preparation has an analytical solution.
    start=14*3600
    finish=start+minutes*60
    prep=(13 if kind=="C" else 14)*3600
    command_end=finish
    q_last=sequence[round(prep/dt)-1][0]
    stored=0.0
    low=high=normal
    floor, event_count, max_miss = math.inf,0,0
    fail,first="",None
    pre,actual,post=[],[],[]
    rebound=fall=held=0
    ready=None
    for i in range(round(prep/dt),len(sequence)):
        t=dt*i
        at_set,lift,ref=sequence[i]
        offset=stored/design
        thermal=at_set-conductance*offset
        # Inverse COP is the electricity needed per unit of net sensible removal.
        electricity=(lift-offset)/(gain*(absolute+offset))
        active=start<=t<command_end
        target=normal
        if kind=="C" and t<start and t<command_end:
            target=22.5
        if kind=="PRE" and active:
            target=level
        request=thermal+(stored+design*(normal-target))/tau
        bound=math.inf if not active or kind=="PRE" else ref*(1-level)
        desired=min(maxq,max(0.0,request),bound/electricity)
        # Limit the change in thermal power first in difference form.
        q=q_last+max(-speed*dt,min(speed*dt,desired-q_last))
        q_last=q
        power=q*electricity
        stored+=(thermal-q)*dt
        new=normal+stored/design
        low=min(low,new)
        high=max(high,new)
        must(20<=new<=30,"outside independent audit domain")
        z=power-ref
        if t<command_end:
            if active:
                event_count+=1
                actual.append(z)
                floor=min(floor,z if kind=="PRE" else -z)
                max_miss=max(max_miss,power-bound)
            else:
                pre.append(z)
            if new<lo-1e-6 or new>hi+1e-6:
                fail="temperature_band"
            elif active and power>bound+1e-6:
                fail="ramp_cap_conflict"
            elif active and (z if kind=="PRE" else -z)<=1e-6:
                fail="no_sustained_uplift" if kind=="PRE" else "no_sustained_shed"
            if fail:
                first=t
                command_end=t+dt
        else:
            post.append(z)
            rebound=max(rebound,z)
            fall=max(fall,-z)
            if ready is None:
                held=held+dt if abs(stored)<=t_tol*design and abs(z)<=p_tol else 0
                if held>=hold:
                    ready=t+dt-hold-command_end
    full=not fail
    recovered=ready is not None
    time=minutes*60 if full else max(0,first-start)
    mean=math.fsum(actual)/len(actual) if full else None
    energy=math.fsum(pre+actual+post)*dt/3600
    valid=full and recovered and low>=lo-1e-6 and high<=hi+1e-6
    return dict(direction="up" if kind=="PRE" else "down",first_limit=fail,
                duration_bound_s=time,bound_type="right_censored" if full else "constraint",
                release_s=command_end,failure_s=first,complete=True,valid_s=86400,
                peak_T_C=high,min_T_C=low,feasible=valid,reason=fail or ("" if recovered else "unrecovered"),
                delivered_min_kW=floor if full else None,
                delivered_mean_kW=(mean if kind=="PRE" else -mean) if full else None,
                recovered=recovered,recovery_s=ready,rebound_kW=rebound,post_drop_kW=fall,
                cycle_delta_kWh=energy if recovered else None,
                pre_delta_kWh=math.fsum(pre)*dt/3600,actual_event_delta_kWh=math.fsum(actual)*dt/3600,
                recovery_delta_kWh=math.fsum(post)*dt/3600,cap_miss_peak_kW=max_miss,
                observed_after_release_s=86400-command_end,event_step_count=event_count)


def daily_reconcile(folder):
    """Integrate the primary exports with Decimal, splitting at each aggregation boundary."""
    data={}; fields=("P_cool_kW","P_pair_kW")
    for x in read(folder/"trace.csv"):
        key=x["mode"]
        rec=data.setdefault(key,dict(E=[D(0),D(0)],t=D(0),qs=D(0),res=D(0),peak=D(0),prior=None,n=0))
        t,h=D(x["t_s"]),D(x["dt_s"])
        t0,t1=D(x["T0_C"]),D(x["T1_C"])
        must(t==rec["t"] and h==5 and (rec["prior"] is None or t0==rec["prior"]),"trace continuity")
        q=sum(D(x[k]) for k in ("Q_it_kW","Q_env_kW","Q_solar_kW","Q_air_kW","Q_light_kW","Q_other_kW"))
        residual=D(x["C_kJ_K"])*(t1-t0)-h*(q-D(x["Q_cool_kW"]))
        rec["res"]+=residual
        rec["peak"]=max(rec["peak"],abs(residual))
        rec["qs"]+=q*h
        for i,k in enumerate(fields):
            rec["E"][i]+=D(x[k])*h
        rec["prior"]=t1
        rec["n"]+=1
        rec["t"]+=h
    gaps={}
    for k,r in data.items():
        must(r["n"]==17280 and r["t"]==86400 and r["peak"]<D("1e-6"),"energy/axis")
        must(abs(r["res"])<=max(D("1e-6"),abs(r["qs"])*D("1e-9")),"heat closure")
        diffs={}
        for name in ("windows","hourly","metrics"):
            series=[row for row in read(folder/(name+".csv")) if row["mode"]==k]
            must(len(series)=={"windows":96,"hourly":24,"metrics":1}[name],"aggregation rows")
            for i,f in enumerate(("E_cool_kWh","E_pair_kWh")):
                diff=sum(D(x[f]) for x in series)-r["E"][i]/3600
                must(abs(diff)<=D("1e-6"),"unequal electrical integrals")
                diffs[name+"_"+f]=str(diff)
        gaps[k]=dict(heat_res_kJ=str(r["res"]),max_step_kJ=str(r["peak"]),differences_kWh=diffs)
    must(set(data)==set("ABCD"),"missing primary mode")
    return gaps


def audit(folder,sub,dt,stress=False):
    masses,loads,params=definitions()
    jump=max(abs(a[0]-b[0]) for a,b in zip(loads,loads[1:]))
    must(jump<=params[5]*dt and all(0<=r[0]<=params[6] for r in loads), "baseline shortcut invalid")
    sequence=[triple for triple in loads for i in range(round(900/dt))]
    data=read(folder/sub/("stress_up.csv" if stress else "flex.csv"))
    indexes={(x["mass_mode"],x["strategy"],float(x["request"]),float(x["duration_min"])):x for x in data}
    keys=[(m,k,r,d) for m in masses for k in ("B","C","PRE") for r in
          ((23.5,23,22.5) if k=="PRE" else (.05,.10,.20,.30,.50)) for d in (1,2,5,10,15,30,60)]
    if stress:
        keys=[("C1","PRE",20.5,15)]
    must(len(data)==len(indexes)==len(keys) and set(keys)==set(indexes),"keys")
    maxima,checks,breakdown={},0,Counter()
    samples=[]
    for m,k,r,d in keys:
        actual=indexes[m,k,r,d]
        other=independent_row(masses[m],sequence,params,dt,k,r,d)
        for f,y in other.items():
            x=actual[f]
            if type(y) in (int,float):
                err=abs(float(x)-y)
                maxima[f]=max(maxima.get(f,0),err)
                ok=math.isfinite(err) and err<=1.e-6
            else:
                ok=x==("" if y is None else str(y).lower() if type(y) is bool else y)
            must(ok,f"independent {m} {k} {r} {d} {f} {x} vs {y}")
            checks+=1
        breakdown[other["first_limit"] or "full"]+=1
        if stress or m=="C1" and d==15 and (r in (.1,.2,.5,22.5)):
            samples.append(dict(mass=m,strategy=k,request=r,minutes=d,**other))
    return dict(dt_s=dt,keys=len(keys),fields_compared=checks,worst_absolute_by_field=maxima,
                first_limits=dict(breakdown),samples=samples,baseline_max_change_kW=jump)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exports",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True,help="new audit JSON")
    a=cli.parse_args()
    if a.out.exists():
        cli.error("choose a new output")
    record=dict(passed=False,field_accuracy_verified=False,python=platform.python_version(),
                method="stored energy, equilibrium prefix, inverse COP, independent difference ramp",
                audit_sha256=sha(Path(__file__)),absolute_grid_tolerance=1e-6)
    try:
        record["manifest"] = manifest(a.exports)
        record["electrical_and_thermal"]=daily_reconcile(a.exports)
        for label,sub,dt,stress in [("main","",5,False),("refined","refined",2.5,False),("stress","",5,True)]:
            record[label]=audit(a.exports,sub,dt,stress)
            print(label,record[label]["keys"],record[label]["fields_compared"],"independent comparisons",flush=True)
        record["direct_reconstruction"] = additional(a.exports,definitions())
        record["passed"]=True
    except Exception as exc:
        record["error"]=f"{type(exc).__name__}: {exc}"
        print(record["error"])
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(record,f,ensure_ascii=False,indent=2,allow_nan=False)
    return 0 if record["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
