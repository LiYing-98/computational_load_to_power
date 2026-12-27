"""Postprocess saved trajectories. Exact energy identity with the A efficiency as reference.

P_s - P_a = (L_s - L_a)/COP_a - (dU_s - dU_a)/(h COP_a)
            + Q_s (1/COP_s - 1/COP_a), where Q is actual cooling.
No new thermal dynamics or mutually independent causal mechanisms are assumed.
"""
import argparse
import csv
from decimal import Decimal as D
from pathlib import Path

from cooling.export import fresh, table
from cooling.inputs import load_json, load_csv

def must(value, label):
    if not value:
        raise ValueError(label)


def calculate(folder):
    config=load_json(folder/"effective.json")["schedule"]
    before,start=config["pre_s"]
    end=config["event_s"][1]
    metrics={r["mode"]:r for r in load_csv(folder/"metrics.csv")}
    phase_sum={(m,s):[D(0)]*5 for m in "BCD" for s in ("before","prepare","event","after","day")}
    base={}
    observed=set()
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        for r in csv.DictReader(f):
            m=r["mode"]
            t=D(r["t_s"])
            must((m,t) not in observed,"repeat input")
            observed.add((m,t))
            if m=="A":
                base[t]=r
                continue
            a=base[t]
            for key in ("dt_s","it_kW","T_out_C","solar_W_m2","C_kJ_K","Q_it_kW",
                        "Q_solar_kW","Q_light_kW","Q_other_kW"):
                must(a[key]==r[key], "unpaired "+key)
            h=D(a["dt_s"])
            def delta(key):
                return D(r[key])-D(a[key])
            cop_a=D(a["cop"])
            env=delta("Q_env_kW")*h/cop_a
            air=delta("Q_air_kW")*h/cop_a
            storage=-D(r["C_kJ_K"])*(delta("T1_C")-delta("T0_C"))/cop_a
            efficiency=h*D(r["Q_cool_kW"])*(1/D(r["cop"])-1/cop_a)
            actual=h*delta("P_cool_kW")
            must(abs(env+air+storage+efficiency-actual)<D("1e-6"),"instantaneous identity")
            phase="before" if t<before else "prepare" if t<start else "event" if t<end else "after"
            for tag in (phase,"day"):
                agg=phase_sum[m,tag]
                for j,v in enumerate((env,air,storage,efficiency,actual)):
                    agg[j]+=v
    must(len(base)==17280 and len(observed)==4*len(base),"coverage")
    for (m,s),values in phase_sum.items():
        env,air,stored,eff,total=[v/3600 for v in values]
        residual=env+air+stored+eff-total
        target=dict(day="day_delta_kWh",prepare="pre_delta_kWh",event="event_reduction_kWh",
                    after="recovery_delta_kWh")
        expected=D(0) if s=="before" else D(metrics[m][target[s]])*(-1 if s=="event" else 1)
        must(abs(total-expected)<D("1e-6") and abs(residual)<D("1e-6"),"phase identity")
        yield dict(mode=m,phase=s,env_kWh=float(env),air_kWh=float(air),
                   heat_load_effect_kWh=float(env+air),storage_timing_kWh=float(stored),
                   cop_effect_kWh=float(eff),actual_delta_kWh=float(total),residual_kWh=float(residual))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exports",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    totals=list(calculate(a.exports))
    table(fresh(a.out)/"electric_effects.csv",totals)
    for r in totals:
        if r["phase"]=="day":
            print(r)
