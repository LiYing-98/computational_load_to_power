"""Bind 28 named assertions to original observations across before and two after runs."""
import argparse
import csv
import json
from pathlib import Path

REVIEW = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def describe(d,keys):
    result = {}
    for kind in ("demo","synthetic_start"):
        for row in d[kind]:
            prefix = f"{kind} @ {row['t0_s']} | "
            a,b,m,g = (row[k] for k in ("previous_A","previous_B","metrics","grid"))
            result[prefix+"previous flows and initial T"] = dict(
                delta_P_kW=b["electric_kW"]-a["electric_kW"],delta_Q_kWth=b["heat_kW"]-a["heat_kW"],
                delta_T_K=m["event_start_C"]-row["T_A"],A=a,B=b,
                T_A=row["T_A"],T_B=m["event_start_C"])
            result[prefix+"energy closure"] = {k:m[k] for k in
                ("closure_kWh","day_delta_kWh","pre_delta_kWh","event_reduction_kWh","recovery_delta_kWh")}
            result[prefix+"no exception"] = g
            if prefix+"aligned positive" in keys:
                result[prefix+"aligned positive"] = dict(main=m,strict=g)
    controls = sorted(d["synthetic_end"],key=lambda x:x["duration_s"])
    for z in controls:
        if z["ratio"]==0:
            result["zero request for %s s"%z["duration_s"]]=z
    positive = [f for f in controls if f["ratio"]==.05]
    result["same 5% instruction through t=63, unequal planned end"] = [f["B"] for f in positive]
    result["aligned 5% positive"] = positive[-1]
    for i,z in enumerate(d["unchanged_PRE"]):
        result["PRE unchanged "+str(i)] = {"duration_s":[3,60][i],"scan":z}
    result["first failure vs final stop"] = d["first_failure"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--batches",nargs=2,required=True)
    args=parser.parse_args()
    paths = [REVIEW/"v102_before",*(REVIEW/("v102_after_"+i) for i in args.batches)]
    statuses = [read(p/"retest.json")["checks"] for p in paths]
    keys = statuses[0].keys()
    observations = [describe(read(p/"edges.json"),keys) for p in paths]
    if (len(keys)!=28 or not all(z.keys()==keys for z in [*statuses,*observations])
        or observations[1]!=observations[2]):
        raise ValueError("edge keys or repeated observations differ")
    with args.out.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["assertion","before",*args.batches,"before_values","after_"+args.batches[0],
                    "after_"+args.batches[1]])
        for k in keys:
            w.writerow([k,*[str(v[k]).lower() for v in statuses],*[json.dumps(v[k],ensure_ascii=False,
                        separators=(",",":"),allow_nan=False) for v in observations]])
    print("Passed per set:",[sum(z.values()) for z in statuses],"of",len(keys),
          "| repeated raw observations identical")


if __name__=="__main__":
    main()
