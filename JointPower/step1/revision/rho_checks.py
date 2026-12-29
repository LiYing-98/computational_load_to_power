"""Independent replay of historical Cluster and JP-rho-1 checks. Outputs must be fresh."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jp_rho import Predictor, ROOT, REV, sha, put, csvout, digest, require

KIT = REV / "sources/kit"
FIX = KIT / "fixtures/mini_2h"
OLD = ROOT / "JointPower/step1"
INPUT = OLD / "sources/execution/JointPower_step1/data"
HIST = ROOT / "cluster/step1"
RATIOS = ["0.0", "0.03", "0.1", "0.2", "0.23", "0.473", "0.501", "0.57", "0.71", "0.9", "0.99", "1.0"]
W_TOL = 1e-6


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def lines(path):
    return [json.loads(t) for t in path.read_text("utf8").splitlines()]


def close(a, b, tol=1e-9):
    require(abs(float(a) - float(b)) <= tol, f"{a!r} versus {b!r}")
    return abs(float(a) - float(b))


def matches(got, expected):
    """Compare every supplied reference column including empty fields and request identities."""
    diffs = {}
    for key, val in expected.items():
        v = got[key]
        if type(v) in (int, float):
            diffs[key] = close(v, val, W_TOL if key.endswith("_W") else 0 if key.startswith("rho") else 1e-9)
        else:
            require((v if v is not None else "") == val, f"field {key}: {v!r} versus {val!r}")
    return diffs


def links(trace):
    store = {}
    for rec in trace:
        k = digest(rec["request"])
        require(rec["request_sha256"] == k and k not in store, "duplicate or altered request")
        require(rec["response"].get("uses_measured_reference") is False, "measured input")
        store[k] = rec["response"]
    return store


def baseline(out, mode):
    p = Predictor(ROOT)
    require(p.live is not None, p.error)
    from src import engine, build
    from src.io1 import load, csvrows
    # Regenerate, then independently compare to old inputs and results.
    layout = load(INPUT / "layout.json")
    layout.update(mode=mode, site=read(INPUT / "site.json")["site"])
    requests = build.bind(layout, csvrows(INPUT / "demand.csv"), series="E1")
    answers = [engine.solve(q, p.live) for q in requests]
    put(out / "requests.jsonl", requests)
    put(out / "cluster.jsonl", answers)
    put(out / "node.jsonl", p.live.trace)
    old = OLD / "audit/live" / (mode + "_01") / mode
    require(len(requests) == 96 and requests == lines(old / "requests.jsonl"), "E1 input mismatch")
    archived = lines(old / "responses.jsonl")
    old_rows = [row for row in rows(OLD / "results/run_01/evidence.csv") if row["case_id"] == "E1"]
    table, native, n = [], links(p.live.trace), 0
    columns = dict(infer_run_kW="run_W", infer_nonrun_kW="idle_W", infer_gpu_kW="G_W", infer_cpu_kW="C_W",
                   infer_residual_kW="R_W", infer_kW="server_kW")
    for current, prev, ref in zip(answers, archived, old_rows, strict=True):
        require(current["mode"] == mode and current["status"] == "scenario"
                and current["start"] == ref["start"] and current["slot"] == int(ref["slot"]), "status/time")
        rec = dict(slot=current["slot"],start=current["start"],mode=mode)
        for key, field in columns.items():
            v = current[field] / (1000 if field.endswith("_W") else 1)
            rec[key] = v
            rec["abs_diff_" + key] = close(v, ref[key])
        for k in ("bare_W", "inactive_W", "resident_W", "B_W", "G_W", "C_W", "R_W", "hosts", "packages",
                  "cards", "run_cards", "idle_W", "instances", "server_kWh"):
            close(current[k], prev[k])
        for a, b in zip(current["calls"], prev["calls"], strict=True):
            require(all(a[k] == b[k] for k in ("service","ids","ref_id","rho","n","support_status","request_sha256")),
                    "per-instance identity")
            close(a["G_group_W"], b["G_group_W"], W_TOL)
            close(a["G_group_W"], native[a["request_sha256"]]["G_group_W"], W_TOL)
            n += 1
        table.append(rec)
    csvout(out / "E1.csv", table)
    require(n == 1248 and len(native) == 72, "instance or cache count")
    points = []
    grid = rows(INPUT / "profile_grid.csv")
    require(len(grid) == 12, "grid length")
    original = p.module.Live()
    for g in grid:
        v = original(mode, g["ref_id"], float(g["rho"]))
        require(v["support_status"] == g["support_status"] and v["level"] == g["level"] and
                v["gpu_model"] == g["gpu_model"] and v["gpu_count"] == int(g["gpu_count"]) and
                v["transfer_validation_status"] == g["transfer_validation_status"], "published grid identity/support")
        close(v["reference_W"], g["reference_W"], W_TOL)
        delta = None
        if g["G_group_W"]:
            delta = close(v["G_group_W"], g["G_group_W"], W_TOL)
            close(v["k"], g["k"], 1e-12)
        else:
            require(v["G_group_W"] is v["k"] is None and g["reason"] in v["reason"], "unsupported must stay null")
        points.append(dict(ref_id=g["ref_id"], rho=g["rho"], grid_status=g["support_status"],
            native_status=v["support_status"], native_reason=v["reason"], grid_W=g["G_group_W"],
            native_W=v["G_group_W"], abs_diff_W=delta, reference_W=v["reference_W"], k=v["k"],
            request_sha256=v["request_sha256"]))
    require(len(links(original.trace)) == 12, "published grid calls")
    csvout(out / "published12.csv", points)
    put(out / "published12_node.jsonl", original.trace)
    put(out / "verified_sources.json", p.live.session.sources)
    return dict(mode=mode, ok=True, windows=len(table), instances=n, unique_requests=len(native),
        model_version=p.live.session.version, input_sha256={k:sha(INPUT/k) for k in ("layout.json","demand.csv","profile_grid.csv")},
        old_requests_sha256=sha(old/"requests.jsonl"), published_points=len(points),
        unsupported=sum(not x["grid_W"] for x in points), max_abs_delta_W=max(x["abs_diff_W"] or 0 for x in points),
        max_abs_delta_kW={k:max(r["abs_diff_"+k] for r in table) for k in columns},
        E1_infer_kWh=math.fsum(t["infer_kW"]*.25 for t in table))


def known(p, out, groups, cat):
    points = [dict(p.predict(g, cat, value), rho=value) for g in groups.values() for value in RATIOS]
    by = {(r["ref_id"],float(r["rho"])):r for r in points}
    ref = rows(KIT / "verification/frozen_points.csv")
    intervals = rows(KIT / "verification/support_intervals.csv")
    require(len(by) == len(ref) == 24 and len(intervals) == len(p.sections) == 5, "points or intervals")
    diff = []
    for row in ref:
        r = by[row["ref_id"],float(row["rho"])]
        errors = matches(r, row)
        diff.append(dict(ref_id=r["ref_id"], rho=r["rho"], checked_fields=len(row), exact=not any(errors.values()),
                         max_delta_W=max(v for k,v in errors.items() if k.endswith("_W")), status="pass"))
    for a,b in zip(p.sections, intervals, strict=True):
        matches(a,b)
    csvout(out / "points24.csv", points)
    csvout(out / "points24_check.csv", diff)
    coverage = Counter(r["planning_method"] for r in points)
    require(by["P0123",.90]["planning_group_W"] > by["P0123",1.]["planning_group_W"], "clipped rebound")
    # Compare 2 h inference only; no cross-day training or facilities.
    mini = []
    for r in rows(FIX / "business/inference_load.csv"):
        g = next(g for g in groups.values() if g["group_id"] == r["group_id"])
        y = p.predict(g, cat, r["rho_exec"])
        mini.append({**r, **y, "group_gpu_kWh":y["group_gpu_kW"]*int(r["duration_s"])/3600})
    for a,b in zip(mini,rows(FIX / "expected/inference_trace.csv"),strict=True):
        matches(a,b)
    csvout(out / "mini_inference.csv", mini)
    return dict(points=len(points),fields=sum(t["checked_fields"] for t in diff),
                all_exact=all(t["exact"] for t in diff), max_abs_delta_W=max(t["max_delta_W"] for t in diff),
                methods=dict(coverage), intervals=len(intervals), mini_rows=len(mini))


def boundary(p, out, groups, cat):
    records = []
    for ref_id,g in groups.items():
        spans = [r for r in rows(KIT / "verification/support_intervals.csv") if r["ref_id"] == ref_id]
        todo = [(edge, float(s[side]), i) for i,s in enumerate(spans)
                for edge,side in [("lower","rho_min"),("upper","rho_max")]]
        for side, x, idx in todo:
            for label, test in [("below",math.nextafter(x,0.)),("at",x),("above",math.nextafter(x,1.))]:
                y = p.predict(g,cat,repr(test))
                if label == "at" or (label == "below") == (side == "upper"):
                    expect = "direct"
                elif idx == 0 and side == "lower":
                    expect = "low_proxy"
                elif idx == len(spans)-1 and side == "upper":
                    expect = "high_interpolation"
                else:
                    expect = "gap_interpolation"
                records.append(dict(ref_id=ref_id, boundary=x, side=side, probe=label, rho=test,
                                    expected=expect, actual=y["planning_method"], raw=y["original_status"],
                                    W=y["planning_group_W"], raw_request_sha256=y["raw_request_sha256"]))
                require(y["planning_method"] == expect, str(records[-1]))
        for x in ("0.12543211234567","0.31415926535","0.640200010000001","0.640200010000002"):
            y = p.predict(g,cat,x)
            require(y["planning_method"] == "direct" and y["planning_group_W"] == y["original_group_W"], "new ratio")
            records.append(dict(ref_id=ref_id, probe="new", rho=x, expected="direct", actual=y["planning_method"],
                                raw=y["original_status"], W=y["planning_group_W"], raw_request_sha256=y["raw_request_sha256"]))
        require(records[-1]["raw_request_sha256"] != records[-2]["raw_request_sha256"], "ratio cache quantized")
        key1 = p.predict(g,cat,"0.640200010000002")["cache_key"]
        key2 = p.predict(g,cat,"0.6402000100000020")["cache_key"]
        require(key1 != key2, "precision lost in planning cache")
    csvout(out / "boundary.csv", records)
    return dict(endpoint_probes=sum(x["probe"] != "new" for x in records),
                new_ratios=sum(x["probe"] == "new" for x in records),
                endpoint_corrections=sum(bool(r["attempt"]) for r in p.boundaries))


def extended(p, out, groups, cat):
    g = groups["P0010"]
    new = read(HIST / "examples/live_new.json")["groups"][0]["gpu"][0]
    catalog = deepcopy(cat)
    catalog["features"]["DEP_NEW_L1"] = new["features"]
    group = dict(g, model_path="artifact", ref_id="DEP_NEW", instances="1", features_key="DEP_NEW_L1")
    put(out / "new_profile.json",dict(inference_group=group, features=catalog["features"]))
    real = [dict(p.predict(group,catalog,x),rho=x) for x in ("0.501","0.0","0.473","1.0","0.99")]
    golden = json.loads(read(HIST/"audit/live/cli_new.json")["stdout"])["calls"][0]
    for k, target in [("planning_group_W", "G_group_W"),("reference_W","reference_W"),("original_k","k")]:
        close(real[0][k], golden[target], 1e-9)
    require([r["planning_method"] for r in real] == ["direct","zero_proxy","gap_interpolation","reference","high_interpolation"],
            "new deployment methods")
    csvout(out / "new_profile_points.csv",real)
    rejections = []
    def unavailable(label,g,c,x,reason):
        result = p.predict(g,c,x)
        require(result["planning_method"] == result["status"] == "missing" and
                result["planning_group_W"] is result["group_gpu_kW"] is None and reason in result["reason"],
                f"missing case {label} => {result}")
        rejections.append(dict(case=label,rho=x,expected_reason=reason,**result))
    for token in ("-0.01", "1.001", "NaN", "Infinity", "0.999999999999999999999999"):
        unavailable("invalid_"+token,g,cat,token,"ratio")
    unavailable("unknown_frozen",dict(g,ref_id="P9999999"),cat,".03","unregistered")
    unavailable("wrong_gpu",dict(g,gpu_model="H100"),cat,".1","gpu_model_mismatch")
    unavailable("wrong_card_count",dict(g,cards_per_instance="2"),cat,".1","cards_per_instance")
    unavailable("no_instances",dict(g,instances="0"),cat,"0","invalid_instances")
    unavailable("missing_key",group,cat,".2","missing_features_key")
    unavailable("reserved_new_ref",dict(group,ref_id="P0010"),catalog,".2","reserved")
    altered = deepcopy(catalog)
    del altered["features"]["DEP_NEW_L1"]["x_deployment_expert_parallel"]
    unavailable("missing_L1_column",group,altered,".2","missing_L1_features")
    altered = deepcopy(catalog)
    altered["features"]["DEP_NEW_L1"]["x_hardware_aggregate_rated_power_w"] *= .97
    unavailable("inconsistent_ratings",group,altered,".2","派生量冲突")
    for cap, reason in [(129,"unobserved_reference_configuration"), (8000,"outside_reference_feature_support")]:
        altered = deepcopy(catalog)
        altered["features"]["DEP_NEW_L1"].update(x_deployment_max_num_seqs=cap,x_p5_max_num_seqs_per_gpu=cap/4)
        unavailable("feature_domain_"+str(cap),dict(group,ref_id="test_"+str(cap)),altered,".03",reason)
    # Fault injection inside this test object only. Deliberately withhold the critical edge.
    x = p.domains["frozen","P0010",p.profiles["frozen","P0010"]["feature_sha256"]][0][0]
    call = p._raw
    def outage(profile, rho):
        if rho == x:
            raise ValueError("injected_missing_anchor")
        return call(profile,rho)
    with patch.object(p,"_raw",outage):
        unavailable("anchor_outage_positive",g,cat,".052","injected_missing_anchor")
        unavailable("anchor_outage_zero",g,cat,"0","injected_missing_anchor")
    csvout(out / "negative.csv",rejections)
    return dict(new_profile_calls=len(real), new_profile_W=real[0]["planning_group_W"],
                expected_rejections=len(rejections))


def planning(out):
    gs = {g["ref_id"]:g for g in rows(FIX / "business/inference_groups.csv")}
    cat = read(FIX / "site/power_catalog.json")
    p = Predictor(ROOT)
    require(p.live is not None, p.error)
    try:
        positive = known(p,out,gs,cat)
        edges = boundary(p,out,gs,cat)
        extra = extended(p,out,gs,cat)
    finally:
        p.export(out/"audit")
    link = links(p.live.trace)
    checked = 0
    for r in p.requests:
        y = r["result"]
        for field, watts in [("raw_request_sha256","original_group_W"), ("left_request_sha256","left_group_W"),
                             ("right_request_sha256","right_group_W"), ("reference_request_sha256","reference_W")]:
            if y[field]:
                require(link[y[field]]["G_group_W"] == y[watts], field)
                checked += 1
        if y["original_status"] == "not_called_zero":
            require(y["raw_request_sha256"] is None and y["original_group_W"] is None and
                    y["original_reason"] == "zero_rho_requires_explicit_state", "fabricated zero call")
    require(all(n["request"]["anchor"]["rho"] != 0 for n in p.live.trace), "zero propagated")
    return dict(ok=True, **positive, **edges, **extra, request_joins=checked,
                native_requests=len(link), requests=len(p.requests), cache_hits=sum(t["cached"] for t in p.requests))


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    modes = ["frozen","artifact","planning"]
    evidence = dict(ok=False, scope="R1b inference only", program_sha256=sha(Path(__file__)),
                    adapter_sha256=sha(REV/"jp_rho.py"), execution=[])
    # Each result is rebuilt in a separate interpreter without a shared model cache.
    for n in (1,2):
        for mode in modes:
            dst = out / f"run_{n:02d}" / mode
            dst.mkdir(parents=True)
            cmd = [sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),
                   "--mode",mode,"--out",str(dst)]
            begin = time.monotonic()
            with (dst/"worker.log").open("xb") as log:
                proc = subprocess.run(cmd,cwd=REV,env=dict(os.environ,TMP=str(dst),TEMP=str(dst),TMPDIR=str(dst),
                                      MPLCONFIGDIR=str(dst / "mpl")),stdout=log,stderr=subprocess.STDOUT)
            status = dict(mode=mode,run=n,command=cmd,exit_code=proc.returncode,elapsed_s=time.monotonic()-begin)
            evidence["execution"].append(status)
            print(status,flush=True)
            require(proc.returncode==0,(dst/"worker.log").read_text("utf8")[-2300:])
    first = out / "run_01"
    evidence["modes"] = {key:read(first/key/"summary.json") for key in modes}
    comparison = {}
    for item in sorted(first.rglob("*")):
        if item.is_file() and item.name != "worker.log":
            name = item.relative_to(first).as_posix()
            comparison[name] = {"sha256_1":sha(item),"sha256_2":sha(out/"run_02"/name)}
    evidence["repeated"] = comparison
    evidence["ok"] = all(v["sha256_1"]==v["sha256_2"] for v in comparison.values())
    put(out/"summary.json",evidence)
    require(evidence["ok"],"comparison mismatch")
    print("matched artifacts including raw native calls",len(comparison))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode",choices=("artifact","frozen","planning"))
    parser.add_argument("--out",type=Path,required=True)
    opt = parser.parse_args()
    dest = opt.out.resolve()
    require(dest.is_relative_to(REV), "new evidence must stay inside revision/")
    if opt.mode:
        dest.mkdir(parents=True,exist_ok=True)
        report = planning(dest) if opt.mode=="planning" else baseline(dest,opt.mode)
        put(dest/"summary.json",report)
        print(report)
    else:
        run(dest)
