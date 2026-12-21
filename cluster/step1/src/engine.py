"""Single-window scenario accounting. No model I/O at import time.

The engine accepts a trusted GPU provider, never a measured wattage in the request.
A template is one server. Its run rows are whole inference instances; all other
GPU rows are per-card. Every value in details is extended by n before rollup.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
from datetime import timedelta
from src.clock1 import instant
from pathlib import Path

# Node/step6/revision_6_1/manifest60.csv, pinned published upstream file.
GRID_SHA256 = "f899194e748fc6689a017e73b3bdddcbfc59e3d8e7d4f488d66fcb4d27ee06e6"
GRID_PATH = "Node/step6/results/profile_grid.csv"
MODES = ("grid_snapshot", "frozen", "artifact")
IDLE = ("bare", "resident", "inactive")
STATES = ("run", *IDLE, "unknown")
CARDS = tuple(label + "_cards" for label in (*STATES, "whole"))
COUNTS = ("hosts", "packages", "cards", "instances", *CARDS)
GPU_W = ("run_W", "bare_W", "resident_W", "inactive_W", "idle_W", "G_W")
NG_W = ("C_W", "R_W", "B_W")
POWER = (*GPU_W, *NG_W, "whole_W")
COVERAGE = tuple(k + "_covered_hosts" for k in ("C", "R", "B", "server"))
METRICS = (*COUNTS, *POWER, *COVERAGE, *("known_" + k for k in POWER),
           "server_kW", "shared_kW", "it_kW", "server_kWh", "it_kWh",
           "server_lo_kW", "server_hi_kW", "known_server_kW")
# L1 schema for preflight, even when live dependencies are absent.
L1_FEATURES = frozenset((
    "x_hardware_gpu_model",
    "diag_architecture_class",
    "x_model_benchmark_weight_precision",
    "x_hardware_num_gpus",
    "x_model_benchmark_total_params_billions",
    "x_p5_precision_bits",
    "x_p5_weight_bytes_total",
    "x_hardware_rated_power_w",
    "x_hardware_aggregate_rated_power_w",
    "x_hardware_hbm_capacity_gb",
    "x_hardware_hbm_bandwidth_gbps",
    "x_hardware_precision_matched_peak_compute_tflops",
    "x_hardware_interconnect_bandwidth_gbps",
    "x_model_benchmark_activated_params_billions",
    "x_p5_active_param_ratio",
    "x_p5_active_weight_bytes_total",
    "x_deployment_max_num_seqs",
    "x_deployment_tensor_parallel",
    "x_deployment_data_parallel",
    "x_deployment_expert_parallel",
    "x_p5_model_parallel_gpus_per_replica",
    "x_p5_max_num_seqs_per_gpu",
    "x_p5_weight_bytes_per_model_parallel_gpu",
    "x_p5_active_weight_bytes_per_model_parallel_gpu",
    "x_p5_weight_hbm_ratio",
    "x_p5_active_weight_hbm_ratio",
))
TIMING = ("series", "slot", "start")


class Grid:
    """Exact lookup of immutable L1 records, indexed by deployment, level and rho."""
    def __init__(self, path):
        raw = Path(path).read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")
        if hashlib.sha256(text.encode("utf-8-sig")).hexdigest() != GRID_SHA256:
            raise ValueError("profile_grid.csv: 源表未通过版本摘要核对")
        self.rows = {}
        self._identity = {}
        for row in csv.DictReader(io.StringIO(text)):
            for key in ("rho", "reference_W", "k", "G_group_W", "overload_ratio"):
                row[key] = float(row[key]) if row[key] else None
            row["gpu_count"] = int(row["gpu_count"])
            for key in ("formal", "measured_W_input"):
                row[key] = row[key].lower() == "true"
            row.update(source_path=GRID_PATH, source_sha256=GRID_SHA256,
                       feature_key=row["prediction_key"].split("/")[0])
            self.rows[row["ref_id"], row["level"], row["rho"]] = row
            self._identity[row["ref_id"]] = (row["gpu_model"], row["gpu_count"])

    def identity(self, mode, ref_id):
        return self._identity.get(ref_id) if mode == "grid_snapshot" else None

    def __call__(self, mode, ref_id, rho, features=None):
        if mode != "grid_snapshot" or features is not None:
            return unavailable(ref_id, "grid_provider_mode_mismatch")
        if (not isinstance(ref_id, str) or type(rho) not in (float, int)
                or not math.isfinite(rho) or not 0 < rho <= 1):
            return unavailable(ref_id, "invalid_snapshot_input")
        row = self.rows.get((ref_id, "L1", rho))
        if row is not None:
            return row.copy()
        identity = self.identity(mode, ref_id)
        miss = unavailable(ref_id, "rho_not_in_snapshot" if identity else "unknown_ref_id")
        miss.update(source_path=GRID_PATH, source_sha256=GRID_SHA256)
        if identity:
            miss["gpu_model"], miss["gpu_count"] = identity
        return miss


def unavailable(ref_id, why):
    return dict(ref_id=ref_id, level="L1", reference_W=None, k=None, G_group_W=None,
                support_status="unavailable", prediction_key=None, gpu_model=None,
                gpu_count=None, transfer_validation_status=None, source_path=None,
                feature_key=None, reason=why)


class Conflict(ValueError):
    """Contradictory request. No calculated metrics are allowed to escape."""


def require(ok, path, why):
    if not ok:
        raise Conflict(f"{path}: {why}")


def fields(obj, path, allowed, required=""):
    require(isinstance(obj, dict), path, "object required")
    extra = set(obj).difference(allowed.split())
    missing = set(required.split()).difference(obj)
    if extra:
        raise Conflict(f"{path}: unsupported fields {sorted(map(str,extra))}")
    if missing:
        raise Conflict(f"{path}: missing fields {sorted(missing)}")


def name(x, path):
    require(isinstance(x, str) and x.strip() and x == x.strip()
            and x.isprintable(), path, "non-empty identifier required")
    return x


def integer(x, path, minimum=1):
    require(type(x) is int and x >= minimum, path, f"integer >= {minimum} required")
    return x


def number(x, path, *, optional=False, positive=False):
    if x is None and optional:
        return None
    require(type(x) in (float, int) and math.isfinite(x) and x >= 0
            and (not positive or x > 0), path, "invalid sign, type or non-finite number")
    return x


def items(xs, path):
    require(isinstance(xs, list) and xs, path, "non-empty list required")
    return xs


def total(xs):
    """Closed total. An empty, fully enumerated class contributes zero."""
    xs = list(xs)
    return None if None in xs else math.fsum(xs)


def known(xs):
    """Visible subset. If none of a non-empty class is known, leave it blank."""
    xs = list(xs)
    valid = [x for x in xs if x is not None]
    return math.fsum(valid) if valid or not xs else None


def scaled(x, n):
    return x * n if x is not None else None


def _ng(data, path, n):
    """Check redundant constraints even when the requested route is incomplete."""
    fields(data, path, "route B_W C_W R_W B_lo_W B_hi_W", "route")
    route = data["route"]
    require(route in ("direct", "split"), path, "invalid route")
    c, r, direct = [number(data.get(k), path + "." + k, optional=True) for k in NG_W]
    split = total((c, r))
    floor = math.fsum(x for x in (c, r) if x is not None)
    if direct is not None:
        require(floor <= direct + 1e-9, path, "known component exceeds B")
        if split is not None:
            require(abs(direct - split) <= 1e-9, path, "B != C+R")
    b = direct if route == "direct" else split
    bounds = "B_lo_W" in data or "B_hi_W" in data
    lo = hi = b
    if bounds:
        lo, hi = [number(data.get(k), path + "." + k) for k in ("B_lo_W", "B_hi_W")]
        require(lo <= hi and floor <= hi + 1e-9, path, "incompatible B interval")
        for point in (direct, split):
            if point is not None:
                require(lo - 1e-9 <= point <= hi + 1e-9, path, "B outside interval")
        if split is None and floor > lo:
            lo = min(hi, floor)
    missing = (["B_W"] if route == "direct" and direct is None else
               [k for k in ("C_W", "R_W") if data.get(k) is None and route == "split"])
    return (dict(route=route, C_W=scaled(c, n), R_W=scaled(r, n), B_W=scaled(b, n),
                 interval=bounds, B_lo_W=scaled(lo, n), B_hi_W=scaled(hi, n)),
            [path + "." + k + ": missing" for k in missing])


def _pool(pool, hosts, packages):
    """Independent, declared partitions. No inference of rack/host allocation."""
    fields(pool, "pool", "unit direct cpu residual", "unit")
    unit = pool["unit"]
    require(unit in ("host", "package"), "pool.unit", "host or package required")
    direct = "direct" in pool
    if direct:
        require(unit == "host" and set(pool) == {"unit", "direct"}, "pool",
                "direct B covers hosts only and excludes split components")
    else:
        require("cpu" in pool or "residual" in pool, "pool", "empty breakdown")
    missing = []
    result = {}
    for key, code in (("direct", "B"), ("cpu", "C"), ("residual", "R")):
        if key not in pool:
            if not direct and key != "direct":
                missing.append(f"pool.{key}: missing")
            continue
        package = key == "cpu" and unit == "package"
        expected_n = packages if package else hosts
        labels, terms = set(), []
        n = n_known = 0
        for j, item in enumerate(items(pool[key], "pool." + key)):
            path = f"pool.{key}[{j}]"
            fields(item, path, "label n W", "label n")
            label = name(item["label"], path + ".label")
            require(label not in labels, path, "duplicate parameter group")
            labels.add(label)
            count = integer(item["n"], path + ".n")
            watts = number(item.get("W"), path + ".W", optional=True)
            if watts is None:
                missing.append(path + ".W: missing")
            else:
                n_known += count
            n += count
            terms.append(scaled(watts, count))
        require(n == expected_n, "pool." + key, f"quantity {n} != {expected_n}")
        result[code + "_W"] = total(terms)
        result["known_" + code + "_W"] = known(terms)
        if package:
            result["C_covered_packages"] = n_known
        result[code + "_covered_hosts"] = (hosts if n_known == expected_n else
                                           None if package and n_known else n_known)
    for code in ("C", "R"):
        result.setdefault(code + "_W", None)
        result.setdefault("known_" + code + "_W", None)
        result.setdefault(code + "_covered_hosts", 0)
    if not direct:
        b = total([result["C_W"], result["R_W"]])
        # Unknown intersections of two partial partitions cannot be attributed.
        result.update(B_W=b, known_B_W=b, B_covered_hosts=hosts if b is not None else None)
    return result, missing


def _identity(provider, mode, ref_id):
    fn = getattr(provider, "identity", None)
    return fn(mode, ref_id) if fn and ref_id else None


def _check_run(card, g, mode, provider, path):
    allowed = "kind ids service ref_id rho" + (" features" if mode == "artifact" else "")
    fields(card, path, allowed, "service")
    name(card["service"], path + ".service")
    number(card.get("rho"), path + ".rho", optional=True)
    ref = card.get("ref_id")
    if ref is not None:
        name(ref, path + ".ref_id")
    identity = _identity(provider, mode, ref)
    if identity is not None:
        require(identity == (g["gpu_model"], len(card["ids"])), path,
                "GPU model/count incompatible with deployment")
    if "features" in card:
        features = card["features"]
        require(isinstance(features, dict), path + ".features", "L1 object required")
        require(set(features) <= L1_FEATURES, path + ".features", "not an L1 feature")
        for k in features:
            if k == "x_hardware_precision_matched_peak_compute_tflops" and features[k] is None:
                continue
            if k in ("x_hardware_gpu_model", "diag_architecture_class",
                     "x_model_benchmark_weight_precision"):
                name(features[k], path + ".features." + k)
            else:
                number(features[k], path + ".features." + k, positive=True)
        require(features.get("x_hardware_gpu_model", g["gpu_model"]) == g["gpu_model"]
                and features.get("x_hardware_num_gpus", len(card["ids"])) == len(card["ids"]),
                path + ".features", "GPU model/count inconsistent with card group")


def _cards(g, mode, provider, path):
    occupied, kinds = set(), set()
    for j, card in enumerate(items(g.get("gpu"), path + ".gpu")):
        place = f"{path}.gpu[{j}]"
        require(isinstance(card, dict), place, "card group required")
        kind = card.get("kind")
        require(kind in STATES, place + ".kind", "invalid state")
        kinds.add(kind)
        for i in items(card.get("ids"), place + ".ids"):
            integer(i, place + ".ids", minimum=0)
            require(i < g["slots"] and i not in occupied, place + ".ids",
                    "duplicate or out-of-range local GPU")
            occupied.add(i)
        if kind == "run":
            _check_run(card, g, mode, provider, place)
        elif kind == "unknown":
            fields(card, place, "kind ids")
        else:
            fields(card, place, "kind ids per_card_W")
            number(card.get("per_card_W"), place + ".per_card_W", optional=True)
    require(len(occupied) == g["slots"], path, "GPU inventory incomplete")
    require("bare" not in kinds or kinds == {"bare"}, path, "bare must cover whole machine")
    require("inactive" not in kinds or "run" in kinds, path, "inactive requires run")


def _preflight(q, provider):
    fields(q, "request",
           "case_id source mode boundary duration_s series slot start groups shared_W pool site",
           "case_id source mode boundary duration_s groups")
    name(q["case_id"], "case_id")
    if "site" in q:
        name(q["site"], "site")
    require(q["source"] == "scenario", "source", "scenario only")
    require(q["mode"] in MODES, "mode", "unknown mode")
    require(q["boundary"] == "AC_input", "boundary", "incompatible power boundary")
    t = number(q["duration_s"], "duration_s", positive=True)
    if any(k in q for k in TIMING):
        name(q.get("series"), "series")
        integer(q.get("slot"), "slot", minimum=0)
        s = name(q.get("start"), "start")
        try:
            start = instant(s)
            require(start.utcoffset() is not None, "start", "timezone required")
            # Time integration uses decimal seconds, including submicrosecond durations.
            _ = start + timedelta(seconds=t)
        except (ValueError, OverflowError) as exc:
            raise Conflict(f"start/duration_s: invalid time window ({exc})") from exc
    number(q.get("shared_W"), "shared_W", optional=True)
    deployments = {}
    group_ids, host_ids, methods = set(), set(), set()
    templates, missing = [], []
    hosts = packages = 0
    for i, g in enumerate(items(q["groups"], "groups")):
        path = f"groups[{i}]"
        fields(g, path, "id n host_ids hardware cpu_model gpu_model slots sockets "
               "rack_group rack_id cooling gpu ng whole", "id hardware gpu_model slots sockets")
        for key in ("id", "hardware", "gpu_model", "rack_group", "cooling", "rack_id", "cpu_model"):
            if key in g:
                name(g[key], path + "." + key)
        require(g["id"] not in group_ids, path + ".id", "duplicate group")
        group_ids.add(g["id"])
        require(("n" in g) != ("host_ids" in g), path, "choose n or host_ids")
        methods.add("host_ids" in g)
        require(len(methods) == 1, path, "unproved disjointness of named and unnamed hosts")
        if "n" in g:
            n = integer(g["n"], path + ".n")
        else:
            for h in items(g["host_ids"], path + ".host_ids"):
                name(h, path + ".host_ids")
                require(h not in host_ids, path + ".host_ids", "duplicate host")
                host_ids.add(h)
            n = len(g["host_ids"])
        hosts += n
        packages += n * integer(g["sockets"], path + ".sockets")
        integer(g["slots"], path + ".slots")
        ng = None
        if "whole" in g:
            require("ng" not in g and "gpu" not in g and "pool" not in q, path,
                    "whole server cannot overlap component accounting")
            whole = g["whole"]
            fields(whole, path + ".whole", "state W", "state")
            require(whole["state"] in ("unknown", "off", "standby"), path, "unknown whole state")
            w = number(whole.get("W"), path + ".whole.W", optional=True)
            require(whole["state"] != "unknown" or w is None, path, "unknown state requires null")
            if w is None:
                missing.append(path + ".whole.W: missing")
        else:
            _cards(g, q["mode"], provider, path)
            for u in g["gpu"]:
                if u.get("ref_id") is None or "features" not in u:continue
                seen = deployments.setdefault(u["ref_id"], {})
                for k, value in u["features"].items():
                    require(seen.setdefault(k, value) == value, path, "conflicting features for same deployment")
            if "pool" in q:
                require("ng" not in g, path, "pool and ng overlap")
            elif g.get("ng") is not None:
                ng, reasons = _ng(g["ng"], path + ".ng", n)
                missing.extend(reasons)
            else:
                missing.append(path + ".ng: non-GPU accounting missing")
        templates.append((path, g, n, ng))
    pool = None
    if "pool" in q:
        pool, reasons = _pool(q["pool"], hosts, packages)
        missing.extend(reasons)
    return templates, pool, missing


def _dispatch(provider, mode, g, card, path):
    ref_id, rho, features = card.get("ref_id"), card.get("rho"), card.get("features")
    info = unavailable(ref_id, "")
    if ref_id is None:
        info["reason"] = "missing_ref_id"
    elif rho is None:
        info["reason"] = "missing_rho"
    elif rho == 0:
        info["reason"] = "zero_rho_requires_explicit_state"
    elif rho > 1:
        info["reason"] = "overload_unsupported"
    elif provider is None:
        info["reason"] = "provider_unavailable"
    else:
        try:
            if hasattr(provider, "mapped"):
                data = provider.mapped(mode, ref_id, rho, features,
                                       group_id=g["id"], service=card["service"],
                                       ids=card["ids"].copy(), slots=g["slots"])
            else:
                data = provider(mode, ref_id, rho, features)
        except (OSError, ImportError) as exc:
            data = unavailable(ref_id, f"provider_unavailable_{type(exc).__name__}")
        require(isinstance(data, dict), path, "provider record required")
        info.update(data)
        require(not info.get("invalid_input"), path, info.get("reason") or "invalid deployment")
        require(info["ref_id"] == ref_id and info.get("rho", rho) == rho
                and info.get("mode", mode) == mode, path, "provider key mismatch")
        require(not info.get("measured_W_input") and not info.get("formal"), path,
                "scenario cannot consume measurements or formal authority")
        for key, expected in (("gpu_model", g["gpu_model"]), ("gpu_count", len(card["ids"]))):
            if info[key] is not None:
                require(info[key] == expected and not isinstance(info[key], bool), path,
                        f"wrong deployment {key}")
        if info.get("unmapped_group_W") is not None:
            info.update(G_group_W=None, reason="unmapped_group_W_excluded")
        elif info["G_group_W"] is not None:
            supported = "defined_reference_anchor" if rho == 1 else "observed_neighbourhood"
            require(info["support_status"] == supported and info["level"] == "L1",
                    path, "incompatible support or level")
            require(info["gpu_model"] and info["gpu_count"] and info["prediction_key"],
                    path, "incomplete prediction identity")
            w, reference, k = [number(info[field], path + "." + field, positive=True)
                               for field in ("G_group_W", "reference_W", "k")]
            require((rho != 1 or k == 1) and abs(w - reference * k) <= 1e-6, path,
                    "inconsistent predicted watts")
    if info["G_group_W"] is None and not info["reason"]:
        info["reason"] = info["support_status"] or "missing prediction"
    return info


def _template(mode, provider, path, g, n, ng, calls, missing):
    # One instance row per local card group; n counts replicas, never GPUs.
    d = {key: g.get(key) for key in ("id", "hardware", "gpu_model", "slots", "sockets",
                                      "cpu_model", "rack_group", "rack_id", "cooling")}
    d.update(n=n, hosts=n, host_ids=g.get("host_ids"), packages=n * g["sockets"],
             cards=n * g["slots"], instances=0, route=None, interval=False,
             B_lo_W=None, B_hi_W=None)
    d.update(dict.fromkeys(CARDS, 0))
    d.update(dict.fromkeys(POWER))
    d.update(dict.fromkeys(("known_" + key for key in POWER)))
    if "whole" in g:
        d.update(route="whole", whole_state=g["whole"]["state"], whole_cards=d["cards"],
                 whole_W=scaled(g["whole"].get("W"), n))
        d.update(known_whole_W=d["whole_W"], server_kW=scaled(d["whole_W"], .001))
        return d
    if ng is not None:
        d.update(ng)
        for key in NG_W:
            d["known_" + key] = d[key]
    terms = {k: [] for k in STATES}
    for j, card in enumerate(g["gpu"]):
        kind, ids = card["kind"], card["ids"]
        loc = f"{path}.gpu[{j}]"
        d[kind + "_cards"] += n * len(ids)
        if kind == "run":
            d["instances"] += n
            call = _dispatch(provider, mode, g, card, loc)
            call.update(mode=mode, group_id=g["id"], service=card["service"], path=loc,
                        rho=card.get("rho"), ids=ids.copy(), n=n, instances=n)
            calls.append(call)
            terms[kind].append(scaled(call["G_group_W"], n))
            if call["G_group_W"] is None:
                missing.append(loc + ": " + call["reason"])
        else:
            terms[kind].append(scaled(card.get("per_card_W"), n * len(ids)))
            if terms[kind][-1] is None:
                missing.append(loc + (": unknown state" if kind == "unknown" else
                                      ".per_card_W: missing " + kind))
    for kind in ("run", *IDLE):
        d[kind + "_W"] = total(terms[kind]) if not terms["unknown"] else None
        d["known_" + kind + "_W"] = known(terms[kind]) if terms[kind] or not terms["unknown"] else None
    idle = [w for kind in IDLE for w in terms[kind]]
    d.update(idle_W=total(idle) if not terms["unknown"] else None,
             known_idle_W=known(idle) if idle or not terms["unknown"] else None,
             known_G_W=known(terms["run"] + idle + terms["unknown"]),
             G_W=total(terms["run"] + idle + terms["unknown"]))
    d["server_kW"] = scaled(total([d["G_W"], d["B_W"]]), .001)
    return d


def _rollup(detailed, pool):
    out = {key: sum(d[key] for d in detailed) for key in COUNTS}
    components = [d for d in detailed if d["route"] != "whole"]
    wholes = [d for d in detailed if d["route"] == "whole"]
    for key in GPU_W + NG_W:
        out[key] = None if wholes else total(d[key] for d in components)
        covered = components
        if key in GPU_W and key != "G_W":
            states = (*IDLE, "unknown") if key == "idle_W" else (key[:-2], "unknown")
            covered = [d for d in components if any(d[state + "_cards"] for state in states)]
        out["known_" + key] = (known(d["known_" + key] for d in covered)
                                if components else None)
    for field in ("C", "R", "B"):
        out[field + "_covered_hosts"] = sum(d["n"] for d in components
                                           if d[field + "_W"] is not None)
    out["whole_W"] = total(d["whole_W"] for d in wholes)
    out["known_whole_W"] = known(d["whole_W"] for d in wholes)
    if pool is not None:
        out.update(pool)
        out["server_kW"] = scaled(total([out["G_W"], out["B_W"]]), .001)
        mapped = out["server_kW"] is not None
        out["server_covered_hosts"] = out["hosts"] if mapped else None
        out["known_server_kW"] = out["server_kW"]
    else:
        out["server_kW"] = total(d["server_kW"] for d in detailed)
        out["server_covered_hosts"] = sum(d["n"] for d in detailed if d["server_kW"] is not None)
        out["known_server_kW"] = known(d["server_kW"] for d in detailed)
    # Intervals are conditional outer envelopes. Unknown dependence may prevent
    # simultaneous endpoint attainment. A redundant point never repairs a gap.
    out.update(server_lo_kW=None, server_hi_kW=None, interval_semantics=None)
    if any(d["interval"] for d in detailed):
        for side in ("lo", "hi"):
            v = total([out["whole_W"]] + [total([d["G_W"], d[f"B_{side}_W"]])
                                         for d in components])
            out[f"server_{side}_kW"] = scaled(v, .001)
        if out["server_lo_kW"] is not None:
            out["interval_semantics"] = "outer_bounds_only_no_joint_attainability_claim"
    return out


def _account(q, provider):
    templates, pool, missing = _preflight(q, provider)
    calls = []
    detailed = [_template(q["mode"], provider, *args, calls, missing) for args in templates]
    out = _rollup(detailed, pool)
    out.update(case_id=q["case_id"], mode=q["mode"], formal=False, duration_s=q["duration_s"],
               source=q["source"], boundary=q["boundary"], site=q.get("site"),
               details=detailed, calls=calls, missing=missing,
               identity_basis=("unique_supplied_host_ids" if "host_ids" in q["groups"][0]
                               else "assumed_disjoint_homogeneous_counts"),
               ng_scope="unmapped_pool" if pool is not None else "per_template",
               status="scenario" if out["server_kW"] is not None else "partial",
               reason=" | ".join(missing))
    out.update({key: q[key] for key in TIMING if key in q})
    out["shared_kW"] = scaled(q.get("shared_W"), .001)
    out["it_kW"] = total((out["server_kW"], out["shared_kW"]))
    out["it_reason"] = ("shared_W not supplied" if q.get("shared_W") is None else
                        "incomplete servers" if out["it_kW"] is None else "")
    for scope in ("server", "it"):
        out[scope + "_kWh"] = scaled(out[scope + "_kW"], q["duration_s"] / 3600)
    return out


def _finite(value):
    if isinstance(value, dict):
        for obj in value.values():
            _finite(obj)
    elif isinstance(value, list):
        for obj in value:
            _finite(obj)
    elif type(value) in (int, float):
        require(math.isfinite(value), "result", "numeric overflow")


def solve(request, provider):
    """Apply physical constraints before availability and preserve missing evidence.

    provider may be Grid(path), the isolated Live adapter or None when unavailable.
    Input and provider caches are never modified by accounting.
    """
    try:
        out = _account(request, provider)
        _finite(out)
        return out
    except (Conflict, OverflowError) as exc:
        q = request if isinstance(request, dict) else {}
        out = dict.fromkeys(METRICS)
        for key in ("case_id", "mode", "series", "slot", "start"):
            if type(q.get(key)) is (int if key == "slot" else str):
                out[key] = q[key]
        out.setdefault("case_id", None)
        out.setdefault("mode", None)
        out.update(status="rejected", formal=False, reason=str(exc), calls=[], details=[])
        return out
