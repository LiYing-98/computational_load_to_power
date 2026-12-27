"""Clock diagnostics, fixed-period and shifted-event experiments for DX_DAY_V1."""
import argparse
from math import fsum
from pathlib import Path

from cooling import (Policy, fixed_pair, response_metrics, paired, integrate, prepare, observations,
                     windows, metrics, replay, step, summarize, simulate)
from cooling.batch import ROOT, load_case, day_checks
from cooling.continuous import ramp_area
from cooling.engine import trace
from cooling.export import fresh, table, save
from cooling.flex import primary_policies, candidate
from cooling.inputs import SECOND, load_json, declared_total
from cooling.physics import require
from experiments import vary


def _tag(h):
    return f"{h:g}".replace(".","p")


def _check_balance(row):
    for residual in ["heat_residual_kJ","pair_residual_kWh"]:
        scale = abs(row["Q_gain_kJ"])+row["Q_removed_kJ"] if residual.startswith("heat") else row["E_pair_kWh"]
        require(abs(row[residual]) <= max(1e-6,1e-9*scale), f"balance failure {residual}")


def _fixed_audit(run, key, sizes, balances):
    previous = None
    dT = dq = residual = 0.
    for p in run.parts:
        if previous is not None:
            require(previous.right==p.left, "missing substep")
            dT = max(dT,abs(previous.T1-p.T0))
            dq = max(dq,abs(previous.q(previous.right)-p.q(p.left)))
        residual = max(residual,abs(run.model.C*(p.T1-p.T0)-p.load*p.seconds+p.heat))
        previous = p
    require(run.complete and max(dT,dq,residual)<1e-6, "thermal continuity")
    E = fsum(c["E_cool_kWh"] for c in run.cycles)
    heat = fsum(c["Q_removed_kJ"] for c in run.cycles)
    drifts = []
    for period in sizes:
        data = list(run.windows(period))
        for row in data:
            _check_balance(row)
            balances.append(dict(**key,report_s=period,**row))
        drifts.append(abs(E-fsum(x["E_cool_kWh"] for x in data)))
        require(abs(heat-fsum(x["Q_removed_kJ"] for x in data)) <= 1e-6, "cycle area mismatch")
    require(max(drifts)<1e-6, "fixed billing mismatch")
    return dict(**key,cycles=len(run.cycles),parts=len(run.parts),control_s=run.H/SECOND,
                day_cool_kWh=E,removed_kJ=heat,valid_s=run.end_us/SECOND,
                max_temperature_jump_K=dT,max_q_jump_kWth=dq,max_heat_residual_kJ=residual,
                max_electric_drift_kWh=max(drifts),band_ok=run.first_band_us is None,
                complete=run.complete,valid=run.valid,formal=False)


def response_study(dest, series, cfg, schedule, options, *, only=None):
    controls = primary_policies(schedule)[:2]
    spec = options["fixed"]
    sub = fresh(dest/"fixed")
    cuts = spec["read_cuts_s"]
    sizes = options["scenarios"]["reporting_s"]
    results, checks, samples, balances, front = [],[],[],[],[]
    by_clock = {}
    for h in spec["integration_s"]:
        if only and only[0]!=h:
            continue
        chosen = [p for p in controls if not only or p.mode==only[1]]
        require(chosen,"unknown mode")
        runs = fixed_pair(series, cfg, chosen, dt_s=h,control_s=spec["control_s"],extra_cuts_s=cuts)
        for name,r in runs.items():
            prefix = sub/(name+"_"+_tag(h))
            key = dict(mode=name,dt_s=h)
            table(prefix.with_name(prefix.name+"_cycles.csv.gz"),r.cycles)
            table(prefix.with_name(prefix.name+"_steps.csv.gz"),(p.trace() for p in r.parts))
            checks.append(_fixed_audit(r,key,sizes,balances))
            samples.extend(dict(**key,**x) for x in r.observe())
            by_clock[name,h] = [(z["P_mean_kW"],z["T1_C"]) for z in r.cycles]
            b = schedule["event_s"][0]
            for p in r.parts:
                if (b-5)*SECOND<=p.left<(b+20)*SECOND:
                    front.append(dict(mode=name,configured_h_s=h,**p.trace()))
            if name!="A":
                results.append(response_metrics(r,spec["grace_s"]))
        print("fixed",h,"temperature and energy checks complete",flush=True)
        del runs, r
    require(len(results)==(1 if only else 8), "expected fixed pairs")
    table(dest/"response.csv",results)
    table(sub/"balances.csv",balances)
    table(sub/"continuity.csv",checks)
    table(sub/"observations.csv",samples)
    table(sub/"event_start.csv",front)
    errors = []
    finest = min(x[1] for x in by_clock)
    for (name,h),data in by_clock.items():
        ref = by_clock[name,finest]
        require(len(data)==len(ref), "different control counts")
        dp = [abs(x[0]-y[0]) for x,y in zip(data,ref)]
        dT = [abs(x[1]-y[1]) for x,y in zip(data,ref)]
        errors.append(dict(mode=name,h_s=h,reference_h_s=finest,common_cycles=len(ref),
                           max_abs_cycle_power_kW=max(dp),mae_cycle_power_kW=fsum(dp)/len(dp),
                           max_abs_end_K=max(dT),mae_end_K=fsum(dT)/len(dT)))
    table(dest/"response_convergence.csv",errors)
    return results


def scenario_cases(schedule, spec):
    for group in spec["cases"]:
        start = group["event_start_s"]
        end = start + schedule["event_s"][1]-schedule["event_s"][0]
        for name,pre in [("A",0),("B",0),("D",0)]+[("C",x) for x in group["C_pre_min"]]:
            p = Policy() if name=="A" else Policy(name,start-60*pre,start,end,**schedule["modes"][name])
            event = p if name!="A" else Policy("timing",start,start,end)
            yield (start,name,pre),p,event


def scenario_study(dest,series,cfg,schedule,options,*,only=None):
    spec = options["scenarios"]
    sub = fresh(dest/"shifted")
    results,checks,balances = [],[],[]
    for key,policy,event in scenario_cases(schedule,spec):
        if only and key!=only:
            continue
        start,mode,minutes = key
        tags = dict(event_start_s=start,mode=mode,pre_min=minutes)
        # Fresh initialization for each configuration, including its counterfactual.
        data = paired(series,cfg,[] if mode=="A" else [policy])
        run = data[mode]
        stats = metrics(data["A"],run,event)
        require(run.complete and data["A"].complete,"incomplete shifted day")
        require(abs(stats["closure_kWh"])<=1e-6,"event decomposition mismatch")
        check = day_checks({mode:run})[0]
        checks.append({**tags,**check})
        table(sub/f"{start}_{mode}_{minutes}_steps.csv.gz",trace(run))
        peak = max(run.pairs(),key=lambda x:x[1].P_pair_kW)
        for size in spec["reporting_s"]:
            rows = list(windows(run,size))
            for i,x in enumerate(rows):
                t0 = run.points[0].T0_C if i==0 else rows[i-1]["T_end_C"]
                gain = x["Q_load_kWhth"]*3600
                heat = x["Q_cool_kWhth"]*3600
                row = dict(**tags,report_s=size,t_s=i*size,duration_s=x["duration_s"],
                           T0_C=t0,T1_C=x["T_end_C"],Q_gain_kJ=gain,Q_removed_kJ=heat,
                           it_kWh=x["it_kWh"], E_cool_kWh=x["E_cool_kWh"],E_pair_kWh=x["E_pair_kWh"],
                           P_cool_kW=x["P_cool_kW"],P_pair_kW=x["P_pair_kW"],
                           heat_residual_kJ=run.grid.model.C*(x["T_end_C"]-t0)-gain+heat,
                           pair_residual_kWh=x["E_pair_kWh"]-x["E_cool_kWh"]-x["it_kWh"])
                _check_balance(row)
                balances.append(row)
            if size==900:
                quarter = rows
        peak_i = max(range(len(quarter)),key=lambda j:quarter[j]["P_pair_kW"])
        result = {**tags,**stats}
        result.update(pair_event_avg_kW=quarter[start//900]["P_pair_kW"],
                      pair_next15_avg_kW=quarter[start//900+1]["P_pair_kW"],
                      pair_peak_5s_kW=peak[1].P_pair_kW,pair_peak_5s_start_s=peak[0].left/SECOND,
                      pair_peak_fixed15_kW=quarter[peak_i]["P_pair_kW"],
                      pair_peak_fixed15_start_s=peak_i*900,formal=False)
        results.append(result)
    require(len(results)==(1 if only else 13),"shifted key count")
    table(dest/"scenarios.csv",results)
    table(sub/"balances.csv",balances)
    table(sub/"conservation.csv",checks)
    print("shifted",len(results),"cases complete",flush=True)
    return results


def synthetic(parts):
    rows = []
    start = 0
    for n,available in parts:
        rows.append(dict(start_s=start,duration_s=n,it_kW=500,T_out_C=35,solar_W_m2=0,
                         available_kW=available,evidence="synthetic_scenario"))
        start += n
    return declared_total(rows,site="revision",series="clock",boundary="site_IT_AC_input",
                          duration_s=start,start="2026-01-01T00:00:00+08:00",
                          complete=True,evidence="synthetic_scenario")


def diagnostics(folder,series,cfg,schedule):
    section = fresh(folder/"diagnostics")
    # Independent of the review kit. Keep actual before/after evidence outside this run.
    b,c = [candidate(schedule,k,.1,15) for k in ("B","C")]
    idle = Policy("idle",0,50401,50500,event_target_C=24)
    other = Policy("other",0,50401,50500,cap_kW=90)
    rows = []
    stamp = {}
    receipts = []
    for label,policies,period,cuts in [
            ("plain",[b,c],900,()), ("cut_50401",[b,c],900,(50401,)),
            ("period_11",[b,c],11,()), ("period_13p7",[b,c],13.7,()),
            ("idle",[idle,b,c],900,()), ("foreign",[other,c,b],900,()),
            ("reverse",[c,b],900,())]:
        grid = prepare(series,cfg,policies,extra_cuts_s=cuts,output_periods_s=[period])
        a = integrate(grid)
        for command in [Policy(),b,c]:
            mode = command.mode
            if mode=="A":
                run,z = a,{}
            else:
                run,z = replay(a,command)
            if label=="plain":
                stamp[mode] = run.points,z
            same = stamp[mode]==(run.points,z)
            require(same,"report/foreign command perturbed the physical run")
            parts = list(windows(run,period))
            drift = fsum(rec["E_cool_kWh"] for rec in parts)-summarize(run)["E_cool_kWh"]
            require(abs(drift)<=1e-6,"allocation error")
            rows.append(dict(case=label,mode=mode,period_s=period,windows=len(parts),last_s=parts[-1]["duration_s"],
                             steps=len(run.points),identical_to_plain=same,drift_kWh=drift,
                             first_limit=z.get("first_limit"),minimum_kW=z.get("delivered_min_kW"),
                             recovery_s=z.get("recovery_s"),cap_miss_kW=z.get("cap_miss_peak_kW")))
            receipts.extend(dict(mode=mode,**x) for x in observations(run))
    table(section/"discrete_clocks.csv",rows)
    table(section/"cut_observations.csv",receipts)
    model = vary(cfg,control=dict(initial_C=24.25))
    initial = None
    calls = []
    for i in range(2):
        result = step(initial,dict(it_kW=500,T_out_C=35,solar_W_m2=0),{},900,model)
        calls.append(result)
        initial = result["next_state"]
    traj = simulate(synthetic([(900,800),(900,800)]),model)
    for x,y in zip(calls,windows(traj)):
        require(x["T1_C"]==y["T_end_C"] and abs(x["E_cool_kWh"]-y["E_cool_kWh"])<1e-6,
                "long-step state or energy")
    short = simulate(synthetic([(150,800)]),cfg,Policy("custom",0,65.3,95.8,cap_kW=120))
    active = fsum(t.sec for t,x in short.pairs() if x.cap_kW is not None)
    require(abs(active-30.5)<1e-9,"action duration")
    table(section/"custom_action.csv",trace(short))
    odd = simulate(synthetic([(3670.3,800)]),vary(cfg,control=dict(dt_s=7)))
    table(section/"hourly_7s.csv",windows(odd,3600))
    J = ramp_area(600,510,30,5)
    require(J==2685 and J-510*5==135,"thermal ramp integration")
    save(section/"time.json",dict(long_windows=calls,active_duration_s=active,final_step_s=odd.grid.ticks[-1].sec,
        hand_check=dict(q_start_kWth=600,target_kWth=510,rate_kWth_s=30,duration_s=5,area_kJ=J,
                        end_value_bias_kJ=510*5-J),formal=False))
    paired_rows = []
    for value in (800,50):
        inputs = synthetic([(1800,800),(140,value),(2000,800)])
        p = Policy("C",0,1800,1940,pre_target_C=22.5,reduce_fraction=.1,direction="down")
        runs = paired(inputs,vary(cfg,control=dict(ramp_kWth_s=None)),[p])
        stat = metrics(runs["A"],runs["C"],p)
        _,flex = replay(runs["A"],p)
        require(stat["baseline_valid"]==(value==800)==flex["feasible"],"invalid counterfactual")
        paired_rows.append(dict(middle_kWth=value,peak_A_C=summarize(runs["A"])["observed_max_C"],
                                peak_C_C=stat["T_max_C"],summary=stat,strict=flex))
        table(section/f"paired_{value}.csv",(z for r in runs.values() for z in trace(r)))
    save(section/"baseline.json",paired_rows)


def supplement(dest,series,cfg,schedule):
    opts = load_json(ROOT/"configs/research.json")
    require(opts["formal"] is False and cfg["formal"] is False,"scenario only")
    save(dest/"timing.json",opts)
    diagnostics(dest,series,cfg,schedule)
    response = response_study(dest,series,cfg,schedule,opts)
    shifted = scenario_study(dest,series,cfg,schedule,opts)
    return len(response),len(shifted)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description="Replay one study pair from raw data. New folder required.")
    parser.add_argument("--out",required=True,type=Path)
    sub = parser.add_subparsers(dest="study",required=True)
    r = sub.add_parser("fixed")
    r.add_argument("--mode",choices=["B","C"],required=True)
    r.add_argument("--dt",type=float,required=True)
    s = sub.add_parser("shifted")
    s.add_argument("--start",type=int,required=True)
    s.add_argument("--mode",choices=list("ABCD"),required=True)
    s.add_argument("--pre",type=int,required=True)
    args = parser.parse_args()
    sequence,config,plan,_ = load_case(template="demo")
    params = load_json(ROOT/"configs/research.json")
    if args.study=="fixed":
        response_study(fresh(args.out),sequence,config,plan,params,only=(args.dt,args.mode))
    else:
        scenario_study(fresh(args.out),sequence,config,plan,params,only=(args.start,args.mode,args.pre))
