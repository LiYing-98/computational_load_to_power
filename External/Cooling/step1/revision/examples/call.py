"""Run from the Step1 folder: python -B examples/call.py. No files are written."""
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from cooling import (Model, candidate, evaluate_flex, integrate, load_csv,
                     prepare, simulate, steady, step, summarize, windows)
from cooling.batch import ROOT, load_case
from connect import attach


def main():
    series,cfg,sched,info=load_case(template="demo")
    model=Model(cfg)
    values={"it_kW":500, "T_out_C":35, "solar_W_m2":0}
    point=steady({**values,"T_C":24},model)
    tick=step(None,values,{},5,model)
    next_tick=step(tick["next_state"],{**values,"it_kW":700},{},5,model)
    base=simulate(series,model)
    daily=summarize(base)
    if not daily["complete"]:
        raise ValueError(daily["reason"])
    source=list(windows(base))
    commands=[candidate(sched,"B",0.10,15),candidate(sched,"C",0.10,15)]
    paired_base=integrate(prepare(series,model,commands))
    results=evaluate_flex(paired_base,commands)
    # Typical prediction-program integration: receive dictionaries and return a separate table.
    original=load_csv(ROOT/"data/it_day.csv")
    weather=load_csv(ROOT/"data/weather.csv")
    enriched,summary=attach(original,weather,info["clock"],cfg)
    if not (len(enriched)==len(source) and summary==daily and
            all(a["cooling_kW"]==b["P_cool_kW"] for a,b in zip(enriched,source))):
        raise ValueError("prediction interface mismatch")
    print(json.dumps(dict(steady_kW=point["P_cool_kW"], first_T_C=tick["T1_C"],
                          after_step_C=next_tick["T1_C"], windows=len(source),
                          E_cool_kWh=daily["E_cool_kWh"], E_pair_kWh=daily["E_pair_kWh"],
                          modeled_5s_min_kW={r["strategy"]:r["delivered_min_kW"] for r in results},
                          evidence=series.evidence,formal=False),indent=2))


if __name__=="__main__":
    main()
