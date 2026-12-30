"""Compare two persisted replays to the signed-off, label-free prediction archive."""
import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path

import pandas as pd


STEP = Path(__file__).resolve().parents[1]
COUNTS = {"L0": (116, 6), "L0A": (116, 6), "L1": (116, 6),
          "L2": (107, 5), "L3": (107, 5), "L4": (34, 2)}
RTOL = 1e-12
ATOL = 1e-10


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def verify_archive(level, reference):
    receipt = read(STEP / "08_confirmatory/predictions_frozen_receipt.json")
    require(receipt["status"] == "PASS" and not receipt["actual_y_read"] and
            receipt["all_predictions_frozen_before_any_outcome_evaluation"], "Invalid prediction freeze")
    final_hash = sha256((STEP / "07_final_fit/all_final_fits_receipt.json").read_bytes()).hexdigest()
    require(receipt["all_final_fits_receipt_sha256"] == final_hash, "Wrong model freeze for archive")
    role = "Candidate_" + level
    matches = [r for r in receipt["records"] if r["role"] == role]
    require(len(matches) == 1, "Missing or duplicate frozen candidate")
    record = matches[0]
    expected_path = f"08_confirmatory/predictions/{role}.parquet"
    require(record["relative_path"] == expected_path, "Wrong archive location")
    path = STEP / expected_path
    payload = path.read_bytes()
    digest = sha256(payload).hexdigest()
    checkpoint = path.with_suffix(".receipt.json").read_bytes()
    require(sha256(checkpoint).hexdigest() == record["checkpoint_sha256"], "Bad archive checkpoint")
    require(digest == record["prediction_sha256"] == json.loads(checkpoint)["prediction_sha256"],
            "Bad archive fingerprint")
    archived = pd.read_parquet(io.BytesIO(payload))
    require((len(archived), archived.model_id.nunique()) == COUNTS[level] ==
            (record["n_rows"], record["n_models"]), "Historical row/model count mismatch")
    for key, value in {"level": level, "role": role, "fit_id": reference["fit_id"],
                       "algorithm": reference["algorithm"], "target_strategy": reference["target"]}.items():
        require(record[key] == value and set(archived[key]) == {value}, f"Archive mismatch: {key}")
    require(archived.run_key.is_unique and archived.paper_row_id.is_unique, "Duplicate historical key")
    return archived, digest


def index_history(result, expected_keys):
    records = result["history"]
    keyed = {row["run_key"]: row for row in records}
    require(len(keyed) == len(records) and set(keyed) == expected_keys, "Missing, duplicate or extra history")
    return keyed


def close(value, expected):
    require(math.isfinite(value) and math.isfinite(expected), "Nonfinite power")
    return value == expected or abs(value - expected) <= ATOL + RTOL * abs(expected)


def compare_history(data, actual, reference):
    keys = set(data.run_key)
    measured = index_history(actual, keys)
    independent = index_history(reference, keys)
    rows = []
    for archived in data.itertuples(index=False):
        key = archived.run_key
        output, original = measured[key], independent[key]
        require(original["paper_row_id"] == archived.paper_row_id and
                original["diag_model_id"] == archived.diag_model_id == archived.model_id and
                original["num_gpus"] == archived.num_gpus, f"Metadata mismatch for {archived.paper_row_id}")
        row = {"paper_row_id": archived.paper_row_id, "run_key": key, "num_gpus": archived.num_gpus}
        passes = []
        for label, field, truth in (("native", "native", archived.y_pred_native_target),
                                    ("total", "total_w", archived.y_pred_total)):
            observed, expected = output[field], original[field]
            row[f"actual_{label}"] = observed
            row[f"independent_{label}"] = expected
            row[f"archive_{label}"] = truth
            row[f"actual_archive_{label}_diff"] = abs(observed - truth)
            row[f"independent_archive_{label}_diff"] = abs(expected - truth)
            row[f"actual_independent_{label}_diff"] = abs(observed - expected)
            passes.extend([close(observed, truth), close(expected, truth), close(observed, expected)])
        row["over_tolerance"] = not all(passes)
        rows.append(row)
    return rows


def verify_calls(actual, reference):
    trace = actual["trace"]
    opened = {Path(name).resolve() for name in trace["model_files"]}
    require(opened == {(STEP / reference["model_path"]).resolve()}, "Wrong or absent model file in trace")
    require(trace["pipeline_predict_calls"] > 0 and trace["regressor_predict_calls"] > 0, "No predict calls")
    require(not trace["denied_reads"], "History or label access attempted during isolated prediction")
    require(set(actual["cases"]) == set(reference["cases"]), "Synthetic case sets differ")
    diffs = {}
    for name, output in actual["cases"].items():
        expected = reference["cases"][name]
        same_vector = output["transformed_sha256"] == expected["transformed_sha256"]
        correct = close(output["native"], expected["native"]) and close(output["total_w"], expected["total_w"])
        diffs[name] = {"native_diff": abs(output["native"] - expected["native"]),
                       "total_diff": abs(output["total_w"] - expected["total_w"]),
                       "same_transformed_vector": same_vector,
                       "physically_positive": expected["physically_positive"],
                       "status": "PASS" if same_vector and correct else "FAIL"}
    return diffs


def compare(level, out):
    # Both new calculations must already have been written before reading any archived prediction.
    actual = read(out / f"actual_{level}.json")
    reference = read(out / f"independent_{level}.json")
    require(actual["level"] == reference["level"] == level and actual["fit_id"] == reference["fit_id"],
            "Replay level or fit identity mismatch")
    case_diffs = verify_calls(actual, reference)
    data, archive_sha = verify_archive(level, reference)
    rows = compare_history(data, actual, reference)
    with (out / f"differences_{level}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    failed = sum(row["over_tolerance"] for row in rows)
    failed_cases = [name for name, stats in case_diffs.items() if stats["status"] != "PASS"]
    maxima = {k: max(row[k] for row in rows) for k in rows[0] if k.endswith("_diff")}
    return {
        "status": "FAIL" if failed or failed_cases else "PASS",
        "level": level, "fit_id": reference["fit_id"], "archive_sha256": archive_sha,
        "n_rows": len(rows), "n_models": int(data.model_id.nunique()), "over_tolerance": failed,
        "max_native_diff": max(v for k, v in maxima.items() if k.endswith("_native_diff")),
        "max_total_diff": max(v for k, v in maxima.items() if k.endswith("_total_diff")),
        "historical_maxima": maxima, "rtol": RTOL, "atol": ATOL,
        "case_differences": case_diffs, "failed_cases": failed_cases,
        "trace_verified": True, "nonpositive_history": int((data.y_pred_total <= 0).sum()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--level", required=True, choices=COUNTS)
    args = parser.parse_args()
    try:
        result = compare(args.level, args.out)
    except Exception as error:
        result = {"status": "FAIL", "level": args.level, "reason": f"{type(error).__name__}: {error}"}
    summary = json.dumps(result, allow_nan=False, indent=2)
    (args.out / f"comparison_{args.level}.json").write_text(summary + "\n", encoding="utf-8")
    if result["status"] != "PASS":
        raise SystemExit(summary)
