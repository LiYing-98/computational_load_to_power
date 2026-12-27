"""Reconcile report table cells to unrounded exports. No calculation inputs for the solver."""
import argparse
import csv
import json
import math
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/"results/run_01"


def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def check():
    raw=(ROOT/"report.md").read_text(encoding="utf8")
    sections=re.split(r"^## [0-9]{2} .*?$",raw,flags=re.MULTILINE)
    if len(sections)!=17:
        raise ValueError("report section count")
    def table(chapter):
        items=[r for r in sections[chapter].splitlines() if r.startswith("|")]
        return [[s.strip() for s in r.strip("|").split("|")] for r in items[2:]]
    tally={}
    def number(chapter,formatted,raw_value):
        text=formatted.replace("−","-").replace(",","")
        decimals=len(text.partition(".")[2])
        if not math.isclose(float(text),float(raw_value),rel_tol=0,abs_tol=.5*10**(-decimals)+1e-12):
            raise ValueError((chapter,formatted,raw_value))
        tally[chapter]=tally.get(chapter,0)+1
    def seconds(clock):
        h,m,s=(int(k) for k in clock.split(":"))
        return 3600*h+60*m+s
    fixed={(z["mode"],float(z["dt_s"])):z for z in rows(R/"response.csv")}
    for row,g in zip(table(1),["0s","2s","5s","10s","avg"]):
        for j,k in enumerate("BC"):
            ref=fixed[k,.625]
            value=-float(ref["mean_margin_kW"]) if g=="avg" else ref["max_excess_"+g+"_kW"]
            ok=ref["mean_ok" if g=="avg" else "ok_"+g]
            number(1,row[1+j*2],value)
            if row[2+j*2]!=("通过" if ok=="true" else "未通过"):
                raise ValueError("wrong power classification")
    for line,expected in zip(table(4)[1:3],json.loads((R/"diagnostics/time.json").read_text())["long_windows"]):
        vals=re.findall(r"[\d.]+",line[1])
        for value,col in zip(vals,["substeps","T1_C","last_Q_cool_kW"]):
            number(4,value,expected[col])
    for line,check in zip(table(5)[-2:],json.loads((R/"diagnostics/baseline.json").read_text())):
        number(5,line[1],check["peak_A_C"])
        number(5,line[2],check["peak_C_C"])
        if line[4]!=check["summary"]["status"]:
            raise ValueError("baseline status")
    day={x["mode"]:x for x in rows(R/"metrics.csv")}
    for line in table(6):
        for value,col in zip(line[1:],["avg_shed_kW","min_shed_kW","E_cool_kWh","peak_step_cool_kW"]):
            number(6,value,day[line[0][0]][col])
    for line in table(10):
        data=fixed[line[0],float(line[1])]
        for value,col in zip(line[2:],["mean_shed_kW","end_C","rebound5_kW","day_delta_kWh"]):
            number(10,value,data[col])
    scenarios={(int(x["event_start_s"]),x["mode"],int(x["pre_min"])):x for x in rows(R/"scenarios.csv")}
    for line in table(11):
        data=scenarios[50400,"B" if line[0]=="0" else "C",int(line[0])]
        for value,col in zip(line[1:],["event_start_C","avg_shed_kW","pre_delta_kWh","event_reduction_kWh",
                                       "recovery_delta_kWh","day_delta_kWh"]):
            number(11,value,data[col])
    for line in table(13):
        data=scenarios[seconds(line[0]+":00"),line[1][0],int(line[1][1:] or "0")]
        for i,col in enumerate(["rebound_kW","rebound_t_s","recovery_s","pair_peak_5s_kW","pair_peak_5s_start_s"],2):
            number(13,str(seconds(line[i])) if i in (3,6) else line[i],data[col])
    target={1:10,4:6,5:4,6:16,10:32,11:42,13:55}
    if tally!=target:
        raise ValueError(f"coverage {tally}")
    return dict(passed=True,by_chapter=tally,numeric_cells=sum(tally.values()),power_verdicts=10,
                counterfactual_statuses=2,method="rounding to displayed precision, times to the second")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    result=check()
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(result)
