"""Versioned B3 inference. No targets, reference tables, gaps or model fitting are needed."""
import argparse
from functools import lru_cache
import hashlib
import io
import json
import math
from numbers import Real
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
import sklearn

POLICY = "planning_continuous_v1"
CANDIDATE = "B3_extra_trees"
B3_SHA = "fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75"
LOCK_SHA = "3a26bf5730f7dd2f7899b94d38bbe919f4b7c0b94189ce01bb120aa4dc24b609"
METHODS_SHA = "24163298ca8937e9e2afca18ba40f46c144423c30d8ec85300ecc34352ce7128"
BASE = Path(__file__).resolve().parents[1]
LOCK = BASE / "03_modeling/candidate_lock.json"
WEIGHT = LOCK.parent / "artifacts/full__B3_extra_trees.joblib"
METHODS = BASE / "scripts/ratio_methods.py"
RHO = "rho_request"
CAP, GPU, N, TOTAL, ACTIVE, PREC, ARCH = FIELDS = (
    "x_deployment_max_num_seqs", "x_hardware_gpu_model", "x_hardware_num_gpus",
    "x_model_benchmark_total_params_billions", "x_model_benchmark_activated_params_billions",
    "x_model_benchmark_weight_precision", "diag_architecture_class")
SEEN, SPARSE = "observed_neighbourhood", "sparse_rho_neighbourhood"
OUTSIDE, ANCHOR = "outside_observed_rho_range", "defined_reference_anchor"
TRANSFER = "not_yet_validated"
NOTICE = "固定生产部署改变外部请求到达率的响应尚未实测验证。"
TRACE_FIELDS = ("policy_version", "prediction_available", "prediction_method",
                "original_support_status", "rho_min", "rho_max", "nearest_training_distance",
                "k_end", "unavailable_reason", "candidate_id", "model_sha256")


def _verified(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("sha256_mismatch: " + path.name)
    return data


@lru_cache(maxsize=1)
def _load(signature):
    if sklearn.__version__ != "1.7.2":
        raise ValueError("requires_scikit_learn_1.7.2")
    lock = json.loads(_verified(LOCK, LOCK_SHA))
    if lock["primary"] != CANDIDATE or lock["artifact_hashes"][WEIGHT.name] != B3_SHA:
        raise ValueError("candidate_lock_mismatch")
    _verified(METHODS, METHODS_SHA)
    if "ratio_methods" not in sys.modules:
        sys.path.insert(0, str(METHODS.parent))
        try:
            import ratio_methods
        finally:
            sys.path.pop(0)
    # Cluster may have already loaded its isolated, byte-identical copy.
    _verified(Path(sys.modules["ratio_methods"].__file__), METHODS_SHA)
    model = joblib.load(io.BytesIO(_verified(WEIGHT, B3_SHA)))
    if (model["candidate"] != CANDIDATE or model["spec"]["columns"] != [RHO, *FIELDS]
            or model["domain"].keys != [CAP, GPU, N] or len(model["regressor"].estimators_) != 128):
        raise ValueError("unexpected_frozen_model")
    return model


def load_model():
    """One verified in-memory estimator per file identity. Never unpickle unchecked bytes."""
    signature = []
    for p in (LOCK, METHODS, WEIGHT):
        stat = p.stat()
        signature.append((p, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    return _load(tuple(signature))


def _number(v, name):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, Real) or not math.isfinite(v):
        raise ValueError("invalid_number: " + name)
    x = float(v)
    if name == RHO and x in (0., 1.) and v != x:
        raise ValueError("invalid_precision_at_boundary")
    return x


def _features(features):
    if not isinstance(features, dict) or set(features) != set(FIELDS):
        raise ValueError("invalid_reference_schema")
    row = dict(features)
    for key in (CAP, N, TOTAL, ACTIVE):
        x = _number(row[key], key)
        if x <= 0 or (key in (CAP, N) and not x.is_integer()):
            raise ValueError("invalid_feature: " + key)
        row[key] = x
    if row[ACTIVE] > row[TOTAL]:
        raise ValueError("active_params_exceed_total")
    for key in (GPU, PREC, ARCH):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError("invalid_category: " + key)
    return row


def _bounds(model, row):
    domain = model["domain"]
    key = tuple(row[k] for k in domain.keys)
    # Do not infer an interval from a key alone. The other four attributes must
    # pass precisely the archived marginal envelope, including its np.isclose rule.
    values = domain.ranges.get(key)
    if values is not None:
        values = np.asarray(values, dtype=float)
        if (values.ndim != 1 or not values.size or not np.all(np.isfinite(values))
                or not 0 < values[0] <= values[-1] < 1 or np.any(np.diff(values) < 0)):
            raise ValueError("invalid_training_range")
    probe = float(values[0]) if values is not None else 0.5
    status = domain.assess(pd.DataFrame([{**row, RHO: probe}])).iat[0]
    if status != SEEN:
        return None, status
    return values, None


def get_bounds(reference_pre_features):
    """Query only the authenticated training domain, independently of any request load."""
    out = dict(policy_version=POLICY, candidate_id=CANDIDATE, model_sha256=B3_SHA,
               bounds_available=False, rho_min=None, rho_max=None, unavailable_reason=None,
               transfer_validation_status=TRANSFER)
    try:
        row = _features(reference_pre_features)
        obs, reason = _bounds(load_model(), row)
        if obs is None:
            return dict(out, unavailable_reason=reason)
        return dict(out, bounds_available=True, rho_min=float(obs[0]), rho_max=float(obs[-1]))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, ImportError) as exc:
        return dict(out, unavailable_reason=_error(exc))


def _error(exc):
    if isinstance(exc, OSError):
        return "file_unavailable: " + Path(exc.filename or "model").name
    return str(exc)


def _result():
    return dict(candidate_id=CANDIDATE, policy_version=POLICY, model_sha256=B3_SHA,
                prediction_available=False, prediction_method="not_available",
                predicted_power_ratio=None, predicted_power_W=None, support_status=None,
                original_support_status=None, unavailable_reason=None, warnings=[NOTICE],
                rho_min=None, rho_max=None, nearest_training_distance=None, k_end=None,
                transfer_validation_status=TRANSFER)


def _fail(out, reason, status=None):
    out["unavailable_reason"] = reason
    out["warnings"].append(reason)
    if status is not None:
        out["support_status"] = out["original_support_status"] = status
    return out


def _finish(out, method, k, w):
    if not math.isfinite(k) or k <= 0:
        return _fail(out, "invalid_model_output")
    watts = None if w is None else w*k
    if watts is not None and (not math.isfinite(watts) or watts <= 0):
        return _fail(out, "invalid_power_conversion")
    out.update(prediction_available=True, prediction_method=method, predicted_power_ratio=k,
               predicted_power_W=watts)
    return out


def _tree(model, row, xs):
    from ratio_methods import predict
    frame = pd.DataFrame({RHO: xs, **row}, columns=model["spec"]["columns"])
    return predict(model, frame)


def predict_many(rhos, reference_pre_features, measured_reference_power_W=None):
    """One deployment, multiple exact loads. Batch only the original tree calculation."""
    xs = list(rhos)
    results = [_result() for _ in xs]
    try:
        watts = measured_reference_power_W
        if watts is not None:
            watts = _number(watts, "measured_reference_power_W")
            if watts <= 0:
                raise ValueError("invalid_reference_power")
        row = _features(reference_pre_features) if reference_pre_features is not None else None
    except (TypeError, ValueError, OverflowError) as exc:
        return [_fail(r, _error(exc)) for r in results]

    variable = {}
    for i, (value, out) in enumerate(zip(xs, results)):
        try:
            x = _number(value, RHO)
        except (ValueError, OverflowError) as exc:
            _fail(out, _error(exc))
            continue
        if x == 1:
            out.update(original_support_status=ANCHOR, support_status=ANCHOR)
            _finish(out, "reference_anchor", 1., watts)
        elif not 0 < x < 1:
            reason = "zero_demand" if x == 0 else "overload" if x > 1 else "negative_demand"
            _fail(out, reason, "outside_study_load_definition")
        elif row is None:
            _fail(out, "invalid_reference_schema")
        else:
            variable[i] = x
    if row is None or not variable and all(x["prediction_available"] for x in results):
        return results
    try:
        model = load_model()
        obs, reason = _bounds(model, row)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, ImportError) as exc:
        obs, reason = None, _error(exc)
    if obs is None:
        for i in variable:
            _fail(results[i], reason, reason if reason in (
                "outside_reference_feature_support", "unobserved_reference_configuration") else None)
        return results
    lo, hi = float(obs[0]), float(obs[-1])
    for out in results:
        if out["prediction_method"] != "reference_anchor":
            out.update(rho_min=lo, rho_max=hi)
    if not variable:
        return results
    frame = pd.DataFrame({**row, RHO: list(variable.values())})
    statuses = model["domain"].assess(frame)
    # Only the endpoint and requested internal loads enter the frozen estimator.
    # In particular no grid rounding, clipping of k, or sparse-region interpolation.
    needed = sorted({min(x, hi) for x in variable.values() if x >= lo})
    try:
        raw = dict(zip(needed, map(float, _tree(model, row, needed)), strict=True)) if needed else {}
    except (TypeError, ValueError, OverflowError, RuntimeError):
        raw = dict.fromkeys(needed, math.nan)
    for (i, x), status in zip(variable.items(), statuses):
        out = results[i]
        out.update(original_support_status=status, support_status=status,
                   nearest_training_distance=float(np.abs(obs-x).min()))
        if x < lo:
            _fail(out, "below_minimum_load")
        elif x <= hi and status in (SEEN, SPARSE):
            if status == SPARSE:
                out["warnings"].append("距最近训练比例超过 5 个百分点，使用原树直接预测。")
            _finish(out, "direct", raw[x], watts)
        elif x > hi and status == OUTSIDE:
            end = raw[hi]
            if not math.isfinite(end) or end <= 0:
                _fail(out, "invalid_endpoint_prediction")
                continue
            t = (x-hi)/(1-hi)
            out["k_end"] = end
            out["warnings"].append("末段按模型端点和参考点线性衔接，属于工程估算。")
            _finish(out, "high_endpoint_interpolation", (1-t)*end + t, watts)
        else:
            _fail(out, "unexpected_support_status")
    return results


def predict_power_ratio(relative_request_load=None, reference_pre_features=None,
                        measured_reference_power_W=None, regime="variable_load"):
    if regime == "backlogged_reference":
        if relative_request_load is None:
            relative_request_load = 1.
        try:
            if _number(relative_request_load, RHO) != 1:
                raise ValueError("reference_requires_one")
        except (ValueError, OverflowError) as exc:
            return _fail(_result(), _error(exc))
    elif regime != "variable_load":
        return _fail(_result(), "unknown_regime")
    return predict_many([relative_request_load], reference_pre_features, measured_reference_power_W)[0]


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate_field")
    return dict(pairs)


def _json_float(token):
    from decimal import Decimal
    x = float(token)
    if not math.isfinite(x) or (x in (0., 1.) and Decimal(token) != x):
        raise ValueError("invalid_precision_or_nonfinite")
    return x


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="JSON file or - for standard input")
    arg = parser.parse_args().request
    try:
        data = sys.stdin.buffer.read() if arg == "-" else Path(arg).read_bytes()
        obj = json.loads(data, object_pairs_hook=_unique, parse_float=_json_float, parse_constant=_json_float)
        if not isinstance(obj, dict):
            raise ValueError("expected_json_object")
        action = obj.pop("op", "predict")
        if action not in ("predict", "bounds"):
            raise ValueError("unknown_operation")
        answer = (get_bounds if action == "bounds" else predict_power_ratio)(**obj)
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        answer = _fail(_result(), _error(exc))
    print(json.dumps(answer, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
