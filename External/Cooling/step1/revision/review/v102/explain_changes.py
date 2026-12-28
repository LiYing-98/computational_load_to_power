"""Independently identify the reason for each cross-version change, fail closed."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def doc(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def check(ok,label):
    if not ok:
        raise ValueError(label)


def read(p):
    with p.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cross",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    cross=args.cross
    report=doc(cross/"summary.json")
    paths=[ROOT/"results"/report[k] for k in ("left","right")]
    check(report["versions"]==["1.0.1","1.0.2"] and report["input_hashes_equal"] and
          all(report["manifest_key_order_equal"].values()),"inputs or order")
    check(report["manifest_hashes"]==[sha(d/"completed.json") for d in paths],"wrong batch")
    check(report["files"]==100 and report["gzip_payload_equal_count"]==report["gzip_count"]==38,
          "different gzip payloads")
    check(all(g["common_checks_unchanged"] and g["keys"]==273 for g in report["grids"].values())
          and len(report["grids"])==2,"common grid fields")
    custom="diagnostics/custom_action.csv"
    detail=[]
    for x in read(cross/"changes.csv"):
        kind=x["category"]
        field=x["field"]
        if kind=="version":
            check([json.loads(x[t]) for t in ("left_json","right_json")]==report["versions"],"version")
        elif kind=="layout":
            a,b=[json.loads(x[t]) for t in ("left_json","right_json")]
            # The scenario exporter appends its own fields after the common metrics.
            pos = a.index("stop_reason")+1
            check(field=="$headers" and a[:pos]+["stop_s"]+a[pos:]==b,"header")
        elif kind=="diagnostic":
            check(field.split("/")[-1]=="stop_s" and x["left_json"]=="<absent>" and
                  json.loads(x["right_json"]) in ("",None),"stop indicator")
        elif kind=="sha256":
            key=field.removeprefix("sha256/").replace("~1","/")
            check(key in report["raw_changes"] and all(sha(d/key)==json.loads(x[t]) for d,t
                  in zip(paths,("left_json","right_json"))),"file hash mismatch")
        else:
            check(x["file"]==custom and x["record_or_key"]=="21" and
                  field in ("actual_ramp_kWth_s","ramp_limited"),"unexpected functional change")
            detail.append(field)
    check(len(detail)==2,"missing changed diagnostics")
    c=doc(ROOT/"examples/day.json")["control"]
    dt,rate=c["dt_s"],c["ramp_kWth_s"]
    result=[]
    for i,folder in enumerate(paths):
        data=read(folder/custom)
        prev,row=data[19:21]
        t=float(row["t_s"])
        h=float(row["dt_s"])
        q0,q1,request=map(float,(prev["Q_cool_kW"],row["Q_cool_kW"],row["Q_req_kW"]))
        period=(h if i==0 else dt)
        ramp=(q1-q0)/period
        upper=min(float(row["available_kW"]),q0+period*rate)
        actual=min(request,upper,float(row["cap_kW"])*float(row["cop"]))
        check(abs(ramp-float(row["actual_ramp_kWth_s"]))<=1e-9 and abs(q1-actual)<=1e-9,
              "inconsistent step")
        check((request>upper)==(row["ramp_limited"]=="true"),"wrong ramp flag")
        check(row["cap_active"]=="true" and row["cap_missed"]=="false","limit response")
        result.append(dict(batch=folder.name,record=21,start_s=t,measured_s=h,horizon_s=period,
                 q_prev_kWth=q0,requested_kWth=request,upper_kWth=upper,actual_kWth=q1,
                 electric_kW=float(row["P_cool_kW"]),ramp_limited=request>upper,
                 equivalent_rate_kWth_s=ramp,kWh=float(row["P_cool_kW"])*h/3600))
    check(result[0]["electric_kW"]==result[1]["electric_kW"] and
          result[0]["actual_kWth"]==result[1]["actual_kWth"],"different actual flows")
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(dict(passed=True,formal=False,explained=report["differences"],custom=result,
                       compared_manifests=report["manifest_hashes"],grid_keys=546,
                       changed_physical_output=False),f,ensure_ascii=False,indent=2)
        f.write("\n")
    print("All observed differences accounted for. Shared outputs checked.")


if __name__=="__main__":
    main()
