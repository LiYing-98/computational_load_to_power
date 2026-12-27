"""Separate thermal-side feasibility of an instantaneous cap from integrated daily error."""
from pathlib import Path
import argparse
import csv
import gzip
import math
from cooling.export import table
from cooling.inputs import load_csv, load_json
from cooling.physics import require


def cap_threshold(folder):
    config=load_json(folder/"effective.json")
    model=config["config"]
    speed=model["control"]["ramp_kWth_s"]
    start=config["schedule"]["event_s"][0]
    for path in [folder/"trace.csv",folder/"refined/trace.csv.gz"]:
        prev={}
        with (gzip.open if path.suffix==".gz" else open)(path,"rt",encoding="utf8",newline="") as f:
            for row in csv.DictReader(f):
                mode=row["mode"]
                if mode in ("B","C") and float(row["t_s"])==start:
                    h=float(row["dt_s"])
                    before=prev[mode]
                    eff=float(row["cop"])
                    cap=float(row["cap_kW"])
                    thermal=cap*eff
                    change=max(0,before-thermal)
                    lower=max(0,before-speed*h)
                    miss=max(0,lower/eff-cap)
                    actual=float(row["P_cool_kW"])
                    require(abs(miss-max(0,actual-cap))<1e-8,"first step ramp check")
                    yield dict(mode=mode,dt_s=h,before_kWth=before,T0_C=row["T0_C"],cop=eff,cap_kW=cap,
                               first_allowed_kWth=thermal,required_drop_kWth=change,
                               ramp_down_kWth_s=speed,available_drop_kWth=h*speed,
                               frozen_state_min_step_s=change/speed,lower_kWth=lower,
                               first_actual_kW=actual,cap_excess_kW=miss)
                prev[mode]=float(row["Q_cool_kW"])


def sensitivity(folder):
    high=load_csv(folder/"flex.csv")
    low=load_csv(folder/"refined/flex.csv")
    for k in ("B","C","PRE"):
        for m in ("C0","C1","C2"):
            def select(data):
                return {(r["request"],r["duration_min"]):r for r in data if
                        r["mass_mode"]==m and r["strategy"]==k and r["feasible"]=="true"}
            a,b=select(high),select(low)
            for length in [1,2,5,10,15,30,60]:
                matches=[key for key in a.keys() & b.keys() if float(key[1])==length]
                def maximum(q):
                    return max((float(r["delivered_min_kW"]) for key,r in q.items()
                                if float(key[1])==length),default=None)
                floor=max((min(float(a[z]["delivered_min_kW"]),float(b[z]["delivered_min_kW"]))
                           for z in matches),default=None)
                yield dict(strategy=k,mass_mode=m,duration_min=length,max_5s_kW=maximum(a),
                           max_2p5s_kW=maximum(b),common_levels=len(matches),max_common_floor_kW=floor)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exports",required=True,type=Path)
    cli.add_argument("--out",required=True,type=Path)
    a=cli.parse_args()
    a.out.mkdir(exist_ok=False,parents=True)
    table(a.out/"first_step.csv",cap_threshold(a.exports))
    table(a.out/"resolution_envelope.csv",sensitivity(a.exports))
    print("Reconciled first-step commands and common feasible grid points.")


if __name__=="__main__":
    main()
