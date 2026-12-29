"""Join Training Step7 revision's host events with an explicit inventory calendar.

The adapter accepts natural quarter-hour boundaries. Step7's in-job F+C1 is
constant. A different phase model requires an event-aware thermal adapter.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import compatibility

STEP7 = Path("Training/step7/revision")
WIDTH = 900
DAY = 86400
PROGRAM = "Step7/revision-1"
PARAMETERS = "Step7/eb61b7c2"


def _require(valid, message):
    if not valid:
        raise ValueError(message)


def _object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "重复的 JSON 键")
    return obj


def _bad(value):
    raise ValueError("训练输入不能使用非有限数值 " + value)


def _number(value, field):
    _require(isinstance(value, (str, float, int)) and type(value) is not bool, field)
    v = float(value)
    _require(math.isfinite(v) and v >= 0, "应为非负有限数 " + field)
    return v


def _edges(row):
    a, b = row["start_s"], row["end_s"]
    if type(a) is str and type(b) is str:
        a, b = int(a), int(b)
    _require(type(a) is int and type(b) is int and 0 <= a < b <= DAY,
             "训练区间须落在当地同一日内，且为正整数秒区间")
    _require(a % WIDTH == b % WIDTH == 0,
             "当前热过程接口仅接收刻钟边界，禁止以刻钟均值替代窗内事件")
    return range(a // WIDTH, b // WIDTH)


def _put(table, key, value, what):
    _require(key not in table, f"{what}同机时间重叠或重复 {key}")
    table[key] = value


def _read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        names = rows.fieldnames or []
        _require(len(names) == len(set(names)), f"{path.name} 表头重复")
        records = list(rows)
    _require(all(None not in r and None not in r.values() for r in records), "列数不符")
    return names, records


def _csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _json(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight(root, data, case, site):
    """Validate clock, installation, assignments and calendar before any calls."""
    name, schedule = case["train_json"], case["state_schedule"]
    _require(name and name == Path(name).name and name.endswith(".json") and schedule.strip(),
             "缺训练日程、状态表选择或文件路径非法")
    start = datetime.fromisoformat(site["start"])
    _require(start.utcoffset() == timedelta(hours=8) and start == start.replace(
        hour=0, minute=0, second=0, microsecond=0) and
        site["duration_s"] == DAY and site["window_s"] == WIDTH, "须为北京时间完整自然日")
    _require(type(site["training_off_kW"]) in (int, float) and site["training_off_kW"] == 0,
             "仅支持显式断电为零，开机空闲请用 idle")
    raw = (data / name).read_bytes()
    req = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object, parse_constant=_bad)
    _require(req.get("op") == "series" and req.get("platform") == "Kestrel_EPYC9554x2_H100x4",
             "训练平台或调用方式不符")
    _require(req["midnight_date"] == start.date().isoformat() and
             (req["utc_offset_min"], req["start_s"], req["end_s"], req["grid_s"]) ==
             (480, 0, DAY, WIDTH), "训练与站点时钟不一致")
    hosts = req["inventory"]
    compatibility.training(req, case, site)
    _require(isinstance(hosts, list) and all(isinstance(h, str) and h.strip() for h in hosts)
             and len(hosts) == len(set(hosts)) == int(case["train_hosts"]) > 0, "训练库存口径不符")
    _require(isinstance(req.get("jobs"), list) and req["jobs"] and
             isinstance(req.get("deployments"), list), "须给出已安排的作业和逐机部署")
    # Only the model's hardware catalogue is read here. No predicted power is imported.
    _, catalog = _read_csv(root / STEP7 / "parameters/frozen.csv")
    sizes = {r["configuration"]: int(r["job_nodes"]) for r in catalog}
    jobs, deployments, state = {}, {}, {}
    for job in req["jobs"]:
        jid = job["job"]
        _require(isinstance(jid, str) and jid.strip() and jid not in jobs, "作业标识为空或重复")
        _require(job["configuration"] in sizes and job.get("gpu_mode") == "F"
                 and job.get("cpu_mode") == "C1" and "gpu_limit" not in job,
                 "本阶段限支持的 F+C1 档位，不限功")
        s = job["scenario"]
        _require(s["model"] == "M0" and s["cpu_domain"] == "RAPL_top0+2_proxy" and
                 isinstance(s["basis"], str) and s["basis"].strip() and
                 type(s["Rp_W"]) in (int, float) and
                 _number(s["Rp_W"], "Rp_W") == _number(case["Rp_W"], "case.Rp_W"),
                 "M0 差额、单位、代理域或情景依据不符")
        jobs[jid] = _edges(job), sizes[job["configuration"]]
    for dep in req["deployments"]:
        h, j = dep["host"], dep["job"]
        _require(h in hosts and j in jobs, "部署主机或作业不在清单")
        cards = dep["active"]
        _require(type(cards) is list and all(type(k) is int and 0 <= k < 4 for k in cards)
                 and len(cards) == len(set(cards)), "卡槽重复或越界")
        for slot in _edges(dep):
            _require(slot in jobs[j][0], "部署超出作业时段")
            _put(deployments, (h, slot), j, "训练部署")
    for slot in range(DAY // WIDTH):
        _require(sum(n for spans, n in jobs.values() if slot in spans) <= len(hosts),
                 "作业计划超过整机库存")
    columns, rows = _read_csv(data / "train_states.csv")
    required = {"schedule", "host", "start_s", "end_s", "state", "job"}
    _require(required <= set(columns) <= required | {"source", "idle_kW"}, "训练状态表字段或单位不符")
    for row in rows:
        if row["schedule"] != schedule:
            continue
        h, j, kind = row["host"], row["job"], row["state"]
        _require(h in hosts and kind in {"active", "idle", "off"}, "状态表设备或状态非法")
        if kind != "idle":
            _require(not row.get("idle_kW"), "在运或断电不能另加空闲输入")
        elif row.get("idle_kW"):
            _require(_number(row["idle_kW"], "idle_kW") > 0, "只有明确断电可计零")
        for slot in _edges(row):
            key = h, slot
            if kind == "active":
                _require(j in jobs and slot in jobs[j][0] and deployments.get(key, j) == j,
                         "在运作业与日程或部署冲突")
            else:
                _require(not j and key not in deployments, "非在运区间与部署冲突")
            _put(state, key, row, "库存状态")
    return start, raw, hosts, deployments, state


def _invoke(root, case, raw, data, out):
    entry = root / STEP7 / "prototype/run.py"
    request = out / "request.json"
    with request.open("xb") as f:
        f.write(raw)
    cmd = [sys.executable, "-B", "-X", "utf8", str(entry), "-", "--out",
           str(out / "raw"), "--case-id", case["case_id"]]
    process = subprocess.run(cmd, cwd=out, input=raw, capture_output=True)
    for name, blob in (("stdout.json", process.stdout), ("stderr.txt", process.stderr)):
        with (out / name).open("xb") as f:
            f.write(blob)
    payload = json.loads(process.stdout) if process.returncode == 0 else {
        "status": "reject", "reason": f"训练模型进程异常 {process.returncode}"}
    record = dict(case_id=case["case_id"], module="Training/step7/revision", cmd=cmd,
                  cwd=str(out), python=sys.version, exit_code=process.returncode,
                  source=str(data / case["train_json"]), source_sha256=_sha(request),
                  states_sha256=_sha(data / "train_states.csv"), schedule=case["state_schedule"],
                  runtime_sha256={p.relative_to(root).as_posix(): _sha(p)
                                  for folder in ("parameters", "prototype")
                                  for p in sorted((root / STEP7 / folder).glob("*")) if p.is_file()},
                  outputs_sha256={p.relative_to(out).as_posix(): _sha(p)
                                  for p in sorted(out.rglob("*")) if p.is_file() and p != request})
    record.update({k: payload.get(k) for k in ("status", "reason", "warning_codes",
                                              "program_version", "parameter_version")})
    _json(out / "call.json", record)
    _require(payload["status"] in {"scenario", "partial", "reject"}, "训练返回状态无法解释")
    if payload["status"] != "reject":
        _require(payload.get("program_version") == PROGRAM and payload.get("parameter_version") == PARAMETERS
                 and not payload.get("reason"), "训练程序、参数版本或调用状态异常")
        _require(all(job["effective_gpu"] == "F" and job["effective_cpu"] == "C1"
                     and job["gpu_limit"]["mode"] == "off" for job in payload["jobs"]),
                 "训练分支或单卡限制与请求不符")
    return payload


def predict(root, data, case, site, out):
    """Return 96 quarter-hour records. Preserve the original Step7 inventory gaps."""
    start, raw, hosts, deployments, states = preflight(root, data, case, site)
    payload = _invoke(root, case, raw, data, out)
    rejected = payload["status"] == "reject"
    events, q15 = {}, {}
    if not rejected:
        for item in _read_csv(out / "raw/hosts.csv")[1]:
            for slot in _edges(item):
                key = item["host"], slot
                _require(item["case_id"] == case["case_id"] and deployments.get(key) == item["job"],
                         "逐机导出跨情景、跨设备或作业不符")
                _put(events, key, item, "逐机导出")
        _require(events.keys() == deployments.keys(), "训练导出未覆盖实际部署")
        for row in _read_csv(out / "raw/q15.csv")[1]:
            slots = _edges(row)
            _require(len(slots) == 1 and row["case_id"] == case["case_id"]
                     and slots[0] not in q15, "训练刻钟导出异常")
            q15[slots[0]] = row
        _require(len(q15) == DAY // WIDTH, "训练刻钟导出不完整")

    results, ledger, idle_rows = [], [], []
    counts = dict(active=0, off=0, idle=0, unknown=0)
    for slot in range(DAY // WIDTH):
        stamp = (start + timedelta(seconds=slot * WIDTH)).isoformat()
        reasons = set()
        if rejected:
            reasons.add("TRAIN_REJECT " + payload["reason"])
        elif float(q15[slot]["unknown_scenario_node_s"]):
            reasons.add(q15[slot]["reason"])
        active = off = idle = 0
        g = c = r = n = idle_sum = 0.0
        active_ok = not reasons
        idle_ok = True
        for h in hosts:
            key = h, slot
            st, event = states.get(key, {}), events.get(key)
            kind = st.get("state", "")
            why = ""
            value = None
            if rejected:
                why = "TRAIN_REJECT"
            elif not kind:
                why = "MISSING_INVENTORY_STATE"
                # A host whose state is unknown may be idle. Do not turn a
                # partial inventory sum into complete idle power or energy.
                idle_ok = False
                if event:
                    active_ok = False
            elif kind == "off":
                off += 1
                value = 0.0
            elif kind == "idle":
                if st.get("idle_kW") and st.get("source", "").strip():
                    value = _number(st["idle_kW"], "idle_kW")
                    idle_sum += value
                    idle += 1
                else:
                    why = "IDLE_POWER_OR_SOURCE_MISSING"
                    idle_ok = False
            elif not event or not event["N_W"]:
                why = (event and event["reason"]) or "ACTIVE_HOST_NOT_COVERED"
                active_ok = False
            else:
                _require(event["job"] == st["job"] and event["active_slots"] == "0|1|2|3"
                         and event["exclusive"] == "true" and event["state"] == "active",
                         "训练在运设备、独占条件或槽位不完整")
                gg, cc, kk, rr, nn = (_number(event[f], f) / 1000.0
                                      for f in ("G_W", "Cp_W", "K_W", "Rp_W", "N_W"))
                _require(abs(gg + cc - kk) < 1e-9 and abs(kk + rr - nn) < 1e-9,
                         "训练逐机分项不闭合")
                g += gg
                c += cc
                r += rr
                n += nn
                active += 1
                value = nn
            if why:
                reasons.add(why)
            counts["unknown" if why else kind] += 1
            ledger.append(dict(site=site["site"], case_id=case["case_id"], slot=slot, start=stamp,
                               duration_s=WIDTH, host=h, state=kind, job=st.get("job", ""),
                               deployment=deployments.get(key), node_kW=value, source=st.get("source", ""),
                               reason=why))
        if not rejected and active_ok:
            _require(abs(n * 1000 - float(q15[slot]["scenario_avg_W"])) < 1e-7,
                     "逐机积分与原始刻钟在运总量不一致")
        idle_rows.append(dict(slot=slot, start=stamp, idle_hosts_known=idle,
                              known_idle_kW=idle_sum if active+idle+off else None,
                              complete_idle_kW=idle_sum if idle_ok and not rejected else None,
                              missing_hosts=len(hosts)-active-idle-off,
                              reason="|".join(sorted(reasons)) if not idle_ok or rejected else ""))
        results.append(dict(slot=slot, start=stamp, active_train_hosts=active,
                            train_gpu_kW=g if active_ok else None, train_cp_kW=c if active_ok else None,
                            train_rp_kW=r if active_ok else None,
                            idle_kW=idle_sum if idle_ok and not rejected else None,
                            train_kW=n + idle_sum if not reasons else None,
                            train_reason="|".join(sorted(reasons)), off_train_hosts=off,
                            idle_train_hosts=idle, known_train_kW=n + idle_sum if active + idle + off else None,
                            train_inventory_coverage=(active + idle + off) / len(hosts)))
    _csv(out / "inventory.csv", ledger)
    _csv(out / "idle_audit.csv", idle_rows)
    _csv(out / "windows.csv", results)
    summary = payload.get("summary", {})
    _json(out / "coverage.json", dict(
        site=site["site"], case_id=case["case_id"], schedule=case["state_schedule"],
        status=payload["status"], reason=payload.get("reason"), warning_codes=payload.get("warning_codes"),
        raw_scenario_inventory_kWh=summary.get("scenario_inventory_kWh"),
        raw_scenario_plan_kWh=summary.get("scenario_plan_kWh"),
        raw_unassigned_node_s=summary.get("unassigned_node_s"),
        joint_host_hours={k: v * WIDTH / 3600 for k, v in counts.items()},
        inventory_coverage=1 - counts["unknown"] / len(ledger),
        valid_s=sum(WIDTH for row in results if row["train_kW"] is not None),
        joint_inventory_kWh=None if any(row["train_kW"] is None for row in results)
        else math.fsum(row["train_kW"] * WIDTH / 3600 for row in results),
        files_sha256={name: _sha(out / name) for name in ("inventory.csv", "windows.csv", "call.json")}))
    return results
