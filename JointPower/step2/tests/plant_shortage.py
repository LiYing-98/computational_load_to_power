"""Reopen every prescribed annual positive unmet-request interval through the uncached solver."""
import argparse
from math import fsum, isclose
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plant_windows import p, original, table, weather, hour, save, save_table, sha, verify, check, plus


def audit(code,version,folder,out):
    summary=json.loads((folder/"summary.json").read_bytes())
    seal=json.loads((folder/"seal.json").read_bytes())
    archive=folder/"segments.csv.gz"
    check(sha(archive)==seal[archive.name] and sha(folder/"summary.json")==seal["summary.json"],"unsealed")
    site=p.site(code)
    meteo=weather(site,summary["start"],summary["end"])
    pairs=[]
    rows=[]
    err={}
    n=0
    cursor=summary["start"]
    previous_power=None
    for r in table(archive):
        start=r["start"]
        check(cursor==start,start+" discontinuity")
        n+=1
        d,power=int(r["duration_s"]),float(r["server_kW"])
        cursor=plus(start,d)
        if float(r["unmet_s"])>0:
            before=json.loads(r["thermal_before"])
            wx=meteo[hour(start)]
            y=original.point(site,start,d,power,wx,{},before)
            verify(r,y,err)
            pairs.append(dict(before=before,weather=wx,reply=y))
            for seg in y["thermal"]["segments"]:
                if seg["short_kW"]>0:
                    rows.append(dict(start=plus(start,seg["start_s"]),event_start=start,duration_s=seg["duration_s"],
                        previous_server_kW=previous_power,server_kW=power,
                        initial_phase_us=before["phase_us"],initial_budget_kWth=before["remaining_kW"],
                        initial_Q_prev_kWth=before["Q_prev_kW"],ramp_kWth_s=site["spec"]["control"]["ramp_kWth_s"],
                        request_kWth=seg["Q_req_kW"],delivered_kWth=seg["Q_act_kW"],
                        short_kWth=seg["short_kW"],short_kWhth=seg["short_kW"]*seg["duration_s"]/3600,
                        ramp_limited=seg["ramp_limited"],thermal_short=seg["thermal_short"],
                        cap_active=seg["cap_active"],mode=seg["mode"],reason=seg["reason"],
                        T0_C=seg["T0_C"],T1_C=seg["T1_C"]))
        previous_power=power
    check(cursor==summary["end"],"end")
    seconds=fsum(row["duration_s"] for row in rows)
    energy=fsum(row["short_kWhth"] for row in rows)
    check(seconds==summary["unmet_s"] and isclose(energy,summary["shortfall_kWh"],
                                                 abs_tol=1e-6,rel_tol=1e-9),"totals")
    status=dict(code=code,run=version,source=seal[archive.name],segments=n,replayed=len(pairs),
                substeps=len(rows),unmet_s=seconds,shortfall_kWhth=energy,
                maximum=max(rows,key=lambda r:r["short_kWth"]) if rows else None,
                first=rows[0] if rows else None,errors=err,status="PASS")
    for field in ("ramp_limited","thermal_short","cap_active"):
        status[field+"_within_unmet_s"]=fsum(z["duration_s"] for z in rows if z[field])
    out.mkdir(parents=True,exist_ok=False)
    if rows:
        save_table(out/"episodes.csv",rows)
        save(out/"receipts.json.gz",pairs)
    save(out/"summary.json",status)
    print(code,version,"PASS",n,len(rows),seconds,energy,flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--results",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--cases",nargs="+",choices=["A","B"],default=["A","B"])
    ap.add_argument("--runs",nargs="+",choices=["base","low","high"],default=["base","low","high"])
    args=ap.parse_args()
    for code in args.cases:
        for version in args.runs:
            audit(code,version,args.results/code/version,args.out/code/version)

