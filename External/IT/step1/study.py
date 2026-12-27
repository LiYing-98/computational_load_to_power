"""Reproduce the study using the public batch path. Never imports the kit checker."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from batch import run
from external import read_json, require

ROOT = Path(__file__).resolve().parent
EX = ROOT / "examples"
DAY = ROOT / "data/server_day.csv"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def close(x, y):
    require(abs(float(x) - float(y)) <= 1e-6, f"差异 {x} 与 {y}")


def experiment(folder, repo=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    require(not any(folder.iterdir()), "试算输出目录应为空")
    plans = read_json(EX/"plans.json")
    base = plans["demo"]
    summaries, checks = [], {}
    for name, plan in plans.items():
        target = folder/(name+".csv")
        s = run(DAY, target, plan)
        rows = read(target)
        require(len(rows) == 96 and not s["counts"].get("rejected"), name)
        first = rows[0]
        summaries.append(dict(case=name, status=first["external_status"], windows=len(rows),
                              **{k:first[k] for k in ("network_kW","storage_kW","rack_it_kW",
                                                      "known_shared_kW","shared_kW")},
                              first_it_kW=first["it_kW"], valid_it_s=s["it"]["valid_s"],
                              shared_day_kWh=s["shared"]["period_kWh"],
                              it_day_kWh=s["it"]["period_kWh"], mean_it_kW=s["it"]["mean_kW"],
                              peak_15min_it_kW=s["it"]["peak_window_kW"], formal="false"))
    save(folder/"scenarios.csv", summaries)
    demo = read(folder/"demo.csv")
    inventory = read(folder/"inventory.csv")
    for a,b in zip(demo,inventory):
        for k in ("network_kW","storage_kW","rack_it_kW","shared_kW","it_kW","it_kWh"):
            close(a[k], b[k])
    baseline = read_json(folder/"demo.summary.json")["it"]["period_kWh"]

    # Independently re-read every original column and every new IT energy.
    integration = {}
    for kind in ("model","gap"):
        own = EX/f"v02_{kind}.csv"
        src = repo/"prediction_code/step1/v0_2/exports"/(kind+".csv") if repo else own
        require(own.read_bytes() == src.read_bytes(), f"{kind} 上游版本发生变化")
        dst = folder/f"v02_{kind}_it.csv"
        s = run(src, dst, base, site="planning_site", series="day" if kind=="model" else "gap")
        raw, rows = read(src), read(dst)
        require(len(rows) == len(raw) == len(demo), kind)
        errors, energies = [], []
        for x, y, expected in zip(raw, rows, demo):
            require(all(x[k] == y[k] for k in x if k not in ("shared_kW","it_kW")),
                    "V0.2 原列发生变化")
            require(x["start"] == expected["start"] and x["slot"] == expected["slot"] and
                    x["duration_s"] == expected["duration_s"], "时标错位")
            close(y["shared_kW"], expected["shared_kW"])
            if not x["server_kW"]:
                require(not y["it_kW"] and not y["it_kWh"] and y["external_status"] == "partial",
                        "缺失处不可推算")
                continue
            close(y["it_kW"],float(x["server_kW"])+float(y["shared_kW"]))
            close(y["it_kWh"],float(y["it_kW"])*float(y["duration_s"])/3600)
            energies.append(float(y["it_kWh"]))
            if kind == "model":
                errors.append(abs(float(y["it_kW"]) - float(expected["it_kW"])))
        close(math.fsum(energies), s["it"]["known_kWh"])
        if kind == "model":
            require(len(errors) == 96 and max(errors) <= 1e-6, "V0.2 与样例不符")
            close(s["it"]["period_kWh"], baseline)
        else:
            require(s["it"]["period_kWh"] is None and s["shared"]["complete"], "缺项被填补")
        integration[kind] = dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                                 mode=raw[0]["mode"], source_version=raw[0]["source_version"],
                                 columns_preserved_except_filled_ports=len(raw[0])-2,
                                 windows=len(rows), it_windows=len(energies),
                                 max_abs_it_error_vs_demo_kW=max(errors) if errors else None,
                                 shared=s["shared"], it=s["it"])
    checks["v0_2"] = integration

    # Change only one storage count at noon. The comparison uses independent arithmetic.
    change = read_json(EX/"storage_change.json")
    s = run(DAY, folder/"storage_change.csv", base, changes=change)
    different = []
    for i,(old,new) in enumerate(zip(demo, read(folder/"storage_change.csv"))):
        for k in ("network_kW","rack_it_kW","server_kW"):
            close(new[k],old[k])
        for k in ("storage_kW","shared_kW","it_kW"):
            close(float(new[k])-float(old[k]), 0 if i < 48 else 0.662)
        if new["storage_kW"] != old["storage_kW"]:
            different.append(new["start"])
    delta = s["it"]["period_kWh"] - baseline
    close(delta, 662 * 12 / 1000)
    require(len(different) == 48 and different[0] == change[0]["start"], "切换时刻")
    checks["storage_change"] = dict(first_changed=different[0], changed_windows=len(different),
                                    delta_kWh=delta, period_it_kWh=s["it"]["period_kWh"])

    raw = read(DAY)
    save(folder/"missing_input.csv", raw[:48]+raw[49:])
    g = run(folder/"missing_input.csv", folder/"missing_it.csv", base)
    require(g["missing_s"] == 900 and g["it"]["valid_s"] == 85500, "缺窗时长")
    require(all(g["it"][k] is None for k in ("period_kWh","mean_kW","peak_window_kW")), "虚假整日")
    close(g["it"]["known_kWh"],baseline-float(demo[48]["it_kWh"]))
    checks["missing"] = dict(omitted=raw[48]["start"], missing_s=g["missing_s"], it=g["it"])
    save(folder/"duplicate_input.csv", raw[:49]+raw[48:])
    try:
        run(folder/"duplicate_input.csv", folder/"invalid.csv", base)
    except ValueError as exc:
        require("重复" in str(exc) and not (folder/"invalid.csv").exists(), "重复窗应整体拒绝")
        checks["duplicate"] = dict(rejected=True, reason=str(exc))
    else:
        raise ValueError("未拒绝重复窗")

    # Tolly 225122: three distinct constant-traffic counterfactuals, not a fitted curve.
    trials = []
    from batch import calculate, read_site
    for case, unit in [("ATIS",1063.73),("idle_ports_up",995.6),("traffic_30",1057.5),("traffic_100",1181.7)]:
        plan = dict(base, groups={"network":[dict(id="switches",count=8,unit_W=unit)]})
        rows, s = calculate(read_site(DAY),plan)
        energy = s["it"]["period_kWh"]
        close(energy-baseline, 8*(unit-1063.73)/1000*24)
        trials.append(dict(case=case, source_id="N1", switches=8, unit_W=unit,
                           network_kW=rows[0]["network_kW"], shared_kW=rows[0]["shared_kW"],
                           it_day_kWh=energy, delta_it_kWh=energy-baseline))
    save(folder/"sensitivity.csv",trials)
    checks["status"] = "PASS"
    with (folder/"crosschecks.json").open("x", encoding="utf8") as f:
        json.dump(checks,f,ensure_ascii=False,indent=2,allow_nan=False)
    print("PASS: seven scenarios, editable inventory, V0.2 model/gap, storage step, missing/duplicate, network loads.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo", type=Path, help="可选，直接读本地仓库 V0.2 两张原表并核对随附副本")
    args = parser.parse_args()
    experiment(args.out, args.repo)
