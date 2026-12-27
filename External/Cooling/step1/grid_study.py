"""Discrete flexibility and temporal diagnostics. No interpolation of the feasible envelope."""
from collections import Counter
from math import fsum
from time import perf_counter

from cooling.batch import day_outputs
from cooling.engine import Policy, integrate, paired, prepare, trace
from cooling.export import fresh, save, table
from cooling.flex import candidate, envelope, evaluate_flex, metrics, primary_policies, replay, scan_policies
from cooling.inputs import SECOND
from cooling.physics import require
from experiments import vary


def key(row):
    return tuple(row[k] for k in ("mass_mode", "strategy", "request", "duration_min"))


def pre_effect(data):
    lookup = {key(r):r for r in data}
    for r in data:
        if r["strategy"] != "B":
            continue
        m, _, rate, duration = key(r)
        other = lookup[(m,"C",rate,duration)]
        both = r["feasible"] and other["feasible"]
        yield dict(mass_mode=m,request=rate,duration_min=duration,
                   B_ok=r["feasible"],C_ok=other["feasible"],
                   B_bound_s=r["duration_bound_s"],C_bound_s=other["duration_bound_s"],
                   C_extra_bound_s=other["duration_bound_s"]-r["duration_bound_s"],
                   B_min_kW=r["delivered_min_kW"],C_min_kW=other["delivered_min_kW"],
                   C_pre_delta_kWh=other["pre_delta_kWh"],
                   C_extra_event_saving_kWh=r["actual_event_delta_kWh"]-other["actual_event_delta_kWh"] if both else None,
                   C_minus_B_recovery_kWh=other["recovery_delta_kWh"]-r["recovery_delta_kWh"] if both else None,
                   C_minus_B_cycle_kWh=other["cycle_delta_kWh"]-r["cycle_delta_kWh"] if both else None)


def grid_results(series, cfg, schedule, masses, *, stress=False):
    policies = scan_policies(schedule)
    rows = []
    tests = []
    t0 = perf_counter()
    for m in masses:
        grid = prepare(series, dict(cfg,mass=m),policies)
        ref = integrate(grid)
        require(ref.complete and all(p.in_band for p in ref.points), "baseline unusable")
        data = evaluate_flex(ref,policies)
        rows.extend(data)
        print("grid",grid.model.dt,m["mode"],len(data),"in",round(perf_counter()-t0,1),"s",flush=True)
        if stress and m["mode"]=="C1":
            # Synthetic stress outside the regulation band, still inside the COP domain.
            _, probe = replay(ref,candidate(schedule,"PRE",20.5,15))
            tests.append(probe)
            require(not probe["feasible"] and probe["first_limit"]=="temperature_band","upward stress")
    require(len(set(key(x) for x in rows))==len(rows), "duplicate scan keys")
    return rows, tests


def save_grid(folder, data):
    table(folder/"flex.csv",data)
    for name, records in zip(["power_duration","request_duration","commitment_duration"],envelope(data)):
        table(folder/(name+".csv"),records)
    table(folder/"pre_vs_direct.csv",pre_effect(data))
    report = {}
    for k in sorted({(x["mass_mode"],x["strategy"]) for x in data}):
        records = [r for r in data if (r["mass_mode"],r["strategy"])==k]
        report["/".join(k)] = dict(cases=len(records),recovered=sum(x["recovered"] for x in records),
                                     reasons=dict(Counter(x["reason"] or "feasible" for x in records)))
    save(folder/"grid_counts.json",report)


def resolution_comparison(folder, coarse, fine):
    rows = []
    lookup = {key(r):r for r in fine}
    for row in coarse:
        refined = lookup[key(row)]
        rows.append(dict(mass_mode=row["mass_mode"],strategy=row["strategy"],request=row["request"],
                         duration_min=row["duration_min"],coarse_ok=row["feasible"],fine_ok=refined["feasible"],
                         changed=row["feasible"]!=refined["feasible"],coarse_limit=row["first_limit"],
                         fine_limit=refined["first_limit"],coarse_bound_s=row["duration_bound_s"],
                         fine_bound_s=refined["duration_bound_s"],coarse_min_kW=row["delivered_min_kW"],
                         fine_min_kW=refined["delivered_min_kW"]))
    table(folder/"grid_resolution.csv",rows)


def compare(coarse, refined, base_stats, fine_stats):
    """Compare end states and interval-averaged power over identical coarse intervals."""
    j = 0
    delta_t, delta_p, n = 0, 0, 0
    require(coarse.complete and refined.complete, "resolution run incomplete")
    for t,p in coarse.pairs():
        energy = 0
        require(refined.grid.ticks[j].left == t.left, "refinement alignment mismatch")
        while j < len(refined.points) and refined.grid.ticks[j].right <= t.right:
            energy += refined.points[j].P_cool_kW * refined.grid.ticks[j].sec
            j += 1
        require(refined.grid.ticks[j-1].right == t.right, "missing common endpoint")
        delta_t = max(delta_t,abs(refined.points[j-1].T1_C-p.T1_C))
        delta_p = max(delta_p,abs(energy/t.sec-p.P_cool_kW))
        n += 1
    err = fine_stats["E_cool_kWh"] - base_stats["E_cool_kWh"]
    rel = err / base_stats["E_cool_kWh"] if base_stats["E_cool_kWh"] else None
    return dict(mode=coarse.policy.mode,reference_dt_s=coarse.grid.model.dt,
                refined_dt_s=refined.grid.model.dt,common_intervals=n,
                delta_E_cool_kWh=err,relative_E_pct=None if rel is None else 100*rel,
                max_endpoint_dT_K=delta_t,max_common_power_diff_kW=delta_p,
                diagnostic_within=(abs(rel)<=0.005 if rel is not None else abs(err)<=1e-6) and delta_t<=.1,
                status_changed=fine_stats["status"]!=base_stats["status"],
                reference_status=base_stats["status"],refined_status=fine_stats["status"],
                cap_missed_s=fsum(t.sec for t,p in refined.pairs() if p.cap_missed),
                max_over_cap_kW=max((max(0,p.P_cool_kW-p.cap_kW) for p in refined.points
                                     if p.cap_kW is not None),default=0),
                refined_min_shed_kW=fine_stats["min_shed_kW"],
                refined_avg_shed_kW=fine_stats["avg_shed_kW"],
                refined_recovery_s=fine_stats["recovery_s"],refined_rebound_kW=fine_stats["rebound_kW"])


def refine(folder,runs,cfg,schedule):
    policies = primary_policies(schedule)
    series = runs["A"].grid.series
    resolutions, diagnostics, switching = [], [], []
    primary = {k:metrics(runs["A"],r,policies[0]) for k,r in runs.items()}
    for name, r in runs.items():
        resolutions.append(dict(dt_s=r.grid.model.dt,**primary[name]))
    dt = cfg["control"]["refine_dt_s"]
    for h in [dt,dt/2,dt/4]:
        variant = vary(cfg,control=dict(dt_s=h))
        grid = prepare(series,variant,policies)
        base = integrate(grid)
        pair = {"A":base}
        for policy in [Policy()]+policies:
            k = policy.mode
            run = base if k=="A" else integrate(grid,policy,base)
            if h==dt:
                pair[k]=run
            stat = metrics(base,run,policies[0])
            resolutions.append(dict(dt_s=h,**stat))
            diagnostics.append(compare(runs[k],run,primary[k],stat))
            for t,p,a in zip(grid.ticks,run.points,base.points):
                if any(-5 <= t.left/SECOND-q < 15 for q in schedule["event_s"]):
                    switching.append(dict(dt_s=h,mode=k,t_s=t.left/SECOND,T0_C=p.T0_C,T1_C=p.T1_C,
                                          Q_cool_kW=p.Q_cool_kW,cap_kW=p.cap_kW,P_cool_kW=p.P_cool_kW,
                                          reduction_kW=a.P_cool_kW-p.P_cool_kW,cap_missed=p.cap_missed))
        if h==dt:
            day_outputs(fresh(folder/"refined"),pair,policies,compress=True)
        print("resolution",h,"done",flush=True)
        del pair,base,grid,run
    table(folder/"convergence.csv",diagnostics)
    table(folder/"resolution_metrics.csv",resolutions)
    table(folder/"switching.csv",switching)
