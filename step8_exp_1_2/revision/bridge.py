"""Shared checks for the isolated Node/Cluster/JointPower planning path."""
import hashlib
import json
import math
from pathlib import Path
import planning as gpu

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POLICY = gpu.POLICY
BASE_VERSION = "60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948"
PINS = json.loads((HERE / "adapter_pins.json").read_bytes())
VERSION = hashlib.sha256(json.dumps(PINS, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def positive(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def valid(resp, rho, k):
    """No acceptance based only on status, or on a caller-declared power."""
    if (resp.get("policy_version") != POLICY or resp.get("candidate_id") != gpu.CANDIDATE
            or resp.get("model_sha256") != gpu.B3_SHA or resp.get("prediction_available") is not True
            or not positive(k) or not positive(rho) or rho > 1):
        return False
    status, method = resp.get("original_support_status"), resp.get("prediction_method")
    if status != resp.get("support_status"):
        return False
    if rho == 1:
        return method == "reference_anchor" and k == 1 and status == gpu.ANCHOR
    a, b = resp.get("rho_min"), resp.get("rho_max")
    if not (positive(a) and positive(b) and a <= b < 1 and a <= rho):
        return False
    if rho <= b:
        return method == "direct" and status in (gpu.SEEN, gpu.SPARSE)
    return (method == "high_endpoint_interpolation" and status == gpu.OUTSIDE
            and positive(resp.get("k_end")))


def variable(rho, attrs):
    ans = gpu.predict_power_ratio(rho, attrs, regime="backlogged_reference" if rho == 1 else "variable_load")
    if (ans["predicted_power_W"] is not None or ans["transfer_validation_status"] != gpu.TRANSFER
            or ans["prediction_available"] != (ans["predicted_power_ratio"] is not None)
            or ans["prediction_available"] and not valid(ans, rho, ans["predicted_power_ratio"])):
        raise ValueError("invalid_planning_response")
    return ans


def diagnostics(out):
    return {key: out[key] for key in gpu.TRACE_FIELDS}


def estimate(predictor, pr, x, result):
    """The only substitutions here are zero and low proxies for installed services."""
    result.update(policy_version=POLICY, original_support_status="not_called_zero" if x == 0 else None,
                  rho_min=pr["rho_min"], rho_max=pr["rho_max"], predicted_power_ratio=None,
                  prediction_method="not_available", prediction_available=False,
                  model_sha256=gpu.B3_SHA, candidate_id=gpu.CANDIDATE, warnings=[])
    if x == 0:
        result.update(original_status="not_called_zero", original_reason="zero_rho_requires_explicit_state")
        raw = None
    else:
        raw = predictor._raw(pr, x)
        status = raw["support_status"]
        result.update(original_status=status, original_support_status=status, original_reason=raw["reason"],
                      raw_request_sha256=raw.get("request_sha256"), warnings=raw.get("warnings", []),
                      unavailable_reason=raw.get("unavailable_reason"),
                      nearest_training_distance=raw.get("nearest_training_distance"), k_end=raw.get("k_end"))
        if status in (gpu.SEEN, gpu.ANCHOR):
            result.update(original_group_W=raw.get("G_group_W"), original_k=raw.get("k"))
    minimum = pr["rho_min"]
    if x == 1 or minimum is not None and x >= minimum:
        used = raw
        method = used.get("prediction_method")
        used_x = x
    else:
        if minimum is None:
            raise ValueError(pr["bounds_reason"] or "missing_minimum")
        if x and (raw.get("unavailable_reason") != "below_minimum_load"
                  or raw.get("prediction_available") is not False or raw["support_status"] != gpu.OUTSIDE):
            raise ValueError("invalid_low_request")
        used_x = minimum
        used = predictor._raw(pr, minimum)
        if used.get("prediction_method") != "direct":
            raise ValueError("missing_minimum_prediction")
        method = "low_proxy" if x else "zero_proxy"
        result.update(rho_left=minimum, left_group_W=used["G_group_W"],
                      left_request_sha256=used["request_sha256"])
    if not valid(used, used_x, used.get("k")):
        raise ValueError(used.get("unavailable_reason") or used["reason"] or "invalid_native_prediction")
    w = used["G_group_W"]
    if not positive(w) or not math.isclose(w, used["reference_W"]*used["k"], rel_tol=1e-12, abs_tol=1e-8):
        raise ValueError("inconsistent_group_power")
    result.update(planning_method=method, planning_group_W=w, reference_W=used["reference_W"],
                  reference_request_sha256=used["request_sha256"], model_version=VERSION,
                  predicted_power_ratio=used["k"], prediction_method=used["prediction_method"],
                  prediction_available=True, applied_rho=used_x, applied_request_sha256=used["request_sha256"],
                  group_gpu_kW=w*result["instances"]/1000, status="scenario")
