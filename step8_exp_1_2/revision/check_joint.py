"""Read-only regression of both GPU planning paths on the original JointPower fixtures.

The legacy and revised paths each run in a clean interpreter.  Only the
temporary working directories are redirected. The existing training-power
component is evaluated on its fixed schedule without fitting any estimators.
"""
from collections import Counter
from copy import deepcopy
import csv
from decimal import Decimal
import hashlib
import json
from math import fsum, isclose
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JP = ROOT / "JointPower/step1/revision"
OUT = HERE / "evidence/joint"
CASES = ("within_day", "artifact")
POLICY = "planning_continuous_v1"
FIXTURE = JP / "sources/kit/verification/frozen_points.csv"


def require(ok, why):
    if not ok:
        raise AssertionError(why)


def close(a, b):
    require(isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-10), (a, b))


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def dump(p, x):
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                 encoding="utf-8", newline="\n")


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(p, records):
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(dict.fromkeys(k for r in records for k in r)))
        w.writeheader()
        w.writerows(records)


def exercise(version, dst):
    """Only JP's own single-day planner and the selected instance API supply predictions."""
    if version == "legacy":
        sys.path.insert(0, str(JP))
        import jp_train
        import jp_rho
        import planning
        require(Path(planning.__file__).resolve() == JP/"planning.py", "planner conflict")
        jp_train.REV = jp_rho.REV = dst
        run, predictor = planning.run, jp_rho.Predictor
    else:
        sys.path.insert(0, str(HERE))
        from joint_planning import run_case as run, Predictor as predictor
    for case in CASES:
        stats = run(JP/"cases"/case, dst/case)
        require(stats["status"] == "scenario" and stats["valid_s"] == 7200, stats)
    p = predictor()
    require(not p.error, p.error)
    sys.path.append(str(JP))
    import jp_io
    biz, cat, *_ = jp_io.read(JP/"cases/within_day")
    art, new_cat, *_ = jp_io.read(JP/"cases/artifact")
    a, d = biz["inference_groups"]
    g = art["inference_groups"][0]
    groups = {r["ref_id"]: r for r in (a, d)}
    points = []

    def query(group, catalog, rho):
        first = len(p.live.trace)
        ans = p.predict(group, catalog, rho)
        touched = [x["request"]["anchor"]["rho"] for x in p.live.trace[first:]]
        points.append(dict(rho=rho, new_node_calls=touched, **ans))
        return ans

    for expected in rows(FIXTURE):
        ans = query(groups[expected["ref_id"]], cat, expected["rho"])
        if version == "legacy":
            for k, x in expected.items():
                if k == "rho":
                    continue
                y = ans[k]
                if type(y) in (int, float):
                    close(y, x)
                else:
                    require(("" if y is None else y) == x, (k, y, x))
    for rho in ("0.573", "0.9999"):
        query(d, cat, rho)
    for rho in ("0", "0.03", "0.473", "0.501", "0.99", "0.9999", "1"):
        query(g, new_cat, rho)
    # P0128 is a genuine frozen Step8 reference without a matching B3 joint key.
    for rho in ("0", "0.03", "0.473", "0.9999", "1"):
        query(dict(d, ref_id="P0128"), cat, rho)
    invalid = []

    def reject(case, group, catalog, rho):
        r = p.predict(group, catalog, rho)
        require(r["status"] == r["planning_method"] == "missing" and r["reason"] and
                r["planning_group_W"] is r["group_gpu_kW"] is None, (case, r))
        invalid.append(dict(case=case, status=r["status"], reason=r["reason"]))

    for rho in ("-1", "1.001", "NaN", "Inf", "0.9999999999999999999999"):
        reject("invalid " + rho, a, cat, rho)
    reject("unknown frozen", dict(d, ref_id="P999999"), cat, "1")
    reject("wrong GPU", dict(a, gpu_model="H100"), cat, "0.473")
    reject("wrong card count", dict(a, cards_per_instance="2"), cat, "0.99")
    reject("absent features", g, cat, "1")
    for field, value in (("x_hardware_aggregate_rated_power_w", 999), ("x_deployment_tensor_parallel", None),
                         ("measured_reference_power_W", 1190)):
        c = deepcopy(new_cat)
        f = c["features"][g["features_key"]]
        if value is None:
            del f[field]
        else:
            f[field] = value
        reject(field, dict(g, ref_id="bad-field-" + field), c, "0.473")
    dump(dst/"probes.json", points)
    dump(dst/"rejections.json", invalid)
    dump(dst/"native.json", p.live.trace)


def compare_probes(legacy, current):
    probes = []
    native = {x["request_sha256"]: x for x in read(current/"native.json")}
    version = digest(read(HERE/"adapter_pins.json"))
    calls = []
    for request_sha, x in native.items():
        require(x["version"] == version and digest([version, x["request"]]) == request_sha, request_sha)
        r = x["response"]
        require(r["uses_measured_reference"] is False and r["reference_source"] == "predicted", r)
        calls.append(dict(request_sha256=request_sha, model_version=version,
                          **{k:r.get(k) for k in ("prediction_key", "method", "model_id", "gpu_model", "gpu_count",
                            "rho", "reference_W", "k", "G_group_W", "policy_version", "prediction_method",
                            "prediction_available", "support_status", "rho_min", "rho_max", "k_end",
                            "reference_source", "uses_measured_reference", "transfer_status")}))
    write(OUT/"node_calls.csv", calls)
    names = {"gap_interpolation": "direct", "high_interpolation": "high_endpoint_interpolation",
             "reference": "reference_anchor"}
    for a, b in zip(read(legacy/"probes.json"), read(current/"probes.json"), strict=True):
        ref, rho = b["ref_id"], float(b["rho"])
        old, new = a["planning_method"], b["planning_method"]
        for key in ("rho", "model_path", "ref_id", "instances", "cards_per_instance"):
            require(a[key] == b[key], key)
        require(b["policy_version"] == POLICY and b["transfer_validation_status"] == "not_yet_validated", b)
        require(a["cache_key"] != b["cache_key"], "cross-version cache collision")
        node = None
        if ref == "P0128":
            require(old == "missing" and new == ("reference_anchor" if rho == 1 else "missing"), b)
            require(b.get("rho_min") is None and b.get("rho_max") is None, b)
        else:
            require(new == names.get(old, old) and old != "missing", (a, b))
            require(b["original_support_status"] == a["original_status"], b)
            close(a["reference_W"], b["reference_W"])
            if old != "gap_interpolation":
                close(a["planning_group_W"], b["planning_group_W"])
        if new == "missing":
            require(b["group_gpu_kW"] is b["planning_group_W"] is None and b["reason"], b)
        else:
            k = b["predicted_power_ratio"]
            require(b["model_version"] == version and b["prediction_available"], b)
            require(k > 0 and b["reference_W"] > 0, b)
            close(b["planning_group_W"], b["reference_W"]*k)
            close(b["group_gpu_kW"], b["reference_W"]*k*b["instances"]/1000)
            if new in ("zero_proxy", "low_proxy"):
                close(b["rho_min"], a["rho_left"])
                close(b["planning_group_W"], a["left_group_W"])
                node = native[b["left_request_sha256"]]
                require(node["response"]["prediction_method"] == "direct", node)
                close(node["request"]["anchor"]["rho"], b["rho_min"])
                close(node["response"]["G_group_W"], b["planning_group_W"])
            else:
                # When JP accepts a prediction, require the matching Node response at
                # that exact rho and no JP calls to any other interpolation points.
                require(set(b["new_node_calls"]) <= {rho}, b)
                node = native[b["raw_request_sha256"]]
                r = node["response"]
                require(node["request"]["anchor"]["rho"] == rho, node)
                require(r["reference_source"] == "predicted" and r["uses_measured_reference"] is False, r)
                require(r["prediction_method"] == new and r["policy_version"] == POLICY, r)
                close(r["k"], k)
                close(r["G_group_W"], b["planning_group_W"])
                if new == "reference_anchor":
                    require(k == 1 and rho == 1, b)
                if new == "high_endpoint_interpolation":
                    t = (rho-b["rho_max"])/(1-b["rho_max"])
                    close(k, (1-t)*b["k_end"] + t)
        probes.append(dict(model_path=b["model_path"], ref_id=ref, rho=b["rho"], instances=b["instances"],
                           old_method=old, new_method=new, policy_version=b["policy_version"],
                           original_support_status=b["original_support_status"], reference_W=b["reference_W"],
                           old_group_W=a["planning_group_W"], new_group_W=b["planning_group_W"],
                           predicted_power_ratio=b.get("predicted_power_ratio"), total_kW=b["group_gpu_kW"],
                           rho_min=b.get("rho_min"), rho_max=b.get("rho_max"), k_end=b.get("k_end"),
                           node_request_sha256=node["request_sha256"] if node else b.get("raw_request_sha256"),
                           old_reason=a["reason"], new_reason=b["reason"]))
    for method in ("frozen", "artifact"):
        require({x["new_method"] for x in probes if x["model_path"] == method} >=
                {"zero_proxy", "low_proxy", "direct", "high_endpoint_interpolation", "reference_anchor"}, method)
    write(OUT/"probes.csv", probes)
    bad = []
    for a, b in zip(read(legacy/"rejections.json"), read(current/"rejections.json"), strict=True):
        require(a["case"] == b["case"], (a, b))
        bad.append(dict(case=a["case"], old=a["reason"], new=b["reason"]))
    write(OUT/"rejections.csv", bad)
    return dict(verified_legacy_frozen_fixture=len(rows(FIXTURE)), probes=len(probes), model_version=version,
                rejected_per_version=len(bad), methods=Counter(x["new_method"] for x in probes),
                no_B3_support="P0128", node_calls=len(native), no_joint_interpolation=True)


PARTS = ("infer_gpu infer_cpu infer_residual train_gpu train_cp train_rp nonrun_gpu idle server "
         "shared it cooling other_aux supply_loss center").split()
CHANGED = "infer_gpu server it cooling supply_loss center".split()


def compare_case(case, legacy, current):
    archive = JP/"results/batch_A"/case
    old, new = legacy/case, current/case
    exactly = ["inference_trace.csv", "method_coverage.csv", "segments.csv", "training_trace.csv",
               "windows_15min.csv", "hourly.csv", "summary.json"]
    for name in exactly:
        require(sha(archive/name) == sha(old/name), (case, "legacy archive mismatch", name))
    manifest = [read(folder/"run_manifest.json") for folder in (archive, old, new)]
    for key in ("business", "preflight", "input_sha256"):
        require(manifest[0][key] == manifest[1][key] == manifest[2][key], (case, key))
    require(sha(old/"training_trace.csv") == sha(new/"training_trace.csv"), "training schedule")
    previous, revised = (read(d/"summary.json") for d in (old, new))
    before, after = (rows(d/"inference_trace.csv") for d in (old, new))
    for a, b in zip(before, after, strict=True):
        for key in ("start", "duration_s", "group_id", "rho_online_exec", "rho_batch_exec",
                    "rho_exec", "instances", "ref_id", "executed_instance_h", "remaining_instance_h"):
            require(a[key] == b[key], key)
        require(Decimal(b["rho_online_exec"]) + Decimal(b["rho_batch_exec"]) == Decimal(b["rho_exec"]), b)
        require(b["planning_method"] == "direct" and b["policy_version"] == POLICY, b)
        kw = float(b["reference_W"])*float(b["predicted_power_ratio"])*int(b["instances"])/1000
        close(kw, b["group_gpu_kW"])
        close(kw*int(b["duration_s"])/3600, b["group_gpu_kWh"])
    close(fsum(float(b["group_gpu_kWh"]) for b in after), revised["infer_gpu_kWh"])
    write(OUT/(case+"_trace.csv"), after)
    coverage = [r for r in rows(new/"method_coverage.csv") if r["group_id"] == "__all__"]
    close(fsum(float(r["time_share"]) for r in coverage), 1)
    close(fsum(float(r["gpu_kWh"]) for r in coverage), revised["infer_gpu_kWh"])
    segments = []
    for a, b in zip(rows(old/"segments.csv"), rows(new/"segments.csv"), strict=True):
        for field in ("start", "end", "duration_s", "active_train_host_s", "active_train_gpu_s",
                      "inference_hosts", "installed_hosts", "idle_hosts", "off_hosts", "T_out_C", "solar_W_m2"):
            require(a[field] == b[field], field)
        row = dict(case=case, start=b["start"], duration_s=b["duration_s"])
        for key in PARTS:
            w = key+"_kW"
            delta = float(b[w])-float(a[w])
            row["old_"+w], row["new_"+w], row["delta_"+w] = a[w], b[w], delta
            if key not in CHANGED:
                close(delta, 0)
        close(row["delta_server_kW"], row["delta_infer_gpu_kW"])
        close(row["delta_it_kW"], row["delta_infer_gpu_kW"])
        close(row["delta_center_kW"], row["delta_it_kW"]+row["delta_cooling_kW"]+row["delta_supply_loss_kW"])
        segments.append(row)
    write(OUT/(case+"_segments.csv"), segments)
    for d, stats in ((old, previous), (new, revised)):
        for table in ("segments", "windows_15min", "hourly"):
            records = rows(d/(table+".csv"))
            require(sum(int(r["duration_s"]) for r in records) == 7200, table)
            for key in PARTS:
                close(fsum(float(r[key+"_kW"])*int(r["duration_s"])/3600 for r in records), stats[key+"_kWh"])
    fields = [k+"_kWh" for k in PARTS] + ["max_15min_kW", "max_hour_kW"]
    return dict(scenario=case, duration_s=7200, window_count=revised["window_count"],
                segments=len(segments), execution_inputs_verified=manifest[2]["input_sha256"],
                archived_tables_exact={n:sha(old/n) for n in exactly}, training_trace_identical=True,
                components_unchanged=[k for k in PARTS if k not in CHANGED],
                metrics={k:dict(old=previous[k], new=revised[k], delta=revised[k]-previous[k]) for k in fields})


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as work:
        legacy, current = (Path(work)/k for k in ("legacy", "current"))
        for path in (legacy, current):
            subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                            path.name, str(path)], check=True, cwd=work)
        report = compare_probes(legacy, current)
        report["fixtures"] = [compare_case(case, legacy, current) for case in CASES]
        report.update(status="PASS", formal=False, policy_version=POLICY,
                      transfer_validation_status="not_yet_validated", test_sha256=sha(Path(__file__)))
        dump(OUT/"acceptance.json", report)
        print(report["status"], report["methods"], "fixtures", list(CASES))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        version, dst = sys.argv[1], Path(sys.argv[2]).resolve()
        require(dst.is_relative_to(OUT) and version in ("legacy", "current"), dst)
        dst.mkdir()
        exercise(version, dst)
    else:
        main()
