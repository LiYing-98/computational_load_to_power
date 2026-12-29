"""Read-only 415-pair regression and same-sample comparison. Run in a fresh process."""

import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
STAGE, REPO = HERE.parent, HERE.parents[1]
OUT = HERE / "evidence/history"
NODE = REPO / "Node/step6/src"
JP = REPO / "JointPower/step1/revision"
SEEN = "observed_neighbourhood"
SPARSE = "sparse_rho_neighbourhood"
OUTSIDE = "outside_observed_rho_range"
B3 = "B3_extra_trees"
MODEL = "full__B3_extra_trees.joblib"
MODEL_HASH = "fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75"


def check(condition, label):
    if not condition:
        raise ValueError(label)


def verify(path, expected):
    with path.open("rb") as fh:
        actual = hashlib.file_digest(fh, "sha256").hexdigest()
    check(actual == expected, f"Unverified source {path.name}")


def old_jointpower():
    """Run the unmodified JP-rho-1 frozen pipeline in its own clean interpreter."""
    verify(JP / "jp_rho.py", "9bfba6b9fc25dbd97de9d5e8e2844aa81ab1299f95ac99b84dd6a0984dd6397a")
    sys.path.insert(0, str(JP))
    import jp_rho

    # Locate scratch space within this revision. All code, pins and model files retain their old roots.
    jp_rho.REV = Path(sys.argv[2])
    predictor = jp_rho.Predictor(root=REPO)
    check(not predictor.error, predictor.error)
    result = {}
    for row in json.load(sys.stdin):
        ref = row["ref_paper_row_id"]
        group = dict(group_id=ref, service_id="history", deployment_id=ref, model_path="frozen",
                     pool_mode="shared", instances=1, cards_per_instance=row["gpu_count"],
                     gpu_model=row["gpu_model"], ref_id=ref, features_key="")
        point = predictor.predict(group, {}, row["rho_request"])
        check(point["status"] == "scenario", (row["pair_id"], point["reason"]))
        result[row["pair_id"]] = {name: point[name] for name in (
            "power_rule", "planning_method", "original_status", "reference_W", "planning_group_W",
            "rho_left", "left_group_W", "rho_right", "right_group_W", "raw_request_sha256",
            "left_request_sha256", "right_request_sha256")}
    print(json.dumps(result, allow_nan=False))


def legacy_comparison(changed):
    # Only deployment identifiers, hardware and input load cross the process boundary.
    fields = ["pair_id", "ref_paper_row_id", "gpu_count", "gpu_model", "rho_request"]
    payload = json.dumps(changed[fields].to_dict("records"), allow_nan=False)
    with tempfile.TemporaryDirectory(dir=HERE, prefix="_legacy_") as temp:
        call = subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, "--legacy-jp", temp],
                              input=payload, stdout=subprocess.PIPE, encoding="utf-8", check=True)
    return json.loads(call.stdout)


def original():
    import numpy as np
    import pandas as pd

    verify(NODE / "base6.py", "f13f2889a4f238ca3b6249b6917d1a6914c2d5ffd2030e9f27be9821a9e34a37")
    verify(NODE / "anchor6.py", "d8f39b0e4fce589a7cb27bc3dd153a0ba56765f050d37715c9aa705cbc9f2169")
    verify(NODE / "artifact_pins.json", "8c4f222e904a4255ce7318081a1041a3904d391b352e21e3fc6725caa62e81cb")
    sys.path[:0] = [str(NODE), str(STAGE / "scripts")]
    import anchor6
    strict = anchor6.ratio_api()  # Loads pinned code and verifies the lock and artifact.
    import predict_power_ratio as legacy
    import ratio_methods as rm

    lock = rm.read_json(rm.LOCK)
    check(lock["primary"] == B3 and lock["artifact_hashes"][MODEL] == MODEL_HASH, "Candidate changed")
    verify(rm.PROTOCOL, lock["protocol_sha256"])
    protocol = rm.read_json(rm.PROTOCOL)
    for file, sha in protocol["input_hash"].items():
        verify(rm.DATA / file, sha)
    verify(rm.EVAL / "predictions.parquet", anchor6.PINS["step8_exp_1_2/04_evaluation/predictions.parquet"])
    model = legacy._load(MODEL, MODEL_HASH)
    check(model["spec"] == protocol["levels"]["B3"] and model["candidate"] == B3, "B3 contract")

    def read(path, extra=()):
        return pd.read_parquet(path, filters=[("split", "==", "confirmatory"), *extra])

    pairs = read(rm.DATA / "pair_master.parquet")
    archive = read(rm.EVAL / "predictions.parquet", [("support", "==", "full"), ("candidate_id", "==", B3)])
    refs = read(rm.DATA / "reference_features.parquet").set_index("paper_row_id")
    check(refs.index.is_unique, "Duplicate reference identifier")
    check(len(pairs) == len(archive) == 415 and not pairs.is_reference_anchor.any(), "Sample count")
    check((pairs.C_point < pairs.C_ref).all() and pairs.rho_request.between(0, 1, inclusive="neither").all(),
          "Non-self definition")
    np.testing.assert_allclose(pairs.rho_request, pairs.Q_point / pairs.Q_ref, atol=1e-14, rtol=0)
    np.testing.assert_allclose(pairs.k_power, pairs.P_point_total_W / pairs.P_ref_total_W, atol=1e-14, rtol=0)
    df = pairs.merge(archive[["pair_id", "k_hat", "api_support_status"]], on="pair_id", validate="1:1")
    check(len(df) == len(pairs), "Archive IDs")
    columns = model["spec"]["columns"]
    attrs = [key for key in columns if key != rm.RHO]
    features = refs.loc[df.ref_paper_row_id, attrs].reset_index(drop=True)
    features[rm.RHO] = df.rho_request
    df["raw_k"] = rm.predict(model, features[columns])
    df["raw_abs_diff"] = abs(df.raw_k - df.k_hat)
    np.testing.assert_allclose(df.raw_k, df.k_hat, atol=1e-12, rtol=0)
    domain = model["domain"]
    np.testing.assert_array_equal(domain.assess(features), df.api_support_status)

    audited = []
    for row in df.itertuples():
        feature = refs.loc[row.ref_paper_row_id, attrs].to_dict()
        old = strict(row.rho_request, feature)
        replay = anchor6.predict(dict(method="replay", level="L1", pair_id=row.pair_id))
        status = row.api_support_status
        check(status == old["support_status"] == replay["support_status"], row.pair_id)
        check(replay["info_mode"] == "X" and replay["rho"] == row.rho_request, row.pair_id)
        check(old["predicted_power_W"] is None, row.pair_id)
        if status == SEEN:
            check(math.isclose(old["predicted_power_ratio"], row.k_hat, rel_tol=0, abs_tol=1e-12), row.pair_id)
            check(replay["k"] == row.k_hat and replay["G_group_W"] == row.k_hat * replay["reference_W"],
                  row.pair_id)
        else:
            check(old["predicted_power_ratio"] is replay["k"] is replay["G_group_W"] is None, row.pair_id)
        seq = domain.ranges.get(tuple(feature[key] for key in domain.keys))
        lo, hi = (float(seq[0]), float(seq[-1])) if seq is not None else (None, None)
        if status == OUTSIDE:
            subset = "below_min" if row.rho_request < lo else "high"
            check(row.rho_request < lo or row.rho_request > hi, row.pair_id)
        else:
            subset = {SEEN: "original_supported", SPARSE: "gap"}.get(status, status)
        audited.append(dict(strict_status=old["support_status"], strict_k=old["predicted_power_ratio"],
                            replay_status=replay["support_status"], replay_k=replay["k"], subset=subset,
                            rho_min=lo, rho_max=hi))
    return pd.concat([df, pd.DataFrame(audited)], axis=1), refs[attrs], rm.hierarchical_weights


def revised(df, refs):
    import pandas as pd
    from planning import predict_many

    result = {}
    for ref, rows in df.groupby("ref_paper_row_id"):
        xs = rows.rho_request.tolist()
        kwargs = refs.loc[ref].to_dict()
        check(rows.P_ref_total_W.nunique() == 1, ref)
        power = float(rows.P_ref_total_W.iloc[0])
        raw = predict_many(xs, kwargs)
        watts = predict_many(xs, kwargs, measured_reference_power_W=power)
        for row, y, w in zip(rows.itertuples(), raw, watts, strict=True):
            expected = {"original_supported": "direct", "gap": "direct",
                        "high": "high_endpoint_interpolation"}.get(row.subset, "not_available")
            ok = expected != "not_available"
            for output in (y, w):
                check(output["original_support_status"] == row.api_support_status, row.pair_id)
                check(output["prediction_available"] == ok and output["prediction_method"] == expected, row.pair_id)
                check(output["transfer_validation_status"] == "not_yet_validated", row.pair_id)
                for key in ("rho_min", "rho_max"):
                    real = getattr(row, key)
                    check(output[key] == (None if pd.isna(real) else real), row.pair_id)
            k = y["predicted_power_ratio"]
            check(k == w["predicted_power_ratio"] and y["predicted_power_W"] is None, row.pair_id)
            if ok:
                check(math.isfinite(k) and k > 0 and w["predicted_power_W"] == power * k, row.pair_id)
                if expected == "direct":
                    check(math.isclose(k, row.raw_k, rel_tol=0, abs_tol=1e-12), row.pair_id)
                else:
                    t = (row.rho_request - row.rho_max) / (1 - row.rho_max)
                    check(math.isclose(k, (1-t)*y["k_end"] + t, rel_tol=0, abs_tol=1e-12), row.pair_id)
            else:
                check(k is w["predicted_power_W"] is None, row.pair_id)
            result[row.Index] = dict(new_method=expected, new_k=k, independent_new_W=w["predicted_power_W"],
                                     new_status=y["original_support_status"], k_end=y.get("k_end"))
    return pd.concat([df, pd.DataFrame.from_dict(result, orient="index")], axis=1)


def compare(df, old, weights):
    import numpy as np
    import pandas as pd

    scores, detail = [], []
    for label, method in (("gap", "gap_interpolation"), ("high", "high_interpolation")):
        data = df[df.subset == label].copy()
        data["weight"] = weights(data)
        check(np.isclose(data.weight.sum(), 1), label)
        records = []
        for row in data.itertuples():
            rec = old[row.pair_id]
            check(rec["original_status"] == row.api_support_status and rec["planning_method"] == method, row.pair_id)
            rec["k"] = rec["planning_group_W"] / rec["reference_W"]
            if label == "high":
                check(rec["rho_left"] == row.rho_max and rec["rho_right"] == 1, row.pair_id)
                check(math.isclose(rec["k"], row.new_k, rel_tol=0, abs_tol=1e-12), row.pair_id)
            records.append(rec)
        jp = pd.DataFrame(records, index=data.index).add_prefix("jp_")
        data = pd.concat([data, jp], axis=1)
        for name in ("raw", "jp", "new"):
            k = data[f"{name}_k"]
            err = 100*(k - data.k_power)
            err_w = k * data.P_ref_total_W - data.P_point_total_W
            data[f"{name}_error_pp"] = err
            data[f"{name}_error_W"] = err_w
            scores.append(dict(subset=label, method=name, pairs=len(data), models=data.model_id.nunique(),
                               groups=data.scan_group_id.nunique(), references=data.reference_curve_id.nunique(),
                               k_MAE_pp=float(np.average(abs(err), weights=data.weight)),
                               k_RMSE_pp=math.sqrt(np.average(err**2, weights=data.weight)),
                               W_MAE=float(np.average(abs(err_w), weights=data.weight))))
        detail.append(data)
    return pd.concat(detail), pd.DataFrame(scores)


def main():
    df, refs, weights = original()
    changed = df[df.subset.isin(["gap", "high"])]
    old = legacy_comparison(changed)
    df = revised(df, refs)
    fields = ("pair_id model_id scan_group_id reference_curve_id ref_paper_row_id point_paper_row_id "
              "rho_request rho_min rho_max P_ref_total_W P_point_total_W k_power k_hat raw_k raw_abs_diff "
              "api_support_status strict_status strict_k replay_status replay_k subset new_method new_status "
              "new_k k_end independent_new_W").split()
    df = df[fields]
    detail, scores = compare(df, old, weights)
    counts = df.subset.value_counts().to_dict()
    coverage = [int(df.strict_k.notna().sum()), int(df.new_method.eq("direct").sum()), int(df.new_k.notna().sum())]
    check(coverage == [330, 341, 360] and len(detail) == 30, counts)
    summary = dict(result="PASS", split="historical_confirmatory", candidate=B3, pairs=len(df),
                   raw_max_abs_diff=float(df.raw_abs_diff.max()), strict_matched=len(df), node_X_matched=len(df),
                   W_optional_checked=len(df), original_supported_max_abs_diff=float(abs(df.strict_k - df.new_k).max()),
                   old_JP_live_count=len(old), subsets=counts, coverage_strict_direct_revised=coverage,
                   weights="Within subset: equal model / scan group / reference curve / pair",
                   W_evaluation="measured P_ref_total_W * k; legacy JP k = planning_group_W / predicted reference_W",
                   transfer_validation_status="not_yet_validated")
    OUT.mkdir(parents=True, exist_ok=True)
    for file, table in (("pair_regression", df), ("changed_pairs", detail), ("metrics", scores)):
        table.to_csv(OUT / (file + ".csv"), index=False, lineterminator="\n")
    report = json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)
    (OUT / "summary.json").write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report, scores.to_string(index=False), sep="\n")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--legacy-jp":
        old_jointpower()
    else:
        main()
