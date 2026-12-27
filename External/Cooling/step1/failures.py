"""Deterministic fault injection into disposable records. Never touches the upstream CSV."""
import argparse
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

from cooling import Model, Policy, align, cop, declared_total, prepare, integrate, replay, simulate, summarize
from cooling.batch import ROOT, load_case
from cooling.export import fresh, save, table
from cooling.inputs import load_csv, SECOND
from cooling.physics import require
from experiments import vary


def cases():
    _,cfg,_,info = load_case(template="demo")
    raw = load_csv(ROOT/"data/it_day.csv")[:3]
    met = load_csv(ROOT/"data/weather.csv")[:3]
    clock = dict(info["clock"],duration_s=2700)
    def inputs(name, *, it=None, weather=None, delete=None, expect="invalid", why=None, seconds=900):
        a,b=deepcopy(raw),deepcopy(met)
        if it:
            a[1].update(it)
        if weather:
            b[1].update(weather)
        if delete=="it":
            del a[1]
        if delete=="weather":
            del b[1]
        record=dict(it=a,weather=b,clock=clock)
        try:
            series=align(a,b,**clock)
            r=simulate(series,cfg)
            result=summarize(r)
            if name=="true_zero":
                require(all(t.span.it==0 for t,p in r.pairs() if t.span.slot==1),"zero lost")
            if expect!="ok":
                require(all(result[k] is None for k in ("E_pair_kWh","E_cool_kWh","mean_cool_kW",
                                                          "peak_step_cool_kW","peak_step_s")),"partial period")
        except ValueError as e:
            result=dict(status="rejected",reason=str(e),valid_s=0)
        check(result,expect,why,seconds)
        return name,expect,record,result

    for s in [
        inputs("overlap",it=dict(start="2026-01-01T00:14:59+08:00"),expect="rejected",why="overlap",seconds=0),
        inputs("duplicate",it=dict(start=raw[0]["start"]),expect="rejected",why="duplicate",seconds=0),
        inputs("mixed_site",it=dict(site="second"),expect="rejected",why="mixed",seconds=0),
        inputs("wrong_series",weather=dict(series="other"),expect="rejected",why="mixed",seconds=0),
        inputs("missing_IT_interval",delete="it",expect="incomplete",why="interval"),
        inputs("missing_weather_interval",delete="weather",expect="incomplete",why="weather interval"),
        inputs("missing_weather_value",weather=dict(T_out_C=""),expect="incomplete",why="weather values"),
        inputs("incomplete_status_with_power",it=dict(combined_it_status="partial"),why="status"),
        inputs("unknown_status",it=dict(shared_status="estimated"),why="unknown"),
        inputs("shared_conflict",it=dict(shared_status="partial"),why="shared"),
        inputs("status_rejected",it=dict(combined_it_status="rejected"),why="rejected"),
        inputs("different_boundary",it=dict(boundary="DC"),why="IT boundary"),
        inputs("energy_conflict",it=dict(it_kWh="0"),why="it_kWh"),
        inputs("component_conflict",it=dict(server_kW="0"),why="component"),
        inputs("missing_IT",it=dict(it_kW="",it_kWh="",combined_it_status="partial",server_kW="",
                                    ref_kW="510",known_shared_kW="11.43"),expect="incomplete",why="incomplete"),
        inputs("no_shared",it=dict(shared_status="not_connected",combined_it_status="not_connected",
                                   shared_kW="",it_kW="",it_kWh=""),expect="incomplete",why="incomplete"),
        inputs("true_zero",it=dict(it_kW="0",it_kWh="0",shared_kW="0",server_kW="0"),expect="ok",seconds=2700),
        inputs("blank_total",it=dict(it_kW="",it_kWh=""),expect="incomplete",why="missing IT"),
        inputs("NaN",it=dict(it_kW="NaN"),why="finite"),
        inputs("prior_cooling",it=dict(cooling_kW="0"),why="prior"),
        inputs("outdoor_domain",weather=dict(T_out_C="50"),why="outdoor"),
    ]:
        yield s

    bad=dict(Tin_C=28,Tout_C=18,Tin_r_C=24,Tout_r_C=35,dTe_K=5,dTc_K=5,Qr_kW=100,Pr_kW=25)
    try:
        cop(**bad)
        raise AssertionError("zero temperature lift")
    except ValueError as exc:
        require("lift" in str(exc),"unexpected COP reason")
        yield "zero_lift","rejected",bad,dict(status="rejected",reason=str(exc),valid_s=0)

    for name,steps,expected in [
        ("insufficient",[(30,400),(270,800)],"capacity_limited"),
        ("shutdown",[(10,800),(30,0),(270,800)],"forced_jump"),
        ("band_and_recovery",[(180,100),(2100,800)],"band_recovered"),
        ("outside_COP_domain",[(600,0),(1200,800)],"invalid"),
    ]:
        x=[]
        start=0
        for seconds,available in steps:
            x.append(dict(start_s=start,duration_s=seconds,available_kW=available,it_kW=500,T_out_C=35,
                          solar_W_m2=0,evidence="synthetic_scenario"))
            start+=seconds
        s=total(x,start)
        r=simulate(s,cfg)
        result=summarize(r)
        if name=="insufficient":
            require(result["max_heat_deficit_kW"]>100 and r.points[0].capacity_limited,"missing deficit")
        if name=="shutdown":
            require(result["first_jump_s"]==10 and r.points[2].P_cool_kW==0,"hard shutdown")
        if name=="band_and_recovery":
            require(result["observed_max_C"]>26 and abs(r.points[-1].T1_C-24)<.1
                    and r.complete,"crossing and recovery")
        if name=="outside_COP_domain":
            require(not r.complete and result["observed_max_C"]>30 and result["E_pair_kWh"] is None
                    and r.end_us<600*SECOND,"domain stop")
        result["last_C"]=r.points[-1].T1_C
        yield name,expected,dict(steps=x),result

    for name,end,level,expected in [
        ("ramp_vs_cap",1200,.5,"ramp_cap_conflict"),
        ("late_truncation",170,.05,"unrecovered"),
        ("within_band",1500,.05,"feasible")
    ]:
        x=[dict(start_s=0,duration_s=end,it_kW=500,T_out_C=35,solar_W_m2=0,evidence="synthetic_scenario")]
        s=total(x,end)
        pol=Policy("B",60,60,120,reduce_fraction=level,direction="down")
        base=integrate(prepare(s,cfg,[pol]))
        r,k=replay(base,pol)
        if name=="ramp_vs_cap":
            require(not k["feasible"] and k["first_limit"]==expected and k["duration_bound_s"]==0
                    and k["event_step_count"]==1 and k["cap_miss_peak_kW"]>0,"first step missed")
        if name=="late_truncation":
            require(k["reason"]==expected and k["delivered_min_kW"]>0 and not k["recovered"]
                    and k["cycle_delta_kWh"] is None and k["recovery_s"] is None,"truncated recovery")
        if name=="within_band":
            require(k["feasible"] and k["recovered"],"small request infeasible")
        k.update(status=k["reason"] or "feasible")
        yield name,expected,dict(steps=x,policy=asdict(pol)),k


def check(result,expected,why,seconds):
    if (result["status"]!=expected or result["valid_s"]!=seconds or
            (why and why not in result["reason"])):
        raise AssertionError((expected,why,seconds,result))


def total(rows,duration):
    return declared_total(rows,site="fault_lab",series="fault",start="2026-01-01T00:00:00+08:00",
                          duration_s=duration,complete=True,boundary="site_IT_AC_input",
                          evidence="synthetic_scenario")


def audit(out):
    dest=fresh(out)
    records,summary=[],[]
    for name,expected,inputs,result in cases():
        records.append(dict(name=name,expected=expected,inputs=inputs,result=result,passed=True))
        summary.append(dict(case=name,expected=expected,status=result["status"],valid_s=result["valid_s"],
                            observed_max_C=result.get("observed_max_C"),
                            deficit_kWth=result.get("max_heat_deficit_kW"),reason=result["reason"],passed=True))
    table(dest/"faults.csv",summary)
    save(dest/"faults.json",dict(passed=True,config="examples/day.json",cases=records))
    print(len(records),"faults and controls passed")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    args=cli.parse_args()
    audit(args.out)
