"""Read-only offline check for the 15 JointPower fixtures, old and two new batches.

No imports of production code, no execution of model objects. The thermal and
bucket checks extend J/review/independent.py for the same demo32 / DX-day-A
fixtures. Only a new output tree is written. The archived tables are checks
after reconstructing the ledgers, never inputs to production.
"""
from pathlib import Path
from decimal import Decimal, localcontext
from datetime import datetime, timedelta
from collections import Counter, defaultdict
from math import fsum, isfinite, isclose
import csv
import json
import argparse
import hashlib
import traceback

ROOT = Path(__file__).resolve().parent
ORIGINAL = "artifact borrowed empty_features equal_execution missing_key mixed no_job_idle no_job_off unloaded weather_gap within_day mini_2h".split()
DERIVED = ["online_only", "batch_only", "p0015_full"]
CASES = ORIGINAL + DERIVED
BATCHES = ("legacy", "new_A", "new_B")
POLICY = "planning_continuous_v1"
OLD = "60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948"
NEW = "bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1"
B3 = "fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75"
COMMIT = "9945bdfded764e3910944d83623a4272ef364c8f"
ANCHOR, SEEN = "defined_reference_anchor", "observed_neighbourhood"
SPARSE, OUTSIDE = "sparse_rho_neighbourhood", "outside_observed_rho_range"
HIGH = "high_endpoint_interpolation"
NEW_METHODS = ["direct","reference_anchor","low_proxy","zero_proxy",HIGH,"missing"]
UNCHANGED = "infer_cpu infer_residual train_gpu train_cp train_rp nonrun_gpu idle shared other_aux".split()
TABLES = defaultdict(list)
MAX_KEY = {}
PARTS = "infer_gpu infer_cpu infer_residual train_gpu train_cp train_rp nonrun_gpu idle server shared it cooling other_aux supply_loss center".split()
METHODS = "direct reference low_proxy zero_proxy gap_interpolation high_interpolation missing".split()
MAX = {}
COUNT = Counter()
WHERE = ""


def check(ok, msg):
    if not ok:
        raise ValueError(f"{WHERE} {msg}")
    COUNT["assertions"] += 1


def expect(row, **want):
    for k, value in want.items():
        v = row[k]
        if type(value) in (int, float):
            delta = abs(float(v)-value)
            ok = type(v) is not bool and isfinite(delta) and delta <= 1e-9
            if k not in MAX or delta > MAX[k]:
                MAX[k], MAX_KEY[k] = delta, WHERE
        elif value is None:
            ok = v in (None, "")
        elif type(value) is bool:
            ok = v is value or v == str(value)
        else:
            ok = v == value
        check(ok, f"{k}: {v!r} vs {value!r}")


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f, strict=True)
        check(r.fieldnames and len(set(r.fieldnames)) == len(r.fieldnames), f"bad header {p}")
        values = list(r)
        check(all(None not in v and None not in v.values() for v in values), f"ragged {p}")
        return values


def load(p):
    return json.loads(p.read_bytes())


def span(row):
    a = datetime.fromisoformat(row["start"])
    b = datetime.fromisoformat(row["end"]) if "end" in row else a + timedelta(seconds=int(row["duration_s"]))
    check(a.utcoffset()==b.utcoffset()==timedelta(hours=8) and b>a and not (a.microsecond or b.microsecond)
          and a.isoformat()==row["start"] and ("end" not in row or b.isoformat()==row["end"]), "clock")
    return a,b


def active(rows,t):
    return [r for r in rows if span(r)[0] <= t < span(r)[1]]


def idx(rows,k):
    mapping = {r[k]:r for r in rows}
    check(len(mapping)==len(rows), f"duplicate {k}")
    return mapping



def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def lines(path):
    return [json.loads(x) for x in path.read_bytes().splitlines()]


def number(x):
    return None if x in (None, "") else float(x)


def diff(a, b):
    return None if a is None or b is None else b-a


def tight(a, b, field):
    check((a is b is None) or (a is not None and b is not None and
          isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-10)), (field, a, b))


def as_csv(x):
    if isinstance(x, (list,dict)):
        return json.dumps(x, ensure_ascii=False)
    return "" if x is None else str(x)


def publish(out):
    for filename, rows in TABLES.items():
        with (out/(filename+".csv")).open("x",encoding="utf-8-sig",newline="") as f:
            cols = list(dict.fromkeys(k for row in rows for k in row))
            writer = csv.DictWriter(f, fieldnames=cols)
            writer.writeheader()
            writer.writerows({k:as_csv(v) for k,v in row.items()} for row in rows)


def est(method):
    return method in ("zero_proxy", "low_proxy", "gap_interpolation", "high_interpolation", HIGH)


def link_nodes(native, new, version, profiles):
    calls = lines(native/"node_calls.jsonl")
    raw = idx(calls, "request_sha256")
    used = set()
    references = {}
    for key, call in raw.items():
        q, r = call["request"], call["response"]
        check(call["version"]==version and digest([version,q] if new else q)==key, "node digest "+key)
        a = q["anchor"]
        x = a["rho"]
        expect(q, op="node", boundary="AC_input", scope="all", state="S2")
        check(0 < x <= 1 and a["level"]=="L1", "non-positive Node request")
        expect(r, method=a["method"], reference_source="predicted", uses_measured_reference=False,
               transfer_status="not_yet_validated", rho=x, formal=False)
        if new:
            expect(r, policy_version=POLICY, prediction_available=r["G_group_W"] is not None,
                   original_support_status=r["support_status"], model_sha256=B3, candidate_id="B3_extra_trees")
        if r["G_group_W"] is not None:
            check(r["k"]>0 and r["reference_W"]>0, "positive k and W")
            tight(r["G_group_W"],r["reference_W"]*r["k"],"Node W")
        else:
            expect(r, k=None)
        if x == 1:
            expect(r, k=1, support_status=ANCHOR)
    def node(key, ref, x):
        call = raw[key]
        q, r = call["request"], call["response"]
        p = profiles[ref]
        mode, cards = p["model_path"], p["cards"]
        ids = [str(i) for i in range(cards)]
        anchor = dict(method=mode, level="L1", rho=x)
        if mode=="frozen":
            anchor["ref_id"]=ref
        else:
            anchor["features"]=p["features"]
        check(q["anchor"]==anchor and q["deployment_id"]=="run-"+json.dumps(["one",ref,list(range(cards))],
              separators=(",",":")), "exact Node deployment or anchor "+key)
        expect(q, installed_ids=ids,active_gpu_ids=ids)
        expect(r, gpu_model=p["gpu_model"], gpu_count=cards, deployment_id=q["deployment_id"],
               installed_ids=ids,active_gpu_ids=ids, ref_id=ref if mode=="frozen" else None)
        if r["reference_W"] is not None:
            tight(r["reference_W"], references.setdefault(ref,r["reference_W"]), "same reference")
        used.add(key)
        return r
    boundaries = read(native/"anchor_audit.csv")
    intervals = read(native/"support_intervals.csv")
    check(not new or not boundaries, "unexpected joint interpolation anchors")
    if not new:
        for a in boundaries:
            r = node(a["request_sha256"], a["ref_id"], float(a["rho_checked"]))
            expect(a,status=r["support_status"],accepted=r["support_status"]==SEEN,group_W=r["G_group_W"])
        for a in intervals:
            for tag, end in (("lower","min"),("upper","max")):
                r = node(a[tag+"_request"],a["ref_id"],float(a["rho_"+end]))
                expect(r, support_status=SEEN, G_group_W=float(a[tag+"_W"]))
    return raw, used, node, intervals


def check_result(r, group, p, x, node, new, intervals):
    ref = group["ref_id"]
    expect(r,feature_sha256=p["feature_sha256"],gpu_model=p["gpu_model"])
    if x:
        raw = node(r["raw_request_sha256"],ref,x)
        status = raw["support_status"]
        strict = status in (SEEN,ANCHOR)
        expect(r, original_status=status, original_group_W=raw["G_group_W"] if strict else None,
               original_k=raw["k"] if strict else None,
               original_reason="" if raw["G_group_W"] is not None else raw["reason"])
    else:
        raw = None
        status = "not_called_zero"
        expect(r,original_group_W=None,original_k=None,original_status=status,
               original_reason="zero_rho_requires_explicit_state",raw_request_sha256=None)
    if new:
        lo, hi = p["rho_min"], p["rho_max"]
        expect(r,original_support_status=status,rho_min=lo,rho_max=hi,
               prediction_available=True,model_sha256=B3,candidate_id="B3_extra_trees",
               rho_right=None,right_group_W=None,right_request_sha256=None)
        if x == 1:
            method = "reference_anchor"
            check(status==ANCHOR and raw["k"]==1,"full load")
        elif x < lo:
            method = "low_proxy" if x else "zero_proxy"
            if x:
                expect(raw,prediction_available=False,support_status=OUTSIDE,
                       unavailable_reason="below_minimum_load",G_group_W=None)
                expect(r,unavailable_reason="below_minimum_load")
        elif x <= hi:
            method = "direct"
            check(status in (SEEN, SPARSE), "direct support")
        else:
            method = HIGH
            check(status==OUTSIDE and raw["k_end"]>0, "last interval support")
            expect(r,k_end=raw["k_end"])
            t = (x-hi)/(1-hi)
            tight(raw["k"],(1-t)*raw["k_end"]+t,"last segment k")
        proxy = method in ("low_proxy","zero_proxy")
        applied = lo if proxy else x
        key = r["left_request_sha256" if proxy else "raw_request_sha256"]
        actual = node(key,ref,applied)
        if applied!=1:
            expect(actual,rho_min=lo,rho_max=hi)
        prediction = "direct" if proxy else method
        expect(actual,prediction_available=True,prediction_method=prediction)
        if proxy:
            expect(actual,support_status=SEEN)
        watts = actual["reference_W"] * actual["k"]
        expect(r, prediction_method=prediction,predicted_power_ratio=actual["k"],
               reference_request_sha256=key,applied_request_sha256=key,reference_W=actual["reference_W"],
               rho_left=lo if proxy else None,left_group_W=watts if proxy else None,
               left_request_sha256=key if proxy else None)
        check(float(r["applied_rho"])==applied,"exact applied ratio")
    else:
        anchor = node(r["reference_request_sha256"],ref,1.)
        expect(r,reference_W=anchor["G_group_W"])
        ranges = sorted((float(a["rho_min"]),float(a["rho_max"])) for a in intervals
                        if a["ref_id"]==ref and a["feature_sha256"]==r["feature_sha256"])
        if ref=="P0015":
            check(not ranges and x==1 and status==ANCHOR and
                  "unobserved_reference_configuration" in r["reason"], "old reference was blocked")
            return "missing",None
        check(ranges, "old bounds missing")
        right = None
        if x==1:
            method,left = "reference",1.
        elif any(a<=x<=b for a,b in ranges):
            method,left = "direct",x
            check(status==SEEN,"old direct")
        elif x<ranges[0][0]:
            method,left = ("low_proxy" if x else "zero_proxy"),ranges[0][0]
        else:
            left = max(b for _,b in ranges if b<x)
            right = min((a for a,b in ranges if a>x),default=1.)
            method = "gap_interpolation" if right<1 else "high_interpolation"
        check((status in (SEEN, ANCHOR))==(method in ("reference","direct")), "old support")
        a = node(r["left_request_sha256"],ref,left)
        watts = a["G_group_W"]
        expect(r,rho_left=left,left_group_W=watts)
        if right is not None:
            b = node(r["right_request_sha256"],ref,right)
            expect(r,rho_right=right,right_group_W=b["G_group_W"])
            watts = (watts*(right-x)+b["G_group_W"]*(x-left))/(right-left)
        else:
            expect(r,rho_right=None,right_group_W=None,right_request_sha256=None)
    return method, watts


def gpu(src, out, groups, name, batch, cat, hosts, meta):
    global WHERE
    records = read(out/"inference_trace.csv")
    inputs = read(src/"inference_load.csv")
    native = out/"raw_inference"
    runtime = load(native/"runtime.json")
    requests = lines(native/"requests.jsonl")
    issues = [v for v in load(out/"issues.json") if v["code"]=="GROUP_GPU_UNKNOWN"]
    profiles = idx(load(native/"domains.json"),"ref_id")
    missing = {"missing_key","empty_features"}
    check(set(profiles)=={g["ref_id"] for k,g in groups.items() if not (k=="A" and name in missing)},
          "expected model profiles")
    new = batch!="legacy"
    rule,version = ("JP-rho-2/"+POLICY,NEW) if new else ("JP-rho-1",OLD)
    expect(meta,inference=runtime,catalog_commit=COMMIT)
    expect(runtime,rule=rule,model_version=version,startup_error="",formal=False,requests=len(inputs))
    inventory = load(out/"model_inventory.json")
    expect(inventory,registration=OLD,file_anomalies=[])
    if new:
        expect(runtime,policy_version=POLICY)
        check(digest(runtime["adapter_pins"])==NEW, "continuous adapter version")
    else:
        check("policy_version" not in runtime,"new policy on old path")
    raw,used,node,intervals = link_nodes(native,new,version,profiles)
    if new:
        check(len(intervals)==len(profiles),"range count")
        for row in intervals:
            p = profiles[row["ref_id"]]
            expect(row,**{k:p[k] for k in ("model_path","rho_min","rho_max","bounds_reason")})
    slots = read(src/"inference_slots.csv")
    for gid, g in groups.items():
        members = [r for r in slots if r["group_id"]==gid]
        models = {hosts[r["host_id"]]["gpu_model"] for r in members}
        check(len(models)==1, "heterogeneous GPU assignment")
        g["gpu_model"], = models
        check(len({r["instance_id"] for r in members})==int(g["instances"]), "instances")
        for instance in {r["instance_id"] for r in members}:
            assigned=[r for r in members if r["instance_id"]==instance]
            check(len(assigned)==int(g["cards_per_instance"]) and
                  len({r["host_id"] for r in assigned})==1, "cards per instance")
        lo,hi=span(g)
        for a,b in sorted(span(v) for v in inputs if v["group_id"]==gid):
            check(lo==a and b<=hi, "deployment time series")
            lo=b
        check(lo==hi, "incomplete time series")
        if g["ref_id"] not in profiles:
            continue
        p=profiles[g["ref_id"]]
        expect(p,gpu_model=g["gpu_model"],cards=int(g["cards_per_instance"]),
               model_path=g["model_path"],feature_sha256=digest(p["features"]))
        check(len(p["features"])==26, "L1 column count")
        if g["model_path"]=="artifact":
            check(p["features"]==cat["features"][g["features_key"]] and
                  any("F_e3c4f0af9e06961f29af2899/full_fit/model_pipeline.joblib" in file
                      for file in runtime["verified_session_sources"]), "artifact call evidence")
        else:
            check(not g["features_key"],"frozen feature key")
    if name=="empty_features":
        values = cat["features"][groups["A"]["features_key"]]
        empty = sorted(k for k,v in values.items() if v in ("",None) and
                       k!="x_hardware_precision_matched_peak_compute_tflops")
        check(len(empty)==25,"required feature gaps")
        feature,=inventory["artifact_features"]
        expect(feature,empty_required=empty,group_id="A",unexpected=[],missing_columns=[])
    cache={}
    known=[]
    count_missing=0
    for index,(r,original,q) in enumerate(zip(records,inputs,requests,strict=True),1):
        gid=original["group_id"]
        WHERE=f"{batch}/{name} {gid} {original['start']}"
        expect(r,**original)
        g=groups[gid]
        n=int(g["instances"])
        d=int(original["duration_s"])
        with localcontext() as ctx:
            ctx.prec=max(96,sum(len(original[k]) for k in original if k.startswith("rho_"))+32)
            a,b,z=(Decimal(original[k]) for k in ("rho_online_exec","rho_batch_exec","rho_exec"))
            check(all(v.is_finite() and 0<=v<=1 and (float(v)==0)==(v==0) and (float(v)==1)==(v==1)
                      for v in (a,b,z)) and a+b<=1 and abs(a+b-z)<=Decimal("1e-12")
                  and (a+b==0)==(z==0) and (a+b==1)==(z==1),"execution sum or precision")
            mode=g["pool_mode"]
            check((mode!="online_only" or not b) and (mode!="batch_only" or not a),"exclusive routing")
            if mode=="batch_only":
                basis=cat["batch_transfer"][g["deployment_id"]]
                check(isinstance(basis,str) and basis.strip() and r["transfer_basis"]==basis,"batch basis")
            cap=Decimal(n*d)/3600
            for key,v in dict(capacity_instance_h=cap,executed_instance_h=cap*z,
                              remaining_instance_h=cap*(1-z),remaining_fraction=1-z).items():
                check(Decimal(r[key])==v, "business accounting "+key)
        x=float(z)
        check(q["rho_float"]==x and q["rho_input"]==original["rho_exec"] and q["group"]==g,
              "input / request identity")
        ans=q["result"]
        for k,v in ans.items():
            if isinstance(v,(list,dict)):
                check(json.loads(r[k])==v,"request result "+k)
            else:
                check(r[k]==as_csv(v),f"response / row {k} {v!r} vs {r[k]!r}")
        expect(r,instances=n,physical_gpu_model=g["gpu_model"],model_path=g["model_path"],ref_id=g["ref_id"],
               deployment_id=g["deployment_id"],service_id=g["service_id"],pool_mode=g["pool_mode"],
               cards_per_instance=g["cards_per_instance"],model_version=version,power_rule=rule,
               transfer_validation_status="not_yet_validated")
        if new:
            expect(r,policy_version=POLICY)
        if name in missing and gid=="A":
            method,watts,key="missing",None,None
            expect(r,original_group_W=None,original_k=None,original_status="not_called",raw_request_sha256=None,
                   reference_request_sha256=None,reference_W=None,cache_key=None,feature_sha256=None)
            if new:
                expect(r,original_support_status=None,prediction_available=False,
                       prediction_method="not_available",predicted_power_ratio=None)
            check(("unregistered_frozen_ref" if name=="missing_key" else "x_hardware_gpu_model") in r["reason"],
                  "expected model rejection")
        else:
            p=profiles[g["ref_id"]]
            key=digest([rule,version,COMMIT,p["feature_sha256"],g,original["rho_exec"],x.hex()])
            expect(r,cache_key=key)
            method,watts=check_result(r,g,p,x,node,new,intervals)
        prior=cache.get(key)
        check(q["cached"] is (prior is not None),"cache source")
        if prior:
            check(prior[1]==ans,"cache response differs from first request")
        elif watts is not None:
            cache[key]=(index,ans)
        power=watts*n/1000 if watts is not None else None
        energy=power*d/3600 if power is not None else None
        expect(r,planning_method=method,planning_group_W=watts,group_gpu_kW=power,group_gpu_kWh=energy,
               status="scenario" if watts is not None else "missing")
        if watts is None:
            expect(issues[count_missing],scope=gid,start=r["start"],duration_s=d,
                   original_status=r["original_status"],reason=r["reason"])
            count_missing+=1
        else:
            expect(r,reason="")
            known.append(energy)
        TABLES["request_links"].append(dict(batch=batch,scenario=name,row=index,group_id=gid,start=r["start"],
            duration_s=d,ref_id=g["ref_id"],instances=n,cards_per_instance=g["cards_per_instance"],
            rho_exec=original["rho_exec"],rho_hex=x.hex(),cache_key=key,cached=q["cached"],
            cache_first_row=prior[0] if prior else None,method=method,original_status=r["original_status"],
            reason=r["reason"],original_reason=r["original_reason"],raw_sha256=r["raw_request_sha256"],
            left_sha256=r["left_request_sha256"],right_sha256=r["right_request_sha256"],
            applied_sha256=r.get("applied_request_sha256"),reference_sha256=r["reference_request_sha256"],
            model_version=version,computed_W=watts,computed_kW=power,computed_kWh=energy))
    WHERE=f"{batch}/{name}"
    check(used==set(raw),"unlinked Node request(s) "+str(set(raw)-used))
    check(count_missing==len(issues),"missing issues")
    hits=sum(q["cached"] for q in requests)
    expect(runtime,hits=hits,missing=count_missing,native_requests=len(raw))
    COUNT["inference_groups_intervals"]+=len(records)
    COUNT["node_requests"]+=len(raw)
    COUNT["cache_hits"]+=hits
    coverage = read(out/"method_coverage.csv")
    methods = NEW_METHODS if new else METHODS
    check(len(coverage)==len(methods)*(len(groups)+1),"coverage row count")
    totals={}
    for group in list(groups)+["__all__"]:
        rows=[r for r in records if group=="__all__" or group==r["group_id"]]
        stats=idx([r for r in coverage if r["group_id"]==group],"planning_method")
        full=sum(int(r["duration_s"])*int(r["instances"]) for r in rows)
        denom=fsum(float(r["group_gpu_kWh"]) for r in rows if r["group_gpu_kWh"])
        for method in methods:
            selected=[r for r in rows if r["planning_method"]==method]
            sec=sum(int(r["duration_s"]) for r in selected)
            total=sum(int(r["duration_s"])*int(r["instances"]) for r in selected)
            e=None if method=="missing" and selected else fsum(float(r["group_gpu_kWh"]) for r in selected)
            values=dict(rows=len(selected),seconds=sec,instance_s=total,time_share=total/full if full else None,
                   gpu_kWh=e,known_gpu_kWh_denominator=denom,gpu_energy_share=None if e is None or not denom else e/denom,
                   time_basis="instance_s" if group=="__all__" else "deployed_s")
            expect(stats[method],**values)
            TABLES["method_coverage"].append(dict(batch=batch,scenario=name,group_id=group,
                planning_method=method,**values,deployed_instance_s=full,engineering_estimate=est(method),
                missing_reason=" | ".join(sorted({r["reason"] for r in selected if r["reason"]}))))
            if group=="__all__":
                totals[method]=values
    estimate=fsum(v["gpu_kWh"] for method,v in totals.items() if est(method))
    sparse=fsum(float(r["group_gpu_kWh"]) for r in records
                if r["original_status"]==SPARSE and r["planning_method"]=="direct")
    tight(denom,fsum(known),"known running inference")
    info=dict(known_run_gpu_kWh=denom,estimated_run_gpu_kWh=estimate,
              estimated_share_known_run_gpu=estimate/denom if denom else None,
              zero_proxy_kWh=totals["zero_proxy"]["gpu_kWh"],low_proxy_kWh=totals["low_proxy"]["gpu_kWh"],
              missing_instance_s=totals["missing"]["instance_s"],deployed_instance_s=full,
              sparse_direct_kWh=sparse,inference_rows=len(records),node_requests=len(raw),cache_hits=hits,
              methods={k:v["rows"] for k,v in totals.items()})
    return records,info


def dx(t, previous, it, temp, sun, seconds):
    # Separate 5 s simulation, restricted to DX_DAY_V1 mode A and the archived fixture domain.
    qsum=[]
    psum=[]
    for _ in range(0,seconds,5):
        q=it+4+1.185*(temp-t)+.02*sun
        want=q+30150*(t-24)/180
        check(0<want<800 and abs(want-previous)<150 and 22<t<26,"thermal control outside review domain")
        cop=132*(261.15+t)/(285.15*(temp+22-t))
        qsum.append(q)
        psum.append(want/cop)
        previous=want
        t+=(q-want)*5/30150
    COUNT["thermal_5s_steps"]+=len(psum)
    return fsum(psum)*5/seconds, t, previous, fsum(qsum)*5/seconds


def ledger(events):
    totals={}
    total=sum(t for t,p in events)
    for k in PARTS:
        available=[(t,p[k]) for t,p in events if p[k] is not None]
        valid=sum(t for t,v in available)
        e=fsum(t*v for t,v in available)/3600 if available else None
        totals[k]=dict(valid_s=valid,missing_s=total-valid,known_kWh=e,
                       kWh=e if valid==total else None,kW=e*3600/total if valid==total else None)
    return totals


def review(src, out, name, batch):
    global WHERE
    WHERE=f"{batch}/{name}"
    biz=src/"business"
    m=load(biz/"manifest.json")
    cat=load(src/"site/power_catalog.json")
    site=load(src/"site/site.json")
    met=read(src/"site/weather.csv")
    meta=load(out/"run_manifest.json")
    branch=name=="mini_2h"
    sid="JP11_"+name if name in DERIVED else name
    expect(m,scenario_id=sid,timezone="Asia/Shanghai",mode="planning",schema_version="JP-annual-1.0",
           policy_version="JP-rho-1",window_s=900)
    expect(cat,model_commit=COMMIT)
    inputs={p.relative_to(src).as_posix():sha(p) for folder in (biz,src/"site") for p in folder.rglob("*") if p.is_file()}
    expect(meta,business=m,input_sha256=inputs,scope="input_and_inference_only" if branch else "single_day_chain",formal=False)
    start,end=span(m)
    def get(k):
        return read(biz/(k+".csv"))
    hosts=idx(get("hosts"),"host_id")
    groups=idx(get("inference_groups"),"group_id")
    profiles={h:cat["profiles"][r["power_profile_id"]] for h,r in hosts.items()}
    trace,info=gpu(biz,out,groups,name,batch,cat,hosts,meta)
    seconds=int((end-start).total_seconds())
    expect(meta["preflight"],hosts=len(hosts),groups=len(groups),rho_rows=len(trace),jobs=len(get("training_jobs")),
           windows=seconds//900,scenario_id=sid)
    check(start.minute==end.minute==start.second==end.second==0, "hour-aligned benchmark")
    check((end>start.replace(hour=0)+timedelta(days=1))==branch,"day boundary")
    summary=load(out/"summary.json")
    receipt=load(out/"integration.json")
    expect(receipt,scenario_id=sid,catalog_commit=COMMIT,original_sha256=inputs,effective_sha256=inputs,
           input_contract={k:m[k] for k in ("schema_version","mode","policy_version")},conversions=[],
           executed_rule=meta["inference"]["rule"],model_version=meta["inference"]["model_version"],
           original_registration=OLD,receipt_check="PASS",request_rows=len(trace),trace_rows=len(trace))
    expect(receipt,actual_policy=POLICY if batch!="legacy" else None)
    hardware=("hardware_id","gpu_model","installed_gpus","cpu_model","sockets","cooling")
    states=[r for r in get("host_states") if r["state"] in ("idle","standby","off")]
    def state_key(row):
        return row["host_id"],row["start"],row["end"]
    state_rows=read(out/"states.csv")
    for state, rec in zip(sorted(states,key=state_key),sorted(state_rows,key=state_key),strict=True):
        h=state["host_id"]
        profile=profiles[h]
        tag=state["state"]
        expect(rec,scenario_id=sid,host_id=h,start=state["start"],end=state["end"],
               state=tag,profile=hosts[h]["power_profile_id"])
        if tag=="off":
            expect(rec,kW=0,match="off",unverified="")
        else:
            gaps=[key for key in hardware if key not in profile]
            check(all(str(profile[k])==hosts[h][k] for k in hardware if k in profile),"state conflict")
            expect(rec,kW=profile[tag+"_kW"],source=profile[tag+"_source"])
            check(set(rec["unverified"].split("|"))==set(gaps) and rec["match"]=="unverified",
                  "incomplete fixture profile must stay unverified")
    result=dict(batch=batch,scenario=name,**info)
    if branch:
        check(len(trace)==4 and seconds==7200,"original cross-day assignment")
        check(summary==dict(scope="input_and_inference_only",power_rows=4,missing_rows=0,formal=False),"branch summary")
        for file in ("segments.csv","windows_15min.csv","hourly.csv","training_trace.csv","raw_site.json","raw_training.json"):
            check(not (out/file).exists(),"full chain result on branch")
        return dict(**result,status="inference_only")
    expect(summary,**{k:info[k] for k in ("estimated_run_gpu_kWh","estimated_share_known_run_gpu",
                                          "zero_proxy_kWh","low_proxy_kWh")})
    expect(site,site_id=m["site_id"],shared_profile="demo32",thermal_id="DX_DAY_V1",control_mode="A",
           eta_IT=0.95,eta_nonIT=0.98,it_heat_fraction=1,conditioned_zones=1,aux_kW=4)
    if name=="weather_gap":
        w,= [r for r in met if span(r)[0].hour==8]
        expect(w,T_out_C=14.99,duration_s=3600)
    train=read(out/"training_trace.csv")
    raw_train=load(out/"raw_training.json")
    jobs=get("training_jobs")
    if jobs:
        expect(raw_train,status="scenario",exit_code=0)
        expect(raw_train["reply"],warning_codes=["UNASSIGNED_INVENTORY"])
        j,=jobs
        expect(j,job_id="J001",allocated_gpus=16)
        job_a,job_b=span(j)
        check(job_a.time().isoformat()=="11:50:00" and job_b.time().isoformat()=="12:10:00", "J001 timing")
        expect(raw_train["reply"]["summary"],scenario_inventory_kWh=None,expected_node_s=4800,known_node_s=4800,
               unassigned_node_s=seconds*4-4800)
        warning,=[x for x in load(out/"issues.json") if x["code"]=="UNASSIGNED_INVENTORY"]
        expect(warning,scope=sid,resolution="non-job periods use explicit host_states.csv")
        original_hosts=idx(raw_train["hosts"],"host")
        request_job,=raw_train["request"]["jobs"]
        expect(request_job,job="J001",configuration="SD-04",start_s=42600,end_s=43800,gpu_mode="F",cpu_mode="C1")
        expect(raw_train["request"],platform="Kestrel_EPYC9554x2_H100x4",inventory=["T1","T2","T3","T4"])
    else:
        expect(raw_train,status="not_called_empty")
        check(not train,"training rows on empty day")
    infslots=get("inference_slots")
    slots=get("training_slots")
    cards=get("card_states")
    states=get("host_states")
    edges={start+timedelta(seconds=i) for i in range(0,int((end-start).total_seconds())+1,900)}
    for r in [*states,*jobs,*slots,*cards,*trace,*groups.values(),*met]:
        edges.update(span(r))
    edges=sorted(edges)
    check(edges[0]==start and edges[-1]==end,"bounds")
    t,prev=site["initial"]["T_C"],site["initial"]["Q_prev_kW"]
    seg=[]
    train_rows=0
    standby=0
    idle_by_host=Counter()
    segments=read(out/"segments.csv")
    for a,b,row,raw in zip(edges[:-1],edges[1:],segments,load(out/"raw_site.json"),strict=True):
        WHERE=f"{batch}/{name} {a.isoformat()}"
        dt=int((b-a).total_seconds())
        check(dt%5==0,"unaligned thermal substeps")
        expect(row,scenario_id=sid,site_id=m["site_id"],start=a.isoformat(),end=b.isoformat(),duration_s=dt,
               installed_hosts=len(hosts))
        hs={h:v["state"] for h,v in idx(active(states,a),"host_id").items()}
        check(hs.keys()==hosts.keys(),"inventory coverage")
        ing={h for h,x in hs.items() if x=="inference"}
        trg={h for h,x in hs.items() if x=="training"}
        for h,state in hs.items():
            check(state in ("training","inference","standby","idle","off"),"unknown inventory state")
            if state in ("standby","idle"):
                val=profiles[h][state+"_kW"]
                source=profiles[h][state+"_source"]
                check(type(val) in (int,float) and isfinite(val) and val>0 and
                      isinstance(source,str) and source.strip(),"state value")
                idle_by_host[h]+=val*dt/3600
                if state=="standby":
                    check(h=="I2" and val==0.17 and name=="unloaded","unexpected standby")
                    standby+=dt
        runs=active(trace,a)
        mapped={r["group_id"] for r in runs}
        needed=[r for r in infslots if r["group_id"] in mapped]
        check({r["host_id"] for r in needed}==ing,"inference inventory")
        for g in mapped:
            n=Counter(r["instance_id"] for r in needed if r["group_id"]==g)
            check(len(n)==int(groups[g]["instances"]) and set(n.values())=={int(groups[g]["cards_per_instance"])},
                  "inference assignment")
        training=active(slots,a)
        extras=active(cards,a)
        covered=Counter((r["host_id"],int(r["slot"])) for r in needed+training+extras)
        check(covered==Counter((h,j) for h in ing|trg for j in range(int(hosts[h]["installed_gpus"]))),"slot coverage")
        check({r["host_id"] for r in training}==trg,"training inventory")
        trained=idx(active(train,a),"host_id")
        check(trained.keys()==trg,"training records")
        train_rows+=len(trained)
        rp=0
        g_sum=cp_sum=0
        for h,r in trained.items():
            p=profiles[h]
            x=cat["profiles"][p["borrow_profile"]]["R_W"] if "borrow_profile" in p else p["Rp_W"]
            rp+=x
            check(("borrow_profile" in p)==(name=="borrowed") and ("Rp_W" in p)==(name!="borrowed"),
                  "exclusive replacement")
            check(x==250,"fixture replacement")
            original=original_hosts[h]
            expect(original,case_id=sid,job="J001",configuration="SD-04",start_s=42600,end_s=43800,
                   state="active",active_cards=4,active_slots="0|1|2|3",gpu_branch="F",cpu_branch="C1",Rp_W=x)
            gw,cw=float(original["G_W"]),float(original["Cp_W"])
            check(gw>0 and cw>0,"nonpositive train component")
            g_sum+=gw
            cp_sum+=cw
            expect(original,K_W=gw+cw,N_W=gw+cw+x)
            expect(request_job["scenario"],model="M0",Rp_W=x)
            expect(raw_train["resolved_Rp"][h],Rp_W=x,borrow_profile=p.get("borrow_profile",""))
            expect(r,scenario_id=sid,site_id=m["site_id"],start=a.isoformat(),end=b.isoformat(),duration_s=dt,
                   job_id=j["job_id"],submit=j["submit"],job_start=j["start"],job_end=j["end"],
                   age_s=(a-job_a).total_seconds(),allocated_gpus=16,active_gpus=4,active_slots="0|1|2|3",
                   active_train_host_s=dt,active_train_gpu_s=4*dt,configuration="SD-04",gpu_mode="F",cpu_mode="C1",
                   residual_mode="replace_Rp",borrow_profile=p.get("borrow_profile",""),rp_grade=p["rp_grade"],
                   G_W=gw,Cp_W=cw,Rp_W=x,N_W=gw+cw+x,host_kWh=(gw+cw+x)*dt/3600000,
                   train_gpu_kWh=gw*dt/3600000,train_cp_kWh=cw*dt/3600000,train_rp_kWh=x*dt/3600000)
        n=len(trg)
        known=fsum(float(r["group_gpu_kW"]) for r in runs if r["group_gpu_kW"])
        v=dict(infer_gpu=known if all(r["group_gpu_kW"] for r in runs) else None,
               infer_cpu=fsum(profiles[h]["C_W"] for h in ing)/1000,
               infer_residual=fsum(profiles[h]["R_W"] for h in ing)/1000,
               idle=fsum(profiles[h][s+"_kW"] for h,s in hs.items() if s in ("standby","idle")),
               nonrun_gpu=fsum(cat["card_profiles"][r["power_key"]]["W"] for r in extras)/1000,
               train_gpu=g_sum/1000,train_cp=cp_sum/1000,train_rp=rp/1000)
        v["server"]=None if None in v.values() else fsum(v.values())
        items=raw["external"]["trace"]["items"]
        expect(raw["external"]["trace"]["profile"],id="demo32",blocks=(len(hosts)+31)//32,hosts=len(hosts))
        check({item["group"] for item in items}=={"network","storage","rack_it"},"shared components")
        v["shared"]=fsum(item["count"]*(item["unit_W"]+item["extra_optics_W"]) for item in items)/1000
        tight(v["shared"],((len(hosts)+31)//32)*2.85866,"demo32")
        v["it"]=None if v["server"] is None else v["server"]+v["shared"]
        v["other_aux"]=site["aux_kW"]
        expect(row,active_train_host_s=n*dt,active_train_gpu_s=n*dt*4,known_group_gpu_kW=known,
               inference_hosts=len(ing),nonrun_cards=len(extras),off_hosts=list(hs.values()).count("off"),
               idle_hosts=sum(value in ("idle","standby") for value in hs.values()),T_start_C=t,Q_prev_start_kWth=prev)
        if name=="unloaded":
            check(len(ing)==(2 if a.hour==11 else 1) and len(extras)==3 and
                  mapped==({"A","B","D"} if a.hour==11 else {"A","B"}), "unload and host deduplication")
        expect(raw,start=a.isoformat(),end=b.isoformat())
        expect(raw["external_input"],hosts=len(hosts),server_kW=v["server"],boundary="AC_input",
               series=sid,start=a.isoformat(),duration_s=dt,site=m["site_id"])
        expect(raw["external"],it_kW=v["it"],shared_kW=v["shared"])
        w,=active(met,a)
        temp,sun=float(w["T_out_C"]),float(w["solar_W_m2"])
        expect(row,T_out_C=temp,solar_W_m2=sun,weather_source=w["source"])
        if t is None:
            status="THERMAL_STATE_UNKNOWN"
        elif not 15<=temp<=45:
            status="WEATHER_DOMAIN"
        elif v["it"] is None:
            status="IT_MISSING"
        else:
            status="within_domain"
        if status=="within_domain":
            cool,t,prev,q=dx(t,prev,v["it"],temp,sun,dt)
            center=v["it"]/site["eta_IT"]+(cool+v["other_aux"])/site["eta_nonIT"]
            loss=center-v["it"]-cool-v["other_aux"]
            expect(raw["cooling"],T1_C=t,P_cool_kW=cool,Q_load_kW=q,valid_s=dt,complete=True,in_band=True)
            expect(raw["cooling"]["next_state"],T_C=t,Q_prev_kW=prev)
        else:
            check(raw["cooling"] is None,"continued thermal simulation after interruption")
            cool=t=prev=center=loss=None
        v.update(cooling=cool,center=center,supply_loss=loss)
        expect(raw,thermal_status=status)
        expect(raw["auxiliary"],other_aux_kW=v["other_aux"],mode="fixed")
        expect(raw["psd_input"],it_kW=v["it"],cooling_kW=cool,other_aux_kW=v["other_aux"],
               eta_IT=site["eta_IT"],eta_nonIT=site["eta_nonIT"])
        expect(raw["psd"],center_kW=center,supply_loss_kW=loss)
        expect(row,T_end_C=t,Q_prev_end_kWth=prev,thermal_status=status,
               temperature_in_band=True if t is not None else None,
               **{k+"_kW":value for k,value in v.items()})
        for k in ("cooling","center","supply_loss"):
            expect(row,**{k+"_valid_s":dt if v[k] is not None else 0,
                          "known_"+k+"_kWh":v[k]*dt/3600 if v[k] is not None else None})
        seg.append((a,b,v,n,status))

    check(train_rows==len(train),"trace duplicates")
    COUNT["segments"]+=len(seg)
    COUNT["training_host_rows"]+=len(train)
    WHERE=f"{batch}/{name}"
    def integrate(lo,hi):
        hits=[]
        host=0
        flags=[]
        for left,right,p,n,flag in seg:
            overlap=(min(hi,right)-max(lo,left)).total_seconds()
            if overlap<=0:
                continue
            hits.append((overlap,p))
            host+=overlap*n
            if flag not in flags:
                flags.append(flag)
        check(sum(w for w,p in hits)==(hi-lo).total_seconds(),"full time cover")
        return ledger(hits),host,"|".join(flags)
    full,host,_=integrate(start,end)
    for k,r in full.items():
        expect(summary["coverage"][k],**r)
        expect(summary,**{k+"_kWh":r["kWh"]})
        TABLES["layer_coverage"].append(dict(batch=batch,scenario=name,component=k,**r))
    c=full["center"]
    complete=c["missing_s"]==0
    expect(summary,scenario_id=sid,site_id=m["site_id"],duration_s=(end-start).total_seconds(),
           valid_s=c["valid_s"],missing_s=c["missing_s"],known_center_kWh=c["known_kWh"],
           status="scenario" if complete else "partial",formal=False,thermal_segments=len(seg),
           pue=c["kWh"]/full["it"]["kWh"] if complete else None,
           active_train_host_h=host/3600,active_train_gpu_h=host/900)
    expect(summary,start=m["start"],end=m["end"],window_count=seconds//900,hour_count=seconds//3600,
           source_resolution=m["resolution_note"],source=m["source"])
    if complete:
        expect(summary["next_state"],T_C=t,Q_prev_kW=prev)
    else:
        expect(summary,next_state=None)
    for width,file,suffix,ties in [(900,"windows_15min","15min","peak_starts"),
                                    (3600,"hourly","hour","hour_peak_starts")]:
        rows=read(out/(file+".csv"))
        COUNT[file]+=len(rows)
        check(len(rows)*width==(end-start).total_seconds(),"bucket count")
        series=[]
        for i,r in enumerate(rows):
            lo=start+timedelta(seconds=i*width)
            hi=lo+timedelta(seconds=width)
            expected,n,flags=integrate(lo,hi)
            x=expected["center"]
            expect(r,start=lo.isoformat(),bucket_start=lo.isoformat(),duration_s=width,
                   full_bucket=True,scenario_id=sid,site_id=m["site_id"],active_train_host_s=n,
                   active_train_gpu_s=4*n,valid_s=x["valid_s"],missing_s=x["missing_s"],
                   thermal_status=flags,status="scenario" if x["kW"] is not None else "partial")
            for key,e in expected.items():
                expect(r,**{key+"_"+unit:e[unit] for unit in ["kW","kWh","valid_s","missing_s"]},
                       **{"known_"+key+"_kWh":e["known_kWh"]})
            expect(r,source_resolution=m["resolution_note"],formal=False,
                   temperature_in_band=True if x["kWh"] is not None else None)
            head,tail=[v for v in segments if span(v)[0]==lo],[v for v in segments if span(v)[1]==hi]
            for key in ("T_start_C","Q_prev_start_kWth","T_end_C","Q_prev_end_kWth"):
                expect(r,**{key:number((head if "start" in key else tail)[0][key])})
            if x["kW"] is not None:
                series.append((lo.isoformat(),x["kW"]))
        peak=max((v for _,v in series),default=None)
        times=[stamp for stamp,v in series if peak-v<=1e-8]
        k="max_"+suffix+"_kW"
        expect(summary,**{k:peak if complete else None,ties:times if complete else [],
                           "known_"+k:peak,"known_"+ties:times})
        if width==900:
            expect(summary,load_factor=c["kW"]/peak if complete else None)
    if jobs:
        check(host==4800 and [float(r["active_train_host_s"]) for r in read(out/"windows_15min.csv")
                              if int(r["active_train_host_s"])]==[2400,2400], "training seconds in two windows")
        expect(raw_train["reply"]["summary"],G_kWh=full["train_gpu"]["kWh"],Cp_kWh=full["train_cp"]["kWh"],
               scenario_plan_kWh=fsum(full[k]["kWh"] for k in ("train_gpu","train_cp","train_rp")))
    if name=="unloaded":
        check(standby==3600,"standby time")
        tight(idle_by_host["I2"],.17,"standby kWh")
    if name=="mixed":
        check(len(hosts)==6 and len(trace)==48 and len(seg)==98 and seconds==86400,"mixed dimensions")
        tight(idle_by_host["T1"],3.55,"T1 idle kWh")
    if name in ("artifact","within_day"):
        check(start.hour==11 and end.hour==13 and seconds==7200 and len(seg)==10,"two hours")
    if name=="weather_gap":
        expect(summary,valid_s=28800,missing_s=57600)
    elif name in ("missing_key","empty_features") or (name=="p0015_full" and batch=="legacy"):
        expect(summary,valid_s=0,missing_s=seconds)
        check(info["missing_instance_s"]==seconds*2 and info["known_run_gpu_kWh"]>0,"A missing / D retained")
    else:
        expect(summary,valid_s=seconds,missing_s=0)
        check(info["missing_instance_s"]==0,"unexpected missing instances")
    result.update({k:v for k,v in summary.items() if k not in ("coverage","scenario_id","site_id","source_resolution")})
    result.update(idle_kWh_by_host=dict(idle_by_host),standby_s=standby)
    return result


def compare_file(left, right, rel, label, name):
    a,b=left/rel,right/rel
    ha,hb=sha(a),sha(b)
    same=ha==hb
    row=dict(comparison=label,scenario=name,file=rel,sha256_left=ha,sha256_right=hb,
             byte_identical=same,excluded_metadata=[],mismatches=0,max_abs_diff=0,
             max_key="all equal",first_difference=None)
    TABLES["repeat" if label=="new_A_vs_new_B" else "archive"].append(row)
    if same:
        return
    def compare(x,y,at):
        if type(x) is type(y) and isinstance(x,(dict,list)):
            if isinstance(x,list):
                x,y=dict(enumerate(x)),dict(enumerate(y))
            for k in sorted(x.keys()|y.keys()):
                compare(x.get(k,object()),y.get(k,object()),f"{at}/{k}")
            return
        if type(x) is type(y) and x==y:
            return
        row["mismatches"]+=1
        if row["first_difference"] is None:
            row["first_difference"]=at
            row["max_key"]="no numeric differences"
        try:
            delta=abs(float(x)-float(y))
        except (ValueError,TypeError):
            return
        if isfinite(delta) and delta>row["max_abs_diff"]:
            row["max_abs_diff"],row["max_key"]=delta,at
    if a.suffix==".json":
        x,y=load(a),load(b)
        if rel=="integration.json":
            for value in (x,y):
                value.pop("process_id")
            row["excluded_metadata"].append("process_id")
        if rel in ("raw_inference/runtime.json","run_manifest.json") and label=="archive_vs_legacy":
            u,v=(x["inference"],y["inference"]) if rel=="run_manifest.json" else (x,y)
            if u["interpreter"]!=v["interpreter"]:
                for value in (u,v):
                    value.pop("interpreter")
                row["excluded_metadata"].append("interpreter")
            # J may have loaded the artifact path earlier in its shared session.
            su,sv=u["verified_session_sources"],v["verified_session_sources"]
            for key in sorted(su.keys() ^ sv.keys()):
                if "F_e3c4f0af9e06961f29af2899/" in key and name!="artifact":
                    row["excluded_metadata"].append("session only: "+key)
                    su.pop(key,None)
                    sv.pop(key,None)
        if rel=="raw_training.json" and label=="archive_vs_legacy" and x.get("entry")!=y.get("entry"):
            for value in (x,y):
                value.pop("entry")
            row["excluded_metadata"].append("training entry path")
        compare(x,y,"")
    elif a.suffix==".jsonl":
        compare(lines(a),lines(b),"record_index")
    elif a.suffix==".csv":
        compare(read(a),read(b),"row_index")
    if not row["mismatches"] and not row["excluded_metadata"]:
        row.update(mismatches=1,first_difference="byte format",max_key="no numeric differences")


def repeat(runs,base):
    global WHERE
    seen_processes=set()
    for batch in BATCHES:
        entries=read(runs/batch/"runs.csv")
        check(len(entries)==len(CASES) and set(v["name"] for v in entries)==set(CASES),"batch case inventory")
        pids={int(v["process_id"]) for v in entries}
        check(len(pids)==1 and not pids & seen_processes,"batch processes")
        seen_processes.update(pids)
        for entry in entries:
            dst=runs/batch/entry["name"]
            check(load(dst/"integration.json")["process_id"]==int(entry["process_id"]),"batch PID")
            metrics=load(dst/"summary.json")
            expect(entry,status=metrics.get("status","branch"),error="")
            for key in ("valid_s","missing_s","known_center_kWh","it_kWh","center_kWh","pue",
                        "max_15min_kW","max_hour_kW","load_factor"):
                expect(entry,**{key:metrics.get(key)})
    left,right=runs/"new_A",runs/"new_B"
    a,b=read(left/"runs.csv"),read(right/"runs.csv")
    check(len(a)==len(b)==len(CASES),"runs table length")
    for entry in (a,b):
        check(set(r["name"] for r in entry)==set(CASES),"batch scenario set")
        for r in entry:
            r.pop("elapsed_s")
            r.pop("process_id")
    mismatches=sum(a1!=b1 for a1,b1 in zip(a,b,strict=True))
    TABLES["repeat"].append(dict(comparison="new_A_vs_new_B",scenario="__batch__",file="runs.csv",
         sha256_left=sha(left/"runs.csv"),sha256_right=sha(right/"runs.csv"),
         byte_identical=sha(left/"runs.csv")==sha(right/"runs.csv"),
         excluded_metadata=["elapsed_s","process_id"],mismatches=mismatches,max_abs_diff=0 if not mismatches else None,
         max_key="all equal" if not mismatches else "see runs.csv",
         first_difference=next((a1["name"] for a1,b1 in zip(a,b) if a1!=b1),None)))
    for name in CASES:
        WHERE="repeat / "+name
        def files(folder):
            return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        a,b=runs/"new_A"/name,runs/"new_B"/name
        check(files(a)==files(b) and "integration.json" in files(a),"replicate inventory")
        check(load(a/"integration.json")["process_id"]!=load(b/"integration.json")["process_id"],
              "independent batch process IDs")
        for rel in sorted(files(a)):
            compare_file(a,b,rel,"new_A_vs_new_B",name)
        if name in ORIGINAL:
            legacy=runs/"legacy"/name
            archived=base/"batch_A"/name
            check(files(archived)==files(legacy)-{"integration.json","states.csv"},"archive inventory")
            for rel in sorted(files(archived)):
                compare_file(archived,legacy,rel,"archive_vs_legacy",name)
    for table in ("repeat","archive"):
        bad=[r for r in TABLES[table] if r["mismatches"]]
        check(not bad,str(len(bad))+" differences in "+table+" "+str(bad[:1]))


def cross_case(runs,name,old,new):
    global WHERE
    WHERE="cross / "+name
    left,right=runs/"legacy"/name,runs/"new_A"/name
    before,after=load(left/"run_manifest.json"),load(right/"run_manifest.json")
    for key in ("business","preflight","input_sha256","model_paths","catalog_commit","scope","site","inventory"):
        check(before.get(key)==after.get(key),"cross-version inputs "+key)
    changes=Counter()
    estimated_switch=[]
    estimated_value=[]
    for a,b in zip(read(left/"inference_trace.csv"),read(right/"inference_trace.csv"),strict=True):
        cols=("start duration_s rho_online_exec rho_batch_exec rho_exec instances cards_per_instance "
              "model_path ref_id group_id deployment_id pool_mode feature_sha256 capacity_instance_h "
              "executed_instance_h remaining_instance_h remaining_fraction").split()
        fields={k:a[k] for k in cols}
        expect(b,**fields)
        if a["cache_key"] or b["cache_key"]:
            check(a["cache_key"]!=b["cache_key"],"cross-version cache collision")
        ma,mb=a["planning_method"],b["planning_method"]
        status=a["original_status"]
        if status!="not_called":
            expect(b,original_support_status=status)
        expect(b,original_status=status)
        valid_reference=name=="p0015_full" and a["group_id"]=="A"
        expected={"reference":"reference_anchor","high_interpolation":HIGH,
                  "gap_interpolation":"direct"}.get(ma,ma)
        expect(b,planning_method="reference_anchor" if valid_reference else expected)
        if ma!="missing" or valid_reference:
            tight(a["reference_W"],b["reference_W"],"same L1")
        if ma not in ("gap_interpolation","missing"):
            tight(a["planning_group_W"],b["planning_group_W"],"W outside gap")
        if ma=="gap_interpolation":
            check(status==SPARSE and mb=="direct","sparse retained")
        wa,wb=number(a["planning_group_W"]),number(b["planning_group_W"])
        ea,eb=number(a["group_gpu_kWh"]),number(b["group_gpu_kWh"])
        # Hold old W fixed for the method effect. Add the remaining value effect on the new method set.
        switch=value=None
        if ea is not None and eb is not None:
            switch=(int(est(mb))-int(est(ma)))*ea
            value=int(est(mb))*(eb-ea)
            estimated_switch.append(switch)
            estimated_value.append(value)
        changes[ma+" -> "+mb]+=1
        row=dict(scenario=name,**fields,old_method=ma,new_method=mb,old_status=a["status"],new_status=b["status"],
            old_original_status=status,new_original_status=b["original_support_status"],
            old_original_reason=a["original_reason"],new_original_reason=b["original_reason"],
            old_reason=a["reason"],new_reason=b["reason"],old_group_W=wa,new_group_W=wb,delta_group_W=diff(wa,wb),
            old_group_kW=number(a["group_gpu_kW"]),new_group_kW=number(b["group_gpu_kW"]),
            delta_group_kW=diff(number(a["group_gpu_kW"]),number(b["group_gpu_kW"])),
            old_group_kWh=ea,new_group_kWh=eb,delta_group_kWh=diff(ea,eb),
            old_estimated=est(ma),new_estimated=est(mb),classification_effect_kWh=switch,estimate_value_effect_kWh=value,
            old_k=None if wa is None else wa/float(a["reference_W"]),new_k=number(b["predicted_power_ratio"]),
            sparse_direct_kWh=eb if status==SPARSE and mb=="direct" else None,
            old_reference_W=number(a["reference_W"]),new_reference_W=number(b["reference_W"]),
            applied_rho=b.get("applied_rho"),new_prediction_method=b["prediction_method"],
            old_raw_request=a["raw_request_sha256"],new_raw_request=b["raw_request_sha256"],
            new_applied_request=b.get("applied_request_sha256"))
        TABLES["inference_changes"].append(row)
    same_support=old["missing_instance_s"]==new["missing_instance_s"]
    if same_support:
        tight(fsum(estimated_switch)+fsum(estimated_value),new["estimated_run_gpu_kWh"]-old["estimated_run_gpu_kWh"],
              "estimated change decomposition")
    comparison=dict(scenario=name,transitions=dict(changes),same_support=same_support,
                    classification_effect_kWh=fsum(estimated_switch) if same_support else None,
                    estimate_value_effect_kWh=fsum(estimated_value) if same_support else None)
    for k in ["known_run_gpu_kWh","estimated_run_gpu_kWh","estimated_share_known_run_gpu","missing_instance_s",
              "sparse_direct_kWh"]+([] if name=="mini_2h" else
              [p+"_kWh" for p in PARTS]+["known_center_kWh","max_15min_kW","max_hour_kW","load_factor","pue"]):
        comparison["old_"+k]=old[k]
        comparison["new_"+k]=new[k]
        comparable=(same_support or k not in ["known_run_gpu_kWh","estimated_run_gpu_kWh",
                     "estimated_share_known_run_gpu","sparse_direct_kWh","known_center_kWh"])
        comparison["delta_"+k]=diff(old[k],new[k]) if comparable else None
    TABLES["scenario_changes"].append(comparison)
    if name=="mini_2h":
        return comparison
    for f in ("training_trace.csv","raw_training.json"):
        check(sha(left/f)==sha(right/f),"training trajectory "+f)
    for file in ("segments","windows_15min","hourly"):
        for a,b in zip(read(left/(file+".csv")),read(right/(file+".csv")),strict=True):
            WHERE=f"cross / {name} / {file} / {a['start']}"
            keys="site_id start duration_s active_train_host_s active_train_gpu_s".split()
            if file=="segments":
                keys+="end installed_hosts inference_hosts nonrun_cards idle_hosts off_hosts T_out_C solar_W_m2 weather_source".split()
            else:
                keys+=["bucket_start","full_bucket","source_resolution"]
            fields={k:a[k] for k in keys}
            expect(b,**fields)
            row=dict(scenario=name,**fields)
            for k in PARTS:
                col=k+"_kW"
                x,y=number(a[col]),number(b[col])
                if k in UNCHANGED:
                    check(a[col]==b[col],"changed "+col)
                if same_support:
                    check((x is None)==(y is None),"changed coverage "+col)
                delta=diff(x,y)
                row["old_"+col],row["new_"+col],row["delta_"+col]=x,y,delta
                if k in ("infer_gpu","server","it","cooling","supply_loss","center"):
                    row["delta_"+k+"_kWh"]=delta*int(a["duration_s"])/3600 if delta is not None else None
            for k in ("server","it"):
                tight(row["delta_"+k+"_kW"],row["delta_infer_gpu_kW"],"delta "+k)
            if row["delta_center_kW"] is not None:
                tight(row["delta_center_kW"],fsum(row["delta_"+k+"_kW"] for k in ("it","cooling","supply_loss")),
                      "delta center")
            row.update(old_center_valid_s=a["center_valid_s"],new_center_valid_s=b["center_valid_s"],
                       old_thermal_status=a["thermal_status"],new_thermal_status=b["thermal_status"])
            TABLES[file+"_changes"].append(row)
    return comparison


def benchmarks(base,runs,results):
    global WHERE
    WHERE="G / acceptance"
    ref=load(base/"joint/acceptance.json")
    expect(ref,status="PASS",model_version=NEW,policy_version=POLICY)
    for fixture in ref["fixtures"]:
        name=fixture["scenario"]
        for label,batch in (("old","legacy"),("new","new_A"),("new","new_B")):
            result=results[batch][name]
            p=runs/batch/name
            expect(load(p/"run_manifest.json"),input_sha256=fixture["execution_inputs_verified"])
            expect(result,window_count=fixture["window_count"],thermal_segments=fixture["segments"],
                   duration_s=fixture["duration_s"])
            if label=="old":
                for file,h in fixture["archived_tables_exact"].items():
                    check(sha(p/file)==h,"G archive "+file)
            for metric,values in fixture["metrics"].items():
                target=values[label]
                actual=result[metric]
                tight(actual,target,name+" "+metric)
                TABLES["benchmarks"].append(dict(batch=batch,scenario=name,field=metric,
                    reference_source="joint/acceptance.json",expected=target,actual=actual,
                    abs_diff=abs(actual-target)))
    probes=read(base/"joint/probes.csv")
    index={(v["ref_id"],Decimal(v["rho"])):v for v in probes}
    check(len(index)==len(probes)==38,"probe set")
    for label,batch in (("old","legacy"),("new","new_A"),("new","new_B")):
        WHERE=batch+" / mixed / probes"
        anchors=[]
        rows=read(runs/batch/"mixed/inference_trace.csv")
        for row in rows:
            point=index[row["ref_id"],Decimal(row["rho_exec"])]
            expect(row,planning_method=point[label+"_method"],original_status=point["original_support_status"],
                   instances=point["instances"])
            watts=float(point[label+"_group_W"])
            tight(row["planning_group_W"],watts,"probe W")
            tight(row["reference_W"],point["reference_W"],"probe reference")
            if label=="new":
                expect(row,applied_request_sha256=point["node_request_sha256"])
                tight(row["predicted_power_ratio"],point["predicted_power_ratio"],"probe k")
            energy=watts*int(row["instances"])*int(row["duration_s"])/3600000
            tight(row["group_gpu_kWh"],energy,"probe energy")
            anchors.append((energy,point[label+"_method"]))
            TABLES["mixed_probe_links"].append(dict(batch=batch,group_id=row["group_id"],start=row["start"],
                duration_s=row["duration_s"],rho_exec=row["rho_exec"],instances=row["instances"],
                ref_id=row["ref_id"],method=row["planning_method"],probe_W=watts,expected_kWh=energy,
                actual_kWh=row["group_gpu_kWh"],abs_diff=abs(energy-float(row["group_gpu_kWh"]))))
        result=results[batch]["mixed"]
        total=fsum(v for v,m in anchors)
        estimated=fsum(v for v,m in anchors if est(m))
        for field,target in (("infer_gpu_kWh",total),("estimated_run_gpu_kWh",estimated),
                             ("estimated_share_known_run_gpu",estimated/total)):
            actual=result[field]
            tight(actual,target,"mixed benchmark "+field)
            TABLES["benchmarks"].append(dict(batch=batch,scenario="mixed",field=field,
                reference_source="joint/probes.csv × 48 loads",expected=target,
                actual=actual,abs_diff=abs(actual-target)))
        if label=="new":
            expect(result,methods={"direct":29,"reference_anchor":3,"zero_proxy":4,"low_proxy":6,HIGH:6,"missing":0})
        else:
            check(result["methods"]["gap_interpolation"]==6,"old sparse interpolation count")


def invariants(runs,cases,results):
    global WHERE
    WHERE="derived inputs"
    for name in DERIVED:
        full=name=="p0015_full"
        parent="mixed" if full else "no_job_off"
        left,right=cases/parent,cases/name
        for sub in ("business","site"):
            for file in (left/sub).iterdir():
                if file.name in ("manifest.json","inference_groups.csv","inference_load.csv","power_catalog.json"):
                    continue
                check(sha(file)==sha(right/sub/file.name),"changed input "+file.name)
        original,revised=(load(p/"site/power_catalog.json") for p in (left,right))
        if name=="batch_only":
            revised.pop("batch_transfer")
        check(original==revised,"changed catalogue")
        for a,b in zip(*(read(p/"business/inference_groups.csv") for p in (left,right)),strict=True):
            changed={k for k in a if a[k]!=b[k]}
            if full:
                if a["group_id"]=="A":
                    expect(b,ref_id="P0015",instances=2,cards_per_instance=4,model_path="frozen")
                    check(changed<={"ref_id","deployment_id","service_id"},"P0015 group change")
                else:
                    check(not changed,"D retained")
            else:
                expect(b,pool_mode=name)
                check(changed<={"pool_mode","deployment_id"},"unexpected routing change")
                if name=="batch_only":
                    check(a["deployment_id"]!=b["deployment_id"],"independent batch deployment")
        for a,b in zip(*(read(p/"business/inference_load.csv") for p in (left,right)),strict=True):
            expect(b,start=a["start"],duration_s=a["duration_s"],group_id=a["group_id"])
            if full:
                if a["group_id"]=="A":
                    expect(b,rho_online_exec=1,rho_batch_exec=0,rho_exec=1)
                else:
                    check(a==b,"D load retained")
            else:
                expect(b,rho_exec=a["rho_exec"])
    for batch,result in results.items():
        WHERE=batch+" / same version"
        off,idle=result["no_job_off"],result["no_job_idle"]
        tight(idle["it_kWh"]-off["it_kWh"],28.8,"idle contribution")
        tight(idle["idle_kWh"],28.8,"idle")
        tight(off["idle_kWh"],0,"off")
        tight(idle["center_kWh"]-off["center_kWh"],28.8+fsum(idle[k]-off[k] for k in
              ("cooling_kWh","supply_loss_kWh")), "facility change")
        check(idle["active_train_host_h"]==off["active_train_host_h"]==0,"no jobs")
        for name,parent in (("online_only","no_job_off"),("batch_only","no_job_off"),
                            ("no_job_idle","no_job_off"),("weather_gap","mixed"),("borrowed","within_day")):
            left,right=runs/batch/parent,runs/batch/name
            identical=[p+"_kW" for p in PARTS]
            if name=="weather_gap":
                identical=[p+"_kW" for p in PARTS if p not in ("cooling","supply_loss","center")]
            if name=="no_job_idle":
                identical=["infer_gpu_kW","infer_cpu_kW","infer_residual_kW","shared_kW","other_aux_kW"]
            for file in ("segments.csv","windows_15min.csv","hourly.csv"):
                for a,b in zip(read(left/file),read(right/file),strict=True):
                    expect(b,**{k:a[k] for k in ["start","duration_s"]+identical})
            for k in identical:
                tight(result[parent][k+"h"],result[name][k+"h"],"same physical trajectory "+k)
            TABLES["controls"].append(dict(batch=batch,parent=parent,scenario=name,matched_fields=identical,
                delta_it_kWh=diff(result[parent]["it_kWh"],result[name]["it_kWh"]),
                delta_center_kWh=diff(result[parent]["center_kWh"],result[name]["center_kWh"]),
                delta_cooling_kWh=diff(result[parent]["cooling_kWh"],result[name]["cooling_kWh"]),
                delta_supply_loss_kWh=diff(result[parent]["supply_loss_kWh"],result[name]["supply_loss_kWh"])))
        records=read(runs/batch/"equal_execution/inference_trace.csv")
        for gid in ("A","D"):
            a,b=[v for v in records if v["group_id"]==gid]
            expect(a,rho_online_exec=.03,rho_batch_exec=.20,rho_exec=.23)
            expect(b,rho_online_exec=.16,rho_batch_exec=.07,rho_exec=.23)
            expect(b,**{k:a[k] for k in ("planning_group_W","group_gpu_kW","group_gpu_kWh",
                                          "raw_request_sha256","cache_key","planning_method")})
        new=read(runs/batch/"p0015_full/inference_trace.csv")
        for row,original in zip(new,read(runs/batch/"mixed/inference_trace.csv"),strict=True):
            if row["group_id"]=="A":
                expect(row,planning_method="missing" if batch=="legacy" else "reference_anchor")
                if batch!="legacy":
                    tight(row["group_gpu_kW"],2*float(row["reference_W"])/1000,"P0015 group")
            else:
                check(row==original,"D unchanged P0015")
        check(result["p0015_full"]["duration_s"]==86400,"P0015 day")


def audit(runs,cases,base):
    global WHERE
    TABLES.clear()
    MAX.clear()
    MAX_KEY.clear()
    COUNT.clear()
    results={}
    issues=[]
    checks=[]
    def step(label,func,*args):
        global WHERE
        WHERE=label
        try:
            value=func(*args)
            checks.append(dict(check=label,status="PASS"))
            return value
        except Exception as exc:
            status="BLOCKED" if isinstance(exc,FileNotFoundError) else "FAIL"
            issue=dict(check=label,where=WHERE,status=status,reason=str(exc),detail=traceback.format_exc())
            issues.append(issue)
            checks.append(issue)
    for batch in BATCHES:
        result=results[batch]={}
        for name in CASES:
            value=step(batch+"/"+name,review,cases/name,runs/batch/name,name,batch)
            if value:
                result[name]=value
                TABLES["scenarios"].append(value)
    step("repeat and archive",repeat,runs,base)
    changes={}
    for name in CASES:
        if all(name in results[k] for k in ("legacy","new_A")):
            changes[name]=step("cross/"+name,cross_case,runs,name,results["legacy"][name],results["new_A"][name])
    if not any(len(results[k])<len(CASES) for k in BATCHES):
        step("benchmarks",benchmarks,base,runs,results)
        step("invariants",invariants,runs,cases,results)
    status="PASS" if not issues else "FAIL" if any(q["status"]=="FAIL" for q in issues) else "BLOCKED"
    return dict(status=status,ok=not issues,formal=False,scope="Independent offline arithmetic and file checks only",
        test_sha256=sha(Path(__file__)),counts=dict(COUNT),comparison="new_A minus legacy",
        repeat={"files":len(TABLES["repeat"]),"mismatches":sum(r["mismatches"] for r in TABLES["repeat"])},
        archive={"files":len(TABLES["archive"]),"mismatches":sum(r["mismatches"] for r in TABLES["archive"])},
        tolerances=dict(independent_abs=1e-9,benchmark_rel=1e-12,benchmark_abs=1e-10,peak_ties_kW=1e-8),
        largest_residuals={k:dict(absolute=v,where=MAX_KEY[k]) for k,v in sorted(MAX.items(),key=lambda kv:-kv[1])},
        csv_rows={k:len(v) for k,v in TABLES.items()},checks=checks,issues=issues,results=results,changes=changes)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs",type=Path,default=ROOT/"results")
    parser.add_argument("--cases",type=Path,default=ROOT/"cases")
    parser.add_argument("--baseline",type=Path,default=ROOT/"baseline")
    parser.add_argument("--out",type=Path,required=True)
    cfg=parser.parse_args()
    out=cfg.out.resolve()
    if any(out.is_relative_to(root.resolve()) for root in [cfg.cases,cfg.baseline]+[cfg.runs/k for k in BATCHES]):
        parser.error("output cannot be inside inputs or measured batches")
    out.mkdir(parents=True,exist_ok=False)
    report=audit(cfg.runs,cfg.cases,cfg.baseline)
    publish(out)
    with (out/"summary.json").open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(report,stream,ensure_ascii=False,allow_nan=False,indent=2)
        stream.write("\n")
    print(report["status"],report["counts"],"archive",report["archive"],"repeat",report["repeat"])
    for issue in report["issues"]:
        print(issue["where"],issue["reason"][:250])
    return 0 if report["ok"] else 1


if __name__=="__main__":
    raise SystemExit(main())
