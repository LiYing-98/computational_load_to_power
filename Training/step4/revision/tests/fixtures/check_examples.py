"""Read-only synthetic arithmetic checks. No source project imports or workload execution."""
import argparse
import json
import math
import sys
from datetime import datetime
from fractions import Fraction as F
from pathlib import Path

def energy(power, seconds):
    return F(power * seconds, 3600000)

def diff(xs):
    return [b - a for a, b in zip(xs, xs[1:])]

def gaps(data):
    rows = data["two_groups_W"]
    known = [None if a is b is None else (a or 0) + (b or 0) for a, b in rows]
    total = [None if None in row else sum(row) for row in rows]
    valid = [x for x in known if x is not None]
    ramp = [abs(x-y) for x,y in zip(known,known[1:]) if x is not None and y is not None]
    return dict(known_W=known, total_W=total, known_bins=len(valid), known_adjacent_pairs=len(ramp),
                known_min_W=min(valid,default=None), known_max_W=max(valid,default=None),
                known_ramp_W=max(ramp,default=None),
                known_kWh=energy(sum(valid),data["step_s"]) if valid else None,
                total_kWh=energy(sum(total),data["step_s"]) if None not in total else None,
                total_peak_W=max(total) if None not in total else None)

def calendar(data):
    t0 = datetime.fromisoformat(data["clock_origin"])
    t = t0.hour * 3600 + t0.minute * 60 + t0.second
    n = data["duration_s"]
    sec = [w for a,b,w in data["group_intervals_s_W"] for _ in range(a,b)]
    if len(sec)!=n:
        raise ValueError("C01 length")
    def bins(step):
        edges = [0] + list(range(step-t%step,n,step)) + [n]
        means = [F(sum(sec[a:b]),b-a) for a,b in zip(edges,edges[1:])]
        return edges, means, diff(edges).count(step)
    qe,qw,nq = bins(900)
    he,hw,nh = bins(3600)
    mae = abs(data["observed_minus_predicted_W"])
    return dict(calendar_q_edges_s=qe, calendar_q_W=qw, calendar_h_edges_s=he, calendar_h_W=hw,
                scored_calendar_q=nq, scored_calendar_h=nh, calendar_q_MAE_W=mae, calendar_h_MAE_W=mae,
                relative_first_q_W=F(sum(sec[:900]),900), planned_kWh=F(sum(sec),3600000))

def support(data):
    a,b = data["observed_gap_s"]
    v = [sum(not a<=i<b for i in range(s,s+60)) for s in range(0,data["duration_s"],60)]
    result = {}
    for p in (95,99):
        m = [s*100>=p*60 for s in v]
        q = [all(m[i:i+15]) for i in range(0,len(m),15)]
        result["at"+str(p)] = dict(minute_count=sum(m),quarter_count=sum(q),hour_count=int(all(q)),
                                  quarter_valid_s=sum(s for i,s in enumerate(v) if q[i//15]),
                                  quarter_MAE_W=abs(data["prediction_W"]-data["observation_W"]))
    return result

def startup(data):
    t1,t0 = (datetime.fromisoformat(data[k]) for k in ("second_origin","clock_origin"))
    c = data["cut_s"]
    n = data["duration_s"]-c
    if (t1-t0).total_seconds()!=c or c!=data["age_s"] or n!=900:
        raise ValueError("A01 time axis")
    d = data["start_s"]
    loss = F(data["loss_Wh_card"]*3600,d)
    joule = data["cards"]*(data["base_W_card"]*n - loss * min(max(0,d-c),n))
    return {k:dict(mean_W=joule/n,energy_kWh=joule/3600000) for k in ("direct","resumed","independent")}

def identity(data):
    ans = {}
    for k,overrides in data["observed_overrides"].items():
        errors = [code for key,code in [("plan_id","plan"),("group_key","group"),("domain","domain"),("clock_origin","clock")]
                  if key in overrides and overrides[key]!=data["metadata"][key]]
        ans[k] = "reject_"+errors[0] if errors else dict(quarter_count=data["duration_s"]//900,
                      quarter_MAE_W=abs(data["prediction_W"]-data["observation_W"]))
    return ans

def compare(got, want, path, exact=False):
    def fail():
        raise ValueError(f"{path} expected {want!r}, received {got!r}")
    if isinstance(want,dict):
        if not isinstance(got,dict) or set(got)!=set(want):
            fail()
        for k,x in want.items():
            compare(got[k],x,path+"."+k,exact)
    elif isinstance(want,list):
        if not isinstance(got,list) or len(got)!=len(want):
            fail()
        for i,x in enumerate(want):
            compare(got[i],x,f"{path}[{i}]",exact)
    elif want is None or isinstance(want,str):
        if got!=want:
            fail()
    elif exact:
        if isinstance(got,bool) or F(got)!=want:
            fail()
    else:
        tol = 1e-10 if path.endswith("_kWh") else (1e-7 if "_W" in path else 0)
        if type(got) not in (int,float) or not math.isfinite(got) or abs(got-float(want))>tol:
            fail()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mx=parser.add_mutually_exclusive_group()
    mx.add_argument("--inputs", action="store_true", help="emit only inputs on stdout")
    mx.add_argument("--actual",type=Path,help="normalized outputs from a separate adapter")
    args=parser.parse_args()
    cases=json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8-sig"))
    checks=dict(G01=gaps,G02=gaps,G03=gaps,C01=calendar,C02=support,A01=startup,I01=identity)
    inputs={k:v["input"] for k,v in cases.items()}
    reference={k:fn(inputs[k]) for k,fn in checks.items()}
    compare({k:v["expected"] for k,v in cases.items()},reference,"fixture",exact=True)
    if args.inputs:
        print(json.dumps(inputs,indent=2))
    elif args.actual:
        actual=json.loads(args.actual.read_text(encoding="utf-8-sig"))
        if actual.get("A01",{}).get("independent")=="reject_need_resume":
            reference["A01"]["independent"]="reject_need_resume"
            print("A01 independent initialization explicitly unavailable. Check the original rejection log.")
        compare(actual,reference,"actual")
        print("PASS: 7 synthetic result groups. Verify adapter provenance separately.")
    else:
        print("PASS: 7 fixture groups verified. No implementation was tested.")
if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,OSError) as exc:
        print("FAIL:",exc,file=sys.stderr)
        sys.exit(1)
