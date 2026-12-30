"""Independent process replay, interface parity and site-IT-only exchange checks.

Run: python -B -X utf8 tests/joint/run.py runs/joint_new
Creates new evidence only. A full replay also requires revision, revision_2 and
the local JointPower/step1/revision_1_1 evidence tree; no upstream code executes.
"""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
SRC = HERE / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(1, str(HERE / "handoff"))
import cooling21 as cool
import bridge21
import settings21
import years21
from example import electrical_port

VERSION = "cooling21/2.1.2"
EVENTS = "switches protections fc_lock_sets fc_lock_clears fc_limited_entries fc_limited_takeovers".split()
SUMS = ("duration_s valid_s known_cool_kWh E_DX_kWh E_FC_kWh Q_DX_kWh Q_FC_kWh DX_s FC_s out_band_s "
        "shortfall_kWh heat_deficit_kWh signed_heat_kWh fc_limited_s unmet_s capped_s ramp_limited_s double_short_s thermal_short_s").split()
LOG = []


def need(test, label):
    if not test:
        raise ValueError(label)


def same(x, y, label):
    need(math.isclose(x, y, abs_tol=1e-6, rel_tol=1e-9), f"{label}: {x} vs {y}")


def sha(path):
    with path.open("rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def rel(path):
    return path.relative_to(HERE).as_posix()


def load(path):
    return json.loads(path.read_text("utf-8-sig"))


def save(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as h:
        json.dump(obj, h, ensure_ascii=False, allow_nan=False, indent=2)
        h.write("\n")


def spawn(*args):
    argv = [rel(k) if isinstance(k, Path) else k for k in args]
    flags = (["-I"] if argv[0]!="src/bridge21.py" else ["-E", "-s"]) + ["-B","-X","utf8"]
    p = subprocess.run([sys.executable, *flags, *argv],
                       cwd=HERE, capture_output=True, encoding="utf8")
    # Production file scripts use adjacent module imports and run without -I.
    LOG.append(dict(command=["python", *flags] + argv, exit=p.returncode,
                    stdout=p.stdout.replace(str(HERE), "."), stderr=p.stderr.replace(str(HERE), ".")))
    need(p.returncode == 0, str(LOG[-1]))


def fixtures(config, lengths, data):
    def ts(s):
        return (datetime.fromisoformat(config["start"]) + timedelta(seconds=s)).isoformat()
    t = 0
    result = []
    for sec, spec in zip(lengths, data, strict=True):
        kw, to, extra, action = spec
        x = dict(start=ts(t), duration_s=sec, site_id=config["site_id"],
                 boundary="site_IT_AC_input", it_kW=kw, T_out_C=to,
                 solar_W_m2=0, source="synthetic")
        x.update(extra)
        result.append((x, action))
        t += sec
    return result


def drive(kw=500, to=-5, action=None, **extra):
    return kw, to, extra, action or {}


def audit_heat(rows):
    # All generated test fixtures in this module use the C room, no adjoining surface.
    worst, total, scale, n = 0., [], [], 0
    for y in rows:
        known = []
        for s in y["segments"]:
            length = s["duration_s"]
            q = y["it_kW"] + 4 + 1.185 * (s["T_out_C"] - s["T_decision_C"])
            same(q, s["Q_load_kW"], "true outdoor temperature and held input")
            err = 30150 * (s["T1_C"] - s["T0_C"]) - (q - s["Q_act_kW"]) * length
            flow = (abs(q) + abs(s["Q_act_kW"])) * length
            need(abs(err) <= max(1e-6, 1e-9 * max(1., flow)), "segment balance")
            worst = max(worst, abs(err))
            total.append(err)
            scale.append(flow)
            known.append(s["P_cool_kW"] * length / 3600)
            n += 1
        same(math.fsum(known), y["known_cool_kWh"], "actual electrical integral")
        port = electrical_port(y)
        if y["complete"]:
            same(port * y["duration_s"] / 3600, math.fsum(known), "PSD integral")
            same(y["E_DX_kWh"] + y["E_FC_kWh"], y["E_cool_kWh"], "mode integral")
        else:
            need(y["E_cool_kWh"] is y["P_cool_kW"] is y["cooling_kW"] is y["cooling_kWh"]
                 is y["next_state"] is port is None, "unknown full window")
    residual = math.fsum(total)
    limit = max(1e-6, 1e-9 * max(1., math.fsum(scale)))
    need(abs(residual) <= limit, "window balance")
    return dict(n=n, max_abs_kJ=worst, residual_kJ=residual, tol_kJ=limit)


def totals(rows):
    return {k: math.fsum(y[k] for y in rows) for k in EVENTS + SUMS}


def check_pair(a, b):
    x, y = totals(a), totals(b)
    for k in EVENTS:
        need(x[k] == y[k], "repeated event " + k)
    for k in SUMS:
        same(x[k], y[k], k)
    full, parts = a[-1]["next_state"], b[-1]["next_state"]
    need(full is not None and full == parts, "different complete state after report cut")
    return dict(total=x, split=y, checksum=full["checksum"], phase_us=full["phase_us"],
                max_delta=max(abs(x[k]-y[k]) for k in x), balance=audit_heat(b))


def probe(out, name, jobs, old=False):
    src, target = out / (name + "_inputs.json"), out / (name + "_outputs.json")
    save(src, jobs)
    spawn("tests/joint/worker.py", src, target, *(["--old"] if old else []))
    data = load(target)
    if not old:
        need(data["version"] == VERSION and all(sha(SRC / (k+".py")) == v for k, v in data["source"].items()),
             "subprocess release")
    return data["cases"]


def job(cfg, policy, records, state=None, reject=False):
    return dict(config=cfg, strategy=policy, records=records, state=state, reject=reject)


def cut_checks(out):
    before, immediate, task, resumes = {}, {}, {}, {}
    spec = load(HERE / "configs/C.json")
    for policy in ("fixed", "capacity"):
        lock = deepcopy(spec)
        lock["fc"]["Q_limit_kWth"] = 400
        lock["control"]["q_initial"] = 200
        wave = deepcopy(spec)
        wave["fc"]["Q_limit_kWth"] = 400
        cold = drive(405.8725, 15.5)
        steady = drive(614, 14.99)
        cross = deepcopy(spec)
        cross.update(start="2026-01-31T23:59:53+08:00", end_exclusive="2026-02-01T00:14:53+08:00")
        cap = drive(628, 14.8, dict(control_mode="B", cap_kW=22))
        adjust = drive(525, 15.2, dict(control_mode="C", set_C=23.7))
        cases = [
            ("8s", lock, [8], [cold], [6, 2], [cold, cold], 1),
            ("10s", lock, [10], [cold], [6, 2, 2], [cold]*3, 1),
            ("900s", spec, [900, 900], [drive(150, 14.99), steady],
             [900, 7, 893], [drive(150, 14.99), steady, steady], 2),
            ("midnight", cross, [7, 10, 883], [drive(160, 14.99), cap, adjust],
             [3, 4, 2, 8, 3, 880], [drive(160, 14.99)]*2 + [cap]*2 + [adjust]*2, 2),
            ("minute_lock", wave, [60]*4, [cold, drive(406.2725, 15.5), cold, drive(403, 15.5)],
             [60]*4, [cold, drive(406.2725, 15.5), cold, drive(403, 15.5)], 2)]
        for tag, cfg, lengths, values, split, divided, cut in cases:
            key = policy + "_" + tag
            full, part = fixtures(cfg, lengths, values), fixtures(cfg, split, divided)
            before[key] = job(cfg, policy, part[:cut])
            immediate[key] = job(cfg, policy, full)
            task[key] = (cfg, policy, part[cut:])
    heads = probe(out, "prefix", before)
    full = probe(out, "continuous", immediate)
    # Exercise the v2.1.1 transient flags on exactly the same second-step transition.
    old_jobs = {}
    for policy in ("fixed","capacity"):
        key = policy + "_8s"
        old_jobs[key] = immediate[key]
        old_jobs[key+"_split"] = job(task[key][0], policy, before[key]["records"] + task[key][2])
    old = probe(out, "v211_events", old_jobs, True)
    for k, (cfg, policy, rest) in task.items():
        checkpoint = heads[k]["data"][-1]["next_state"]
        need(checkpoint is not None, "unexpected cutoff")
        resumes[k] = job(cfg, policy, rest, checkpoint)
    tail = probe(out, "restart", resumes)
    answer = {}
    for k in task:
        a = full[k]["data"]
        b = heads[k]["data"] + tail[k]["data"]
        need(all(x["complete"] for x in a + b), k)
        cp = resumes[k]["state"]
        result = check_pair(a, b)
        if k.endswith(("8s", "10s")):
            need(cp["fc_cap_lock"] and cp["phase_us"] == 1000000 and
                 result["total"]["switches"] == result["total"]["fc_lock_sets"] == 1, "no event on second native step")
            need(not b[1]["switches"] and not b[1]["fc_lock_sets"], "duplicated edge")
        if k.endswith("8s"):
            lhs, rhs = [old[i]["data"][-1]["next_state"] for i in (k, k+"_split")]
            need(lhs["checksum"]!=rhs["checksum"],"v2.1.1 transient not exposed")
            changed = [name for name,v in lhs["hold"]["row"].items() if rhs["hold"]["row"][name]!=v]
            need("fc_lock_set" in changed and lhs["T_C"]==rhs["T_C"] and lhs["Q_prev_kW"]==rhs["Q_prev_kW"],
                 "v2.1.1 cut mismatch not isolated")
            result.update(legacy_hold_differences=changed, legacy_checksum_pair=[lhs["checksum"], rhs["checksum"]])
        if k.endswith("900s"):
            need(cp["phase_us"] == 2000000 and result["total"]["unmet_s"] > 0, "nontrivial ramp")
        if k.endswith("minute_lock"):
            need(cp["fc_cap_lock"] and b[2]["next_state"]["fc_cap_lock"] and not b[3]["next_state"]["fc_cap_lock"] and
                 result["total"]["fc_lock_sets"] == result["total"]["fc_lock_clears"] == 1, "lock not retained or released")
        if k.endswith("midnight"):
            need(cp["start"] == "2026-02-01T00:00:00+08:00" and cp["phase_us"] == 2000000 and
                 result["total"]["capped_s"] > 0 and b[-1]["segments"][0]["set_C"] == 23.7, "inactive cross-day controls")
        answer[k] = dict(cut=cp["start"], phase_at_cut=cp["phase_us"], lock_at_cut=cp["fc_cap_lock"], **result)
    return answer


def faults(out):
    spec = load(HERE / "configs/C.json")
    prev = HERE.parent / "revision_2"
    historical = load(prev / "configs/C.json")
    first = fixtures(historical, [7], [drive(150, 14.99)])
    original = probe(out, "v211", {"real": job(historical, "fixed", first)}, True)["real"]["data"][0]["next_state"]
    need(original["version"] == "cooling21/2.1.1", "legacy control")
    cfg = deepcopy(spec)
    cfg["dx"].update(outside_domain_C=[-12.25, 45], cop_min_outdoor_C=10.75)
    sample = fixtures(cfg, [7, 3], [drive(), drive()])
    cp = probe(out, "valid", {"real": job(cfg, "fixed", sample[:1])})["real"]["data"][0]["next_state"]
    probes = {}
    for tag, obj, key, value in [
            ("DX_domain", "dx", "outside_domain_C", [-11.25, 45]),
            ("FC_domain", "fc", "outside_domain_C", [-9.5, 25]),
            ("hardware", "fc", "Q_limit_kWth", 479),
            ("COP_floor", "dx", "cop_min_outdoor_C", 11.5),
            ("physics", "dx", "evap_gap_K", 12.125)]:
        modified = deepcopy(cfg)
        modified[obj][key] = value
        probes[tag] = job(modified, "fixed", sample[1:], cp, True)
    probes["policy"] = job(cfg, "capacity", sample[1:], cp, True)
    probes["legacy"] = job(historical, "fixed", sample[1:], original, True)
    probes["checksum"] = job(cfg, "fixed", sample[1:], dict(cp, remaining_kW=999), True)
    probes["missing_restart"] = job(cfg, "fixed", sample[1:], None, True)
    probes["control"] = job(cfg, "fixed", sample[1:], cp)
    results = probe(out, "incompatible", probes)
    need(results["control"]["data"][0]["complete"], "positive resume")
    for k, v in results.items():
        if k == "control":
            continue
        message = ("missing or repeated interval" if k=="missing_restart" else
                   "corrupt state" if k=="checksum" else "state clock/site/config mismatch")
        need(v.get("rejection") == message, k)
        if k not in ("checksum","missing_restart"):
            need(v["uid"] != probes[k]["state"]["uid"], "unmodified uid on " + k)
    return {k: v.get("rejection", "accepted") for k, v in results.items()}


def losses(out):
    spec = load(HERE / "configs/C.json")
    tasks = {}
    for k, x in [
            ("missing_it", drive(None, 18)), ("missing_weather", drive(150, None)),
            ("missing_available", drive(150, 18, available_kW=None)),
            ("missing_control", drive(150, 18, dict(available_kW=None))),
            ("domain", drive(150, -10.25)), ("off", drive(150, 18, available_kW=0)),
            ("stopped", drive(1050, 14.99)), ("out", drive(950, 14.99))]:
        tasks[k] = job(spec, "fixed", fixtures(spec, [900, 900, 15],
                                               [drive(150,14.99), x, drive(150,14.99)]))
    outputs = probe(out, "gaps", tasks)
    report = {}
    for tag, run in outputs.items():
        rows = run["data"]
        a, b, d = rows
        heat = audit_heat(rows)
        need(a["complete"], "trusted prefix")
        if tag == "off":
            need(b["complete"] and b["valid_s"]==900 and b["E_cool_kWh"]==0 and d["complete"], "zero is known")
        elif tag == "out":
            need(b["complete"] and b["out_band_s"] > 0 and d["complete"], "out of band but modelled")
        else:
            reason = "missing_input" if tag.startswith("missing") else "room_outside" if tag=="stopped" else "no_valid_mode"
            need(not b["complete"] and b["reason"]==reason, tag+" wrong interruption")
            need(d["reason"]=="no_restart_state" and d["valid_s"]==0 and d["known_cool_kWh"]==0, "silent reset")
            if tag == "stopped":
                need(0 < b["valid_s"] == b["stop_s"] < 900 and b["known_cool_kWh"] > 0, "missing valid prefix")
            else:
                need(b["valid_s"] == b["known_cool_kWh"] == 0, "fabricated prefix")
        if tag in ("out", "stopped"):
            x = next(s for s in b["segments"] if s["first_out_s"] is not None)
            need(x["start_s"] > 0 and 0 <= x["first_out_s"] <= x["duration_s"], "first time origin")
            same(x["first_out_s"] + x["start_s"], x["window_first_out_s"], "first offset")
            same(b["first_out_s"], x["window_first_out_s"], "window relative time")
            same(26, x["T0_C"] + (x["T1_C"]-x["T0_C"])*x["first_out_s"]/x["duration_s"], "band crossing")
        report[tag] = dict(valid_s=b["valid_s"], reason=b["reason"], later_reason=d["reason"],
                           known_kWh=b["known_cool_kWh"], full_kWh=b["E_cool_kWh"],
                           port_kW=electrical_port(b), first_out_s=b["first_out_s"], heat=heat)
    return report


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="") as h:
        writer = csv.DictWriter(h, fieldnames=list(dict.fromkeys(k for v in rows for k in v)))
        writer.writeheader()
        writer.writerows(rows)


def file_cli(folder, cfg, site, met, it, actions, policy, checkpoint=None):
    data, answer = folder / "input", folder / "output"
    save(data / "annual_case.json", cfg)
    save(data / "site/site.json", site)
    write_csv(data / "site/weather.csv", met)
    write_csv(data / "it_hourly.csv", it)
    if actions:
        write_csv(data / "actions.csv", actions)
    args = ["src/bridge21.py", "--data", data, "--strategy", policy, "--out", answer]
    if checkpoint is not None:
        save(data / "resume.json", checkpoint)
        args += ["--state", data / "resume.json"]
    spawn(*args)
    need(load(answer/"diagnostics.json")==json.loads(json.dumps(settings21.Config(cfg,policy).diagnostics,allow_nan=False)),"file parameter provenance")
    with (answer/"windows.csv").open(encoding="utf-8-sig",newline="") as h:
        rows = list(csv.DictReader(h))
    return rows, load(answer / "next_state.json")


def check_cell(value, observed, name):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        same(value, float(observed), name)
    else:
        need(observed == ("" if value is None else str(value)), f"{name} {value} != {observed}")


def routes(out):
    root = load(HERE / "configs/C_winter.json")
    root["dx"]["outside_domain_C"] = [-12.25, 45]
    root["dx"]["cop_min_outdoor_C"] = 10.75
    root["fc"]["enabled"] = False
    root["start"] = "2026-01-31T23:59:53+08:00"
    root["end_exclusive"] = "2026-02-01T00:14:53+08:00"
    records = fixtures(root, [7, 10, 883], [
        drive(500,-11.5), drive(610,-11.5,dict(control_mode="B",cap_kW=26,available_kW=740)),
        drive(610,-11.5,dict(control_mode="C",set_C=23.8,available_kW=715))])
    report = {}
    for pol in ("fixed", "capacity"):
        for tag in ("custom", "other_floor", "out_of_domain", "reversed", "zero", "unknown"):
            cfg = deepcopy(root)
            if tag == "other_floor":
                cfg["dx"]["cop_min_outdoor_C"] = 15
            if tag == "out_of_domain":
                cfg["dx"]["outside_domain_C"][0] = -11.25
            c, dest = settings21.Config(cfg, pol), out / (pol+"_"+tag)
            site = dict(site_id=c.site,thermal_id=c.case,timezone=c.offset,formal=False,
                        weather_source="synthetic",conditioned_zones=1,it_heat_fraction=1)
            met, it, actions = [], [], []
            active = deepcopy(records)
            for i, (x, action) in enumerate(active):
                if tag in ("zero", "unknown"):
                    x["available_kW"] = (0 if tag=="zero" else None) if i==1 else 800
                item = {k:x[k] for k in ("start", "duration_s", "site_id", "boundary", "it_kW")}
                it.append(dict(item, evidence="synthetic",it_kWh=x["it_kW"]*x["duration_s"]/3600))
                met.append({k:x[k] for k in ("start","duration_s","T_out_C","solar_W_m2","source","available_kW") if k in x})
                if action:
                    actions.append(dict(start=x["start"],duration_s=x["duration_s"],**action))
                action.setdefault("control_mode","A")
            end = cfg["end_exclusive"]
            rows = list(cool.simulate(active, c))
            batch = list(bridge21.batch(site, met, it, c, end, actions))
            disk, cp = file_cli(dest, cfg, site, met, it, actions, pol)
            state, direct = None, []
            for x,a in active:
                y = cool.step(state, x, a, x["duration_s"], c)
                state = y["next_state"]
                direct.append(y)
                if state is None:
                    break
            need(direct == rows[:len(direct)], "step vs simulate")
            save(dest/"step.json",direct)
            save(dest/"simulate.json",rows)
            save(dest/"batch.json",batch)
            checked = 0
            for (z,s), y, observed in zip(batch, rows, disk, strict=True):
                need(s == y["next_state"], "batch state")
                need(z["start"] == y["start"] and z["uid"]==c.uid, "configuration propagation")
                if y["complete"]:
                    need(z["T_out_C"] == -11.5, "clipped outdoor temperature")
                    need(z["T_out_eff_C"] == (cfg["dx"]["cop_min_outdoor_C"] if y["DX_s"] else None),
                         "wrong effective temperature")
                    need(bool(z["mode_reasons"]), "missing operating reason")
                for field in EVENTS + SUMS + ["mode_end","complete","reason","P_cool_kW","cooling_kW",
                                               "E_cool_kWh","cooling_kWh","Q_cool_kW","Q_cool_kWh",
                                               "T0_C","T1_C","first_out_s","fc_cap_lock"]:
                    need(z[field] == y[field], "batch mismatch "+field)
                for key, value in z.items():
                    if key == "diagnostics":
                        need(value == c.diagnostics, "batch diagnostics")
                    else:
                        check_cell(value, observed[key], "file mismatch "+key)
                        checked += 1
            need(cp == rows[-1]["next_state"], "file state")
            if tag == "out_of_domain":
                need([row["reason"] for row in rows]==["no_valid_mode","no_restart_state","no_restart_state"],
                     "file domain ignored")
            elif tag == "unknown":
                need([row["reason"] for row in rows]==[None,"missing_input","no_restart_state"],
                     "empty limit changed to zero")
            elif tag == "zero":
                need(rows[1]["complete"] and not rows[1]["P_cool_kW"] and cp, "zero limit lost")
            else:
                need(cp and rows[1]["capped_s"] > 0 and rows[2]["segments"][0]["set_C"]==23.8,
                     "inactive action")
                power = (500+4+1.185*(-11.5-24))*(cfg["dx"]["cop_min_outdoor_C"]+10-12)/132
                same(rows[0]["P_cool_kW"], power, "file analytical check")
                restarted, last = file_cli(dest / "restart", cfg, site, met[1:], it[1:], actions, pol, rows[0]["next_state"])
                need(restarted == disk[1:] and last == cp, "CLI restart mismatch")
            report[pol+"_"+tag] = dict(uid=c.uid, file_cells_checked=checked, direct_windows=len(direct),
                    windows=len(rows), reason=[y["reason"] for y in rows], heat=audit_heat(rows),
                    checksum=cp["checksum"] if cp else None, P_first_kW=rows[0]["P_cool_kW"],
                    port_kW=[electrical_port(y) for y in rows])
        a, b, d = [report[pol+"_"+k] for k in ("custom", "other_floor", "reversed")]
        need(a == d and a["P_first_kW"] < b["P_first_kW"], "reverse intervention did not restore output")
    return report


def fingerprint():
    return {rel(p): sha(p) for sub in ("src","configs") for p in sorted((HERE / sub).rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def main(out):
    out = out.resolve()
    need(out.parent == HERE / "runs" and out.name.startswith("joint"), "use a new runs/joint* directory")
    need(all(Path(m.__file__).resolve().parent==SRC for m in (cool, bridge21, years21, settings21))
         and settings21.VERSION==VERSION, "wrong source loaded")
    out.mkdir()
    report = dict(ok=False, version=VERSION, formal=False, source=fingerprint(), python=sys.version,
                  tools={rel(p):sha(p) for p in [*Path(__file__).resolve().parent.glob("*.py"), HERE / "handoff/example.py"]})
    try:
        for name, func in [("cuts", cut_checks), ("mismatches",faults), ("gaps",losses), ("routes",routes)]:
            data = func(out/name)
            save(out / name / "summary.json", data)
            report[name] = data
            print(name, "ok", len(data), flush=True)
        spawn("handoff/example.py", out / "example")
        port = load(out / "example/port.json")
        need([x["reason"] for x in port["windows"]]==[None,None,None,"missing_input","no_restart_state"],
             "example gaps")
        report["example"] = port
        spawn("tests/joint/archive.py", out / "archive")
        arch = load(out / "archive/summary.json")
        need(arch["passed"] and all(report["source"][p]==h for p,h in arch["source_sha256"].items()), "archive source")
        report["archive"] = dict(summary_sha256=sha(out / "archive/summary.json"),
            mixed_kWh=arch["C"]["fixed"]["JP_1_1"]["mixed"]["total_kWh"],
            weather_gap_kWh=arch["C"]["fixed"]["JP_1_1"]["weather_gap"]["total_kWh"],
            JP72_kWh=arch["C"]["fixed"]["JP72"]["E_cool_kWh"])
        need(fingerprint()==report["source"], "source changed during run")
        report["ok"] = True
    except Exception as e:
        report["error"] = str(e).replace(str(HERE),".")
        raise
    finally:
        save(out / "commands.json", LOG)
        save(out / "summary.json", report)
    print("joint replay passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
