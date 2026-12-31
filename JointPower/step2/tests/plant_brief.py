"""Additional uncached station replay of the C and D sealed 72-hour cuts."""
import argparse
from math import isclose, fsum
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plant_windows import p, original, table, weather, hour, save, save_table, sha, verify, check, plus, enc
from plant_check import Audit


def run(code,base,out):
    seal=json.loads((base/"seal.json").read_bytes())
    for f in ("summary.json","segments.csv.gz"):
        check(sha(base/f)==seal[f],code+" seal "+f)
    reports=json.loads((base/"summary.json").read_bytes())
    design=p.site(code)
    meteo=weather(design,reports["start"],reports["end"])
    q=original.initial(design,reports["start"])
    m=Audit()
    rows=[]
    errors={}
    for r in table(base/"segments.csv.gz"):
        before=q
        t=r["start"]
        d=int(r["duration_s"])
        check(before["start"]==t and enc(before)==enc(json.loads(r["thermal_before"])),t+" continuity")
        x=original.point(design,t,d,float(r["server_kW"]),meteo[hour(t)],{},q)
        verify(r,x,errors)
        check(x["events"]==json.loads(r["events"]) and x["mode_end"]==r["mode_end"],t+" events")
        m.receipt(design,x,code+" direct")
        q=x["next_state"]
        rows.append(dict(start=t,end=plus(t,d),duration_s=d,server_kW=r["server_kW"],
                 center_kWh=x["center_kW"]*d/3600,checksum_in=before["checksum"],checksum_out=q["checksum"]))
    center=fsum(row["center_kWh"] for row in rows)
    check(q["start"]==reports["end"] and len(meteo)==72 and len(rows)==m.receipts and
          isclose(center,reports["center_kWh"],abs_tol=1e-6,rel_tol=1e-9),code)
    save_table(out/f"{code}.csv.gz",rows)
    return dict(status="PASS",source=seal["segments.csv.gz"],n= m.receipts,substeps=m.substeps,
                energy_kWh=center,final=q,direct=errors,arithmetic=m.maximum)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--results",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False,parents=True)
    results={k:run(k,args.results/k/"base",args.out) for k in "CD"}
    save(args.out/"summary.json",results)
    print({k:(v["status"],v["n"],v["energy_kWh"]) for k,v in results.items()})

