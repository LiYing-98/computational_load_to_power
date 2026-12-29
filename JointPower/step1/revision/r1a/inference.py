"""Read-only bridge to cluster/step1. Grid calculations and model calls use clean interpreters."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _save(p, contents):
    with p.open("x", encoding="utf-8", newline="\n") as f:
        f.write(contents)


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require(condition, why):
    if not condition:
        raise ValueError(why)


def _prepare(root, data, case, site):
    from src.build import bind
    from src.io1 import load, csvrows
    from src.engine import Grid, _preflight

    layout = load(data / "layout.json")
    demand = csvrows(data / "demand.csv")
    _require(layout.get("mode") == "grid_snapshot", "主批须显式选择 grid_snapshot")
    _require(layout.get("shared_W") is None, "推理服务器层禁止提前纳入机外共享功率")
    _require(layout.setdefault("site", site["site"]) == site["site"], "推理部署跨站")
    groups = layout["groups"]
    _require("pool" not in layout, "本阶段仅支持按同质主机组给出 C 与 R，不接收跨组池")
    for g in groups:
        ng = g.get("ng") or {}
        _require(ng.get("route") == "split" and "B_W" not in ng and
                 ng.get("C_W") is not None and ng.get("R_W") is not None,
                 "本阶段分项须完整提供每台 C_W 和 R_W，不接受直接 B 或同时提供 B")
    count = sum(g["n"] if "n" in g else len(g["host_ids"]) for g in groups)
    _require(count == int(case["infer_hosts"]) > 0, "推理安装清单与情景台数不符")
    if case.get("train_json") and any("host_ids" in g for g in groups):
        request = (data / case["train_json"]).resolve()
        _require(request.parent == data, "训练清单路径须位于输入目录")
        train_names = set(load(request)["inventory"])
        for g in groups:
            _require(train_names.isdisjoint(g.get("host_ids", [])), "推理与训练物理主机重叠")
    services = {u["service"] for g in groups for u in g.get("gpu", []) if u["kind"] == "run"}
    _require(bool(services) and services.isdisjoint({"slot", "start", "duration_s", "site", "series", "case_id"}),
             "缺少推理服务部署或服务名冲突")
    _require(len(demand) == 96 and site["duration_s"] == 86400 and site["window_s"] == 900,
             "需要一日 96 条自然刻钟的逐服务需求和部署信息")
    required = {"slot", "start", "duration_s"} | services
    _require(required <= set(demand[0]) <= required | {"site", "series", "case_id"},
             "部署与需求列不符，需逐服务相对需求和时钟，不能用请求或 token 总量替代")
    first = dt.datetime.fromisoformat(site["start"])
    _require(first.utcoffset() == dt.timedelta(hours=8) and first.time() == dt.time(),
             "首窗须为 UTC+08:00 当地零点")
    for i, item in enumerate(demand):
        for key, value in (("site", site["site"]), ("series", site["source_series"]), ("case_id", case["case_id"])):
            _require(item.get(key, value) == value, f"推理需求跨站或混入其他序列 {key}")
        start = first + dt.timedelta(seconds=i * 900)
        _require(item["slot"] == str(i) and item["duration_s"] == "900" and
                 item["start"] == start.isoformat(timespec="seconds"), f"需求第 {i} 窗重复、错位或时长无效")
    qs = bind(layout, demand, series=case["case_id"])
    grid = Grid(data / "profile_grid.csv")
    for q in qs:
        _preflight(q, grid)  # upstream inventory and physical constraints, no prediction
    return qs, grid


def _project(x):
    def kw(key):
        return None if x[key] is None else x[key] / 1000
    return dict(slot=x["slot"], start=x["start"], infer_run_kW=kw("run_W"), infer_nonrun_kW=kw("idle_W"),
                infer_gpu_kW=kw("G_W"), infer_cpu_kW=kw("C_W"), infer_residual_kW=kw("R_W"),
                infer_kW=x["server_kW"], infer_reason=x["reason"])


def _calculate(root, data, case, site, out, mode):
    from src.engine import solve

    qs, provider = _prepare(root, data, case, site)
    if mode == "check":
        return None
    if mode != "grid_snapshot":
        from src import live
        live.WORK = out / "scratch"
        provider = live.Live()
        _require(not provider.error, provider.error)
        for q in qs:
            q["mode"] = mode
    _save(out / "requests.jsonl", "".join(_json(q) + "\n" for q in qs))
    responses = [solve(q, provider) for q in qs]
    _save(out / "responses.jsonl", "".join(_json(x) + "\n" for x in responses))
    if mode != "grid_snapshot":
        _save(out / "node.jsonl", "".join(_json(r) + "\n" for r in provider.trace))
        _save(out / "verified_sources.json", _json(provider.session.sources))
    with (out / "instances.csv").open("x", encoding="utf-8", newline="") as f:
        fields = "site series slot start group_id service ids ref_id rho instances reference_W k G_group_W support_status reason prediction_key request_sha256".split()
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        w.writeheader()
        for x in responses:
            for c in x["calls"]:
                w.writerow({**c, **{k: x[k] for k in fields[:4]}})
    for q, x in zip(qs, responses):
        _require(x["status"] in ("scenario", "partial"), x["reason"])
        _require(all(q[k] == x[k] for k in ("site", "series", "case_id", "slot", "start", "duration_s", "mode"))
                 and x["boundary"] == "AC_input" and x["formal"] is False and x["shared_kW"] is None
                 and x["hosts"] == int(case["infer_hosts"]), "推理输出身份或边界不匹配")
    return [_project(x) for x in responses]


def _call(root, data, case, site, out=None, mode="check", python=None):
    import compatibility
    root, data = Path(root).resolve(), Path(data).resolve()
    compatibility.inference(data, case, site)
    if out is not None:
        out = Path(out).resolve()
        out.mkdir(parents=True, exist_ok=True)
        _require(not any(out.iterdir()), "推理输出目录非空")
    cmd = [str(python or sys.executable), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--worker"]
    args = dict(root=str(root), data=str(data), case=case, site=site, out=str(out) if out else None, mode=mode)
    env = os.environ.copy()
    if out:
        env.update(TMP=str(out), TEMP=str(out), TMPDIR=str(out), MPLCONFIGDIR=str(out / "mpl"))
    proc = subprocess.run(cmd, input=_json(args).encode(), capture_output=True, cwd=out or Path(__file__).parent, env=env)
    err = proc.stderr.decode("utf-8", "replace")
    if out:
        _save(out / "stderr.txt", err)
        _save(out / "stdout.json", proc.stdout.decode("utf-8", "replace"))
        src = root / "cluster/step1/src"
        record = dict(module="cluster/step1", entry="src.build.bind → src.engine.solve", mode=mode,
                      version="cluster 45aa89f4 / Node 6.2 / research 6.1 / L1 + B3",
                      command=cmd, parameters=args, exit_code=proc.returncode,
                      source_sha256={p.name:_hash(p) for p in sorted(src.glob("*.py"))},
                      input_sha256={n:_hash(data/n) for n in ("layout.json", "demand.csv", "profile_grid.csv")},
                      files_sha256={p.name:_hash(p) for p in sorted(out.iterdir()) if p.is_file()})
        _save(out / "call.json", _json(record))
    if proc.returncode:
        raise ValueError(err.strip() or "推理进程失败")
    return json.loads(proc.stdout)


def preflight(root, data, case, site):
    """Check the entire demand day, site and per-machine inventory before dispatch."""
    return _call(root, data, case, site)


def predict(root, data, case, site, out):
    """Only exact released values; invalid and unobserved demand remain gaps."""
    return _call(root, data, case, site, out, "grid_snapshot")


def _worker():
    params = json.load(sys.stdin)
    root = Path(params["root"])
    sys.path.insert(0, str(root / "cluster/step1"))
    result = _calculate(root, Path(params["data"]), params["case"], params["site"],
                        Path(params["out"]) if params["out"] else None, params["mode"])
    print(_json(result))


def compare(root, data, out, python, mode):
    """Regenerate a day independently from released points and from a verified model."""
    with (data / "cases.csv").open(encoding="utf-8-sig", newline="") as f:
        case = next(r for r in csv.DictReader(f) if r["case_id"] == "E1")
    site = json.loads((data / "site.json").read_text(encoding="utf-8-sig"))
    out.mkdir(parents=True, exist_ok=False)
    grid = predict(root, data, case, site, out / "grid_snapshot")
    actual = _call(root, data, case, site, out / mode, mode, python=python)
    rows = []
    def read(name, fname="responses.jsonl"):
        return [json.loads(s) for s in (out / name / fname).read_text(encoding="utf-8").splitlines()]
    for a, b, q, x in zip(grid, actual, read("grid_snapshot"), read(mode), strict=True):
        _require(a["start"] == b["start"] and a["slot"] == b["slot"], "推理输出错窗")
        joint = list(zip(q["calls"], x["calls"], strict=True))
        _require(all(all(u[k] == v[k] for k in ("path","service","ref_id","rho","ids","n")) for u,v in joint),
                 "失配的卡组")
        def diff(u, v):
            return u - v if u is not None and v is not None else None
        group = [diff(v["G_group_W"], u["G_group_W"]) for u,v in joint]
        rows.append(dict(slot=a["slot"], start=a["start"], grid_kW=a["infer_kW"], live_kW=b["infer_kW"],
                         delta_kW=diff(b["infer_kW"],a["infer_kW"]), calls=len(joint),
                         max_abs_group_delta_W=max(map(abs,group)) if None not in group else None,
                         support_match=all(u["support_status"] == v["support_status"] for u,v in joint),
                         status=x["status"], reason=x["reason"]))
    with (out / "comparison.csv").open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    trace = read(mode,"node.jsonl")
    errors = [abs(r["delta_kW"]) for r in rows if r["delta_kW"] is not None]
    groups = [r["max_abs_group_delta_W"] for r in rows if r["max_abs_group_delta_W"] is not None]
    ok = (len(rows) == len(errors) == len(groups) == 96 and max(errors) <= 1e-6 and max(groups) <= 1e-6
          and all(r["support_match"] for r in rows) and bool(trace))
    summary = dict(mode=mode, ok=ok, scenario="E1", valid_windows=len(errors), model_requests=len(trace),
                   calls=sum(r["calls"] for r in rows), max_abs_delta_kW=max(errors,default=None),
                   max_abs_group_delta_W=max(groups,default=None), source="same_model_comparison", formal=False)
    _save(out / "summary.json", _json(summary))
    print(_json(summary))
    _require(ok, "权重实调与发布点未能完整按窗复核")


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        _worker()
    else:
        parser = argparse.ArgumentParser()
        for field in ("root", "data", "out"):
            parser.add_argument("--" + field, type=Path, required=True)
        parser.add_argument("--python", type=Path, default=Path(sys.executable))
        parser.add_argument("--mode", choices=("artifact","frozen"), default="artifact")
        args = parser.parse_args()
        compare(args.root.resolve(), args.data.resolve(), args.out.resolve(), args.python.resolve(), args.mode)
