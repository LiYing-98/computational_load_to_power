"""Supplementary C1 resolution test of the actual 15-minute response, including 5% commands."""
import argparse
from pathlib import Path

from cooling.batch import load_case
from cooling.engine import integrate, prepare
from cooling.export import fresh, table
from cooling.flex import candidate, replay
from cooling.inputs import SECOND, load_csv
from cooling.physics import require
from experiments import vary


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--exports", type=Path, required=True)
    args=cli.parse_args()
    dest=fresh(args.out)
    series,cfg,schedule,_=load_case(template="demo")
    records=[]
    summary=[]
    scan=schedule["scan"]
    policies=[candidate(schedule,k,a,15) for k in ("B","C","PRE")
              for a in (scan["pre_target_grid_C"] if k=="PRE" else scan["reduce_fractions"])]
    for dt,subdir in [(5,""),(2.5,"refined"),(1.25,None),(.625,None)]:
        grid=prepare(series,vary(cfg,control=dict(dt_s=dt)),policies)
        base=integrate(grid)
        start=next(i for i,t in enumerate(grid.ticks) if t.left==scan["start_s"]*SECOND)
        ref=load_csv(args.exports/subdir/"flex.csv") if subdir is not None else []
        for pol in policies:
            scenario,row=replay(base,pol)
            at=scenario.points[start]
            previous=scenario.points[start-1].Q_cool_kW
            threshold=excess=None
            if at.cap_kW is not None:
                rate=cfg["control"]["ramp_kWth_s"]
                threshold=max(0,previous-at.cap_kW*at.cop)/rate
                excess=max(0,(previous-rate*dt)/at.cop-at.cap_kW)
                require(abs(excess-max(0,at.P_cool_kW-at.cap_kW))<1e-6,"first interval mismatch")
                if excess>1e-6:
                    require(row["first_limit"]=="ramp_cap_conflict" and row["duration_bound_s"]==0,
                            "no implicit delay")
            if ref:
                rr=next(r for r in ref if r["mass_mode"]=="C1" and r["strategy"]==row["strategy"]
                        and float(r["duration_min"])==15 and float(r["request"])==row["request"])
                for field in ("duration_bound_s","first_limit","feasible","delivered_min_kW","cycle_delta_kWh"):
                    v=row[field]
                    if v is None or isinstance(v,(bool,str)):
                        require(("" if v is None else str(v)).lower()==rr[field].lower(),field)
                    else:
                        require(abs(v-float(rr[field]))<1e-6,field)
            records.append(dict(dt_s=dt,first_required_dt_s=threshold,first_excess_kW=excess,
                                first_actual_kW=at.P_cool_kW,first_cap_kW=at.cap_kW,**row))
            del scenario
        for k in ("B","C","PRE"):
            rows=[r for r in records if r["dt_s"]==dt and r["strategy"]==k]
            ok=[r for r in rows if r["feasible"]]
            best=max(ok,key=lambda r:r["delivered_min_kW"]) if ok else {}
            summary.append(dict(dt_s=dt,strategy=k,requests=len(rows),feasible=len(ok),
                                immediate_failures=sum(r["duration_bound_s"]==0 for r in rows),
                                best_request=best.get("request"),max_sustained_kW=best.get("delivered_min_kW")))
        del base,grid
        print(dt,"s / C1 checked",len(policies),flush=True)
    table(dest/"diagnostic_15.csv",records)
    table(dest/"bounds_15.csv",summary)


if __name__=="__main__":
    main()
