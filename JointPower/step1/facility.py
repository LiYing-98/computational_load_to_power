"""One-way adapters for External. No calibration, policy selection or PUE shortcut."""
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

IT = "External/IT/step1"
DX = "External/Cooling/step1/revision"
AUX = "External/Auxiliary/step1"
PSD = "External/PSD/step1"
WEATHER = "site series start duration_s T_out_C solar_W_m2 evidence".split()
SERVER = "slot start duration_s hosts server_kW spatial_level boundary scope_id series".split()
VERSIONS = {"IT": "1.0.1", "Cooling": "1.0.2", "Auxiliary": "1.0.0", "PSD": "1.0.0"}
STEP = Path(__file__).resolve().parent


def _check(test, msg):
    if not test:
        raise ValueError(msg)


def _load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def _csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        _check(len(set(reader.fieldnames or ())) == len(reader.fieldnames or ()), "重复表头")
        return list(reader)


def _num(x, name):
    _check(type(x) in (int, float) and math.isfinite(x) and x >= 0, f"{name} 须非负有限")
    return float(x)


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(root):
    return [root / IT / f for f in ("batch.py", "external.py", "data/catalog.csv", "data/profile.json")] + [
        *sorted((root / DX / "cooling").glob("*.py")), root / DX / "configs/demo.json",
        root / DX / "examples/day.json", root / DX / "examples/modes.json",
        root / DX / "data/it_day.csv", root / DX / "data/weather.csv",
        root / AUX / "auxiliary.py", root / PSD / "psd.py"]


def preflight(root, data, case, site):
    """Validate all thermal inputs and the joint clock before model invocation."""
    for path in _sources(root):
        _check(path.is_file(), f"缺少上游文件 {path}")
    cfg = _load(root / DX / "examples/day.json")
    meta = _load(root / DX / "configs/demo.json")["clock"]
    _check(site["formal"] is False and site["thermal_mode"] == "A" and
           site["thermal_file"] == DX + "/examples/day.json" and
           site["thermal_template"] == cfg["id"] == "DX_DAY_V1" and
           site["external_profile"] == "demo32", "设施适配器仅支持 demo32、DX_DAY_V1 正常 A 合成情景")
    _check(site["conditioned_zones"] == 1 and type(site["conditioned_zones"]) is int and
           _num(site["it_heat_fraction"], "it_heat_fraction") == cfg["room"]["it_heat_fraction"] == 1,
           "单区散热比例不正确")
    _check(all(site[k] == meta[k] for k in ("site", "start", "duration_s", "evidence"))
           and site["source_series"] == meta["series"] and site["window_s"] == 900
           and type(site["window_s"]) is int and type(site["duration_s"]) is int,
           "仅支持演示配置的单日同站自然刻钟时标")
    for k in ("eta_IT", "eta_nonIT"):
        _check(0 < _num(site[k], k) <= 1, f"{k} 应在 (0,1] 范围")
    if site["fixed_kW"] is not None:
        power = _num(site["fixed_kW"], "fixed_kW")
        detail = site.get("aux_breakdown_kW")
        if detail is not None:
            _check(isinstance(detail, dict) and
                   abs(math.fsum(_num(x, k) for k, x in detail.items()) - power) <= 1e-9,
                   "辅助清单与固定电负荷不一致，修改总量时须同步说明清单或移除分项")
    t0 = datetime.fromisoformat(site["start"])
    delta = float(case["dT_C"])
    low, high = cfg["plant"]["outside_domain_C"]
    met = _rows(data / "weather.csv")
    _check(len(met) == 96, "需完整 96 窗气象")
    for n, row in enumerate(met):
        stamp = (t0 + timedelta(seconds=n * site["window_s"])).isoformat()
        _check(set(row) == set(WEATHER) and row["site"] == site["site"] and
               row["series"] == site["source_series"] and row["evidence"] == site["evidence"]
               and row["start"] == stamp and int(row["duration_s"]) == site["window_s"],
               f"气象窗 {n} 站点、系列、来源、单位或时钟冲突")
        _check(low <= float(row["T_out_C"]) + delta <= high, f"气象窗 {n} 超出制冷效率域")
        _num(float(row["solar_W_m2"]), "solar_W_m2")
    return met


def _station(servers, met, site, case):
    expected = int(case["infer_hosts"]) + int(case["train_hosts"])
    _check(expected > 0, "缺少装机清单")
    selected = []
    for s in servers:
        _check(set(s) == set(SERVER), "仅接收服务器交流输入，禁止混入其他单位、分项或下游值")
        _check(s["series"] == case["case_id"] and s["boundary"] == "AC_input", "计量边界或情景错误")
        if s["spatial_level"] == "rack_group":
            continue
        _check(s["spatial_level"] == "site" and s["scope_id"] == site["site"], "站点错误")
        i = len(selected)
        _check(i < len(met) and type(s["slot"]) is int and s["slot"] == i and
               s["start"] == met[i]["start"] and type(s["duration_s"]) is int and
               s["duration_s"] == site["window_s"], "服务器时钟冲突")
        _check(type(s["hosts"]) is int and s["hosts"] == expected, "装机数不符")
        power = s["server_kW"]
        if power is not None:
            _num(power, "server_kW")
        selected.append(dict(s, site=site["site"], server_status="scenario" if power is not None else "partial"))
    _check(len(selected) == len(met), "站点窗口不足，不能从机架推定全站")
    return selected


def predict(root, data, case, site, out, servers):
    """Run four versioned modules in an isolated process. All outputs are new."""
    met = preflight(root, data, case, site)
    station = _station(servers, met, site, case)
    weather = [dict(r, series=case["case_id"], T_out_C=float(r["T_out_C"]) + float(case["dT_C"]),
                    duration_s=int(r["duration_s"]), solar_W_m2=float(r["solar_W_m2"])) for r in met]
    out.mkdir(exist_ok=True, parents=True)
    _check(not any(out.iterdir()), "设施输出目录必须为空")
    _csv(out / "server.csv", station)
    _csv(out / "weather.csv", weather)
    _save(out / "request.json", dict(case=case, site=site, source_weather_sha256=_digest(data / "weather.csv"),
                                    omitted_rack_rows=len(servers)-len(station)))
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), str(root), str(out)]
    proc = subprocess.run(cmd, cwd=out, capture_output=True, encoding="utf-8", errors="replace")
    _save(out / "process.json", dict(command=cmd, cwd=str(out), exit_code=proc.returncode,
                                    stdout=proc.stdout, stderr=proc.stderr))
    if proc.returncode:
        raise RuntimeError(f"设施联调异常，见 {out / 'process.json'}\n{proc.stderr}")
    return _load(out / "projection.json")


def _thermal(cooling, cfg, clock, it, weather):
    series = cooling.align(it, weather, **clock)
    run = cooling.simulate(series, cfg)
    summary = cooling.summarize(run)
    raw = list(cooling.windows(run))
    grouped = {}
    for tick, point in run.pairs():
        grouped.setdefault(tick.span.slot, []).append((tick.sec, point))
    records = {}
    for w in raw:
        group = grouped[w["slot"]]
        seconds = w["duration_s"]
        stats = dict(substeps=len(group), T_start_C=group[0][1].T0_C,
                     Q_last_kWth=group[-1][1].Q_cool_kW,
                     cop=math.fsum(sec * p.cop for sec, p in group) / seconds,
                     ramp_limited=any(p.ramp_limited for _, p in group),
                     capacity_limited=any(p.capacity_limited for _, p in group),
                     heat_deficit=any(p.Q_short_kW > 1e-9 for _, p in group),
                     forced_jump=any(p.forced_jump for _, p in group))
        records[w["slot"]] = {**w, **stats}
    return records, summary


def _cool_row(record, summary, i, met):
    fields = ("T_start_C T_min_C T_max_C T_end_C in_band Q_last_kWth cop ramp_limited "
              "capacity_limited heat_deficit forced_jump substeps").split()
    heat = "Q_load Q_cool Q_short Q_it Q_light Q_other Q_solar Q_env Q_air".split()
    valid = record and record["duration_s"] == met["duration_s"]
    if not valid:
        stopped = summary["valid_s"] < i * met["duration_s"]
        values = dict.fromkeys(fields + [k + "_kWth" for k in heat])
        return dict(values, cooling_status="stopped" if stopped else summary["status"],
                    cooling_reason="无独立热重启状态" if stopped else summary["reason"],
                    cooling_valid_s=record["duration_s"] if record else 0, cooling_kW=None)
    _check(record["start"] == met["start"] and record["mode"] == "A", "制冷窗映射冲突")
    values = {k: record[k] for k in fields}
    for k in heat:
        values[k + "_kWth"] = record[k + "_kWhth"] * 3600 / record["duration_s"]
    return dict(values, cooling_status="scenario" if record["in_band"] else "out_of_band",
                cooling_reason="" if record["in_band"] else "超出温带",
                cooling_valid_s=record["duration_s"], cooling_kW=record["P_cool_kW"])


def _worker(root, out):
    # Isolate upstream modules with common names from the calling process.
    sys.path[:0] = [str(root / path) for path in (IT, DX, AUX, PSD)]
    import batch
    import cooling
    from cooling.batch import load_case
    import auxiliary
    import psd
    versions = dict(IT=batch.VERSION, Cooling=cooling.__version__, Auxiliary=auxiliary.__version__,
                    PSD=psd.__version__)
    _check(versions == VERSIONS, f"模型版本不匹配 {versions}")
    request = _load(out / "request.json")
    site, case = request["site"], request["case"]
    calls = []
    def log(module, method, files_in, files_out, status):
        def hashes(names):
            return {f: _digest(out / f) for f in names}
        calls.append(dict(module=module, version=versions[module], method=method, status=status,
                          inputs=hashes(files_in), outputs=hashes(files_out), returned=True))
    profile = {"profile": site["external_profile"]}
    it_summary = batch.run(out / "server.csv", out / "it.csv", profile,
                           start=site["start"], seconds=site["duration_s"])
    log("IT", "batch.run", ["request.json", "server.csv"], ["it.csv", "it.summary.json"], it_summary["counts"])
    it = _rows(out / "it.csv")
    weather = _rows(out / "weather.csv")
    for r, w in zip(it, weather, strict=True):
        _check(r["site"] == r["scope_id"] == site["site"] and r["spatial_level"] == "site" and
               r["boundary"] == "AC_input" and r["series"] == w["series"] == case["case_id"] and
               r["start"] == w["start"] and r["external_formal"] == "false", "机外输出与目标时空边界冲突")
        _check(r["combined_it_status"] in ("scenario", "partial") and
               r["shared_status"] == "scenario" and
               (r["combined_it_status"] == "scenario") == bool(r["it_kW"]), "机外输出拒绝或缺失")
        w.update(duration_s=int(w["duration_s"]), T_out_C=float(w["T_out_C"]), solar_W_m2=float(w["solar_W_m2"]))

    # Only configuration and clock come from the reference template. No archived IT enters the solver.
    _, cfg, _, meta = load_case(template="demo")
    clock = dict(meta["clock"], series=case["case_id"])
    _save(out / "thermal.json", dict(config=cfg, clock=clock, mode=site["thermal_mode"],
                                    zone="unspecified -> single DX_DAY_V1", formal=False))
    controls, summary = _thermal(cooling, cfg, clock, it, weather)
    _save(out / "cooling.json", dict(summary=summary, windows=list(controls.values())))
    log("Cooling", "cooling.align + simulate + windows + summarize", ["thermal.json", "it.csv", "weather.csv"],
        ["cooling.json"], summary["status"])
    times = [dict(start=w["start"], duration_s=w["duration_s"]) for w in weather]
    aux_input = dict(windows=times, fixed_kW=site["fixed_kW"])
    _save(out / "aux_input.json", aux_input)
    aux = auxiliary.series(**aux_input)
    _save(out / "aux.json", aux)
    log("Auxiliary", "auxiliary.series", ["aux_input.json"], ["aux.json"], aux["summary"]["status"])
    result, loads = [], []
    for i, (r, w, a) in enumerate(zip(it, weather, aux["rows"], strict=True)):
        _check(int(r["slot"]) == i and r["start"] == a["start"] and int(r["duration_s"]) == a["duration_s"],
               "机外、辅助时标冲突")
        trace = json.loads(r["external_trace"])
        point = dict(slot=i, start=r["start"], T_out_C=w["T_out_C"], solar_W_m2=w["solar_W_m2"],
                     shared_blocks=trace["profile"]["blocks"], shared_status=r["shared_status"],
                     combined_it_status=r["combined_it_status"], external_formal=False,
                     other_aux_kW=a["other_aux_kW"], auxiliary_status=a["status"],
                     external_reason=r["external_reason"],
                     **{f"{k}_version": v for k, v in versions.items()})
        for k in ("network_kW", "storage_kW", "rack_it_kW", "shared_kW", "it_kW"):
            point[k] = float(r[k]) if r[k] else None
        point.update(_cool_row(controls.get(i), summary, i, w))
        result.append(point)
        loads.append(dict(times[i], **{k: point[k] for k in ("it_kW", "cooling_kW", "other_aux_kW")}))
    psd_input = dict(rows=loads, eta_IT=site["eta_IT"], eta_nonIT=site["eta_nonIT"])
    _save(out / "psd_input.json", psd_input)
    power = psd.series(**psd_input)
    _save(out / "psd.json", power)
    log("PSD", "psd.series", ["psd_input.json"], ["psd.json"], power["summary"]["status"])
    for r, p in zip(result, power["rows"], strict=True):
        _check(r["start"] == p["start"], "供电窗口未对齐")
        for k in ("center_kW", "supply_loss_kW", "it_supply_loss_kW", "cooling_supply_loss_kW",
                  "aux_supply_loss_kW", "known_center_kW"):
            r[k] = p[k]
        r["psd_status"] = p["status"]
        missing = "供电缺项 " + ",".join(p["missing_fields"]) if p["missing_fields"] else ""
        r["facility_reason"] = "；".join(filter(None, (r["external_reason"], r["cooling_reason"], missing)))
    _save(out / "projection.json", result)
    _save(out / "calls.json", dict(root=str(root), out=str(out), calls=calls, python=sys.version,
                                    sources={p.relative_to(root).as_posix(): _digest(p) for p in _sources(root)},
                                    result_sha256=_digest(out / "projection.json")))
    print(json.dumps(dict(case=case["case_id"], versions=versions, status=power["summary"]["status"])))


if __name__ == "__main__":
    _worker(Path(sys.argv[1]), Path(sys.argv[2]))
