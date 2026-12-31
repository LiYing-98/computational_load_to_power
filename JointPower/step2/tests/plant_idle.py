"""Check each interval with valid time outside the active DX and FC counters."""
import argparse
from collections import Counter
from math import fsum
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plant_windows import p, original, table, weather, hour, save, save_table, sha, verify, check
from plant_check import Audit


def run(code,base,out):
    seal=json.loads((base/"seal.json").read_bytes())
    for f in ("summary.json","segments.csv.gz"):
        check(sha(base/f)==seal[f],code+" seal "+f)
    result=json.loads((base/"summary.json").read_bytes())
    s=p.site(code)
    wm=weather(s,result["start"],result["end"])
    rows=[]
    err={}
    audit=Audit()
    reasons=Counter()
    digest=[]
    low=None
    high=None
    for r in table(base/"segments.csv.gz"):
        if low is None or float(r["T_min_C"])<float(low["T_min_C"]):
            low=r
        if high is None or float(r["T_max_C"])>float(high["T_max_C"]):
            high=r
        t=r["start"]
        seconds=int(r["duration_s"])
        check(float(r["valid_s"])==seconds==float(r["center_valid_s"]),t+" incomplete")
        residual=seconds-float(r["DX_s"])-float(r["FC_s"])
        check(residual>=0,t+" overlap")
        if not residual:
            continue
        state=json.loads(r["thermal_before"])
        y=original.point(s,t,seconds,float(r["server_kW"]),wm[hour(t)],{},state)
        verify(r,y,err)
        audit.receipt(s,y,code+" thermal idle")
        stopped=[seg for seg in y["thermal"]["segments"] if not seg["mode"]]
        check(fsum(item["duration_s"] for item in stopped)==residual,t+" idle duration")
        for a in stopped:
            reasons[a["reason"]]+=a["duration_s"]
            check(not a["P_cool_kW"] and not a["Q_act_kW"],t+" nonzero load")
        rows.append(dict(start=t,end=r["end"],seconds=seconds,inactive_s=residual,T_min_C=r["T_min_C"],
                   T_max_C=r["T_max_C"],it_kW=r["it_kW"],T_out_C=wm[hour(t)]["T_out_C"],
                   active_gpu_s=r["active_gpu_s"],causes=",".join(sorted({z["reason"] for z in stopped}))))
    for label,r in (("min",low),("max",high)):
        state=json.loads(r["thermal_before"])
        t=r["start"]
        y=original.point(s,t,int(r["duration_s"]),float(r["server_kW"]),wm[hour(t)],{},state)
        verify(r,y,err)
        audit.receipt(s,y,code+" annual "+label)
        digest.append(dict(extreme=label,start=t,value_C=r["T_"+label+"_C"],active_gpu_s=r["active_gpu_s"],
                    before=state,weather=wm[hour(t)],reply=y))
    total=result["duration_s"]-result["DX_s"]-result["FC_s"]
    check(sum(reasons.values())==total,code+" time budget")
    if rows:
        save_table(out/f"{code}.csv.gz",rows)
    save(out/f"{code}_extremes.json.gz",digest)
    return dict(status="PASS",source=seal["segments.csv.gz"],direct_calls=audit.receipts,
                substeps=audit.substeps,direct=err,arithmetic=audit.maximum,
                idle_s=total,partial_or_idle_intervals=len(rows),reason_s=reasons,
                extremes=[{k:v for k,v in obj.items() if k in ("extreme","start","value_C")} for obj in digest])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--results",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False,parents=True)
    results={k:run(k,args.results/k/"base",args.out) for k in "AB"}
    save(args.out/"summary.json",results)
    print({k:(v["status"],v["direct_calls"],v["reason_s"]) for k,v in results.items()})

