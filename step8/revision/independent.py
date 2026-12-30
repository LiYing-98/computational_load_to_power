"""One fresh, label-free replay from the original freeze, without the inference adapter.

Run this before compare.py. This process never reads archived predictions and does
not import other revision modules. The six trusted hashes come from the taskbook.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits


STEP = Path(__file__).resolve().parents[1]
IDENTITY = ["paper_row_id", "run_key", "diag_model_id"]
EXPECTED = {
    "L0": ("F_841a2fe9497f3a04d24e10a9", "5ffc0fd6b64bc5621d3a3932076b6819df6d2a4767cf263d309e58e870de9c6e", "XGBoost", 10, 3),
    "L0A": ("F_c6357fc2cf9d2472c83038f8", "ea196643965cb146d112b22e32bca7a2a0d6ddc84654563b2cefd2a20cdbbf9e", "CatBoost", 13, 3),
    "L1": ("F_e3c4f0af9e06961f29af2899", "e0bfa34fbaf3da4fe31d9c6525948534fc7c19eebd65489a7c45587b409c12c3", "CatBoost", 23, 3),
    "L2": ("F_b8578d197a39367ce63e4133", "da7dd944fa39f04137a2148df0574cf779e6e6f6f13776a434f7e9bbfb68420b", "RandomForest", 40, 5),
    "L3": ("F_95000eccb96da47b4fe1d005", "06c4a049f6bb3932a6f0f915591a058b74895466aa2f2fbd586054d0ba7347a1", "RandomForest", 51, 5),
    "L4": ("F_8568556dfa8d0bd08e66de50", "8cb235d6e1078b793f03231675b2232e1637b64fe4735eee32e7748ad251dac3", "XGBoost", 58, 5),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def document(path, digest=None):
    data = path.read_bytes()
    if digest is not None:
        require(sha(data) == digest, f"Wrong fingerprint: {path}")
    return json.loads(data)


def canonical_hash(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha(data.encode())


def unique(records, field, value):
    matches = [row for row in records if row[field] == value]
    require(len(matches) == 1, f"Expected a unique {field}={value}")
    return matches[0]


def original_model(level):
    fit_id, expected_sha, algorithm, n_numeric, n_categories = EXPECTED[level]
    target = "T-total" if level == "L3" else "G-perGPU"
    role = "Candidate_" + level
    final = STEP / "07_final_fit"
    registry = document(final / "final_fit_registry.json")
    receipt = document(final / "all_final_fits_receipt.json")
    registry_sha = canonical_hash({k: v for k, v in registry.items() if k != "content_sha256"})
    require(registry_sha == registry["content_sha256"] == receipt["final_registry_sha256"],
            "Final fit registry fingerprint mismatch")
    require(receipt["status"] == "PASS" and receipt["all_predeclared_fits_complete"], "Incomplete final fits")
    lock_receipt = document(STEP / "06_candidate_lock/candidate_lock_receipt.json", registry["lock_sha256"])
    lock_file = "06_candidate_lock/per_level_candidates.json"
    lock = document(STEP / lock_file, lock_receipt["files"][lock_file])
    candidate = unique(lock["candidates"], "candidate_name", role)
    binding = unique(registry["bindings"], "role", role)
    fit = unique(registry["fits"], "fit_id", binding["fit_id"])
    require(candidate["stage"] == "main" and fit["fit_id"] == fit_id, "Unexpected main role or fit")
    require(candidate["experiment_id"] == binding["source_experiment_id"] == fit["source_experiment_id"],
            "Source experiment mismatch")
    require(fit["support_id"] == candidate["support_id"], "Development support mismatch")
    for entry in (candidate, fit):
        require((entry["level"], entry["algorithm"], entry["target_strategy"]) == (level, algorithm, target),
                f"Unexpected candidate signature for {role}")
    contract = document(STEP / "02_feature_engineering/feature_contract.json", lock["contract_sha256"])
    spec = contract["levels"][level]
    require(spec == registry["feature_specs"][level], "Frozen contract differs from registry")
    require((len(spec["numeric"]), len(spec["categorical"])) == (n_numeric, n_categories), "Input dimension")
    folder = final / "unique_fits" / fit_id
    require(folder == STEP / fit["relative_dir"], "Unexpected fit directory")
    audit = unique(receipt["results"], "fit_id", fit_id)["audit"]
    require(audit["fit_id"] == fit_id and audit["status"] == "PASS", "Missing audited fit")
    inventory = document(folder / "completion_receipt.json", audit["completion_sha256"])["files"]
    full = folder / "full_fit"
    files = document(full / "completion_receipt.json", inventory["full_fit/completion_receipt.json"])["files"]
    for name in ("model_schema.json", "training_manifest.json", "preprocessing_fit.json", "model_pipeline.joblib"):
        require(files[name] == inventory["full_fit/" + name], f"Receipt conflict for {name}")
    schema = document(full / "model_schema.json", files["model_schema.json"])
    train = document(full / "training_manifest.json", files["training_manifest.json"])
    prep = document(full / "preprocessing_fit.json", files["preprocessing_fit.json"])
    require(schema["level"] == level and schema["feature_spec"] == spec, "Frozen schema mismatch")
    require(train["definition"] == fit and not train["confirmatory_labels_used"], "Wrong model manifest")
    require(train["parent"]["final_registry_sha256"] == registry_sha, "Wrong training parent")
    path = full / "model_pipeline.joblib"
    data = path.read_bytes()
    require(sha(data) == files[path.name] == train["saved_pipeline_sha256"] == expected_sha,
            f"Untrusted binary: {path}")
    # Deserialize the exact bytes that were verified above, not a second file read.
    sys.path.append(str(STEP.parent / "step5/.packages"))
    os.environ.setdefault("MPLCONFIGDIR", str(STEP / ".runtime/matplotlib"))
    pipeline = joblib.load(io.BytesIO(data))
    check_preprocessing(pipeline, spec, prep, algorithm)
    return pipeline, path, candidate, contract


def check_preprocessing(pipeline, spec, prep, algorithm):
    steps = pipeline.named_steps
    require(list(steps) == ["select", "preprocess", "regressor"], "Pipeline structure mismatch")
    require(steps["select"].columns == prep["feature_columns"] == spec["columns"], "Selection mismatch")
    pre = steps["preprocess"]
    require(list(pre.feature_names_in_) == spec["columns"], "Preprocessor input order mismatch")
    columns = {name: list(fields) for name, _, fields in pre.transformers_}
    for name in ("numeric", "categorical"):
        require(columns[name] == spec[name], "Preprocessor partition mismatch")
    numeric = pre.named_transformers_["numeric"].named_steps
    categorical = pre.named_transformers_["categorical"].named_steps
    require(list(numeric) == ["normalize", "impute"] and
            list(categorical) == ["normalize", "impute", "strings", "onehot"], "Unexpected transform stages")
    imputer = numeric["impute"]
    require(imputer.strategy == "median" and imputer.add_indicator, "Wrong numeric imputer")
    require(imputer.statistics_.tolist() == prep["numeric_statistics"], "Numeric statistics mismatch")
    require(imputer.indicator_.features_.tolist() == prep["numeric_missing_indicator_columns"], "Indicators changed")
    require(categorical["impute"].strategy == "most_frequent" and
            categorical["impute"].statistics_.tolist() == prep["categorical_imputation_statistics"], "Categories changed")
    encoder = categorical["onehot"]
    require(encoder.handle_unknown == "ignore" and
            [v.tolist() for v in encoder.categories_] == prep["category_vocabulary"], "OHE changed")
    estimator = steps["regressor"]
    expected_type = {"CatBoost": "CatBoostCPU", "XGBoost": "XGBRegressor", "RandomForest": "RandomForestRegressor"}
    require(type(estimator).__name__ == expected_type[algorithm], "Estimator mismatch")
    if algorithm == "CatBoost":
        require(type(estimator.model_).__name__ == "CatBoostRegressor", "Wrong CatBoost backend")
    require(len(pre.get_feature_names_out()) == estimator.n_features_in_, "Wrong transformed width")


def read_features(split, level, contract, support):
    base = f"01_data/04_model_inputs/{split}/{level}"
    manifest = document(STEP / base / "data_manifest.json")
    require(manifest["x_path"] == f"{base}/X_{level}.parquet", "Unexpected X path")
    require(manifest["contract_sha256"] == contract["content_sha256"], "X contract mismatch")
    data = (STEP / manifest["x_path"]).read_bytes()
    require(sha(data) == manifest["x_sha256"], "X fingerprint mismatch")
    frame = pd.read_parquet(io.BytesIO(data))
    columns = contract["levels"][level]["columns"]
    require(list(frame.columns) == IDENTITY + columns, "Unexpected input columns")
    require(frame.run_key.is_unique and frame.paper_row_id.is_unique, "Duplicate input identity")
    require(len(frame) == manifest["n_rows"] == support["n_rows"], "Unexpected X count")
    require(frame.diag_model_id.nunique() == support["n_models"], "Unexpected model count")
    records = frame[IDENTITY].to_dict("records")
    require(canonical_hash(records) == manifest["row_identity_sha256"] == support["identity_sha256"],
            "Wrong membership fingerprint")
    require(records == support["members"], "Row identities do not agree with locked support")
    return frame[IDENTITY].copy(), frame[columns].copy()


def predict(pipeline, X, target):
    counts = X["x_hardware_num_gpus"].to_numpy(dtype=float)
    require(np.all(np.isfinite(counts) & (counts > 0) & (counts % 1 == 0)), "Invalid GPU count")
    with threadpool_limits(limits=1):
        native = np.asarray(pipeline.predict(X), dtype=float)
        selected = pipeline.named_steps["select"].transform(X)
        encoded = pipeline.named_steps["preprocess"].transform(selected)
        manual = np.asarray(pipeline.named_steps["regressor"].predict(encoded), dtype=float)
    require(native.shape == manual.shape == (len(X),), "Unexpected output shape")
    require(np.isfinite(native).all() and np.isfinite(manual).all(), "Nonfinite output")
    np.testing.assert_allclose(native, manual, rtol=1e-12, atol=1e-10)
    total = native * counts if target == "G-perGPU" else native.copy()
    require(np.isfinite(total).all(), "Nonfinite restored power")
    return [
        {"native": float(raw), "total_w": float(watts), "num_gpus": int(n),
         "transformed_sha256": sha(np.asarray(vector, dtype="<f8").tobytes(order="C")),
         "manual_native_diff": abs(float(raw) - float(direct)), "physically_positive": bool(watts > 0)}
        for raw, watts, n, vector, direct in zip(native, total, counts, encoded, manual, strict=True)
    ]


def novelty(cases, development, spec, pipeline):
    combination = cases["new_combination"]
    matches = np.ones(len(development), dtype=bool)
    for name in spec["columns"]:
        values = development[name]
        if combination[name] is None:
            matches &= values.isna().to_numpy()
        elif name in spec["numeric"]:
            matches &= np.isclose(values.to_numpy(), combination[name], rtol=1e-12, atol=1e-10)
        else:
            matches &= values.eq(combination[name]).fillna(False).to_numpy(dtype=bool)
    require(not matches.any(), "Synthetic combination matches a development row")
    field = "x_hardware_hbm_bandwidth_gbps"
    low, high = float(development[field].min()), float(development[field].max())
    value = cases["out_of_range"][field]
    require(np.isfinite(value) and value > 0 and (value < low or value > high), "Numeric case is in range")
    gpu = "x_hardware_gpu_model"
    encoder = pipeline.named_steps["preprocess"].named_transformers_["categorical"].named_steps["onehot"]
    vocabulary = encoder.categories_[spec["categorical"].index(gpu)].tolist()
    unseen = cases["unseen_category"][gpu]
    require(isinstance(unseen, str) and unseen.strip() and unseen not in vocabulary, "Category is known or empty")
    return {"development_rows": len(development), "matching_combination_rows": int(matches.sum()),
            "range": {"field": field, "min": low, "max": high, "test": value},
            "category": {"field": gpu, "vocabulary": vocabulary, "test": unseen}}


def run(level, out):
    pipeline, path, candidate, contract = original_model(level)
    target = candidate["target_strategy"]
    spec = contract["levels"][level]
    _, dev = read_features("development", level, contract, candidate["development_support"])
    keys, X = read_features("confirmatory", level, contract, candidate["confirmatory_expected_support"])
    history = predict(pipeline, X, target)
    for row, metadata in zip(history, keys.to_dict("records"), strict=True):
        row.update(metadata)
    cases = document(out / f"cases_{level}.json")
    example = document(STEP / f"revision/examples/{level}.json")
    require(cases["new_combination"] == example, "Published example does not match the test input")
    coverage = novelty(cases, dev, spec, pipeline)
    outputs = {}
    for name, features in cases.items():
        require(set(features) == set(spec["columns"]), f"Unexpected input fields for {name}")
        outputs[name] = predict(pipeline, pd.DataFrame([features]), target)[0]
    evidence = {
        "level": level, "role": candidate["candidate_name"], "target": target, "pid": os.getpid(),
        "algorithm": candidate["algorithm"], "fit_id": EXPECTED[level][0], "model_sha256": EXPECTED[level][1],
        "model_path": path.relative_to(STEP).as_posix(), "input_width": len(spec["columns"]),
        "transformed_width": int(pipeline.named_steps["regressor"].n_features_in_),
        "novelty": coverage, "history": history, "cases": outputs,
    }
    destination = out / f"independent_{level}.json"
    destination.write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", required=True, choices=EXPECTED)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    run(args.level, args.out)
