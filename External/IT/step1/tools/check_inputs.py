"""Optional audit of the frozen local CSV files. No upstream code is invoked."""
import argparse
import csv
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "45aa89f4d9b39fa46b67d375d905f86f101cb536"
BLOBS = {
    "series.csv": "0f930a38be202cfd4dc7ba401469f57f42677f42",
    "facility_input.csv": "a441b2ac23ac922f3c44faab2158ec264a8354a0",
    "external.csv": "e1c7937edd9157155ccbb9bd5b11f625e8392245",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def indexed(records, label):
    records = list(records)
    by_slot = {int(r["slot"]): r for r in records}
    require(len(records) == 96 and set(by_slot) == set(range(96)), label)
    return [by_slot[i] for i in range(96)]


def audit(repo, kit):
    fingerprints = {}

    def identify(path, name):
        data = path.read_bytes()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        fingerprints[name] = {"sha256": hashlib.sha256(data).hexdigest(), "git_blob": blob}
        return blob

    cluster = repo / "cluster/step1/results"
    for name, expected in BLOBS.items():
        require(identify(cluster / name, f"cluster/step1/results/{name}") == expected, name)
    original = kit / "data/server_day.csv"
    require(original.read_bytes() == (ROOT / "data/server_day.csv").read_bytes(), "server_day copy")
    identify(original, "kit/data/server_day.csv")
    baseline = indexed(rows(original), "kit day")
    series = rows(cluster / "series.csv")
    facilities = rows(cluster / "facility_input.csv")
    site = [r for r in facilities if r["spatial_level"] == "site"]
    errors = {}
    t0 = datetime.fromisoformat("2026-01-01T00:00:00+08:00")
    for i, b in enumerate(baseline):
        require(b["site"] == "planning_site" and b["series"] == "day" and
                b["boundary"] == "AC_input" and b["spatial_level"] == "site" and
                b["hosts"] == "100" and b["duration_s"] == "900" and
                b["start"] == (t0 + timedelta(minutes=15*i)).isoformat(), f"kit slot {i}")
    for kind, col in [("day", "server_kW"), ("ref", "ref_kW")]:
        s = indexed((r for r in series if r["series"] == kind), "series " + kind)
        f = indexed((r for r in site if r["series"] == kind), "facility " + kind)
        for b, a, h in zip(baseline, s, f):
            require(all(b[k] == a[k] == h[k] for k in ("start", "duration_s", "hosts")) and
                    h["scope_id"] == b["site"] and h["timezone"] == b["start"][-6:] and
                    h["boundary"] == b["boundary"] and a["case_id"] == h["scenario_id"] and
                    all(not r[k] for r in (a, h) for k in ("shared_kW", "it_kW")), a["case_id"])
        errors[kind] = max(abs(float(b[col])-float(v["server_kW"]))
                           for b, a, h in zip(baseline, s, f) for v in (a, h))
        require(errors[kind] <= 1e-6, kind + " upstream mismatch")

    historical = kit / "checks/external_reference.csv"
    require(historical.read_bytes() == (cluster / "external.csv").read_bytes(), "external copy")
    ref = rows(historical)
    cases = ("unknown", "zero", "site_assumption", "network_only")
    require(len(ref) == 384 and {(r["assumption"], r["start"]) for r in ref} ==
            {(case, b["start"]) for case in cases for b in baseline}, "archived cases")

    program = {}
    for suffix, method in [("exports/day.csv", "grid_snapshot"),
                           ("v0_2/exports/day.csv", "grid_snapshot"),
                           ("v0_2/exports/model.csv", "artifact")]:
        name = "prediction_code/step1/" + suffix
        identify(repo / name, name)
        data = indexed(rows(repo / name), name)
        version = SNAPSHOT if method == "grid_snapshot" else "v0.2-083f089665f960a4"
        for b, a in zip(baseline, data):
            require(all(a[k] == b[k] for k in ("start", "duration_s", "hosts", "boundary")) and
                    a["scope"] == "服务器集群功率" and a["mode"] == method and
                    a["source_version"] == version and a["formal"] == "false" and
                    a["status"] == "scenario" and all(float(a[k]) >= 0 for k in ("server_kW", "ref_kW")) and
                    abs(float(a["server_kWh"])-float(b["server_kW"])*int(b["duration_s"])/3600) <= 1e-6 and
                    all(not a[k] for k in ("shared_kW", "it_kW", "cooling_kW",
                                          "supply_loss_kW", "other_aux_kW", "center_kW")),
                    f"{name} slot {a['slot']}")
        delta = {k: max(abs(float(a[k])-float(b[k])) for b, a in zip(baseline, data))
                 for k in ("server_kW", "ref_kW")}
        require(max(delta.values()) <= 1e-6, name + " power mismatch")
        program[suffix] = dict(rows=len(data), mode=method, source_version=data[0]["source_version"],
                               max_abs_error_vs_kit=delta,
                               server_kWh=math.fsum(float(r["server_kWh"]) for r in data))
    return dict(status="PASS", cluster_snapshot=SNAPSHOT, kit_windows=len(baseline),
                cluster_max_abs_error_kW=errors, site_rows_all_series=len(site),
                rack_group_rows_excluded=sum(r["spatial_level"] == "rack_group" for r in facilities),
                external_reference_byte_identical_rows=len(ref), program=program, files=fingerprints,
                mapping=[
                    "cluster 使用 site 层的 scope_id 作为 site，仅用 day 的 server_kW，ref 只对账。",
                    "两版程序的 day.csv 均为历史点表。V0.2 的 model.csv 使用内嵌模型。",
                    "上述程序导出为站点服务器交流输入，按本例补 planning_site、day、site 三项身份。",
                    "历史 external.csv 中 shared_W 为 W，仅供对照。不得作为服务器曲线输入。",
                    "机内风扇、电源损耗、内存和网卡已包含。只验证文件和口径，未重跑上游。",
                ])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=ROOT.parents[2])
    p.add_argument("--kit", type=Path, default=ROOT / ".runtime/input/External/IT/step1")
    args = p.parse_args()
    result = audit(args.repo, args.kit)
    (ROOT / "audit/upstream.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: 96 day/ref pairs, 384 archived checks, 3 program exports, 3 Git blobs.")
