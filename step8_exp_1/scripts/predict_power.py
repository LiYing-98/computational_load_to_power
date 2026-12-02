"""Prediction API. See reports/task_B_variable_load.md for measured scope."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from load_model import (CAP, COUNT, KEYS, MODEL_DIR, RHO, json_read, key_tuple, level,
                        multiplier, reference_power, sha, support_map, support_one)


def predict_variable_power(deployment_pre_features, max_num_seqs, relative_request_load=None,
                           regime="variable_load"):
    if regime not in {"variable_load", "backlogged_reference"}:
        raise ValueError("regime must be variable_load or backlogged_reference")
    if regime == "backlogged_reference" and relative_request_load is not None:
        raise ValueError("Omit relative_request_load in backlogged_reference mode.")
    if regime == "variable_load" and (relative_request_load is None
            or not np.isfinite(relative_request_load) or relative_request_load < 0):
        raise ValueError("Specify a finite, nonnegative relative request load.")
    spec = level()
    features = dict(deployment_pre_features)
    if CAP in features and features[CAP] != max_num_seqs:
        raise ValueError("max_num_seqs conflicts with the L1 reference features.")
    features[CAP] = max_num_seqs
    if set(features) != set(spec["columns"]):
        raise ValueError("Provide precisely the L1 contract features of the reference deployment.")
    count = float(features[COUNT])
    if not (np.isfinite(count) and count.is_integer() and count > 0 and
            np.isfinite(max_num_seqs) and int(max_num_seqs) == max_num_seqs and max_num_seqs > 0):
        raise ValueError("Positive integer GPU count and max_num_seqs are required.")
    if not np.isclose(features["x_p5_max_num_seqs_per_gpu"], max_num_seqs / count):
        raise ValueError("Inconsistent x_p5_max_num_seqs_per_gpu in reference deployment.")
    X = pd.DataFrame([features], columns=spec["columns"])
    X[spec["numeric"]] = X[spec["numeric"]].apply(pd.to_numeric)
    if np.isinf(X[spec["numeric"]].to_numpy(dtype=float)).any():
        raise ValueError("Infinite L1 feature value.")
    lock = json_read(MODEL_DIR / "candidate_lock.json")
    for name in ("model.joblib", "development_load_support.parquet", "reference_support.parquet"):
        if sha(MODEL_DIR / name) != lock["artifact_hashes"][name]:
            raise ValueError("Artifact hash mismatch: " + name)
    reference = pd.read_parquet(MODEL_DIR / "reference_support.parquet")
    # Match observed hardware/parallelism/precision/architecture/C combinations. The
    # full development numerical envelope permits interpolation for unseen model IDs.
    supported = key_tuple(X.iloc[0]) in {key_tuple(r) for _, r in reference[KEYS].drop_duplicates().iterrows()}
    numeric = spec["numeric"]
    v = X[numeric].iloc[0].astype(float)
    low, high = reference[numeric].min(), reference[numeric].max()
    outside = ((v < low) & ~np.isclose(v, low)) | ((v > high) & ~np.isclose(v, high))
    warnings = ["固定生产并发上限的外部到达率实验尚待验证。"]
    result = dict(reference_power_W=None, predicted_power_W=None, power_multiplier=None,
                  gpu_count=int(count), predicted_mean_gpu_W=None, support_status="unsupported_configuration",
                  ambiguity_flag=None, transfer_validation_status="not_yet_validated", warnings=warnings)
    if not supported or outside.any():
        warnings.append("该参考配置超出开发数据已观察的配置组合或 L1 数值范围。")
        return result
    reference_W = float(reference_power(X)[0])
    result["reference_power_W"] = reference_W
    if regime == "backlogged_reference":
        k = 1.0
        result.update(support_status="observed_reference_configuration", ambiguity_flag=False)
    else:
        X[RHO] = float(relative_request_load)
        training_support = pd.read_parquet(MODEL_DIR / "development_load_support.parquet")
        status, ambiguity = support_one(X.iloc[0], support_map(training_support))
        result.update(support_status=status, ambiguity_flag=ambiguity)
        if status != "observed_neighbourhood":
            warnings.append("该参考条件下的负荷邻域缺乏开发集支持，未提供变负荷功率。")
            return result
        if ambiguity:
            warnings.append("相似参考条件的开发曲线出现相近吞吐量对应多个功率的现象。")
        if relative_request_load > 1:
            warnings.append("负荷坐标超过参考吞吐量，可持续生产工况需另行验证。")
        model = joblib.load(MODEL_DIR / "model.joblib")
        k = float(multiplier(model, lock["selected"], X)[0])
        if not np.isfinite(k) or k <= 0:
            result["support_status"] = "invalid_model_output"
            warnings.append("模型给出无效功率，未报告预测值。")
            return result
    result.update(power_multiplier=k, predicted_power_W=reference_W * k,
                  predicted_mean_gpu_W=reference_W * k / count)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path, help="JSON object with predict_variable_power keyword arguments")
    args = parser.parse_args()
    print(json.dumps(predict_variable_power(**json_read(args.request)), ensure_ascii=False, indent=2))

