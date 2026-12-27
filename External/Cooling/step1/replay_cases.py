"""Replay selectable CLI keys, re-open physical traces, check the recorded release, save excerpts."""
import argparse
import csv
import gzip
import math
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

from cooling.batch import ROOT
from cooling.export import fresh, table, save
from cooling.inputs import load_csv, load_json
from cooling.physics import require


def getkey(r):
    return r["mass_mode"],r["strategy"],float(r["request"]),float(r["duration_min"])


def compare(row, old):
    for k,v in row.items():
        z=old[k]
        if type(v) in (int,float):
            require(abs(v-float(z))<1e-7,"mismatch "+k)
        else:
            require(z==("" if v is None else str(v).lower() if type(v) is bool else v),"mismatch "+k)


def reproduce(exports,dest):
    dest=fresh(dest)
    stored=load_csv(exports/"flex.csv")+load_csv(exports/"stress_up.csv")
    indexed={getkey(row):row for row in stored}
    chosen=[("B",.1,15),("B",.1,60),("B",.5,15),("C",.1,15),("C",.2,15),
            ("PRE",22.5,15),("PRE",20.5,15)]
    checks,examples=[],[]
    for kind,r,d in chosen:
        name=f"C1_{kind}_{r:g}_{d}"
        args=["run.py","--template","demo","--replay","C1",kind,str(r),str(d)]
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/name
            completed=subprocess.run([sys.executable,"-B","-X","utf8",*args,"--out",str(folder)],
                                     cwd=ROOT,capture_output=True,check=True)
            rec=load_json(folder/"result.json")
            compare(rec,indexed[getkey(rec)])
            with gzip.open(folder/"baseline.csv.gz","rt",encoding="utf8") as fa, \
                 gzip.open(folder/"response.csv.gz","rt",encoding="utf8") as fb:
                ref,actual=csv.DictReader(fa),csv.DictReader(fb)
                count=0
                shed=[]
                first=None
                rebound=0
                wait=None
                recent=deque(maxlen=60)
                for a,b in zip(ref,actual):
                    t=int(float(a["t_s"]))
                    require(t==5*count==float(b["t_s"]) and a["it_kW"]==b["it_kW"],"axis")
                    delta=float(b["P_cool_kW"])-float(a["P_cool_kW"])
                    count+=1
                    if 50400<=t<rec["release_s"]:
                        power=delta if kind=="PRE" else -delta
                        shed.append(power)
                        miss=b["cap_kW"] and float(b["P_cool_kW"])>float(b["cap_kW"])+1e-6
                        if first is None and (power<=1e-6 or miss or b["in_band"]=="false"):
                            first=t
                    if t>=rec["release_s"]:
                        rebound=max(rebound,delta)
                        recent.append(abs(delta)<=1 and abs(float(b["T1_C"])-float(a["T1_C"]))<=.1)
                        if wait is None and len(recent)==60 and all(recent):
                            wait=t+5-300-rec["release_s"]
                    if (50390<=t<=50410 or abs(t-rec["release_s"])<=10 or
                            rec["recovery_s"] is not None and
                            abs(t-rec["release_s"]-rec["recovery_s"])<=5):
                        examples.append(dict(case=name,t_s=t,T0_C=b["T0_C"],T1_C=b["T1_C"],
                            set_C=b["set_C"],Q_cool_kW=b["Q_cool_kW"],P_cool_kW=b["P_cool_kW"],
                            cap_kW=b["cap_kW"],P_ref_kW=a["P_cool_kW"],change_kW=delta,
                            in_band=b["in_band"],cap_missed=b["cap_missed"]))
                require(count==17280,"lost steps")
                require(first==rec["failure_s"] and wait==rec["recovery_s"],"boundary mismatch")
                require(abs(rebound-rec["rebound_kW"])<1e-8,"rebound")
                if first is None:
                    require(abs(min(shed)-rec["delivered_min_kW"])<1e-8,"minimum")
                    require(abs(math.fsum(shed)/len(shed)-rec["delivered_mean_kW"])<1e-8,"mean")
                else:
                    require(first-50400==rec["duration_bound_s"] and first+5==rec["release_s"],"release")
            checks.append(dict(case=name,in_standard_grid=r!=20.5,command="python -B "+" ".join(args)+
                               " --out replay/"+name,exit_code=completed.returncode,
                               source_steps=count,agreement=True,**rec))
    table(dest/"checked.csv",checks)
    table(dest/"turning_points.csv",examples)
    print(len(checks),"CLI replays agree with the original grid, first risk tick and post-release trace.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exports",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    reproduce(args.exports,args.out)
