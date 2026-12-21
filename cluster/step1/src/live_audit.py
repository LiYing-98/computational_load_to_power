"""Rehearse three distinct upstream capabilities in clean processes.

Usage from cluster/step1: python -B -X utf8 -m src.live_audit [--out .runtime/recheck]
The two live workers do not read a grid. Compare with the signed table only afterwards.
"""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .live import BASE, ROOT, WORK, PRESETS, Live, signature, digest, source, read_pins

NODE = ROOT / "Node/step6"
MANIFEST = "6b86b1afe1975a785017054f7cc7ed51f7d35199ae63de861258816a0736b651"
MODES = ("frozen", "artifact")
POINTS = (.1, .25, .473, .5, .501, .75, .9, 1.)
VERSION = "Node6.2 / research 6.1 / L1 CatBoost + B3 ExtraTrees"


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def emit(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix == ".csv":
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for d in obj for k in d)),
                               lineterminator="\n")
            w.writeheader()
            w.writerows(obj)
    else:
        if p.suffix == ".jsonl":
            t = "\n".join(json.dumps(v, ensure_ascii=False, allow_nan=False) for v in obj)
        else:
            t = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)
        p.write_text(t + "\n", encoding="utf8", newline="\n")


def check(val, label):
    if not val:
        raise ValueError(str(label))


def command(cmd, cwd, out, tag, tokens):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, *cmd], cwd=cwd, capture_output=True, env=env)
    record = dict(command="python " + " ".join(tokens), cwd="cluster/step1" if cwd == BASE else "<isolated_repo>",
                  exit_code=proc.returncode, stdout=proc.stdout.decode("utf8"), stderr=proc.stderr.decode("utf8"))
    emit(out / ("audit/live/" + tag + ".json"), record)
    return record


def replay(out, stage):
    rel = "Node/step6/reproducibility/manifest.csv"
    check(digest(ROOT/rel) == MANIFEST, "Node v6.2 清单不匹配")
    entries = {"Node/step6/" + a["path"]: a["sha256"] for a in rows(ROOT/rel)}
    entries[rel] = MANIFEST
    for file, sha in entries.items():
        check(digest(ROOT/file) == sha, "v6.2 不匹配 " + file)
        p = stage/file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((ROOT/file).read_bytes())
        check(digest(p) == sha, file)
    cmd = ["-I", "-B", "-S", "-X", "utf8", "Node/step6/revision_6_1/replay61.py"]
    log = command(cmd, stage, out, "E1", cmd)
    check(not log["exit_code"], "E1 replay61")
    check(all(digest(stage/k) == digest(ROOT/k) == h for k, h in entries.items()), "E1 上游不符")
    points = [json.loads(line) for line in log["stdout"].splitlines()]
    check(len(points) == 12, "E1 点数")
    return entries, points, log


def worker(mode, out):
    """Profile real Python calls. Only requests with explicit, exogenous rho are made."""
    pins = read_pins()
    origins = Counter()
    paths = {str(source(key)).casefold(): key for key in pins}
    def watch(event, args):
        if event == "open" and type(args[0]) is str:
            fn = args[0].casefold()
            if fn in paths:
                origins[paths[fn]] += 1
    sys.addaudithook(watch)

    counters = Counter()
    by_name = {("engine6", "solve"): "node", ("anchor6", "infer"): "absolute",
               ("anchor6", "frozen"): "frozen_lookup", ("predict_power_ratio", "predict_power_ratio"): "ratio_api",
               ("ratio_methods", "predict"): "b3_predict", ("catboost.core", "predict"): "catboost_predict",
               ("sklearn.ensemble._forest", "predict"): "forest_predict",
               ("sklearn.ensemble._forest", "fit"): "forest_fit", ("catboost.core", "fit"): "catboost_fit"}
    def profile(frame, event, arg):
        if event == "call":
            k = by_name.get((frame.f_globals.get("__name__"), frame.f_code.co_name))
            if k:
                counters[k] += 1
    provider = Live()
    check(not provider.error, provider.error)
    calls = []
    def invoke(key, rho, f=None):
        counters.clear()
        sys.setprofile(profile)
        try:
            d = provider(mode, key, rho, f)
        finally:
            sys.setprofile(None)
        check(d["prediction_key"] is not None, d)
        check(counters["node"] == counters["ratio_api"] == 1, d)
        check(counters["forest_fit"] == counters["catboost_fit"] == 0, "unexpected training")
        check(counters["absolute"] == counters["catboost_predict"] == int(mode == "artifact"), counters)
        check(counters["b3_predict"] == counters["forest_predict"] == int(
            d["support_status"] == "observed_neighbourhood"), counters)
        check(d["transfer_validation_status"] == "not_yet_validated", d)
        calls.append({**d, **{k + "_calls": counters[k] for k in by_name.values()}})
        return d

    for key in PRESETS:
        for rho in POINTS:
            invoke(key, rho)

    extra = []
    if mode == "artifact":
        # Compare complete identities with the signed L1 matrix after both preset calls.
        matrix, columns, _, _ = provider.session.anchor.design("L1")
        identity = []
        for label in [*PRESETS, "new"]:
            file = ("examples/upstream/profile_" + label + ".json" if label != "new" else "examples/live_new.json")
            obj = json.loads((BASE/file).read_bytes())
            f = (obj["anchor"] if label != "new" else obj["groups"][0]["gpu"][0])["features"]
            check(set(columns) == set(f) and len(columns) == 26, file)
            match = matrix[columns].eq(f, axis="columns").all(axis="columns")
            exact = int(match.sum())
            same_key = bool(match.loc[label]) if label in PRESETS else None
            check(same_key if label in PRESETS else exact == 0, (label, exact))
            identity.append(dict(profile=label, columns=len(columns), matrix_rows=len(matrix), exact_matches=exact,
                                 published_key_match=same_key, input_path=file, input_sha256=digest(BASE/file),
                                 features_sha256=signature(f)))
        emit(out/"audit/live/profiles.csv", identity)
        example = json.loads((BASE/"examples/live_new.json").read_bytes())
        g = example["groups"][0]["gpu"][0]
        for rho in (g["rho"], 1.):
            z = invoke(g["ref_id"], rho, g["features"])
            check(z["G_group_W"] is not None, z)
        # Two gates. The user-facing adapter identifies a missing feature as a gap.
        # Check upstream strict rejection separately by calling Node directly.
        sample = json.loads((BASE/"examples/live_missing.json").read_bytes())
        f = sample["groups"][0]["gpu"][0]["features"]
        d = provider(mode, g["ref_id"], g["rho"], f)
        check(d["G_group_W"] is None and "缺少 L1" in d["reason"] and not d["invalid_input"], d)
        extra.append(dict(test="missing feature", result=d))
        q = provider.trace[-1]["request"]
        for label, features in [("missing upstream", f),
                                ("label leak", dict(g["features"], target_measured_W=123)),
                                ("inconsistent hardware", dict(g["features"], x_hardware_rated_power_w=999))]:
            q1 = dict(q, anchor=dict(q["anchor"], features=features))
            answer = provider.session.engine.solve(q1)
            check(answer["status"] == "rejected" and answer.get("G_group_W") is None, answer)
            extra.append(dict(test=label, request=q1, response=answer))
        unbound = dict(q)
        unbound.pop("host_id")
        z = provider.session.engine.solve(unbound)
        check(z["G_group_W"] is None and z["unmapped_group_W"] is not None, z)
        extra.append(dict(test="unmapped group", request=unbound, response=z))
        emit(out/"audit/live/feature_gates.json", extra)
        cache_test = Live()
        source_profile = cache_test.session.profile("P0010")
        variant = dict(source_profile, x_hardware_num_gpus=4)
        a = cache_test(mode, "P0010", .5, variant)
        b = cache_test(mode, "P0010", .5)
        check(a == b and a["G_group_W"] is not None and len(cache_test.trace) == 1, "等值整数规范化")
        bind = dict(group_id="one", ids=[0, 1, 2, 3], slots=4)
        c = cache_test.mapped(mode, "z", .5, variant, service="x-y", **bind)
        d = cache_test.mapped(mode, "y-z", .5, variant, service="x", **bind)
        check(c["feature_key"] != a["feature_key"] and c["feature_key"] == d["feature_key"], "用户特征保真")
        check(c["request_sha256"] != d["request_sha256"] and len(cache_test.trace) == 3, "逻辑部署冲突")
        check(c["G_group_W"] == d["G_group_W"] == a["G_group_W"], "等值部署")
        emit(out/"audit/live/cache_probes.json", dict(equal_integer_cache_hit=a == b,
             distinct_bindings=c["request_sha256"] != d["request_sha256"], traces=cache_test.trace))
    else:
        check(not any(k.endswith("model_pipeline.joblib") for k in origins), "frozen 读了绝对权重")
        check("catboost" not in sys.modules, "frozen 载入 CatBoost")
    check(len(provider.trace) == len(calls), "唯一请求")
    check({v["request_sha256"] for v in provider.trace} == {v["request_sha256"] for v in calls}, "调用对接")
    for pair in provider.trace:
        check(not set(pair["request"]) & {"B_W", "hours", "count", "N_W", "C_W", "R_W"}, "模板污染")
    emit(out/f"audit/live/{mode}_node.jsonl", provider.trace)
    emit(out/f"audit/live/{mode}_calls.jsonl", calls)
    emit(out/f"audit/live/{mode}_sources.json", dict(verified=provider.session.sources, original_opens=origins,
         anchor6_registry=provider.session.anchor.inputs,
         versions={k: getattr(sys.modules[k], "__version__", None) for k in (
           "catboost", "pandas", "numpy", "sklearn", "scipy", "pyarrow", "joblib") if k in sys.modules}))
    print(json.dumps(dict(mode=mode, requests=len(calls), unique=len(provider.trace),
          python_calls={k: sum(d[k + "_calls"] for d in calls) for k in by_name.values()})))


def validate(out, entries, e1, logs):
    # Deliberately outside the model processes.
    original = rows(NODE/"results/profile_grid.csv")
    snapshot = rows(BASE/"examples/upstream/profile_grid.csv")
    idx = lambda d: (d["ref_id"], float(d["rho"]))
    grid = {idx(d): d for d in original}
    replayed = {idx(d): d for d in e1}
    check(grid == {idx(d): d for d in snapshot} and len(grid) == len(replayed) == 12, "源表")
    check(len(set((d["ref_id"], d["level"], d["rho"]) for d in original)) == 12, "网格键冲突")
    outputs = []
    meta = {}
    for mode in MODES:
        data = [json.loads(s) for s in (out/f"audit/live/{mode}_calls.jsonl").read_text("utf8").splitlines()]
        meta[mode] = json.loads((out/f"audit/live/{mode}_sources.json").read_bytes())
        for call in data:
            key = idx(call)
            raw = grid.get(key)
            call["warnings"] = "|".join(call["warnings"])
            call["in_grid"] = str(raw is not None).lower()
            call["formal"] = "false"
            if raw is not None:
                replay = replayed[key]
                check(call["support_status"] == raw["support_status"] == replay["support_status"], call)
                check(raw["level"] == call["level"] == "L1" and
                      int(raw["gpu_count"]) == call["gpu_count"] and
                      raw["gpu_model"] == call["gpu_model"] and
                      raw["transfer_validation_status"] == call["transfer_validation_status"], call)
                if mode == "artifact":
                    check(call["prediction_key"] == raw["prediction_key"] and call["warnings"] == raw["warnings"], call)
                for k in ("reference_W", "G_group_W", "k"):
                    a, b, c = call[k], float(raw[k]) if raw[k] else None, replay[k]
                    if a is None:
                        check(b is None and c is None, k)
                    else:
                        check(abs(a-b) <= 1e-6 and abs(b-c) <= 1e-6, k)
                        call["minus_grid_" + k] = a-b
                if raw["k"]:
                    check(abs(float(raw["k"]) * float(raw["reference_W"]) - float(raw["G_group_W"])) <= 1e-6, raw)
            outputs.append(call)
    by_mode = {m: {idx(d): d for d in outputs if d["mode"] == m} for m in MODES}
    for key, a in by_mode["frozen"].items():
        b = by_mode["artifact"][key]
        check(a["support_status"] == b["support_status"], key)
        for k in ("reference_W", "k", "G_group_W"):
            if a[k] is None:
                check(b[k] is None, key)
            else:
                check(abs(a[k] - b[k]) <= 1e-6, key)
                b["minus_frozen_" + k] = b[k] - a[k]
    for m in MODES:
        d = by_mode[m]
        check(all(d["P0123", r]["k"] > 1 for r in (.75, .9)), "截断回升")
        check(all(d["P0010", r]["k"] is None for r in (.1, .9)), "超支持")
        check(sum(key in grid for key in d) == 12, "覆盖")
    emit(out/"results/live_points.csv", outputs)
    # Cross-check first-window H1: same homogeneous template, two active groups per host.
    item = json.loads((BASE/"examples/day_first.json").read_bytes())
    h = item["groups"][0]
    request = dict(op="scale", n_on=h["n"], n_all=h["n"], hours=item["duration_s"]/3600,
                   host_id=h["id"], boundary=item["boundary"], installed_ids=list(map(str, range(h["slots"]))),
                   groups=[dict(ids=list(map(str, g["ids"])), W=by_mode["artifact"][g["ref_id"], g["rho"]]["G_group_W"])
                           for g in h["gpu"]], **h["ng"])
    from .live import _session
    response = _session().engine.solve(request)
    check(response["status"] == "scenario", response)
    kw = h["n"]*(sum(z["W"] for z in request["groups"]) + h["ng"]["C_W"] + h["ng"]["R_W"])/1000
    check(abs(kw-response["fleet_kW"]) <= 1e-6, "H1 kW")
    check(abs(kw*request["hours"]-response["energy_MWh"]*1000) <= 1e-6, "H1 kWh")
    emit(out/"audit/live/scale.json", dict(request=request, response=response, independent_kW=kw,
                                          independent_kWh=kw*request["hours"]))
    inputs = []
    for p, h in sorted({**entries, **read_pins()}.items()):
        uses = (["E1"] if p in entries else []) + [mode for mode in MODES if p in meta[mode]["verified"]]
        sha = digest(source(p)) if source(p).is_file() else None
        inputs.append(dict(path=p, branches="|".join(uses), pinned_sha256=h, after_sha256=sha,
                           frozen_source_opens=meta["frozen"]["original_opens"].get(p, 0),
                           artifact_source_opens=meta["artifact"]["original_opens"].get(p, 0)))
        check(not uses or h == sha, p)
    emit(out/"audit/live/sources.csv", inputs)
    capabilities = []
    for tag, label, used, claim, status in [
            ("E1", "grid_snapshot + replay61", entries, "固定发布投影，不能创建新点", "12点回放及全量指标核对"),
            ("E2", "frozen", meta["frozen"]["verified"], "冻结 L1 绝对输出 + B3，未载入绝对工件", "两部署各8点"),
            ("E3", "artifact", meta["artifact"]["verified"], "L1 与 B3 实调，支持完整新特征，未验证迁移", "两部署各8点，变更特征2点，缺列拒绝")]:
        log = logs[tag]
        capabilities.append(dict(stage=tag, requested_mode=label, available="true", source_version=VERSION,
            command=log["command"], exit_code=log["exit_code"], input_sha256=signature(used),
            output_path=f"audit/live/{tag}.json", model_called=str(tag != "E1").lower(),
            support_status=status, missing_dependency="", scope_of_claim=claim))
    emit(out/"audit/capabilities.csv", capabilities)
    print(json.dumps(dict(E1_records=len(entries), E2=len(by_mode["frozen"]), E3=len(by_mode["artifact"]),
                          H1_kW=kw, status="PASS")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=MODES)
    parser.add_argument("--out", type=Path, default=BASE)
    args = parser.parse_args()
    out = args.out.resolve()
    check(out.is_relative_to(BASE) and not out.is_relative_to(BASE/".runtime/kit"), "输出限本阶段及非执行包目录")
    check(__debug__, "不得关闭断言")
    if args.worker:
        worker(args.worker, out)
        return
    WORK.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK, prefix="e1-") as path:
        entries, replayed, replay_log = replay(out, Path(path))
    logs = {"E1": replay_log}
    for tag, m in zip(("E2", "E3"), MODES):
        args = ["-B", "-X", "utf8", "-m", "src.live_audit", "--worker", m, "--out"]
        logs[tag] = command(args + [str(out)], BASE, out, tag, args + ["."])
    check(all(not x["exit_code"] for x in logs.values()), "实调依赖或核对失败，见 audit/live")
    validate(out, entries, replayed, logs)


if __name__ == "__main__":
    main()
