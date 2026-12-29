"""独立复核 Predictor 导出的请求、响应、上游锚点和 L1 清单。禁止导入求解器。"""
from collections import Counter
import json
import math
import traceback

from probe_suite import (FROZEN, G, J, N, RATIOS, ROOT, VERSIONS, check, digest, group116,
                         output, read, reference_rows, sha, standard, table, write)

MODEL = {"old": "60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948",
         "new": "bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1"}
POLICY = "planning_continuous_v1"
RULE = {"old": "JP-rho-1", "new": "JP-rho-2/" + POLICY}
COMMIT = "9945bdfded764e3910944d83623a4272ef364c8f"
TRANSFER = "not_yet_validated"
SEEN = "observed_neighbourhood"
SPARSE = "sparse_rho_neighbourhood"
OUTSIDE = "outside_observed_rho_range"
ANCHOR = "defined_reference_anchor"
ZERO = "not_called_zero"
ARCHIVE = G / "evidence/joint"
PROXIES = {"low_proxy", "zero_proxy"}
NO_DOMAIN = {"unobserved_reference_configuration", "outside_reference_feature_support"}
B3 = "fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75"


def close(a, b, key):
    check(type(a) in (float, int) and type(b) in (float, int) and math.isfinite(a)
          and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-10), (key, a, b))


def archive_compare(path, records, dst):
    expected = table(path)
    check(len(records) == len(expected), (path, len(records), len(expected)))
    absmax, position, details = -1, "", []
    for i, (actual, ref) in enumerate(zip(records, expected, strict=True), 1):
        check(set(actual) == set(ref), (path, actual.keys(), ref.keys()))
        max_d = 0.
        for k, v in actual.items():
            key = (path.name, i, k)
            if type(v) in (int, float) and k not in ("instances", "gpu_count"):
                close(v, float(ref[k]), key)
                d = abs(v - float(ref[k]))
                max_d = max(d, max_d)
                if d > absmax:
                    absmax, position = d, f"{i}:{k}"
            else:
                check(("" if v is None else str(v)) == ref[k], (key, v, ref[k]))
        details.append(dict(row=i, key=actual.get("ref_id", actual.get("case", actual.get("request_sha256"))),
                            rho=actual.get("rho"), checked_columns=len(ref), max_abs=max_d, status="PASS"))
    output(dst / (path.stem + "_check.csv"), details)
    return dict(file=path.relative_to(ROOT).as_posix(), sha256=sha(path), rows=len(expected),
                fields=len(expected) * len(expected[0]), mismatches=0,
                max_abs=None if absmax < 0 else absmax, position=position)


def load_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def native(x, version):
    q, r = x["request"], x["response"]
    a = q["anchor"]
    ident = x["request_sha256"]
    expected = digest([MODEL[version], q] if version == "new" else q)
    check(ident == expected and x["version"] == MODEL[version], ident)
    check(q["op"] == "node" and q["active_gpu_ids"] == q["installed_ids"] == r["active_gpu_ids"]
          and r["gpu_count"] == len(q["installed_ids"]) and r["scope"] == q["scope"] == "all", ident)
    check(r["reference_source"] == "predicted" and r["uses_measured_reference"] is False
          and r["method"] == a["method"] and r["level"] == a["level"] == "L1"
          and r["transfer_status"] == TRANSFER and r["formal"] is False, ident)
    check(r["rho"] == a["rho"] and 0 < r["rho"] <= 1 and r["reference_W"] > 0, (ident, r))
    k, w = r["k"], r["G_group_W"]
    if k is None:
        check(w is None, ident)
    else:
        check(k > 0, ident)
        close(w, k * r["reference_W"], ident)
    if version == "new":
        check(r["policy_version"] == POLICY and r["candidate_id"] == "B3_extra_trees"
              and r["model_sha256"] == B3 and r["prediction_available"] is (w is not None)
              and r["support_status"] == r["original_support_status"], ident)
    return ident


def status_and_value(raw, s, pointers, version, where):
    """按真实原始响应核对支持状态、端点、代理及所有有功率的计算。"""
    rho = raw["rho_float"]
    old = version == "old"
    available = s["planning_method"] != "missing"
    check((s["status"] == ("scenario" if available else "missing")) and bool(s["reason"]) != available, where)
    if not old:
        check(s["policy_version"] == POLICY and s["prediction_available"] is available, where)
    if not available:
        check(s["planning_group_W"] is None and s["group_gpu_kW"] is None, where)
        if not old:
            check(s["predicted_power_ratio"] is None and s["prediction_method"] == "not_available"
                  and s.get("applied_rho") is None, where)
    if not s.get("cache_key"):
        check(not available and not pointers, where)
        return
    if rho:
        r = pointers["raw"]["response"]
        check(r["rho"] == rho and r["support_status"] == s["original_status"], where)
    else:
        check("raw" not in pointers and s["original_status"] == ZERO, where)
    if not old:
        check(s["original_support_status"] == s["original_status"], where)
    if s["original_status"] in (SEEN, ANCHOR):
        close(s["original_group_W"], r["G_group_W"], where)
        close(s["original_k"], r["k"], where)
    else:
        check(s["original_group_W"] is s["original_k"] is None, where)
    if not available:
        return
    watts = s["planning_group_W"]
    check(watts > 0 and s["reference_W"] > 0, where)
    close(s["group_gpu_kW"], watts*s["instances"]/1000, where)
    close(s["reference_W"], pointers["reference"]["response"]["reference_W"], where)
    if old:
        left = pointers["left"]["response"]
        check(left["rho"] == s["rho_left"] and pointers["reference"]["response"]["rho"] == 1., where)
        close(s["left_group_W"], left["G_group_W"], where)
        if s["planning_method"] in ("gap_interpolation", "high_interpolation"):
            right = pointers["right"]["response"]
            check(right["rho"] == s["rho_right"] and left["rho"] < rho < right["rho"], where)
            close(s["right_group_W"], right["G_group_W"], where)
            fraction = (rho-left["rho"])/(right["rho"]-left["rho"])
            close(watts, left["G_group_W"] + fraction*(right["G_group_W"]-left["G_group_W"]), where)
        else:
            close(watts, left["G_group_W"], where)
        return
    k = s["predicted_power_ratio"]
    used = pointers["applied"]["response"]
    check(pointers["reference"] == pointers["applied"] and s["applied_rho"] == used["rho"]
          and s["prediction_method"] == used["prediction_method"] and used["prediction_available"] is True, where)
    close(k, used["k"], where)
    close(watts, used["G_group_W"], where)
    close(watts, k*s["reference_W"], where)
    method = s["planning_method"]
    if method in PROXIES:
        check(s["applied_rho"] == s["rho_min"] > rho and s["prediction_method"] == "direct"
              and s["original_reason"] and pointers["left"] == pointers["applied"], where)
        if rho:
            check(method == "low_proxy" and r["unavailable_reason"] == "below_minimum_load"
                  and r["prediction_available"] is False and s["original_status"] == OUTSIDE, where)
        else:
            check(method == "zero_proxy", where)
    else:
        check(s["applied_rho"] == rho and method == s["prediction_method"]
              and pointers["applied"] == pointers["raw"] and "left" not in pointers
              and "right" not in pointers and s.get("rho_left") is s.get("rho_right") is None, where)
        if method == "high_endpoint_interpolation":
            check(s["original_status"] == OUTSIDE and s["rho_max"] < rho < 1. and s["k_end"] == used["k_end"], where)
            t = (rho-s["rho_max"])/(1-s["rho_max"])
            close(k, (1-t)*s["k_end"] + t, where)
        elif method == "reference_anchor":
            check(rho == k == 1 and s["original_status"] == ANCHOR, where)
        else:
            check(method == "direct" and s["rho_min"] <= rho <= s["rho_max"]
                  and s["original_status"] in (SEEN, SPARSE), where)


def examine(folder, version):
    run = read(folder / "runtime.json")
    pins = read(G / "adapter_pins.json")
    check(not run["startup_error"] and run["formal"] is False and run["rule"] == RULE[version]
          and run["model_version"] == MODEL[version], folder)
    if version == "new":
        check(run["policy_version"] == POLICY and run["adapter_pins"] == pins
              and digest(pins) == MODEL[version] and run["predictor_sha256"] == pins["bindings"]["jp_rho_v1.py"]["result"], folder)
    else:
        check(sha(J / "jp_rho.py") == run["predictor_sha256"] == pins["bindings"]["jp_rho_v1.py"]["original"], folder)
    cats = read(folder / "catalogs.json")
    check(all(digest(c) == ident and c["model_commit"] == COMMIT for ident, c in cats.items()), folder)
    domains = {(d["model_path"], d["ref_id"]): d for d in read(folder / "domains.json")}
    calls = table(folder / "calls.csv")
    req = load_lines(folder / "requests.jsonl")
    events = load_lines(folder / "node_calls.jsonl")
    check(run["native_requests"] == len(events) and run["requests"] == len(req) == len(calls), folder)
    check(run["hits"] == sum(r["cached"] for r in req) and
          run["missing"] == sum(r["result"]["status"] == "missing" for r in req), folder)
    seen, cache = {}, {}
    index = 0
    for i, (line, row) in enumerate(zip(calls, req, strict=True)):
        where = (folder.name, version, i+1, line["case"])
        stop = int(line["end"])
        check(index == int(line["begin"]) <= stop <= len(events), where)
        batch = events[index:stop]
        index = stop
        touched = [x["request"]["anchor"]["rho"] for x in batch]
        for x in batch:
            key = native(x, version)
            check(key not in seen, where)
            seen[key] = x
        g, token, x, s = (row[k] for k in ("group", "rho_input", "rho_float", "result"))
        cat = cats[line["catalog_sha256"]]
        check(s["model_version"] == MODEL[version] and s["power_rule"] == RULE[version]
              and s["transfer_validation_status"] == TRANSFER
              and all(g[k] == s[k] for k in ("ref_id", "model_path", "group_id")), where)
        if x is not None:
            check(x == float(token) and 0 <= x <= 1, where)
        if s["cache_key"]:
            profile = domains[g["model_path"], g["ref_id"]]
            check(s["feature_sha256"] == profile["feature_sha256"] == digest(profile["features"]), where)
            check(s["instances"] == int(g["instances"]) and s["cards_per_instance"] == int(g["cards_per_instance"])
                  == profile["cards"] and s["gpu_model"] == profile["gpu_model"] == g["gpu_model"], where)
            key = digest([RULE[version], MODEL[version], COMMIT, profile["feature_sha256"], g, token, x.hex()])
            check(s["cache_key"] == key and row["cached"] == (key in cache), where)
            if row["cached"]:
                check(not batch and cache[key] == s, where)
            elif s["status"] == "scenario":
                cache[key] = s
            if version == "new":
                check(all(profile[k] == s[k] for k in ("rho_min", "rho_max")), where)
                allowed = {x} if x else set()
                if s["planning_method"] in PROXIES:
                    allowed.add(s["rho_min"])
                check(set(touched) <= allowed, (where, touched, allowed))
        else:
            check(not batch and not row["cached"], where)
        pointers = {}
        for tag in ("left", "right", "reference", "raw", "applied"):
            h = s.get(tag + "_request_sha256")
            if not h:
                continue
            node = pointers[tag] = seen[h]
            a = node["request"]["anchor"]
            r = node["response"]
            check(a["method"] == s["model_path"] and r["gpu_count"] == s["cards_per_instance"]
                  and r["gpu_model"] == s["gpu_model"], where)
            if a["method"] == "frozen":
                check(a["ref_id"] == g["ref_id"] and "features" not in a, where)
            else:
                check(a["features"] == cat["features"][g["features_key"]] and len(a["features"]) == 26, where)
        status_and_value(row, s, pointers, version, where)
        row.update(case=line["case"], touched=touched, catalog_sha256=line["catalog_sha256"])
    check(index == len(events), folder)
    return req, events, domains


def paired(raw, label):
    old, new = (examine(raw/v/label, v) for v in VERSIONS)
    for a, b in zip(old[0], new[0], strict=True):
        check(all(a[k] == b[k] for k in ("group", "rho_input", "rho_float", "catalog_sha256", "case")), label)
        if a["result"]["cache_key"]:
            check(a["result"]["cache_key"] != b["result"]["cache_key"], label)
    return old, new


def point(a, b):
    o, n = a["result"], b["result"]
    return dict(model_path=n["model_path"], ref_id=n["ref_id"], rho=b["rho_input"], instances=n["instances"],
                old_method=o["planning_method"], new_method=n["planning_method"], policy_version=n["policy_version"],
                original_support_status=n["original_support_status"], reference_W=n["reference_W"],
                old_group_W=o["planning_group_W"], new_group_W=n["planning_group_W"],
                predicted_power_ratio=n.get("predicted_power_ratio"), total_kW=n["group_gpu_kW"],
                rho_min=n.get("rho_min"), rho_max=n.get("rho_max"), k_end=n.get("k_end"),
                node_request_sha256=n.get("applied_request_sha256") or n.get("raw_request_sha256"),
                old_reason=o["reason"], new_reason=n["reason"])


def standard_check(raw, dst):
    (old, old_native, _), (new, nodes, _) = paired(raw, "standard")
    check(len(old) == len(new) == 50 and len(nodes) == 37, (len(old), len(new), len(nodes)))
    def inputs(name):
        folder = J / "cases" / name
        groups = table(folder / "business/inference_groups.csv")
        return [dict(g, gpu_model="B200") for g in groups], read(folder / "site/power_catalog.json")
    (a, d), cat = inputs("within_day")
    (g, _), alt = inputs("artifact")
    for row, (tag, group, catalog, token) in zip(new, standard(a, d, g, cat, alt), strict=True):
        check(row["case"] == tag and row["group"] == group and row["rho_input"] == token
              and row["catalog_sha256"] == digest(catalog), (tag, row["group"], group))

    cols = table(FROZEN)[0]
    frozen = [{k: r["rho_input"] if k == "rho" else r["result"][k] for k in cols} for r in old[:24]]
    output(dst / "frozen_points.csv", frozen)
    points = [point(a, b) for a, b in zip(old[:38], new[:38], strict=True)]
    output(dst / "probes.csv", points)
    rejects = [dict(case=a["case"], old=a["result"]["reason"], new=b["result"]["reason"])
               for a, b in zip(old[38:], new[38:], strict=True)]
    check(all(r["result"]["status"] == "missing" and not r["touched"] for r in old[38:]+new[38:]), rejects)
    output(dst / "rejections.csv", rejects)
    names = "prediction_key method model_id gpu_model gpu_count rho reference_W k G_group_W policy_version " \
            "prediction_method prediction_available support_status rho_min rho_max k_end reference_source " \
            "uses_measured_reference transfer_status"
    calls = [dict(request_sha256=n["request_sha256"], model_version=n["version"],
                  **{k:n["response"].get(k) for k in names.split()}) for n in nodes]
    output(dst / "node_calls.csv", calls)
    comparisons = [archive_compare(p, records, dst) for p, records in
                   [(FROZEN, frozen), (ARCHIVE/"probes.csv", points), (ARCHIVE/"rejections.csv", rejects),
                    (ARCHIVE/"node_calls.csv", calls)]]
    count = Counter(r["new_method"] for r in points)
    check(count == dict(direct=17, high_endpoint_interpolation=6, reference_anchor=4, zero_proxy=3,
                        low_proxy=4, missing=4), count)
    for source in ("frozen", "artifact"):
        check({r["new_method"] for r in points if r["model_path"] == source} >= count.keys()-{"missing"}, source)
    for a, b in zip(old[:38], new[:38], strict=True):
        o, n = a["result"], b["result"]
        if o["ref_id"] == "P0128":
            check(o["status"] == "missing" and n["rho_min"] is n["rho_max"] is None
                  and n["prediction_available"] == (b["rho_float"] == 1.), b)
        else:
            check(o["original_status"] == n["original_support_status"], a["case"])
            close(o["reference_W"], n["reference_W"], a["case"])
            if o["planning_method"] != "gap_interpolation":
                close(o["planning_group_W"], n["planning_group_W"], a["case"])
    return dict(verified_legacy_frozen_fixture=len(frozen), probes=len(points), rejected_per_version=len(rejects),
                methods=count, node_calls=len(calls), old_node_calls=len(old_native), no_joint_interpolation=True,
                comparisons=comparisons)


def boundary_check(raw, dst):
    (old, _, _), (new, _, _) = paired(raw, "boundary")
    rows = [dict(**point(a, b), case=b["case"], rho_hex=b["rho_float"].hex() if b["rho_float"] is not None else None,
                 old_cache_hit=a["cached"], new_cache_hit=b["cached"], old_key=a["result"]["cache_key"],
                 new_key=b["result"]["cache_key"], old_node_rhos=json.dumps(a["touched"]),
                 new_node_rhos=json.dumps(b["touched"]), raw_node=b["result"]["raw_request_sha256"],
                 applied_rho=b["result"].get("applied_rho"), original_k=b["result"].get("original_k"),
                 original_group_W=b["result"]["original_group_W"])
            for a,b in zip(old, new, strict=True)]
    output(dst / "boundaries.csv", rows)
    bounds = {}
    for ref in ("P0010", "P0123"):
        items = {r["case"]: r for r in rows if r["ref_id"] == ref}
        check(len(items) == 22, (ref, len(items)))
        lo, hi = (items["cold_sparse"][k] for k in ("rho_min", "rho_max"))
        bounds[ref] = [lo, hi]
        for name, bound in (("lower", lo), ("upper", hi)):
            for suffix, x in (("minus", math.nextafter(bound, 0.)), ("at", bound),
                              ("plus", math.nextafter(bound, 1.))):
                row = items[name+"_"+suffix]
                check(row["rho_hex"] == x.hex() and row["new_method"] == (
                    "low_proxy" if x < lo else "high_endpoint_interpolation" if x > hi else "direct"), row)
        for tag, expect in (("cold_sparse", "direct"), ("cold_high", "high_endpoint_interpolation")):
            row = items[tag]
            check(row["new_method"] == expect and json.loads(row["new_node_rhos"]) == [float(row["rho"])], row)
        sparse = items["cold_sparse"]
        check(sparse["old_method"] == "gap_interpolation" and sparse["original_support_status"] == SPARSE, sparse)
        check(items["tiny"]["new_method"] == "low_proxy" and float(items["tiny"]["rho"]) == math.ulp(0.)
              and items["near_one"]["new_method"] == "high_endpoint_interpolation"
              and float(items["near_one"]["rho"]) == math.nextafter(1., 0.), ref)
        for tag in ("underflow", "rounds_to_one"):
            row = items[tag]
            check(row["old_reason"] == row["new_reason"] == "ValueError: ratio_precision_at_boundary"
                  and row["old_method"] == row["new_method"] == "missing", row)
        for version in VERSIONS:
            key = version + "_key"
            hit = version + "_cache_hit"
            check(items["repeat"][key] == items["precise"][key] and items["repeat"][hit], ref)
            tags = ("precise", "next_float", "more_digits", "same_float", "other_deployment")
            check(len({items[t][key] for t in tags}) == len(tags) and not any(items[t][hit] for t in tags), ref)
        check(items["precise"]["raw_node"] != items["next_float"]["raw_node"]
              and items["precise"]["rho_hex"] == items["same_float"]["rho_hex"]
              and items["precise"]["rho_hex"] != items["next_float"]["rho_hex"], ref)
        check(items["diagnostic_0.1"]["new_method"] == ("low_proxy" if lo > .1 else "direct"), ref)
        if ref == "P0010":
            check(lo > .1 and sparse["instances"] == 2, ref)
            close(sparse["new_group_W"], 3027.3647386127327, ref)
            close(sparse["total_kW"], 6.054729477225465, ref)
        else:
            n90, full = items["diagnostic_0.9"], items["diagnostic_1"]
            check(lo < .1 and n90["new_group_W"] > full["new_group_W"] and n90["predicted_power_ratio"] > 1., ref)
    p128 = [r for r in rows if r["ref_id"] == "P0128"]
    check([r["rho"] for r in p128] == ["0", "0.03", "0.473", "0.9999", "1"], p128)
    check(all(r["old_method"] == "missing" and r["instances"] == 8 for r in p128)
          and all(r["new_method"] == "missing" for r in p128[:-1])
          and p128[-1]["new_method"] == "reference_anchor", p128)
    close(p128[-1]["new_group_W"], 639.9470411002328, "P0128")
    close(p128[-1]["total_kW"], 5.1195763288018625, "P0128")
    return dict(rows=len(rows), bounds=bounds, precision_and_cache=True, cold_sparse_high_requests_per_point=1,
                p0010_0473_kW=items_for(rows, "P0010", "diagnostic_0.473")["total_kW"],
                p0123_09_W=n90["new_group_W"], p0123_full_W=full["new_group_W"], p0128_full_kW=p128[-1]["total_kW"])


def items_for(rows, key, tag):
    row, = [r for r in rows if r["ref_id"] == key and r["case"] == tag]
    return row


def all_keys(raw, dst):
    refs, registry = reference_rows(compare=True)
    check(all(read(raw/v/"registry.json") == registry for v in VERSIONS), "L1 registry mismatch")
    (old, _, old_d), (new, _, new_d) = paired(raw, "all_keys")
    check(len(old_d) == len(new_d) == 116 and len(old) == len(new) == 464, "domain coverage")
    rows, recovered = [], []
    errors = []
    for i, data in enumerate(refs):
        ref = data["ref_id"]
        target = data["ground_reference_W"]
        orig, rev = (domains["frozen", ref] for domains in (old_d, new_d))
        observed = orig["observed"]
        check(orig["features"] == rev["features"], ref)
        lo, hi = rev["rho_min"], rev["rho_max"]
        if rev["bounds_reason"]:
            check(rev["bounds_reason"] in NO_DOMAIN and lo is hi is None, ref)
            if rev["bounds_reason"] == "unobserved_reference_configuration":
                check(not observed, ref)
        else:
            check(observed and (observed[0],observed[-1]) == (lo,hi) and 0 < lo <= hi < 1, ref)
        for j, token in enumerate(RATIOS):
            a, b = old[i*4+j], new[i*4+j]
            o, n = a["result"], b["result"]
            check(a["group"] == group116(data) and a["rho_input"] == token and not a["cached"] and not b["cached"], ref)
            rho = float(token)
            expected = ("reference_anchor" if rho == 1 else "missing" if lo is None else "zero_proxy"
                        if rho == 0 else "low_proxy" if rho < lo else "direct"
                        if rho <= hi else "high_endpoint_interpolation")
            old_wanted = ("missing" if lo is None else "reference" if rho == 1 else
                          "high_interpolation" if expected == "high_endpoint_interpolation" else
                          "gap_interpolation" if expected == "direct" and min(abs(x-rho) for x in observed) > .05
                          else expected)
            row = dict(ref_id=ref, rho=token, gpu_model=data["gpu_model"], cards_per_instance=data["cards_per_instance"],
                       instances=data["instances"], L1_reference_W=target, rho_min=lo, rho_max=hi,
                       bounds_reason=rev["bounds_reason"], expected_old=old_wanted, expected_new=expected,
                       old_method=o["planning_method"], new_method=n["planning_method"],
                       old_available=o["status"]=="scenario", new_available=n["prediction_available"],
                       old_support=o["original_status"], new_support=n["original_support_status"],
                       old_group_W=o["planning_group_W"], new_group_W=n["planning_group_W"],
                       old_kW=o["group_gpu_kW"], new_kW=n["group_gpu_kW"],
                       old_reason=o["reason"], new_reason=n["reason"],
                       old_raw_sha256=o["raw_request_sha256"], new_raw_sha256=n["raw_request_sha256"],
                       new_applied_sha256=n.get("applied_request_sha256"))
            try:
                check(row["new_method"] == expected and row["old_method"] == old_wanted, (ref, token, row))
                if row["new_available"]:
                    check(n["reference_W"] == target, (ref, n["reference_W"], target))
                if row["old_available"]:
                    check(o["reference_W"] == target, ref)
                    if o["planning_method"] != "gap_interpolation":
                        close(o["planning_group_W"], n["planning_group_W"], (ref, token))
                if rho == 1:
                    check(n["planning_group_W"] == target and n["predicted_power_ratio"] == 1, ref)
                    if not row["old_available"]:
                        check(lo is hi is None and any(code in o["reason"] for code in NO_DOMAIN), row)
                        recovered.append(row)
                    else:
                        check(o["planning_group_W"] == target, ref)
                elif lo is None:
                    check(not row["old_available"] and not row["new_available"] and rev["bounds_reason"] in n["reason"], row)
                row["check"] = "PASS"
            except AssertionError as exc:
                errors.append(str(exc))
                row["check"] = "FAIL"
            rows.append(row)
    output(dst/"compare_116.csv", rows)
    output(dst/"restored_22.csv", recovered)
    check(not errors, errors[:5])
    counts = {}
    for token in RATIOS:
        part = [r for r in rows if r["rho"] == token]
        counts[token] = dict(old_available=sum(r["old_available"] for r in part),
                             new_available=sum(r["new_available"] for r in part),
                             old_methods=Counter(r["old_method"] for r in part),
                             new_methods=Counter(r["new_method"] for r in part),
                             new_missing_reasons=Counter(r["new_reason"] for r in part if not r["new_available"]))
    check(len(recovered) == 22 and counts["1"]["old_available"] == 94 and counts["1"]["new_available"] == 116, counts)
    restored = [r["ref_id"] for r in recovered]
    check({"P0015", "P0128"} <= set(restored), restored)
    return dict(keys=len(refs), requests_per_version=len(rows), counts=counts,
                restored_count=len(restored), restored_keys=restored, exactly_equal_L1=116,
                mismatches=0, reference_receipt="old/registry.json", full_load_max_abs_W=0.)


def curve_check(raw, dst):
    (old, _, _), (new, _, _) = paired(raw, "curves")
    rows = [point(a,b) for a,b in zip(old,new,strict=True) if b["case"] == "curve"]
    for ref in ("P0010", "P0123"):
        part = [p for p in rows if p["ref_id"] == ref]
        check(all(p["old_group_W"] > 0 and p["new_group_W"] > 0 for p in part), ref)
        expected = {i/100 for i in range(101)} | {part[0]["rho_min"],part[0]["rho_max"],.473,.501,.573,.9999}
        check([float(p["rho"]) for p in part] == sorted(expected), ref)
    output(dst / "curves.csv", rows)
    return dict(rows=len(rows), distinct_per_ref=len(rows)//2, units="W per instance, all cards", grid_step=.01)


def review(raw, dst):
    checks = []
    report = dict(status="PASS", formal=False, model_version=MODEL["new"], policy_version=POLICY,
                  previous_model_version=MODEL["old"], raw=raw.relative_to(N).as_posix(),
                  checks=checks, mismatches=0, abs_tol=1e-10, rel_tol=1e-12)
    def assess(tag, expected, fn, evidence):
        try:
            result = fn(raw, dst)
            report[tag] = result
            checks.append(dict(name=tag, expected=expected, actual=result, status="PASS", evidence=evidence, reason=""))
        except Exception as exc:
            missing = isinstance(exc, (ImportError, FileNotFoundError, OSError))
            state = "BLOCKED" if missing else "FAIL"
            checks.append(dict(name=tag, expected=expected, actual=None, status=state, evidence=evidence,
                               reason=str(exc), traceback=traceback.format_exc()))
            if report["status"] != "FAIL":
                report["status"] = state
            report["mismatches"] += 1

    def processes(src, _dst):
        cmds = read(src/"commands.json")
        check([c["version"] for c in cmds] == list(VERSIONS), cmds)
        for cmd in cmds:
            worker = read(src/cmd["version"]/"worker.json")
            if cmd["exit_code"] != 0 or worker["status"] != "PASS":
                raise OSError(worker)
        return dict(exit_codes=[c["exit_code"] for c in cmds], versions=list(VERSIONS))
    assess("processes", "旧、新独立进程按顺序成功退出", processes, "commands.json")
    assess("standard", "24 旧点、38 双版点、新版 37 个 Node 请求、每版 12 个拒绝原因均匹配原档",
           standard_check, "frozen_points.csv, probes.csv, node_calls.csv, rejections.csv, *_check.csv")
    assess("boundary", "上下限及相邻值、极小比例、端点跨界、缓存与两个空缓存调用顺序符合契约",
           boundary_check, "boundaries.csv")
    assess("all_keys", "每版 116×4 点，满载 94→116，其余比例按部署支持保留缺失", all_keys,
           "compare_116.csv, restored_22.csv")
    assess("curves", "两个部署 0–1 每 1% 及上下限、关键点实调", curve_check, "curves.csv")
    return report

