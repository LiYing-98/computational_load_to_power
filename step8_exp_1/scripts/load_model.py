"""Frozen-reference and correction-model utilities shared by training and inference."""
import hashlib
import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT.parent / "step8"
MODEL_DIR = ROOT / "04_task_B_modeling"
RHO = "rho_request"
CAP = "x_deployment_max_num_seqs"
GPU = "x_hardware_gpu_model"
COUNT = "x_hardware_num_gpus"
KEYS = [GPU, COUNT, CAP, "x_deployment_tensor_parallel", "x_deployment_data_parallel",
        "x_deployment_expert_parallel", "x_model_benchmark_weight_precision", "diag_architecture_class"]
KNOTS = [0.1, 0.25, 0.5, 0.75, 0.9, 1.0]
METHODS = ["M0", "M1", "M2", "M3"]
SEED = 20261201


def json_read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def json_write(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                          encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def level():
    return json_read(HISTORY / "02_feature_engineering/feature_contract.json")["levels"]["L1"]


def step8_paths():
    registry = json_read(HISTORY / "07_final_fit/final_fit_registry.json")
    binding = next(x for x in registry["bindings"] if x["role"] == "Candidate_L1")
    fit = next(x for x in registry["fits"] if x["fit_id"] == binding["fit_id"])
    path = HISTORY / fit["relative_dir"] / "full_fit/model_pipeline.joblib"
    dev = HISTORY / "05_development/catboost/L1/G-perGPU"
    assert fit["target_strategy"] == "G-perGPU"
    assert json_read(dev / "experiment_manifest.json")["definition"]["experiment_id"] == binding["source_experiment_id"]
    assert sha(path) == json_read(path.parent / "completion_receipt.json")["files"][path.name]
    return (path, dev / "oof_predictions.parquet",
            HISTORY / "08_confirmatory/evaluated_predictions/Candidate_L1.parquet")


def reference_power(X):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT.parent)) if str(ROOT.parent) not in sys.path else None
    packages = str(ROOT.parent / "step5/.packages")
    if packages not in sys.path:
        sys.path.append(packages)
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime/matplotlib"))
    pipe = joblib.load(step8_paths()[0])
    pred = pipe.predict(X[level()["columns"]]) * X[COUNT].to_numpy()
    if not np.all(np.isfinite(pred) & (pred > 0)):
        raise ValueError("Invalid reference power from Candidate_L1.")
    return pred


def weights(frame):
    keys = ["model_id", "scan_group_id", "reference_curve_id"]
    model_w = 1 / frame.model_id.nunique()
    groups = frame.groupby("model_id").scan_group_id.transform("nunique")
    refs = frame.groupby(keys[:2]).reference_curve_id.transform("nunique")
    points = frame.groupby(keys).pair_id.transform("size")
    return model_w / groups / refs / points


def design(X, method):
    rho = X[RHO]
    if method == "M3":
        return X[level()["columns"] + [RHO]]
    out = pd.DataFrame({"rho": rho}, index=X.index)
    for knot in KNOTS:
        out[f"hinge_{knot}"] = np.maximum(0, rho - knot)
    if method == "M2":
        base = out.copy()
        context = {"log2_ref_cap_center_128": np.log2(X[CAP]) - 7,
                   "log2_gpu_count": np.log2(X[COUNT]), "B200": (X[GPU] == "B200").astype(float)}
        for name, value in context.items():
            out[name] = value
            for col in base.columns:
                out[name + "_" + col] = value * base[col]
    return out


def fit_model(method, X, y, w):
    if method == "M0":
        return None
    Z = design(X, method)
    if method == "M3":
        spec = level()
        numeric = SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)
        categorical = make_pipeline(SimpleImputer(strategy="most_frequent",keep_empty_features=True),
                                    OneHotEncoder(handle_unknown="ignore", sparse_output=False))
        preprocess = ColumnTransformer([("num", numeric, spec["numeric"] + [RHO]),
                                        ("cat", categorical, spec["categorical"])])
        model = make_pipeline(preprocess, ExtraTreesRegressor(n_estimators=128, min_samples_leaf=6,
                              max_features=1.0, n_jobs=1, random_state=SEED))
        return model.fit(Z, y, extratreesregressor__sample_weight=np.asarray(w) * len(w))
    # Fixed basis in physical units. Average sample weight is one in each fit.
    return Ridge(alpha=1.0).fit(Z, y, sample_weight=np.asarray(w) * len(w))


def multiplier(model, method, X):
    if method == "M0":
        return np.ones(len(X))
    return model.predict(design(X, method))


def support_table(X, meta):
    """Training examples only. Raw rates, powers and benchmark IDs aren't inference fields."""
    out = X[KEYS + [RHO]].copy()
    out["ambiguous_curve"] = meta["ref_curve_has_ambiguity"].to_numpy()
    return out.drop_duplicates()


def key_tuple(row):
    return tuple(None if pd.isna(row[k]) else row[k] for k in KEYS)


def support_map(support):
    result = {}
    for _, frame in support.groupby(KEYS, dropna=False):
        result[key_tuple(frame.iloc[0])] = (frame[RHO].to_numpy(), frame.ambiguous_curve.to_numpy())
    return result


def support_one(row, support):
    local = support.get(key_tuple(row))
    if local is None:
        return "unsupported_configuration", None
    coordinates, ambiguous = local
    rho = float(row[RHO])
    distance = np.abs(coordinates - rho)
    if rho < coordinates.min() or rho > coordinates.max():
        return "outside_observed_rho_range", None
    if distance.min() > 0.05:
        return "sparse_neighbourhood", None
    return "observed_neighbourhood", bool(ambiguous[distance <= 0.05].any())

