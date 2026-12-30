"""Black-box source selection checks. Python 3.12+, one version per process.
python -B checks/supply.py PATH/TO/revision_2 [--model PATH/TO/revision_3/src] --out NEW.json
Without --model, success means v2.1.1 failures were reproduced, not that they were fixed.
"""
from argparse import ArgumentParser
from datetime import timedelta
import hashlib
import json
import math
from pathlib import Path
import sys

ap = ArgumentParser(description=__doc__)
ap.add_argument("baseline", type=Path)
ap.add_argument("--model", type=Path)
ap.add_argument("--out", type=Path, required=True)
args = ap.parse_args()
if args.out.exists():
    ap.error("choose a fresh output file")
old = args.model is None
src = ((args.baseline/"src") if old else args.model).resolve()
if args.out.resolve().is_relative_to(args.baseline.resolve()) or args.out.resolve().is_relative_to(src):ap.error("choose an output outside baseline and model source")
sys.path.insert(0, str(src))
import cooling21 as model
import settings21 as settings

for module in (model, settings):
    if Path(module.__file__).resolve().parent != src:
        ap.error("model loaded from the wrong directory")
cfg = args.baseline/"configs/C.json"
base = json.loads(cfg.read_text(encoding="utf-8-sig"))
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

report = dict(stage="v211_reproduction" if old else "v212_acceptance",
              version=settings.VERSION, config_sha256=sha(cfg),
              sources={x.name:sha(x) for x in sorted(src.glob("*.py"))},
              trace_columns="start_s duration_s T0_C T1_C Q_load_kW Q_req_kW Q_FC_max_kW Q_DX_max_kW selected mode Q_act_kW P_cool_kW switched reason".split(),
              results={})
def need(test, msg):
    if not test:
        raise ValueError(msg)

def close(x, ref, label):
    need(type(x) in (float,int) and math.isclose(x, ref, abs_tol=1e-6, rel_tol=1e-9),
         f"{label}: {x!r} vs {ref!r}")

def run(policy, name, data, fc, dx, shared, b, windows):
    spec = json.loads(json.dumps(base))
    spec["fc"]["Q_limit_kWth"] = fc
    spec["dx"]["available_cooling_kW"] = dx
    if dx == 0:
        spec["dx"]["n_enabled"] = 0
    spec["shared_capacity_kWth"] = shared
    spec["strategies"][policy]["cap_reentry_fraction"] = b
    data.update(fc=fc, dx=dx, shared=shared, b=b, windows=[])
    c = model.Config(spec, policy)
    state, elapsed, temp = None, 0, 24.
    results = []
    for secs, it, to, act in windows:
        inp = dict(start=(c.t0+timedelta(seconds=elapsed)).isoformat(), duration_s=secs,
                   site_id=c.site, boundary="site_IT_AC_input", it_kW=it, T_out_C=to,
                   solar_W_m2=0., source="supply_regression")
        y = model.step(state, inp, act, secs, c)
        rows = y["segments"]
        record = {k:y[k] for k in ("complete","valid_s","T1_C","T_max_C","E_cool_kWh","known_cool_kWh",
                  "FC_s","DX_s","switches","fc_lock_sets","unmet_s","shortfall_kWh","reason")}
        record.update(inputs=inp, action=act, trace=[[r[k] for k in report["trace_columns"]] for r in rows])
        data["windows"].append(record)
        results.append(y)
        need(rows, "missing trajectory")
        dt, energy = 0., 0.
        for r in rows:
            t, q, p = r["duration_s"], r["Q_act_kW"], r["P_cool_kW"]
            close(r["start_s"], dt, "segment time")
            close(r["T0_C"], temp, "room continuity")
            load = it+4+1.185*(to-temp)
            close(r["Q_load_kW"], load, "true ambient load")
            close(r["Q_req_kW"], max(0.,load+30150*(temp-24)/180), "requested cooling")
            need(t>0 and q>=0 and p>=0, "nonphysical segment")
            limit = min(shared,act.get("available_kW",shared))
            m = r["mode"]
            if m in ("FC","DX"):
                need(q>0 and m==r["selected"], "inactive selection")
                maximum = min(fc,67.6566*(temp-to)) if m=="FC" else dx
                need(q<=min(maximum,limit)+1e-6, "capacity exceeded")
                cop = (.55*1.2*1005*.65/700)*(temp-to) if m=="FC" else (4*33/285.15)*(temp-12+273.15)/(to+10-temp+12)
                close(p, q/cop, "power")
            else:
                need(q==p==0 and (old or r["selected"] is None), "off state")
            temp += (load-q)*t/30150
            close(r["T1_C"], temp, "thermal balance")
            dt += t
            energy += p*t/3600
        close(y["valid_s"], dt, "valid time")
        close(y["known_cool_kWh"], energy, "prefix energy")
        close(y["T1_C"], temp, "end temperature")
        if y["complete"]:
            close(dt, secs, "window")
            close(y["E_cool_kWh"], energy, "energy")
            need(y["next_state"] is not None, "missing continuation")
        else:
            need(y["next_state"] is None and y["E_cool_kWh"] is None, "invalid stop")
        state = json.loads(json.dumps(y["next_state"], allow_nan=False))
        elapsed += secs
        if state is None:
            break
    need(len(results)==len(windows), "premature stop")
    last = results[-1]
    if name.startswith("jump"):
        r = last["segments"][1]
        close(r["start_s"], 5., "second decision")
        close(r["Q_req_kW"], 615.9955157545606, "second request")
        if old:
            need(not last["complete"] and last["reason"]=="room_outside" and r["selected"]=="DX","counterexample missing")
            close(last["valid_s"], 302.00163950975224 if dx==0 else 595.3569998422589, "old stop")
            close(last["T1_C"],30., "old stop temperature")
            close(r["Q_act_kW"], dx, "old output")
        else:
            need(last["complete"] and last["FC_s"]==900 and last["DX_s"]==0 and last["unmet_s"]>0,
                 "FC must carry the step and expose shortfall")
            close(r["Q_act_kW"],443.335,"5 s FC output")
            close(last["T_max_C"],24.08156623056971,"peak")
            close(last["T1_C"],24.001235250948213,"end")
            close(last["E_cool_kWh"],27.312428812259796,"integral")
    elif name.startswith("wave"):
        independent = name.startswith("wave_fc")
        count = (1 if b else 59) if independent else (59 if old else 0)
        data["switches"] = sum(y["switches"] for y in results)
        expected = (["FC","DX"]*30 if count==59 else ["FC"]+(["DX"] if count else ["FC"])*59)
        need(all(y["complete"] for y in results) and data["switches"]==count, f"expected {count} switches")
        need(sum(y["fc_lock_sets"] for y in results)==((30 if not b else 1) if independent else 0), "wrong lock count")
        need([y["mode_end"] for y in results]==expected, "wrong end-of-minute modes")
        if not count:
            need(all(y["FC_s"]==60 for y in results) and sum(y["unmet_s"] for y in results)>0,
                 "common limit must preserve FC and report shortfall")
    else:
        want, q = {"strong_dx":("DX",450.),"strong_fc":(("DX",400.) if old else ("FC",450.)),
                   "keep_dx":("DX",400.),"off":(None,0.),"full_dx":("DX",493.9275)}[name]
        r = last["segments"][0]
        need(last["complete"] and r["mode"]==want, f"expected {want}")
        close(r["Q_act_kW"], q, "actual output")
        need(results[0]["mode_end"]==("DX" if name in ("keep_dx","strong_fc") else "FC"), "wrong initial source")

def cases():
    for dx in (0,300):
        yield "jump_dx"+str(dx),800,dx,800,.005,[(900,150.,15.,{}),(900,614.,15.,{})]
    for label,fc,dx,shared,b in (("shared",800,800,400,.005),("available",800,800,800,.005),
                  ("equal",400,400,800,.005),("fc_zero",400,800,800,0.),("fc_lock",400,800,800,.005)):
        act = {"available_kW":400.} if label=="available" else {}
        yield "wave_"+label,fc,dx,shared,b,[(60,406.0725+u*.2,15.5,act) for u in [-1,1]*30]
    for label,fc,dx in (("strong_dx",400,450),("strong_fc",450,400),("keep_dx",400,400),("off",400,400),("full_dx",400,800)):
        warm = (5,400.,19.5,{}) if label in ("strong_fc","keep_dx") else (5,350.,15.5,{})
        yield label,fc,dx,800,.005,[warm,(5,550.,15.5,{"available_kW":0.} if label=="off" else {})]

for policy in ("fixed","capacity"):
    for label,*params in cases():
        result = report["results"][policy+"/"+label] = {"ok":False}
        try:
            run(policy, label, result, *params)
            result["ok"] = True
        except Exception as exc:
            result["error"] = type(exc).__name__+": "+str(exc)
            print(policy, label, result["error"], file=sys.stderr)

report["passed"] = sum(item["ok"] for item in report["results"].values())
report["version_ok"] = settings.VERSION==("cooling21/2.1.1" if old else "cooling21/2.1.2")
report["ok"] = report["version_ok"] and report["passed"]==len(report["results"])==24
args.out.parent.mkdir(parents=True, exist_ok=True)
with args.out.open("x", encoding="utf8") as dest:
    json.dump(report,dest,allow_nan=False,ensure_ascii=False,separators=(",",":"))
print(report["stage"],settings.VERSION,report["passed"],"/ 24","overall",report["ok"])
raise SystemExit(0 if report["ok"] else 1)
