"""Check all six 72 h traces from their held input segments. No production imports."""
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path

from independent211 import (Evidence, combine, compare_runs, derive, event_record, finite,
                           read_blocks, read_json, replay, require, rows, save_report, sha,
                           summarize, totals)


SEASONS=("winter","transition","summer")


def trial(cfg,p,drivers,streams,season,strategy,ev):
    raw_hours,actual_hours,events=[],[],[]
    epoch=datetime.fromisoformat(cfg["start"])
    prior=initial=cfg["control"]["initial_C"]
    ev.band=band=cfg["control"]["scenario_band_C"]
    first=None
    for t,x,ref in replay(cfg,p,drivers,strategy):
        ev.at=t
        span=int(x["duration_s"])
        require(x["control_mode"] in ("A","B","C"),"Unexpected action")
        obs=read_blocks(streams["trace"],t,span,ev,season)
        prior=compare_runs(ev,ref,obs,p,band,prior)
        for b in ref:
            if b["event"] or b["protection"]:
                record=dict(event_record(b),season=season,strategy=strategy)
                ev.compare("events",b["start_s"],record,next(streams["events"]))
                events.append(record)
        row=next(streams["windows"])
        raw={k:finite(x[k]) for k in ("it_kW","T_out_C","solar_W_m2")}
        predicted=dict(summarize(ref,band),**raw,start_s=t,season=season,
                       start=(epoch+timedelta(seconds=t)).isoformat(),
                       strategy=strategy,control_mode=x["control_mode"])
        if first is None and predicted["first_out_s"] is not None:
            first=t+predicted["first_out_s"]
        ev.compare("window",t,predicted,row)
        ev.compare("segments_to_window",t,summarize(obs,band),row)
        raw_hours.append(predicted)
        actual_hours.append(row)
    require(ev.report["counts"]["steps"]==51840,"Incomplete 72 h")
    summary=next(streams["summary"])
    replayed=totals(raw_hours)
    replayed.update(season=season,strategy=strategy,first_out_s=first,
        off_s=replayed["valid_s"]-replayed["DX_s"]-replayed["FC_s"])
    ev.compare("summary",0,replayed,summary)
    ev.compare("windows_to_summary",0,combine(actual_hours),summary)
    ev.heat_report(p["C_kJ_K"],initial,replayed["T1_C"],prior)
    ev.report.update(replayed=replayed,events=events,windows=len(raw_hours))
    ev.report["ok"]=not ev.report["failed_comparisons"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("data","run","out"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    import sys
    result=dict(ok=False,scenarios={},production_imports=[k for k in ("cooling21","settings21","years21","bridge21") if k in sys.modules])
    require(not result["production_imports"],"Unexpected production dependencies")
    ev=None
    try:
        cfg=read_json(args.data/"annual_case.json")
        p=result["derived"]=derive(cfg)
        inputs=args.run/"drivers.csv"
        result["input_sha256"]=dict(configuration=sha(args.data/"annual_case.json"),drivers=sha(inputs))
        dr=list(rows(inputs))
        baseline=args.data.parent/"seasons"/"drivers.csv"
        require(list(rows(baseline))==dr,"Seasonal drivers differ from v2.1.0")
        result["input_sha256"]["original_drivers"]=sha(baseline)
        require({x["season"] for x in dr}==set(SEASONS),"Unexpected or missing season")
        streams={k:rows(args.run/(k+".csv")) for k in ("windows","summary","events")}
        streams["trace"]=rows(args.run/"trace.csv.gz")
        for season in SEASONS:
            season_inputs=[x for x in dr if x["season"]==season]
            for strategy in ("fixed","capacity"):
                ev=Evidence(strategy,season+" 72 h / synthetic B / 5 s")
                result["scenarios"][season+"_"+strategy]=ev.report
                trial(cfg,p,season_inputs,streams,season,strategy,ev)
        for name,stream in streams.items():
            require(next(stream,None) is None,"Extra row in "+name)
        result["steps"]=sum(x["counts"]["steps"] for x in result["scenarios"].values())
        result["ok"]=all(x["ok"] for x in result["scenarios"].values())
    except (ValueError,TypeError,KeyError,OSError,csv.Error,EOFError,ArithmeticError,StopIteration) as exc:
        result["error"]=f"{type(exc).__name__}: {exc}"
        if ev is not None:
            ev.fail(dict(group="structure",start_s=ev.at,error=result["error"]))
            ev.report["ok"]=False
    save_report(args.out,result)
    print(result["ok"],result.get("steps"),result.get("error"))
    return int(not result["ok"])


if __name__=="__main__":
    raise SystemExit(main())
