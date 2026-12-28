"""Offline delivery audit for Cooling 1.0.2. No solver calls or outside inputs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVIEW = ROOT / "review"
V = REVIEW / "v102"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def doc(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def inventory(path):
    return {p.relative_to(path).as_posix(): digest(p) for p in path.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


def check_map(folder, hashes):
    for name, expected in hashes.items():
        p = (folder / name).resolve()
        require(folder in p.parents and p.is_file() and digest(p) == expected, "changed: " + name)


def check_manifest(ids):
    hashes = {}
    for row in (V / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        h, name = row.split("  ", 1)
        require(name not in hashes, "duplicate file: " + name)
        hashes[name] = h
    check_map(ROOT, hashes)
    must = {"review/v102/report.md", "review/v102/README.md", "review/v102/acceptance.json",
            "review/v102/protection.json", "review/v102/cross/summary.json",
            "review/v102/edge_01/summary.json", "review/v102/edge_01/segments.csv.gz",
            "review/v102_before/snapshot.json", "review/v102_preserved/files.json",
            "verify_v102.py", "review/v102_repeat_" + "_".join(ids) + ".json"}
    for i in ids:
        must.update({"results/run_"+i+"/completed.json", "review/v102_after_"+i+"/summary.json"})
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
              if p.is_file() and not {".runtime","__pycache__",".git",".pytest_cache"} &
              set(p.relative_to(ROOT).parts) and p.suffix not in (".pyo",".pyc")}
    selected = {k for k in actual if (k.startswith(("review/v102", "cooling/","tests/","data/",
                "examples/","configs/")) or ("/" not in k and k.endswith((".py",".md")))
                or any(k.startswith("results/run_"+i+"/") for i in ids))}
    # Later numbered runs can coexist. The sealed list, source map and prior inventory
    # establish the accepted scope. No self-hash or private runtime material.
    require(must <= hashes.keys() and "review/v102/SHA256SUMS.txt" not in hashes,
            "delivery manifest incomplete")
    required = {k for k in selected if k.startswith(("review/v102/","review/v102_preserved/",
                "review/v102_before/","cooling/","tests/","data/","examples/","configs/"))
                or "/" not in k or any(k.startswith(("results/run_"+i+"/","review/v102_after_"+i+"/"))
                                         for i in ids)}
    require(required - {"review/v102/SHA256SUMS.txt"} <= hashes.keys(), "unlisted current exports")
    require(all(not k.startswith(".runtime/") for k in hashes), "private runtime artifact")
    require(doc(V/"acceptance.json")["acceptance"] == "PASS" and doc(V/"protection.json")["passed"]
            and doc(V/"acceptance.json")["batches"] == ["run_"+i for i in ids], "review status")
    print("Delivery manifest:", len(hashes), "entries verified")


def preflight():
    pre = REVIEW/"v102_before"
    a, snap = doc(pre/"summary.json"), doc(pre/"snapshot.json")
    require(a["phase"]=="before" and a["diagnosis_ran"] and a["matches_published_diagnosis"]
            and a["edge_passed"]==17 and a["edge_total"]==28 and a["v101_manifest_ok"]
            and a["upstream_present"] and digest(pre/"snapshot.json")==a["snapshot_sha256"],
            "before receipt")
    preserved = REVIEW/"v102_preserved"
    originals = doc(preserved/"files.json")
    check_map(preserved, originals)
    for k, h in snap["revision"].items():
        p = ROOT/k
        require(p.is_file() and (digest(p)==h or originals.get(k)==h and k in
                {"README.md","API.md","cooling/__init__.py","cooling/model.py",
                 "cooling/engine.py","cooling/flex.py"}), "missing original: "+k)
    src = doc(V/"source.json")
    check_map(ROOT,src)
    require({"cooling/engine.py","cooling/flex.py","cooling/model.py","verify_v102.py",
             "tests/test_real_edges.py","independent.py","recompute.py","study.py"} <= src.keys(),
            "source coverage")
    e = doc(V/"edge_01/summary.json")
    require(e["passed"] and e["version"]=="1.0.2" and e["script_sha256"]==digest(V/"edge_audit.py")
            and e["segments"]>0 and e["prefix_checks"]>=73 and e["max_closure_kWh"]<=1e-6
            and max(e["prefix_maxima"].values())<=1e-6 and e["max_heat_residual_kJ"]<=1e-6
            and e["max_parent_ramp_excess_kWth"]<=1e-6, "edge evidence")
    check_map(ROOT/"cooling",e["modules"])
    check_map(V/"edge_01",e["evidence"])
    print("Preflight: preserved baseline, current sources, inputs and segment audit verified")
    return a, snap, src


def batch(i, version, prior, snap, src):
    folder, out = ROOT/"results"/("run_"+i), REVIEW/("v102_after_"+i)
    raw = out/"original_kit"
    m = doc(folder/"completed.json")
    hashes = inventory(folder)
    require(m["version"]==version and m["formal"] is False and m["field_accuracy_verified"] is False
            and m["trace_steps"]==69120 and m["feasible"]==141 and m["refined_feasible"]==118
            and m["sha256"]=={k:v for k,v in hashes.items() if k!="completed.json"}, "batch coverage")
    require(not any(k.startswith("results/"+folder.name+"/") for k in snap["revision"]), "old batch")
    require(len(m["inputs_sha256"])==12 and all(src.get(k)==v for k,v in m["inputs_sha256"].items()),
            "input mismatch")
    a = doc(out/"summary.json")
    require(a["phase"]=="after" and a["batch"]==folder.name and a["prior"]=="v102_before"
            and a["kit"]==prior["kit"] and a["model_version"]==version and a["unit_tests"]>=70
            and all(a[k] for k in ("automatic_checks_passed","original_kit_ok","independent_ok",
                                    "bindings_ok","it_ok","edges_ok","scope_ok"))
            and not a["changed_protected"] and not a["changed_upstream"], "after receipt: "+i)
    checks = doc(out/"retest.json")["checks"]
    require(len(checks)==28 and all(checks.values())
            and checks.keys()==doc(REVIEW/"v102_before/retest.json")["checks"].keys(), "edge keys")
    sub = doc(raw/"summary.json")
    require(sub["revision_checks_passed"] and sub["prior_checks_ok"] and sub["export_hashes"]==hashes
            and sub["model_manifest_sha256"]==digest(raw/"model_files.json")
            and doc(raw/"model_files.json")==src and not sub["original_changed"]
            and not sub["model_changed_during_test"] and all(x["passed"] for x in sub["runs"].values()),
            "source or export binding: "+i)
    for name, count in (("clocks",26),("contracts",53),("grids",546),("response",8),("scenarios",13)):
        test = doc(raw/(name+".json"))
        require(test["passed"] and test["total"]==test["passed_count"]==count, name)
    faults = doc(raw/"faults/faults.json")
    day, probe = doc(raw/"legacy/day.json"), doc(raw/"legacy/probe.json")
    require(faults["passed"] and len(faults["cases"])==29 and day["passed"] and day["trace_rows"]==69120
            and day["window_rows"]==384 and probe["total"]==probe["passed"]==50, "legacy coverage")
    ind = doc(out/"independent.json")
    require(ind["passed"] and ind["audit_sha256"]==src["independent.py"]
            and ind["manifest"]["audit_module_sha256"]==src["recompute.py"]
            and ind["manifest"]["complete_manifest_sha256"]==hashes["completed.json"]
            and ind["main"]["keys"]==ind["refined"]["keys"]==273, "independent reconstruction")
    link = doc(out/"link/connection.json")
    frozen = doc(REVIEW/"upstream.json")["upstream_local_sha256"]
    require(link["passed"] and link["frozen_version"]=="1.0.1", "IT binding")
    for name,n in (("demo",96),("v02_model_it",96),("v02_gap_it",40)):
        s = link["sources"][name]
        f = out/"link"/(name+"_cooling.csv")
        require(s["calculated_windows"]==n and s["input_sha256"]==frozen[name+".csv"]
                and digest(f)==s["output_sha256"], "IT input/output: "+name)
        with f.open(encoding="utf-8-sig",newline="") as stream:
            rows = list(csv.DictReader(stream))
        require(len(rows)==96 and all(bool(row["cooling_kW"])==(j<n) for j,row in enumerate(rows)),
                "IT gap coverage")
    gap = s["summary"]
    require(gap["first_stop_s"]==36000 and gap["E_cool_kWh"] is gap["E_pair_kWh"] is None
            and abs(gap["known_cool_kWh"]-1063.1839744176282)<=1e-6, "incomplete totals")
    print(folder.name,len(hashes),"files, checks, independent reconstruction and IT verified")
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, choices=["1.0.2"])
    parser.add_argument("--batches", nargs=2, required=True, metavar=("LEFT","RIGHT"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--preflight", action="store_true")
    modes.add_argument("--receipts-only", action="store_true")
    args = parser.parse_args()
    ids = args.batches
    require(ids[0]!=ids[1] and all(i.isascii() and i.isdigit() and int(i)>2 for i in ids), "new IDs required")
    prior, snap, src = preflight()
    if args.preflight:
        return
    left,right = [batch(i,args.version,prior,snap,src) for i in ids]
    repeat = doc(REVIEW/("v102_repeat_"+"_".join(ids)+".json"))
    require(repeat["passed"] and not repeat["differences"] and left==right
            and [repeat["left"],repeat["right"]]==["run_"+i for i in ids]
            and {k:h["sha256"] for k,h in repeat["identical_files"].items()}==left, "repeat coverage")
    if not args.receipts_only:
        check_manifest(ids)
    print("Two independent batches matched. Technical checks only. Research review pending.")


if __name__=="__main__":
    main()
