"""JP-rho-1. One deployed, balanced group at a time; raw and planning results stay separate."""
from copy import deepcopy
import csv
from decimal import Decimal, InvalidOperation
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import re
import sys

REV = Path(__file__).resolve().parent
ROOT = REV.parents[2]
RULE = "JP-rho-1"
ANCHOR = "defined_reference_anchor"
SEEN = "observed_neighbourhood"
GAPS = {"outside_observed_rho_range", "sparse_rho_neighbourhood"}
LIVE_SHA = "84255b82c1c24dc39a5fa0da0c3db687a9ee6b88a6a4086568e509528f757396"
VERSION = "60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948"
POWER = ("original_group_W planning_group_W reference_W rho_left left_group_W rho_right right_group_W "
         "group_gpu_kW raw_request_sha256 left_request_sha256 right_request_sha256 reference_request_sha256 "
         "feature_sha256 cache_key original_k").split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def put(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        if path.suffix == ".jsonl":
            for item in value:
                print(json.dumps(item, ensure_ascii=False, allow_nan=False, separators=(",", ":")), file=f)
        else:
            json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")


def csvout(path, rows, required=()):
    keys = dict.fromkeys([*required, *(k for x in rows for k in x)])
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(keys))
        writer.writeheader()
        writer.writerows(rows)


def _ratio(token):
    # No binning. The raw decimal and its model-side float representation are both recorded.
    require(type(token) in (str, float, int, Decimal), "invalid_ratio_type")
    try:
        value = Decimal(str(token))
    except InvalidOperation:
        raise ValueError("invalid_ratio") from None
    require(value.is_finite() and 0 <= value <= 1, "invalid_ratio")
    x = float(value)
    require((x == 1) == (value == 1) and (x == 0) == (value == 0), "ratio_precision_at_boundary")
    return x


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _init_live(root):
    sys.dont_write_bytecode = True
    base = root / "cluster/step1"
    require(sha(base / "src/live.py") == LIVE_SHA, "unverified_cluster_live")
    require(version("scikit-learn") == "1.7.2", "requires_scikit_learn_1.7.2")
    sys.path.insert(0, str(base))
    try:
        from src import live
    finally:
        sys.path.pop(0)
    require(live.ROOT == root and Path(live.__file__).resolve() == base / "src/live.py", "cluster_import_conflict")
    live.WORK = REV / "rho_evidence/_runtime"
    ll = live.Live()
    require(not ll.error and ll.session and ll.session.version == VERSION, ll.error or "model_version_conflict")
    require(ll.session.root.is_relative_to(live.WORK), "live_work_directory_conflict")
    return live, ll


class Predictor:
    """In-process trusted upstream session. The caller validates occupancy and the three ratios."""

    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("JOINTPOWER_ROOT") or ROOT).resolve()
        self.cache, self.domains, self.profiles = {}, {}, {}
        self.boundaries, self.sections, self.requests = [], [], []
        self.error, self.live, self.deps = "", None, {}
        self.packages = {}
        try:
            self.module, self.live = _init_live(self.root)
            self.packages = {k: version(k) for k in ("scikit-learn", "joblib", "numpy", "scipy", "pandas", "pyarrow")}
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"

    def _profile(self, group, catalog):
        mode, ref, fk = (group[k] for k in ("model_path", "ref_id", "features_key"))
        require(mode in ("frozen", "artifact") and type(ref) is str and ref.strip() and ref == ref.strip(),
                "unknown_deployment_or_mode")
        require(not self.error, self.error)
        session = self.live.session
        if mode == "frozen":
            require(not fk, "frozen_disallows_feature_key")
            if (mode, ref) in self.profiles:
                return self.profiles[(mode, ref)]
            require(session.lookup(ref) is not None, "unregistered_frozen_ref")
            table, cols, _, _ = session.anchor.design("L1")
            row = table.loc[ref, cols]
            features = {k: None if isinstance(v, float) and math.isnan(v) else session.anchor.clean(v)
                        for k, v in row.items()}
        else:
            require(not re.fullmatch(r"P[0-9]+", ref), "reserved_historical_ref")
            require(type(fk) is str and fk.strip() and fk in catalog.get("features", {}), "missing_features_key")
            features = catalog["features"][fk]
            require(type(features) is dict, "missing_L1_features")
            expected = set(session.contract["columns"])
            absent = sorted(expected.difference(features))
            require(not absent, "missing_L1_features: " + ",".join(absent))
            reason, _ = self.module._valid(features, session.contract)
            require(not reason, reason)
            for k in ("x_hardware_num_gpus", "x_deployment_max_num_seqs", "x_deployment_tensor_parallel",
                      "x_deployment_data_parallel", "x_deployment_expert_parallel"):
                require(int(features[k]) == features[k], "non_integer " + k)
            session.anchor.check_features(features)
        signature = digest(features)
        prior = self.profiles.get((mode, ref))
        require(prior is None or prior["feature_sha256"] == signature, "conflicting_ref_features")
        if prior:
            return prior
        session.ready(mode)
        # This API verifies B3 identifiers, code and the serialized estimator before any call.
        session.anchor.ratio_api()
        import predict_power_ratio as ratio
        lock = ratio.read_json(ratio.LOCK)
        filename = "full__" + lock["primary"] + ".joblib"
        fitted = ratio._load(filename, lock["artifact_hashes"][filename])
        require(fitted["candidate"] == lock["primary"] == "B3_extra_trees", "untrusted_ratio_candidate")
        keys = fitted["domain"].keys
        key = tuple(features[c] for c in keys)
        obs = sorted(map(float, fitted["domain"].ranges.get(key, ())))
        profile = dict(model_path=mode, ref_id=ref, feature_sha256=signature, features=deepcopy(features),
                       gpu_model=features["x_hardware_gpu_model"], cards=int(features["x_hardware_num_gpus"]),
                       b3_keys=dict(zip(keys, key)), observed=obs)
        self.profiles[mode, ref] = profile
        return profile

    def _raw(self, pr, x):
        require(0 < x <= 1, "zero_rho_requires_explicit_state")
        result = self.live(pr["model_path"], pr["ref_id"], x,
                           pr["features"] if pr["model_path"] == "artifact" else None)
        require(not result["invalid_input"], result["reason"] or "invalid_native_input")
        if result["support_status"] in (SEEN, ANCHOR):
            require(result["support_status"] == (ANCHOR if x == 1 else SEEN)
                    and _positive(result["G_group_W"]) and _positive(result["reference_W"])
                    and result["gpu_model"] == pr["gpu_model"] and result["gpu_count"] == pr["cards"]
                    and result.get("request_sha256") and result.get("model_version") == VERSION,
                    "invalid_native_result")
        return result

    def _edge(self, pr, candidate, inward, side):
        x = candidate
        for step in range(9):
            raw = self._raw(pr, x)
            status = raw["support_status"]
            self.boundaries.append(dict(ref_id=pr["ref_id"], model_path=pr["model_path"], side=side,
                candidate=candidate, toward=inward, attempt=step, rho_checked=x, status=status,
                request_sha256=raw.get("request_sha256"), group_W=raw.get("G_group_W"),
                reason=raw.get("reason"), accepted=status == SEEN))
            if status == SEEN:
                return x, raw
            require(status in GAPS and x != inward, "missing_anchor: " + (raw["reason"] or status))
            x = math.nextafter(x, inward)
        raise ValueError("missing_anchor: could not certify interval boundary")

    def _ranges(self, pr):
        key = (pr["model_path"], pr["ref_id"], pr["feature_sha256"])
        if key in self.domains:
            return self.domains[key]
        seq = pr["observed"]
        require(seq and 0 < seq[0] <= seq[-1] < 1, "unobserved_reference_configuration")
        # Merge intervals in this key's own observation set only. Probe final endpoints with the model.
        spans = []
        for s in seq:
            a, b = max(seq[0], s - .05), min(seq[-1], s + .05)
            if spans and a <= spans[-1][1]:
                spans[-1][1], spans[-1][3] = b, s
            else:
                spans.append([a, b, s, s])
        ranges, records = [], []
        for a, b, first, last in spans:
            l, left = self._edge(pr, a, first, "lower")
            r, right = self._edge(pr, b, last, "upper")
            require(l <= r, "no_valid_interval")
            ranges.append((l, r))
            records.append(dict(ref_id=pr["ref_id"], rho_min=l, rho_max=r, lower_W=left["G_group_W"],
                                upper_W=right["G_group_W"], model_path=pr["model_path"],
                                feature_sha256=pr["feature_sha256"], lower_request=left["request_sha256"],
                                upper_request=right["request_sha256"]))
        self.sections.extend(records)
        self.domains[key] = ranges
        return ranges

    def _estimate(self, pr, x, r):
        if x == 0:
            r.update(original_status="not_called_zero", original_reason="zero_rho_requires_explicit_state")
            raw = None
        else:
            raw = self._raw(pr, x)
            status = raw["support_status"]
            r.update(original_status=status, original_reason=raw["reason"], original_group_W=raw["G_group_W"],
                     raw_request_sha256=raw.get("request_sha256"), original_k=raw.get("k"))
            require(status in GAPS | {ANCHOR, SEEN}, raw["reason"] or status)
        ref = self._raw(pr, 1.)
        require(ref["support_status"] == ANCHOR, "missing_reference: " + ref["reason"])
        r.update(reference_W=ref["G_group_W"], reference_request_sha256=ref["request_sha256"])
        ranges = self._ranges(pr)
        b = None
        if raw and status in (SEEN, ANCHOR):
            method, a = ("reference" if x == 1 else "direct"), x
        elif x < ranges[0][0]:
            method, a = ("zero_proxy" if x == 0 else "low_proxy"), ranges[0][0]
        elif x > ranges[-1][1]:
            method, a, b = "high_interpolation", ranges[-1][1], 1.
        else:
            found = [(u, v) for (_, u), (v, _) in zip(ranges, ranges[1:]) if u < x < v]
            require(len(found) == 1, "uncertified_gap")
            method, (a, b) = "gap_interpolation", found[0]
        left = self._raw(pr, a)
        require(left["support_status"] == (ANCHOR if a == 1 else SEEN), "missing_left_anchor")
        w = left["G_group_W"]
        r.update(rho_left=a, left_group_W=w, left_request_sha256=left["request_sha256"])
        if b is not None:
            right = self._raw(pr, b)
            require(a < x < b and right["support_status"] == (ANCHOR if b == 1 else SEEN), "missing_right_anchor")
            r.update(rho_right=b, right_group_W=right["G_group_W"], right_request_sha256=right["request_sha256"])
            w += (x-a)/(b-a) * (right["G_group_W"] - w)
        require(_positive(w), "invalid_planning_result")
        r.update(planning_method=method, planning_group_W=w, group_gpu_kW=w*r["instances"]/1000, status="scenario")

    def predict(self, group, catalog, rho):
        """Caller must pass only an installed service's in-deployment execution segment."""
        g = dict(group)
        result = dict.fromkeys(POWER)
        result.update(group_id=g.get("group_id"), ref_id=g.get("ref_id"), instances=None, model_path=g.get("model_path"),
                      model_version=VERSION if self.live else None, original_status="not_called",
                      original_reason="", planning_method="missing", status="missing", reason="",
                      power_rule=RULE, transfer_validation_status="not_yet_validated", gpu_model=None,
                      cards_per_instance=None)
        hit, x = False, None
        try:
            x = _ratio(rho)
            for k in ("group_id", "service_id", "deployment_id"):
                require(isinstance(g.get(k), str) and g[k].strip(), "missing_" + k)
            require(g["pool_mode"] in ("shared", "online_only", "batch_only"), "invalid_pool_mode")
            for k in ("instances", "cards_per_instance"):
                require(re.fullmatch(r"[1-9][0-9]*", str(g[k])), "invalid_" + k)
                result[k] = int(g[k])
            pr = self._profile(g, catalog)
            result.update(gpu_model=pr["gpu_model"], feature_sha256=pr["feature_sha256"])
            require(g.get("gpu_model", pr["gpu_model"]) == pr["gpu_model"], "gpu_model_mismatch")
            require(result["cards_per_instance"] == pr["cards"], "cards_per_instance_mismatch")
            key = digest([RULE, VERSION, catalog.get("model_commit"), pr["feature_sha256"], g, str(rho), x.hex()])
            result["cache_key"] = key
            if key in self.cache:
                result = dict(self.cache[key])
                hit = True
            else:
                self._estimate(pr, x, result)
                self.cache[key] = dict(result)
        except Exception as exc:
            result["reason"] = f"{type(exc).__name__}: {exc}"
        self.requests.append(dict(group=g, rho_input=str(rho), rho_float=x, cached=hit, result=dict(result)))
        return result

    def export(self, out_path):
        """Store original Node calls, model identities, all planning requests and certified intervals."""
        dst = Path(out_path).resolve()
        dst.mkdir(exist_ok=True, parents=True)
        trace = self.live.trace if self.live else []
        session = self.live.session if self.live else None
        put(dst/"node_calls.jsonl", trace)
        put(dst/"requests.jsonl", self.requests)
        put(dst/"domains.json", list(self.profiles.values()))
        csvout(dst/"support_intervals.csv", self.sections, ["ref_id","rho_min","rho_max","lower_W","upper_W"])
        csvout(dst/"anchor_audit.csv", self.boundaries, ["ref_id","model_path","side","candidate","rho_checked"])
        put(dst/"runtime.json", dict(rule=RULE, model_version=session.version if session else None,
            dependencies=self.packages, python=sys.version, interpreter=sys.executable,
            cluster_live_sha256=LIVE_SHA, verified_session_sources=session.sources if session else {},
            predictor_sha256=sha(Path(__file__)), native_requests=len(trace), requests=len(self.requests),
            missing=sum(r["result"]["status"] == "missing" for r in self.requests),
            hits=sum(r["cached"] for r in self.requests), startup_error=self.error, formal=False))
