"""Independent X diagnosis and read-only eligibility audit for cluster_step1.

Only Python 3.10+ stdlib. This module is deliberately separate from any
production prediction path. Historical targets never supply scenario inputs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction as F
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
SNAP = ROOT / "examples/upstream/bw_windows.csv"
METHODS = ("all_B", "deployment_B", "deployment_CR")
ROW4 = "Node/step4/results/step5_interface.csv"
ROW5 = "Node/step5/results/step6_interface.csv"
ROW6 = "Node/step6/results/handoff_rows.csv"
FLAGS = "can_compute_B can_compute_R can_delta_B can_delta_R can_plan can_use_calibration can_connect_gpu can_validate_node".split()
REFERENCES = [
    "CPU/step1/README.md", "CPU/step2/README.md", "CPU/step3/README.md",
    *[f"Node/step{i}/README.md" for i in range(1, 7)],
    "Node/step1/reports/measurement_audit.md", "Node/step2/研究成果导读.md",
    "Node/step3/decision.md", "Node/step4/revision/report.md",
    "Node/step4/approval/README.md", "Node/step4/src/approval4.py",
    "Node/step5/revision/patch52/report.md",
    "Node/step6/audit/engine.md", "Node/step6/audit/handoff_findings.md",
    "Node/step6/audit/non_findings.md", "Node/step6/audit/physical_findings.md",
    "Node/step6/audit/raw_findings.md", "Node/step6/revision_6_1/report.md",
    "Node/step6/revision_6_1/budget_notes.md", "Node/step6/revision_6_2/report.md",
    "Node/step6/results/upstream_evidence.csv", "Node/step6/results/measurement_plan.csv",
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def table(data):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    require(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames), "bad header")
    for row in reader:
        require(None not in row and None not in row.values(), "bad row")
        yield row


def index(items, key):
    result = {}
    for x in items:
        k = x[key]
        require(k and k not in result, f"missing or duplicated {key}: {k!r}")
        result[k] = x
    return result


def encode_csv(data):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, data[0], lineterminator="\n")
    writer.writeheader()
    for r in data:
        writer.writerow({k: float(v) if isinstance(v, F) else v for k, v in r.items()})
    return out.getvalue().encode("utf-8")


def s02(rows):
    """Use integer display values, derive B and R without importing targets."""
    cases = {}
    for key, rec in sorted(index(rows, "window_id").items()):
        require(rec["source_id"] == "S02" and key.startswith("S02_v2_")
                and rec["boundary"] == "BMC_IPMI" and rec["host_id"] == "BW"
                and rec["state"] == "S2" and rec["installed_gpus"] == "2"
                and rec["G_scope"] == "实装双卡原报，含闲卡" and rec["C_scope"] == "双路封装原报"
                and rec["unit"] == "W/台" and rec["reported_windows"] == "3"
                and rec["individual_window_s"] == "300" and rec["nominal_total_s"] == "900"
                and rec["eligible_B"] == rec["eligible_R"] == "False", key)
        p = {k: F(rec[k + "_W"]) for k in ["N", "G", "C", "DRAM", "other_reported"]}
        p["B"] = p["N"] - p["G"]
        p["R"] = p["B"] - p["C"]
        p["closure"] = p["R"] - p["DRAM"] - p["other_reported"]
        for k, width in zip("NGCBR", [F(1, 2)] * 3 + [F(1), F(3, 2)]):
            require(F(rec[k + "_W"]) == p[k] and F(rec[k + "_lo_W"]) == p[k] - width
                    and F(rec[k + "_hi_W"]) == p[k] + width, f"{key} arithmetic: {k}")
        require(p["closure"] == F(rec["closure_W"]) and abs(p["closure"]) <=
                F(rec["rounding_closure_bound_W"]) == F(5, 2), key + " closure")
        cases[key] = dict(deployment=rec["deployment_id"], plan=rec["plan_req_s"],
                          model=rec["model"], active=rec["active_gpus"], **p)
    require(Counter(r["deployment"] for r in cases.values()) == {"BWG": 5, "BWQ": 5}, "two deployments")
    for dep in ("BWG", "BWQ"):
        g = [r for r in cases.values() if r["deployment"] == dep]
        require(len({r["plan"] for r in g}) == 5 and len({r["model"] for r in g}) == 1
                and {r["active"] for r in g} == ({"1"} if dep == "BWG" else {"2"}), dep)
    return cases


def diagnose(cases):
    rows = []
    for k, x in sorted(cases.items()):
        for method in METHODS:
            train = sorted(t for t in cases if t != k and
                           (method == "all_B" or cases[t]["deployment"] == x["deployment"]))
            require(len(train) == (9 if method == "all_B" else 4), k)
            split = method == "deployment_CR"
            c = mean(cases[t]["C"] for t in train) if split else None
            r = mean(cases[t]["R"] for t in train) if split else None
            b = c + r if split else mean(cases[t]["B"] for t in train)
            eb = b - x["B"]
            ec, er = (c - x["C"], r - x["R"]) if split else (None, None)
            if split:
                require(ec + er == eb and b == rows[-1]["pred_B_W"], k + " differs by route")
            rows.append(dict(
                source="S02_v2", host_id="BW", boundary="BMC_IPMI", info_mode="X", formal="false",
                method=method, deployment=x["deployment"], holdout=k,
                plan_req_s_label=x["plan"], model=x["model"], installed=2, active=x["active"],
                train_keys=" ".join(train), train_count=len(train), unit="W/台",
                N_W=x["N"], G_W=x["G"], B_W=x["B"], C_W=x["C"], R_W=x["R"],
                DRAM_W=x["DRAM"], other_reported_W=x["other_reported"], closure_W=x["closure"],
                pred_B_W=b, pred_C_W=c, pred_R_W=r, eB_W=eb, eC_W=ec, eR_W=er,
                abs_eB_W=abs(eb), abs_eB_over_N_pct=100 * abs(eb) / x["N"],
                eC_times_eR_W2=ec * er if split else None,
                cancelled_abs_W=abs(ec) + abs(er) - abs(eb) if split else None,
                # Maximum change from rounding in a difference of B estimates
                # on disjoint rows. No distributional or metrological claim.
                eB_round_lo_W=eb - 2, eB_round_hi_W=eb + 2))
    return rows


def summarize(rows):
    out = []
    for method in METHODS:
        for group in ("BWQ", "BWG", "both"):
            g = [x for x in rows if x["method"] == method and
                 (group == "both" or x["deployment"] == group)]
            split = method == "deployment_CR"
            peak = max(x["abs_eB_W"] for x in g)
            out.append(dict(
                method=method, deployment=group, info_mode="X", formal="false", hosts=1, n=len(g),
                mean_B_W=mean(x["B_W"] for x in g), mean_C_W=mean(x["C_W"] for x in g),
                mean_R_W=mean(x["R_W"] for x in g), mean_pred_B_W=mean(x["pred_B_W"] for x in g),
                bias_B_W=mean(x["eB_W"] for x in g), MAE_B_W=mean(x["abs_eB_W"] for x in g),
                max_abs_B_W=peak, worst_keys=" ".join(x["holdout"] for x in g if x["abs_eB_W"] == peak),
                mean_abs_eB_over_N_pct=mean(x["abs_eB_over_N_pct"] for x in g),
                MAE_C_W=mean(abs(x["eC_W"]) for x in g) if split else None,
                MAE_R_W=mean(abs(x["eR_W"]) for x in g) if split else None,
                opposite_count=sum(x["eC_times_eR_W2"] < 0 for x in g) if split else None,
                reinforcing_count=sum(x["eC_times_eR_W2"] > 0 for x in g) if split else None,
                mean_abs_cancelled_W=mean(x["cancelled_abs_W"] for x in g) if split else None,
                MAE_round_lower_bound_W=mean(max(F(0), x["abs_eB_W"] - 2) for x in g),
                MAE_round_upper_bound_W=mean(x["abs_eB_W"] + 2 for x in g)))
    return out


class Sources:
    def __init__(self):
        self.entries = {}

    def read(self, key):
        path = (REPO / key).resolve()
        require(path.is_relative_to(REPO), "outside repo")
        data = path.read_bytes()
        rec = dict(path=key, bytes=len(data), sha256=digest(data))
        require(self.entries.setdefault(key, rec) == rec, "input changed: " + key)
        return data

    def rows(self, key):
        return table(self.read(key))

    def confirm(self):
        return [{**rec, "sha256_after": digest(self.read(p)), "changed": "false"}
                for p, rec in sorted(self.entries.items())]


def grouping(rows, fields):
    keys = fields.split()
    counts = Counter(tuple(x[k] for k in keys) for x in rows)
    return [dict(zip(keys, v), rows=n) for v, n in sorted(counts.items())]


def cpu_audit(src):
    base = "Node/step4/"
    interface = index(src.rows(ROW4), "row_id")
    windows = index(src.rows(base + "evidence/windows.csv"), "window_id")
    pairs = index(src.rows(base + "evidence/pairs.csv"), "pair_id")
    refs = index(src.rows("Node/step3/results/step4_interface.csv"), "reference_id")
    cov = list(src.rows(base + "parameters/coverage.csv"))
    require(set(pairs) == {r["pair_id"] for r in interface.values() if r["pair_id"]}, "CPU pairs")
    require(set(refs) == {r["reference_id"] for r in interface.values()
                          if r["row_type"] == "upstream"}, "CPU references")
    require({r["cpu_record_id"] for r in interface.values() if r["cpu_record_id"]} == set(windows),
            "CPU windows")
    for key, x in interface.items():
        require(all(x[k] for k in ("source_id", "CPU_scope", "unit", "reason", "value_type")), key)
        require(x["eligible_node"] == x["eligible_residual"] == "False"
                and all(x["can_dC" + z] == "False" and not x["dC" + z + "_W"]
                        for z in ("01", "02", "12", "22")), key)
        require(x["eligible_cpu"] in ("True", "False"), key)
        if x["source_id"] == "J4":
            require(x["unit"] == "W/通道", key)
        if x["row_type"] == "candidate_pair":
            p = pairs[x["pair_id"]]
            require(all(x[k] == p[k] for k in ("source_id", "host_id", "unit", "pair_kind",
                                                "from_unit", "to_unit"))
                    and x["window_ids"].split() == [p["from_window_id"], p["to_window_id"]]
                    and all(z in windows for z in x["window_ids"].split()), key)
        if x["cpu_record_id"]:
            w = windows[x["cpu_record_id"]]
            require(all(x[k] == w[k] for k in ("CPU_scope", "host_id", "source_id", "deployment_id"))
                    and w["state"] == x["to_state"] and w["display_unit"] == x["unit"], key)
            if x["row_type"] == "observation":
                require(w["status"] == x["value_type"], key)
        else:
            require(x["row_type"] == "upstream" and x["reference_id"] in refs, key)
    # Reproduce the current singleton's content binding without importing or
    # executing the upstream register. Scope remains original host only.
    reviews = list(src.rows(base + "approval/reviews.csv"))
    eligible = [x for x in interface.values() if x["eligible_cpu"] == "True"]
    require(len(reviews) == len(eligible) == 1, "review history changed; re-audit")
    e, x = reviews[0], eligible[0]
    key = e["record_id"]
    require(e["scope"] == "original" and e["state"] == "approved"
            and e["target"] == "C0" and key == x["cpu_record_id"]
            and e["host_id"] == x["host_id"] and e["source_id"] == x["source_id"]
            and x["to_state"] == "S0" and x["unit"] == "W/台", key)
    source = index(src.rows(base + "evidence/sources.csv"), "source_id")[e["source_id"]]
    host = index(src.rows(base + "evidence/hosts.csv"), "host_id")[e["host_id"]]
    sockets = sorted((r for r in src.rows(base + "evidence/socket_readings.csv")
                      if r["window_id"] == key and r["domain"] == "package"),
                     key=lambda r: r["row_id"])
    topo = json.loads(e["topology"])
    ids = [topo["aliases"][r["socket_id"]] for r in sockets]
    require(topo["verified"] is True and topo["host_id"] == x["host_id"]
            and topo["domain"] == "package" and set(ids) == set(topo["installed_ids"])
            and len(set(ids)) == len(ids) == int(host["sockets_installed"])
            and all(r["unit"] == "W" for r in sockets)
            and sum(F(r["value"]) for r in sockets) == F(x["reported_W"]), key)
    parts = [{k: v for k, v in row.items() if v and k != "evidence_sha256"}
             for row in [e, source, host, windows[key], *sockets]]
    require(digest(json.dumps(parts, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")).encode()) == e["evidence_sha256"], "CPU review")
    require(all(r["formal_available"] == "False" for r in cov), "CPU planning changed")
    summary = dict(rows=len(interface), dimensions=len(next(iter(interface.values()))),
                   row_types=Counter(x["row_type"] for x in interface.values()),
                   units=Counter(x["unit"] for x in interface.values()),
                   missing_host_id=sum(not x["host_id"] for x in interface.values()),
                   window_ids=len(windows), pairs=len(pairs), references=len(refs),
                   approved_record=key, host=x["host_id"], state=x["to_state"],
                   approved_scope=e["scope"], cpu_model=x["cpu_model"],
                   packages=ids, readings_W=[r["value"] for r in sockets],
                   reading_keys=[r["row_id"] for r in sockets],
                   package_total_W=x["reported_W"], binding=e["evidence_sha256"],
                   applicable=sum(r["applicable"] == "True" for r in cov),
                   questions=len(cov), planning=0, node=0, residual=0, delta=0)
    groups = grouping(interface.values(), "source_id row_type CPU_scope unit value_type eligible_cpu reason")
    return summary, groups


def bridge(src, cases):
    # Node5 handoff is row-addressed. Node6 added source version, checks and
    # purpose. Compare every shared field, preserve CT's non-physical marker.
    current = index(src.rows(ROW5), "row_id")
    audit = index(src.rows(ROW6), "row_id")
    targets = index(src.rows("Node/step5/validation/all_targets.csv"), "target_id")
    ledger = json.loads(src.read("Node/step5/parameters/registry.json"))
    require(not ledger["records"] and not ledger["events"], "formal B/R ledger changed")
    require(current.keys() == audit.keys(), "row_id mismatch")
    require(Counter(x["target_id"] for x in current.values() if x["target_id"])
            == Counter(targets.keys()), "target keys")
    common = sorted(current[next(iter(current))].keys() & audit[next(iter(audit))].keys())
    no_port, lookup = 0, []
    for key, x in current.items():
        y = audit[key]
        require(x["interface_version"] == "5.1" and x["unit"] and x["count_unit"]
                and x["dependencies"] and x["reason"] and x["cpu_scope"]
                and x["value_type"] and x["use_mode"], key)
        require(all(x[k] == "False" for k in FLAGS + ["observed_event"])
                and y["formal"] == y["independent_node_validation"] == "False"
                and y["join_gap"] == "NO_JOINT_EVIDENCE" and y["permissions_open"] == "0"
                and y["link_verified"] == "True", key)
        if x["boundary"] != y["boundary"]:
            require(x["source_id"] in ("CT-green", "CT-zen")
                    and x["boundary"] == "X_partial" and not y["boundary"], key)
            no_port += 1
        require(all(x[k] == y[k] for k in common if k != "boundary"), key)
        if x["row_type"] != "demand":
            require(x["source_id"] and x["family_id"] and x["record_keys"]
                    and x["use_mode"] == "X" and not x["target_id"], key)
            continue
        t = targets[x["target_id"]]
        require(t["formal"] == "False" and not t["predicted_W"]
                and t["mode"] == x["use_mode"] and t["quantity"] == x["component"]
                and t["applicable"] == y["applicable"] and t["reason"] == x["reason"]
                and t["calculable"] == y["demand_calculable"]
                and t["diagnostic_W"] == x["diagnostic_W"]
                and all(x["formal_" + k] == "False" for k in ("direct", "split", "residual")), key)
        if t["calculable"] == "True":
            require(x["source_id"] == "S02" and x["use_mode"] == "X"
                    and t["applicable"] == "True", key)
            anchors = x["record_keys"].split("|")
            vals = [cases[z][x["component"][0]] for z in anchors]
            require(len(vals) in (1, 2) and len({cases[z]["deployment"] for z in anchors}) == 1
                    and F(t["diagnostic_W"]) == vals[-1] - (vals[0] if len(vals) == 2 else 0), key)
            lookup.append({k: x[k] for k in "row_id target_id host_id deployment_id component "
                           "record_keys unit diagnostic_W use_mode formal_direct formal_split "
                           "formal_residual reason".split()})
    totals = []
    coverage = list(src.rows("Node/step6/results/coverage.csv"))
    for mode in ("P", "K", "X"):
        for route in ("B", "R"):
            g = [t for t in targets.values() if t["mode"] == mode and t["quantity"].startswith(route)]
            eligible = [q for q in g if q["applicable"] == "True"]
            states = sum(len(q["quantity"]) == 2 for q in eligible)
            calc = sum(q["calculable"] == "True" for q in eligible)
            record, = (r for r in coverage if r["object"] == "component"
                       and r["mode"] == mode and r["route"] == route)
            require([len(g), len(eligible), calc, 0, 0] ==
                    [int(record[z]) for z in ("total", "applicable", "hits", "formal_allowed",
                                              "independently_validated")], mode + route)
            totals.append(dict(use_mode=mode, component=route, questions=len(g),
                               applicable=len(eligible), states=states, endpoints=len(eligible)-states,
                               calculable=calc, formal=0, independently_validated=0,
                               reason=record["reason"]))
    summary = dict(rows=len(current), dimensions=len(next(iter(current.values()))),
                   compared_fields=common, CT_marker_cleared_for_port_comparison=no_port,
                   permissions={k: 0 for k in FLAGS}, formal_demand_routes=dict(direct=0, split=0, residual=0),
                   registry_records=len(ledger["records"]), registry_events=len(ledger["events"]),
                   row_types=Counter(x["row_type"] for x in current.values()),
                   count_units=Counter(x["count_unit"] for x in current.values()),
                   target_rows=len(targets), applicable=sum(r["applicable"] for r in totals),
                   diagnostics=len(lookup), validated_joint_rows=0, events=0)
    groups = grouping(current.values(), "row_type source_id use_mode unit count_unit boundary value_type reason")
    return summary, groups, totals, lookup


def overlap(a, b):
    """Intersect sorted disjoint lists of half-open intervals."""
    i = j = 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if hi > lo:
            yield lo, hi
        if a[i][1] <= b[j][1]:
            i += 1
        else:
            j += 1


def support(intervals, start, duration):
    return sum(v - u for u, v in overlap(intervals, [(start, start + duration)]))


def validate_masks(ng, ngc):
    for a in (ng, ngc):
        require(all(0 <= l < u <= 86400 for l, u in a)
                and all(l >= u for (_, u), (l, _) in zip(a, a[1:])), "invalid intervals")
    require(abs(support(ngc, 0, 86400) - sum(v-u for u, v in overlap(ng, ngc))) <= 1e-8,
            "NGC outside NG")


def meter_audit(src):
    # Rebuild temporal supports from interval metadata, without assuming
    # wall-clock alignment, calibrated physical coverage or comparable tasks.
    stamps = defaultdict(list)
    interval_rows = list(src.rows("Node/step5/orfeo/intervals.csv"))
    days = {r["utc_day"] for r in interval_rows}
    require(len(days) == 1, "O5N UTC day changed")
    midnight = datetime.fromisoformat(next(iter(days))).replace(tzinfo=timezone.utc)
    for r in interval_rows:
        a, b = float(r["start_s"]), float(r["end_s"])
        require(abs(b - a - float(r["duration_s"])) <= 1e-8 and r["unit"] == "s", r["mask_id"])
        stamps[r["mask_id"]].append((a, b))
    for k in stamps:
        stamps[k].sort()
    meters = list(src.rows("Node/step5/orfeo/channels.csv"))
    readings = list(src.rows("Node/step5/evidence/windows.csv"))
    require(all(r["eligible_B"] == r["eligible_R"] == "False" for r in readings),
            "changed evidence")
    obs = [r for r in readings if r["source_id"] == "O5N"]
    hosts = sorted({r["host_id"] for r in obs})
    common = {mask: [(0.0, 86400.0)] for mask in ("NG", "NGC")}
    for h in hosts:
        validate_masks(stamps[h+"NG"], stamps[h+"NGC"])
        for mask in common:
            common[mask] = list(overlap(common[mask], stamps[h + mask]))
    checked = defaultdict(list)
    for x in obs:
        k = x["window_id"]
        host, dur = x["host_id"], int(x["duration_s"])
        time = datetime.fromisoformat(x["start_utc"])
        t = (time - midnight).total_seconds()
        require(t % dur == 0 and 0 <= t <= 86400 - dur and dur in (60, 900)
                and (datetime.fromisoformat(x["end_utc"]) - time).total_seconds() == dur, k)
        require(x["state"] == "unknown" and x["boundary"] == "System_Board_Pwr_Consumption", k)
        values = {}
        for mask in common:
            seconds = support(stamps[host + mask], t, dur)
            valid = float(x["valid_" + mask + "_s"])
            require(abs(seconds - valid) <= 1e-6 and
                    abs(seconds/dur - float(x["coverage_" + mask])) <= 1e-9 and
                    (x["pass95_" + mask] == "True") == (seconds >= dur * 0.95), k)
            require(x["mask_" + mask] == (host + mask if seconds else ""), k + " mask ID")
            values[mask] = seconds
            if seconds:
                b = float(x[f"N_{mask}_W"]) - float(x[f"G_{mask}_W"])
                require(abs(b - float(x[f"B_{mask}_W"])) <= 1e-6, k + " B")
                if mask == "NGC":
                    require(abs(b - float(x["C_NGC_W"]) - float(x["R_NGC_W"])) <= 1e-6, k + " R")
                    values["B_gap"] = abs(b - float(x["B_NG_W"]))
        checked[host, dur].append(dict(start=t, key=k, **values))
    by_scope = []
    for host in [*hosts, "joint_time_only"]:
        joint = host == "joint_time_only"
        for dur in (60, 900):
            g = checked[host, dur] if not joint else [
                {z: support(common[z], start, dur) for z in common} for start in range(0, 86400, dur)]
            if not joint:
                require(sorted(x["start"] for x in g) == list(range(0, 86400, dur)), host)
            paired = [x for x in g if "B_gap" in x]
            worst = max(paired, key=lambda r: r["B_gap"]) if paired else {}
            row = dict(scope=host, hosts=len(hosts) if joint else 1,
                       utc_day=midnight.date().isoformat(), duration_s=dur, windows=len(g),
                       NG_valid_s=sum(x["NG"] for x in g), NGC_valid_s=sum(x["NGC"] for x in g),
                       NG_covered=sum(x["NG"] > 0 for x in g), NGC_covered=sum(x["NGC"] > 0 for x in g),
                       NG_95=sum(x["NG"] >= dur * .95 for x in g),
                       NGC_95=sum(x["NGC"] >= dur * .95 for x in g),
                       max_B_NGC_minus_B_NG_abs_W=worst.get("B_gap"),
                       at_window=worst.get("key"), verified_cluster_windows=0)
            by_scope.append(row)
    samples = [{k: x[k] for k in ("channel_id", "host_id", "quantity", "meter_kind",
                                  "clock_source", "sample_ms", "refresh_ms", "offset_ms",
                                  "verified", "max_gap_s", "gap")} for x in meters
               if x["quantity"] in ("N", "G", "C0", "C1")]
    require(all(r["verified"] == "False" for r in samples), "O5N meters changed")
    return dict(windows=len(readings), by_source=Counter(x["source_id"] for x in readings),
                eligible_B=0, eligible_R=0, O5N_hosts=hosts, O5N_mask_windows=len(obs),
                O5N_calendar_only=[r for r in by_scope if r["scope"] == "joint_time_only"]), by_scope, samples


def context(src, cases, diagnosis):
    a = list(src.rows("CPU/step1/01_data/coverage_summary.csv"))
    b = json.loads(src.read("CPU/step2/05_simplification/scientific_verdict.json"))
    c = json.loads(src.read("CPU/step3/04_model_evaluation/scientific_verdict.json"))
    require(not b["verified_full_cpu"] and not c["approved_for_production"]
            and c["primary_label_count"] == 0, "CPU eligibility changed")
    machine = dict(ML_ENERGY=[x for x in a if x["cohort"] == "all" and x["dimension"] == "gpu_model"],
                   NLR=b["measurement_status"], CPU3=c["evidence_level"],
                   primary_labels=c["primary_label_count"])
    idle = [x for x in src.rows("Node/step2/planning_values.csv") if x["normalized"] == "B200"]
    fields = "target_id normalized state grade unit mid_W measurement deployment policy source_id gap_reason"
    machine["idle"] = [{k: x[k] for k in fields.split()} for x in idle]
    physical = index(src.rows("Node/step6/audit/boundaries.csv"), "boundary_id")
    require(all(x["formal_node"] == "False" for x in physical.values()), "boundaries changed")
    machine["boundary_index_rows"] = len(physical)
    n02 = [x for x in src.rows("Node/step1/analysis_windows.csv") if x["source_id"] == "N02"]
    n02_reference = index(src.rows("Node/step6/revision_6_1/n02.csv"), "run_id")
    require(len(n02) == len(n02_reference) and len({x["trace_sha256"] for x in n02}) == len(n02), "AC keys")
    for x in n02:
        require(abs(float(x["N_W"]) - float(n02_reference[x["run_id"]]["N_W"])) <= 1e-6
                and not x["G_all_W"] and not x["C_pkg_W"] and x["grade_G"] == "blocked", x["run_id"])
    machine["N02"] = [{k: r[k] for k in ("run_id", "nominal_step_s", "port", "N_W", "clock",
                                        "common_s", "coverage", "grade_G", "grade_GC", "reason_codes")}
                      for r in n02]
    prior = {(r["model"], r["test"]): r for r in src.rows("Node/step6/revision_6_1/b_detail.csv")
             if r["holdout"] == "level" and r["model"] in ("B_mean", "CR_mean")}
    checks = []
    for x in diagnosis:
        if x["method"] == "all_B":
            continue
        k = x["holdout"]
        label = "B_mean" if x["method"] == "deployment_B" else "CR_mean"
        y = prior[label, k]
        require(y["info_mode"] == "X" and y["formal"] == "False" and
                sorted(y["train"].split()) == x["train_keys"].split() and
                y["deployment"] == cases[k]["deployment"], k)
        names = dict(N_W="observed_N_W", B_W="observed_B_W", pred_B_W="predicted_B_W", eB_W="eB_W")
        if label == "CR_mean":
            names.update({v: v for v in ("pred_C_W", "pred_R_W", "eC_W", "eR_W")})
        delta = max(abs(x[a] - F(y[z])) for a, z in names.items())
        require(delta <= F("0.000001"), k)
        checks.append(dict(holdout=k, method=x["method"], prior_model=label, values=len(names),
                           train_keys_match="true", max_abs_diff_W=delta))
    require(len(prior) == len(checks), "Step6 comparison")
    return machine, checks


def measurement_plan():
    header = ("priority", "unresolved_issue", "evidence_needed", "equipment_and_deployment",
              "meters", "window_and_sync", "holdout_method", "decision_affected", "remaining_limit")
    items = [
        ("1a", "整群功率均值、日积分缺同期真值",
         "实装表与电源拓扑，站点、机柜、主机、独立馈线、卡 UUID 和插槽对应关系，状态、功率策略、散热、环境、全日业务及质量日志",
         "覆盖全体计算节点及所有供电路，交换机、存储和公用电路单列计量，登记型号、固件、PSU 冗余与每路方向",
         "校准总表及分路三相有功功率和电能、各节点全路交流 N、每张卡 G 与误差证书",
         "UTC 记录同步源和偏移漂移，保留原生时间戳、积分窗和刷新周期。建议至少覆盖完整峰谷日并跨日重复，900 秒半开窗，检查总表与分表闭合",
         "先冻结全日预测，独立场站或整群另留完整日期，主机、会话、训练来源、共享参考和原窗隔离",
         "先评价服务器日均和日电量、峰段与设备覆盖，独立核实同窗总输入",
         "没有独立机外测量只能核对服务器。非满日仅报支持内电量。无设施或调节结论"),
        ("1b", "固定部署真实负荷变化与参考偏差",
         "版本、权重、精度、上下文、引擎、TP/DP、并发上限、独立供应参考、请求时间和 token 分布，计划、到达、接纳、拒绝、失败、完成、在途、队列与延时",
         "同卡组固定部署和策略，分层交错低中高及回升档，重复充分供应点。另做并发上限扫描，保留模型和原始请求亲缘",
         "沿用 1a，业务逐条时间戳、逐卡能量及功限、温度",
         "共同 UTC、手工核时脉冲及读数延迟，按稳定段及 900 秒积分，突变段单列，先核请求守恒再看实际完成吞吐",
         "独立预报参考和 k。按来源、模型、物理机、部署、会话、双父、共享参考、请求批次切分",
         "区分绝对参考误差和负荷响应偏差，验证固定并发下代理迁移、回升与日内变化",
         "请求率只用于实验对照。训练邻域外、队列增长或未测部署仍无保证"),
        ("2a", "同机异构推理实例能否相加",
         "卡号与实例映射、实例吞吐与队列、NUMA 和绑核、共用进程、风扇策略、通信流量、同机并发起止与时延",
         "优先 H2 型混部，同主机将各实例单跑与多实例并跑交错配对，固定各实例需求、参考与卡位，重复换机",
         "沿用 1a，逐卡 G、全部 CPU 封装 C 和机内通信计数",
         "同钟保留原生样本，同步划稳定窗和切换窗，分别算 NG 与 NGC，测加和偏差及业务干扰",
         "成组保留独跑和并跑，按主机、会话、共享参考及混部组合整组留出",
         "检验独跑卡组相加、共享非 GPU 项和峰段误差",
         "不能将整机差额唯一归给一个任务，未覆盖的组合需再测"),
        ("2b", "裸空闲、驻留和未参与卡的有效条件",
         "上电、加载、预热、就绪、排空与卸载事件，确认无在途及解码，逐卡显存、时钟、功率策略与同机其他实例状态",
         "同卡交错测裸空闲、整机驻留、混部驻留及运行中未参与，另记关机和过渡，覆盖代表性驱动与板型",
         "逐卡 UUID 能量或功率、全路 N，必要时 C 和风扇",
         "UTC 原生记录及读数延迟，稳态和过渡分开；同步测量各状态驻留时间，不从零需求推断待机",
         "同一张卡和共享主机全段成组，独立留出服务器、部署、运行日和策略",
         "按场景库存和持续时间修正低谷与日积分",
         "不能把离线任务后持模等同在线待机，状态参数仅限同环境"),
        ("3a", "非 GPU 合计 B 能否移植到未见机",
         "全路 N、全实装卡 G、主机序列、CPU 型号和颗数、DIMM、盘、网卡、策略、温度、风扇、部署、背景与空闲条件",
         "跨物理机和配置，同机交错多部署多需求档，独立机器重复。正式 P 无目标机参考，K 另设更早同机同策略窗口",
         "按 1a 分路电表和逐卡能量计，查时钟偏移、刷新、校准和负差",
         "NG 共同有效秒及掩码，至少 95% 窗覆盖，保留被拒窗与原因。原窗与相邻档配对分开评分",
         "P 先按来源与主机整组留出，再隔离会话、部署、双父及基准。K 用时间更早、读数与父窗无交集的独立标定并复核授权",
         "同边界评价事前 B、分组收益、eG 与 eB 联合偏差，核实跨机系统偏移及日电量风险",
         "直接 B 不给分项。准确度合格后仍需逐用途审批"),
        ("3b", "分拆 CPU 与剩余功率能否带来增益",
         "在 3a 的设备上补全实装插槽与域映射、计数器回绕及 DRAM 归属，风扇、存储、网络负荷和策略",
         "不重叠的所有 CPU 封装，逐插槽验证，与各自电源及全机配对",
         "RAPL 或已校准的逐封装累计能量，不能重复计 Sum、core、DRAM",
         "NGC 是 NG 子集，两种路线在同一 NGC 掩码重积分，秒数、覆盖率、偏移与缺测逐项核验，沿用 95% 门",
         "沿用 3a，所有算法同测试行和供体，同部署留档并另留完整物理机",
         "识别分项误差抵消与方向风险，比较直接法和分项法增益",
         "R 仍为同窗差额，不能当成独立传感器标签或设备分摊")
    ]
    return [dict(zip(header, row, strict=True)) for row in items]


def build(snapshot_only=False):
    snapshot = SNAP.read_bytes()
    cases = s02(table(snapshot))
    detail = diagnose(cases)
    metrics = summarize(detail)
    files = {
        "results/non_gpu_loo.csv": encode_csv(detail),
        "results/non_gpu_summary.csv": encode_csv(metrics),
    }
    if snapshot_only:
        return files
    src = Sources()
    for key in REFERENCES:
        src.read(key)
    require(src.read("Node/step5/evidence/bw_windows.csv") == snapshot, "S02 snapshot changed")
    cpu, cpu_groups = cpu_audit(src)
    counts, ng_groups, cov, hits = bridge(src, cases)
    windows, masks, channels = meter_audit(src)
    boundary, cross = context(src, cases, detail)
    facts = dict(S02_snapshot=digest(snapshot), context=boundary, CPU=cpu, handoff=counts,
                 windows=windows,
                 independent_cluster=dict(eligible_windows=0, verified_seconds=0, field_days=None,
                                          duration_coverage=None, bias_kW=None, MAE_kW=None,
                                          P90_kW=None, peak_delta_kW=None, delta_kWh=None,
                                          guaranteed_action=None, D05="BLOCKED",
                                          reason="没有同窗同范围、实装映射与来源隔离均核实的独立集群真值"))
    files.update({
        "results/measurement_plan.csv": encode_csv(measurement_plan()),
        "audit/history.json": (json.dumps(facts, ensure_ascii=False, indent=2,
                                           sort_keys=True, allow_nan=False) + "\n").encode(),
        "audit/history_cpu.csv": encode_csv(cpu_groups),
        "audit/history_bridge.csv": encode_csv(ng_groups),
        "audit/history_coverage.csv": encode_csv(cov),
        "audit/history_hits.csv": encode_csv(hits),
        "audit/history_masks.csv": encode_csv(masks),
        "audit/history_channels.csv": encode_csv(channels),
        "audit/history_compare.csv": encode_csv(cross),
        "audit/history_sources.csv": encode_csv(src.confirm()),
    })
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot-only", action="store_true", help="rebuild only the two S02 outputs")
    ap.add_argument("--out", type=Path, required=True, help="stage directory below cluster/step1")
    args = ap.parse_args()
    out = args.out.resolve()
    require(out.is_relative_to(ROOT), "output outside cluster/step1")
    files = build(args.snapshot_only)
    for name, data in files.items():
        path = (out / name).resolve()
        require(path.is_relative_to(out) and not path.exists(), "output already exists or outside stage: " + name)
    for name, data in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        print(name, digest(data))


if __name__ == "__main__":
    main()
