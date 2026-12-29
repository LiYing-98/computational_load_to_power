"""复跑历史严格模式及 33 项训练设施检查，独立核算段内与段末失效。
--out 仅向 N 下新目录写入。--check 校验保存的真实响应，不加载任何模型。
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import re
import sys
import traceback

if __package__:
    from . import legacy_run as execution
else:
    import legacy_run as execution

N, J, ROOT = execution.N, execution.J, execution.ROOT
read, rows, sha, dump, require = (execution.read, execution.rows, execution.sha,
                                  execution.dump, execution.require)
PUBLISHED = ROOT.parent/".runtime/jpr_pub_9c48b/readback/JointPower/step1/revision"
ARCHIVE = execution.STRICT/"results"
SITE = execution.SITE_ARCHIVE
SITE_PARTS = execution.SITE_PARTS


def same(a, b, key, tol=1e-9):
    require(math.isclose(float(a), float(b), rel_tol=0., abs_tol=tol), (key, a, b))


def check_execution(folder, tag):
    command = read(folder/(tag+".json"))
    require(command["exit_code"] == 0 and sha(folder/(tag+".log")) == command["log_sha256"],
            (folder.name, tag, command["exit_code"]))


def check_sources(folder, source):
    recorded = read(folder/"sources.json")
    for path, digest in recorded.items():
        require(sha(source/path) == digest, path)
    return recorded


def original_tests(path):
    log = path.read_text(encoding="utf-8-sig")
    tests = re.findall(r"^test_\w+ \([^\n)]+\)", log, re.M)
    require(len(set(tests)) == len(tests) == 28 and "Ran 28 tests" in log
            and log.rstrip().endswith("OK") and "test_T02_unsupported_and_preserved" in log, path)
    return tests


def check_strict(folder):
    o = folder/"r1a"
    check_execution(o, "replay")
    check_execution(o, "probe")
    upstream = read(o/"upstream.json")
    require(sha(ROOT/upstream["manifest"]) == upstream["sha256"], "upstream files.csv")
    manifest = rows(ROOT/upstream["manifest"])
    require(len(manifest) == upstream["verified"] > 0, "upstream count")
    for entry in manifest:
        require(sha(execution.UPSTREAM/entry["path"]) == entry["sha256"], entry["path"])
    review = o/"review"
    staged = check_sources(o, execution.STRICT)
    published = PUBLISHED/"r1a"
    public = published.is_dir()
    report = read(review/"run.json")
    require(Path(report["root"]) == execution.UPSTREAM and Path(report["baseline"]) == execution.BASELINE,
            "untrusted replay paths")
    changed_helpers = {}
    for path, token in staged.items():
        if public and sha(published/path) != token:
            require(path in {"audit/original.json", "review/check_chain.py"}, path)
            changed_helpers[path] = dict(local=token, published=sha(published/path))
        if path.endswith(".py") and "/" not in path:
            require(report["source"][path] == token, path)
    if changed_helpers:
        for base in (published, execution.STRICT):
            index = read(base/"audit/original.json")
            require(index["review/check_chain.py"] == sha(base/"review/check_chain.py"), "chain registration")
    commands = [json.loads(line) for line in (review/"commands.jsonl").read_text(encoding="utf-8").splitlines()]
    require([c["tag"] for c in commands] == ["original_tests", "run_01", "run_02", "original_accept",
                                            "original_chain", "rp250", "accept_extra"], "strict stages")
    for c in commands:
        require(c["exit_code"] == 0 and c["sha256"] == sha(review/(c["tag"]+".log")), c["tag"])
    tests = original_tests(review/"original_tests.log")
    extra = rows(review/"changes.csv")
    require(len({r["test"] for r in extra}) == len(extra) == 11
            and all(x["status"] == "pass" for x in extra), "R1a changes")
    require(read(review/"chain.json")["ok"] is True, "strict independent chain")
    receipts = [ARCHIVE/"review"]
    if public:
        receipts.append(published/"results/review")
    for baseline in receipts:
        require(original_tests(baseline/"original_tests.log") == tests, "test IDs changed")
        for name in ("changes.csv", "tables.csv", "extra.json", "accept.json"):
            require(sha(review/name) == sha(baseline/name), (baseline.name, name))
    decisions = read(review/"extra.json")
    require(decisions["ok"] and decisions["tables"] == 16 and decisions["exact_data_cells"] == 199066
            and read(review/"accept.json")["ok"] is True, "R1a decisions")
    tables = rows(review/"tables.csv")
    rebuilt = read(o/"rebuilt_sha256.json")
    labels = {f"run_{n:02d}/{table}.csv" for n in (1, 2)
              for table in "windows evidence daily coverage peaks pue differences deltas".split()}
    require(len(tables) == 16 and {r["table"] for r in tables} == set(rebuilt) == labels
            and sum(int(r["cells"]) for r in tables) == 199066, "table count")
    for row in tables:
        name = row["table"]
        digests = {row["original_sha256"], row["actual_sha256"], rebuilt[name],
                   sha(execution.BASELINE/name), sha(ARCHIVE/name)}
        if public:
            digests.add(sha(published/"results"/name))
        require(len(digests) == 1 and row["different_cells"] == "0" and row["same_bytes"] == "True", name)
    e3 = read(o/"E3.json")
    require([batch["batch"] for batch in e3] == ["run_01", "run_02"], "E3 batches")
    for batch in e3:
        base = ARCHIVE/batch["batch"]
        daily, = batch["daily"]
        windows = batch["windows"]
        require([daily] == [r for r in rows(base/"daily.csv") if r["case_id"] == "E3"], "E3 daily")
        archive_rows = [r for r in rows(base/"windows.csv") if r["case_id"] == "E3"]
        require(len(windows) == len(archive_rows) == 96, "E3 windows")
        for i, (r, ref) in enumerate(zip(windows, archive_rows, strict=True)):
            require(all(r[k] == ref[k] for k in r) and int(r["slot"]) == i
                    and int(r["valid_s"]) == int(r["duration_s"]) == 900, ("E3", i))
            same(float(r["center_kW"])/4, r["center_kWh"], ("E3", i))
        energy = math.fsum(float(r["center_kW"])/4 for r in windows)
        peak = max(float(r["center_kW"]) for r in windows)
        times = [r["start"] for r in windows if abs(float(r["center_kW"])-peak) <= 1e-8]
        same(energy, daily["center_kWh"], "E3 energy")
        same(peak, daily["peak_kW"], "E3 peak")
        require(times == [daily["peak_starts"]] == ["2026-01-01T13:15:00+08:00"]
                and float(daily["train_rp_kWh"]) == 0, "E3 peak or historical Rp")
    data = read(o/"strict_010.json")
    first, raw = data["first"], data["response"]
    require(data["request"]["mode"] == raw["mode"] == "grid_snapshot" and data["input"]["A"] == "0.10"
            and data["windows"] == 96 and data["missing_slots"] == [0], "T02 strict identity")
    a = [r for r in raw["calls"] if r["service"] == "A"]
    require(sum(r["instances"] for r in a) == 80 and all(
        r["ref_id"] == "P0010" and r["rho"] == .1 and r["G_group_W"] is r["k"] is None
        and r["support_status"] == "outside_observed_rho_range" and r["mode"] == "grid_snapshot"
        and r["source_sha256"] == staged["sources/execution/JointPower_step1/data/profile_grid.csv"]
        for r in a), "P0010 10%")
    require({r["service"] for r in raw["calls"] if r["G_group_W"] is not None} == {"B","C","D"}
            and first["infer_kW"] is first["infer_gpu_kW"] is first["infer_run_kW"] is None
            and [first["infer_"+x+"_kW"] for x in ("nonrun", "cpu", "residual")] == [28,28.15,25.35],
            "T02 preservation")
    return dict(mode="grid_snapshot", tables=len(tables), identical_cells=decisions["exact_data_cells"],
                original_tests=len(tests), changes=len(extra), local_archive=True, published_readback=public,
                published_helper_differences=changed_helpers,
                E3_center_kWh=energy, E3_peak_kW=peak, E3_starts=times, E3_Rp_kWh=float(daily["train_rp_kWh"]),
                P0010_at_010="outside_observed_rho_range", missing_s=900, retained_services=["B","C","D"],
                evidence=["r1a/review/tables.csv", "r1a/review/original_tests.log", "r1a/review/changes.csv",
                          "r1a/E3.json", "r1a/strict_010.json", "r1a/review/commands.jsonl"])


def check_site(folder):
    o = folder/"site"
    check_execution(o, "suite")
    check_sources(o, J)
    live = o/"verify_33"
    suite = read(live/"checks.json")
    require(suite["count"] == len(suite["tests"]) == 33 and suite["passed"] is True
            and all(t["passed"] is True for t in suite["tests"]), "33 returned tests")
    for name in ("checks.json", "borrow_trace.json", "borrow_catalog.json", "thermal_stop.json"):
        require(read(live/name) == read(SITE/name), ("site replay", name))
    for source, digest in suite["site_modules"]["sources"].items():
        require(sha(ROOT/source) == digest, source)
    training = read(live/"borrow_raw.json")
    archive = read(SITE/"borrow_raw.json")
    require(training == archive, "borrowed training payload")
    request = training["request"]
    reply = training["reply"]
    stats = reply["summary"]
    require(request["platform"] == "Kestrel_EPYC9554x2_H100x4"
            and request["inventory"] == ["T1","T2","T3","T4"]
            and reply["program_version"] == "Step7/revision-1" and reply["parameter_version"] == "Step7/eb61b7c2"
            and reply["status"] == "scenario" and "UNASSIGNED_INVENTORY" in reply["warning_codes"]
            and stats["scenario_inventory_kWh"] is None
            and stats["unassigned_node_s"] == stats["unknown_inventory_node_s"] == 24000,
            "Training original warning")
    require(any(w["code"] == "UNASSIGNED_INVENTORY" and "host_states.csv" in w["resolution"]
                for w in suite["tests"][0]["warnings"]), "Training inventory resolution")
    fixture = read(o/"fixture.json")
    hosts = {h["host_id"]:h for h in fixture["hosts"]}
    native = {r["host"]:r for r in training["hosts"]}
    require(len(native) == len(training["hosts"]) == 4, "native host count")
    resolution = []
    totals = Counter()
    for host in request["inventory"]:
        record = hosts[host]
        require([record[k] for k in ("hardware_id","gpu_model","installed_gpus","cpu_model","sockets","cooling")]
                == ["Kestrel","H100_SXM_80GB","4","EPYC9554","2","air"], host)
        intervals = sorted((r for r in fixture["host_states"] if r["host_id"] == host), key=lambda r:r["start"])
        start = datetime.fromisoformat(fixture["manifest"]["start"])
        origin = start.replace(hour=0, minute=0)
        for row in intervals:
            left, right = (datetime.fromisoformat(row[k]) for k in ("start","end"))
            require(left == start and right > left and row["source"].strip(), (host, start))
            duration = int((right-left).total_seconds())
            state = row["state"]
            require(state in ("training", "idle", "off"), (host, state))
            if state == "training":
                active = native[host]
                require([int(active[k]) for k in ("start_s", "end_s")] ==
                        [int((t-origin).total_seconds()) for t in (left,right)]
                        and active["active_slots"] == "0|1|2|3" and active["gpu_branch"] == "F"
                        and active["cpu_branch"] == "C1" and active["configuration"] == "SD-04",
                        (host, "occupancy"))
                same(float(active["N_W"]), math.fsum(float(active[k]) for k in ("G_W","Cp_W","Rp_W")),
                     (host, "M0"))
                off_job = None
            elif state == "idle":
                profile = fixture["profiles"][record["power_profile_id"]]
                require(profile["idle_source"].strip() and profile["idle_kW"] > 0, host)
                off_job = duration * profile["idle_kW"] / 3600
            else:
                off_job = 0.
            resolution.append(dict(**row, duration_s=duration, nonjob_kWh=off_job))
            totals[state] += duration
            start = right
        require(start.isoformat() == fixture["manifest"]["end"], host)
    require(totals == {"training":4800, "off":21000, "idle":3000}
            and stats["inventory_node_s"] == sum(totals.values())
            and stats["unassigned_node_s"] == totals["off"] + totals["idle"]
            and stats["expected_node_s"] == stats["known_node_s"] == totals["training"],
            "Training declared inventory duration")
    idle = math.fsum(r["nonjob_kWh"] for r in resolution if r["state"] == "idle")
    same(idle, .25, "T1 idle kWh in 2 h component fixture")
    summary = dict(count=33, host_s=totals["training"], gpu_s=4*totals["training"],
                   version=reply["program_version"], parameter_version=reply["parameter_version"],
                   platform=request["platform"], warnings=reply["warning_codes"],
                   original_inventory_kWh=stats["scenario_inventory_kWh"], unassigned_host_s=stats["unassigned_node_s"],
                   explicit_state_host_s=dict(totals), T1_idle_kWh=idle,
                   evidence=["site/verify_33/checks.json", "site/verify_33/borrow_raw.json",
                             "site/fixture.json", "inventory.json"])
    return summary, resolution


def check_thermal(folder):
    o = folder/"site"
    check_execution(o, "probe")
    fixture = read(o/"fixture.json")
    config = fixture["site"]
    expected = read(SITE/"thermal_stop.json")
    report = {}
    diagnostics = []
    for tag, server, seconds in (("inside",1500.,235), ("near_end",976.5,895), ("end",976.,900)):
        test = read(o/(tag+".json"))
        first, second = test["readings"]
        call, after = test["raw"]
        current = first["row"]
        future = second["row"]
        thermal = call["cooling"]
        start = datetime.fromisoformat(first["start"])
        stopped_at = (start + timedelta(seconds=seconds)).isoformat()
        require(call["state_in"] == config["initial"] == expected["initial"] and
                call["external_input"]["server_kW"] == server and after["external_input"]["server_kW"] == 20.
                and call["env"]["T_out_C"] == expected["raw"][0]["env"]["T_out_C"]
                and call["env"]["solar_W_m2"] == expected["raw"][0]["env"]["solar_W_m2"], tag)
        if tag == "inside":
            require(test["raw"] == expected["raw"] and current == expected["first"]
                    and future == expected["after"], "1500 kW source reproduction")
        require(thermal["period_s"] == 900 and thermal["complete"] is False
                and thermal["end_in_domain"] is False and thermal["status"] == "invalid"
                and thermal["valid_s"] == thermal["first_domain_exit_s"] == seconds
                and thermal["E_cool_kWh"] is thermal["E_pair_kWh"] is None
                and thermal["reason"] == "first end outside COP domain", (tag, "thermal domain"))
        warning, = first["issues"]
        require(warning["code"] == current["thermal_status"] == "THERMAL_STOP"
                and warning["stop"] == stopped_at and warning["valid_s"] == seconds
                and warning["missing_s"] == 900-seconds and test["first_failure"] == stopped_at+" THERMAL_STOP",
                (tag, "stop time"))
        require(after["state_in"] is after["cooling"] is after["psd_prefix"] is None
                and future["thermal_status"] == second["issues"][0]["code"] == "THERMAL_STATE_UNKNOWN"
                and future["T_start_C"] is future["Q_prev_start_kWth"] is None, (tag, "no restart"))
        require(call["psd_prefix"]["status"] == "complete", (tag, "PSD prefix"))
        known_cool = thermal["P_cool_kW"]*seconds/3600
        it = (server + call["external"]["shared_kW"]) * seconds/3600
        auxiliary = config["aux_kW"] * seconds/3600
        same(known_cool, thermal["known_cool_kWh"], (tag, "cooling"))
        same(known_cool+it, thermal["known_pair_kWh"], (tag, "thermal + IT"))
        center = it/config["eta_IT"] + (known_cool+auxiliary)/config["eta_nonIT"]
        loss = center - it - auxiliary - known_cool
        partial = dict(cooling=known_cool, supply_loss=loss, center=center)
        for k in ("center","supply_loss"):
            same(call["psd_prefix"][k+"_kW"]*seconds/3600, partial[k], (tag, k, "PSD"))
        for index, (window, raw) in enumerate(zip(test["readings"], test["raw"], strict=True)):
            row = window["row"]
            stamp = start + timedelta(seconds=900*index)
            require(raw["start"] == window["start"] == stamp.isoformat()
                    and raw["end"] == window["end"] == (stamp+timedelta(seconds=900)).isoformat()
                    and raw["psd"]["status"] == "partial"
                    and raw["psd"]["center_kW"] is raw["psd"]["supply_loss_kW"] is None
                    and window["next_state"] is row["T_end_C"] is row["Q_prev_end_kWth"] is None,
                    (tag, index, "complete PSD or next state"))
            imposed = server if index == 0 else 20.
            ext = raw["external"]
            shared = math.fsum(ext[k+"_kW"] for k in ("network", "storage", "rack_it"))
            full = dict(server=imposed, shared=shared, it=imposed+shared, other_aux=config["aux_kW"])
            same(ext["it_kWh"], full["it"]/4, (tag, index, "IT kWh"))
            for k in SITE_PARTS:
                observed = window["ledger"][k]
                valid = 900 if k in full else (seconds if index == 0 else 0)
                require(observed["valid_s"] == valid and observed["missing_s"] == 900-valid,
                        (tag, index, k, "duration"))
                if k in full:
                    if k != "server":
                        same(row[k+"_kW"], full[k], (tag, index, k, "kW"))
                    same(observed["kW"], full[k], (tag, index, k, "full kW"))
                    same(observed["kWh"], full[k]/4, (tag, index, k, "full kWh"))
                    same(observed["known_kWh"], full[k]/4, (tag, index, k, "observed"))
                else:
                    require(row[k+"_valid_s"] == valid and
                            row[k+"_kW"] is observed["kWh"] is observed["kW"] is None,
                            (tag, index, k, "incomplete despite end point"))
                    if index == 0:
                        same(row["known_"+k+"_kWh"], partial[k], (tag, k, "known segment"))
                        same(observed["known_kWh"], partial[k], (tag, k, "known ledger"))
                    else:
                        require(observed["known_kWh"] is row["known_"+k+"_kWh"] is None,
                                (tag, k, "post-gap"))
                diagnostics.append(dict(test=tag, start=window["start"], end=window["end"], part=k,
                     thermal_status=row["thermal_status"], integration_covers_duration=valid == 900,
                     complete=observed["kWh"] is not None, reusable_thermal_state=False, **observed))
        report[tag] = dict(server_kW=server, stop=stopped_at, valid_s=seconds, missing_s=900-seconds,
            known_cooling_kWh=current["known_cooling_kWh"], known_supply_loss_kWh=current["known_supply_loss_kWh"],
            known_center_kWh=current["known_center_kWh"], complete_center_kWh=first["ledger"]["center"]["kWh"],
            thermal_complete=thermal["complete"], diagnostic_T1_C=thermal["T1_C"], next_state=first["next_state"],
            following_it_kW=future["it_kW"], following_center_valid_s=future["center_valid_s"],
            following_status=future["thermal_status"], evidence=["site/"+tag+".json", "thermal.json"])
    return report, diagnostics


def verify(folder, *, writing):
    checks = {}
    for tag, checker, diagnostic in (("r1a", check_strict, None), ("site", check_site, "inventory.json"),
                                     ("thermal", check_thermal, "thermal.json")):
        try:
            if diagnostic:
                result, values = checker(folder)
                if writing:
                    dump(folder/diagnostic, values)
                else:
                    require(read(folder/diagnostic) == values, diagnostic)
            else:
                result = checker(folder)
            checks[tag] = dict(status="PASS", **result)
        except Exception as error:
            status = "BLOCKED" if isinstance(error, OSError) else "FAIL"
            checks[tag] = dict(status=status, reason=f"{type(error).__name__}: {error}")
            if writing:
                (folder/(tag+"_audit.log")).write_text(traceback.format_exc(), encoding="utf-8")
    statuses = {v["status"] for v in checks.values()}
    status = "FAIL" if "FAIL" in statuses else "BLOCKED" if "BLOCKED" in statuses else "PASS"
    return dict(status=status, formal=False, **checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--out", type=Path, help="Run in two isolated temporary copies. New output under N only.")
    args.add_argument("--check", type=Path, help="Read-only audit of retained evidence and original archives.")
    cfg = parser.parse_args()
    folder = (cfg.out or cfg.check).resolve()
    if cfg.out:
        require(folder.is_relative_to(N) and folder != N, "new directory under revision_1_1 required")
        if folder.exists():
            suffix = 1
            while folder.with_name(f"{folder.name}_{suffix:02d}").exists():
                suffix += 1
            folder = folder.with_name(f"{folder.name}_{suffix:02d}")
        execution.run_all(folder)
        result = verify(folder, writing=True)
        dump(folder/"summary.json", result)
    else:
        result = verify(folder, writing=False)
        require(read(folder/"summary.json") == result, ("legacy summary changed", result))
    print(json.dumps(dict(folder=str(folder), **result), ensure_ascii=False, indent=2))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
