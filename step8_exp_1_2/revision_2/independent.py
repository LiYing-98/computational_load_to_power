"""Per-level audit in an independent process. No imports of revision or revision_2 code.

Predeclared outcomes: require exact, unique key sets, exact request values and
finite raw outputs. Missing rows, duplicates, changed bindings, fingerprints,
incorrect basis, dropped endpoints or numerical mismatches fail the run.
No old API-domain filter. Never use archived labels to construct model inputs.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import types

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.utils.validation import check_is_fitted

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ATOL = RTOL = 1e-12
# Expected support, method, width, historical row count and number of curves.
EXPECTED = {
    "B0": ("full", "constant", 0, 415, 1),
    "B1": ("full", "ridge", 1, 415, 1),
    "B2": ("full", "extra_trees", 2, 415, 565),
    "B3": ("full", "extra_trees", 8, 415, 565),
    "B4": ("full", "extra_trees", 27, 415, 565),
    "B5": ("L3_reference", "extra_trees", 57, 379, 448),
}
KEY = ["support", "split", "candidate_id", "pair_id"]
RHO = "rho_request"
HINGES = [0.1, 0.25, 0.5, 0.75, 0.9]
LOCK = "3a26bf5730f7dd2f7899b94d38bbe919f4b7c0b94189ce01bb120aa4dc24b609"
METHODS = "24163298ca8937e9e2afca18ba40f46c144423c30d8ec85300ecc34352ce7128"
RECEIPT = "5260ae7777323bc0c16391695ca8ce439f5cda9cd8c804016f49b0ece709e51f"
WEIGHTS = {
    "B0": "59c280304351103e3af8532a95de28f87171ea34968692179ff31574e7637876",
    "B1": "62364961e864825e26a0382c8cf1b18721e1496f84be5182814c9c98ccb1b492",
    "B2": "ce011efe8f733f2b2a1d70d00ac5c9a296242a0f56b621dbed704e3357ddec9d",
    "B3": "fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75",
    "B4": "ba723bd0c2891ccf89759302a25cd7ecd6df7a1b0b5d29ade6064a1c3291b3a0",
    "B5": "74de140473de913c005b9b21206a5c7167ce2ea2bdfb9fc1a1b4eef2e7f259f5",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(name, expected):
    raw = (ROOT / name).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "SHA-256 mismatch: " + name)
    return raw


def read_unique(path):
    def distinct(pairs):
        require(len(dict(pairs)) == len(pairs), f"duplicate JSON key in {path.name}")
        return dict(pairs)
    return json.loads(path.read_bytes(), object_pairs_hook=distinct)


def save(path, item):
    path.write_text(json.dumps(item, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def bind(level):
    support, method, width, _, _ = EXPECTED[level]
    receipt = json.loads(verified("04_evaluation/evaluation_receipt.json", RECEIPT))
    require(receipt["lock_sha256"] == LOCK, "receipt binding")
    lock = json.loads(verified("03_modeling/candidate_lock.json", LOCK))
    require(lock["protocol_sha256"] == receipt["protocol_sha256"], "protocol binding")
    protocol = json.loads(verified("00_protocol/model_protocol.json", lock["protocol_sha256"]))
    require(sklearn.__version__ == protocol["software"]["sklearn"] == "1.7.2", "sklearn")
    require(len(lock["artifact_hashes"]) == 16 and
            sum(map(len, lock["level_winners"].values())) == 9, "incomplete lock")
    winner = lock["level_winners"][support][level]
    require(winner == level + "_" + method and winner in protocol["candidates"][support],
            "unexpected winner")
    filename = f"{support}__{winner}.joblib"
    require(lock["artifact_hashes"][filename] == WEIGHTS[level], "unexpected artifact")
    raw = verified("03_modeling/artifacts/" + filename, WEIGHTS[level])
    require(protocol["algorithm_code_sha256"]["ratio_methods.py"] == METHODS, "code binding")
    source = verified("scripts/ratio_methods.py", METHODS)
    methods = types.ModuleType("ratio_methods")
    methods.__file__ = str(ROOT / "scripts/ratio_methods.py")
    exec(compile(source, methods.__file__, "exec"), methods.__dict__)
    spec = protocol["levels"][level]
    require(len(spec["columns"]) == width, "input width")
    if level in ("B4", "B5"):
        contract = json.loads((ROOT.parent / "step8/02_feature_engineering/feature_contract.json")
                              .read_bytes())
        tier = "L1" if level == "B4" else "L3"
        require(spec["columns"] == [RHO] + contract["levels"][tier]["columns"], tier)
    # The original bundle also serializes a SupportDomain object, never called here.
    sys.modules["ratio_methods"] = methods
    fitted = joblib.load(io.BytesIO(raw))
    require(fitted["spec"] == spec and fitted["candidate"] == winner, "artifact identity")
    model, prep = fitted["regressor"], fitted["context"]
    if level == "B0":
        require(model is None and prep is None, "constant structure")
    elif level == "B1":
        require(isinstance(model, Ridge) and prep is None and model.coef_.shape == (6,)
                and methods.KNOTS == protocol["ridge"]["hinges"] == HINGES, "piecewise ridge")
        check_is_fitted(model)
    else:
        require(isinstance(prep, ColumnTransformer) and isinstance(model, ExtraTreesRegressor)
                and len(model.estimators_) == 128 and list(prep.feature_names_in_) == spec["columns"],
                "tree ensemble or fitted feature order")
        check_is_fitted(prep)
        check_is_fitted(model)
    identity = dict(level=level, support=support, candidate_id=winner,
                    sha256=hashlib.sha256(raw).hexdigest())
    return identity, protocol, receipt, fitted, methods


def cross_check(level, fitted, X):
    """Separate formula. The forest never calls the aggregate regressor here."""
    if level == "B0":
        return np.ones(len(X), dtype=float)
    model = fitted["regressor"]
    r = X[RHO].to_numpy(float)
    if level == "B1":
        values = model.intercept_ + r * model.coef_[0]
        for weight, knot in zip(model.coef_[1:], HINGES, strict=True):
            values += weight * np.maximum(r - knot, 0.0)
        return values
    context = fitted["context"].transform(X)
    matrix = np.column_stack((r, context))
    require(matrix.shape[1] == model.n_features_in_, "incorrect design width")
    return np.mean([tree.predict(matrix) for tree in model.estimators_], axis=0)


def rebuild(level, protocol):
    _, _, _, n_history, n_curves = EXPECTED[level]

    def read(name, columns=None):
        content = verified("01_data/" + name, protocol["input_hash"][name])
        return pd.read_parquet(io.BytesIO(content), columns=columns)

    refs = read("reference_features.parquet")
    require(refs.paper_row_id.is_unique and len(refs) == 565 and refs.eligible_B5.sum() == 448,
            "reference population")
    pairs = read("pair_master.parquet", ["split", "pair_id", "ref_paper_row_id",
                                        "point_paper_row_id", "is_reference_anchor", RHO])
    pairs = pairs[(pairs.split == "confirmatory") & ~pairs.is_reference_anchor &
                  (pairs.ref_paper_row_id != pairs.point_paper_row_id)]
    require(len(pairs) == 415 and pairs.pair_id.is_unique, "confirmatory pairs")
    paired = pairs.merge(refs, left_on=["ref_paper_row_id", "split"],
                         right_on=["paper_row_id", "split"], validate="many_to_one", how="left")
    require(not paired.paper_row_id.isna().any(), "missing reference")
    if level == "B5":
        paired = paired[paired.eligible_B5]
        refs = refs[refs.eligible_B5]
    if level in ("B0", "B1"):
        refs = pd.DataFrame({"paper_row_id": ["global"]})
    require(len(refs) == n_curves and len(paired) == n_history, "support counts")
    grid = refs.merge(pd.DataFrame({"grid_index": range(101),
                                   RHO: [i / 100 for i in range(101)]}), how="cross")
    return paired.reset_index(drop=True), grid


def cases_from_file(folder, level, spec):
    sample = read_unique(folder / "cases.json")
    records = []
    for name, request in sample.items():
        features = request["reference_pre_features"]
        if features is None:
            features = {}
        require(isinstance(features, dict) and set(features) == set(spec["columns"][1:]),
                "representative inputs: " + name)
        r = request[RHO]
        require(type(r) in (int, float) and 0 <= r <= 1, "case rho: " + name)
        records.append({"case": name, RHO: r, **features})
    frame = pd.DataFrame.from_records(records)
    for name in spec["numeric"]:
        frame[name] = frame[name].astype(float)
    for name in spec["categorical"]:
        frame[name] = frame[name].astype("str")
    expected_points = {0.0, np.nextafter(0.0, 1.0), 0.473, np.nextafter(1.0, 0.0), 1.0}
    if level == "B1":
        for knot in HINGES:
            expected_points.update((np.nextafter(knot, 0.0), knot, np.nextafter(knot, 1.0)))
    require(expected_points.issubset(set(frame[RHO])), "missing boundary probes")
    return frame


def compare(frame, right, keys, label):
    require(not right[keys].isna().any().any() and right.columns.is_unique,
            label + " invalid columns or keys")
    joined = frame.merge(right, how="outer", on=keys, validate="one_to_one", indicator=True)
    mismatch = joined.loc[joined["_merge"] != "both", keys + ["_merge"]]
    require(mismatch.empty, f"{label} unmatched: {mismatch.head().to_dict('records')}")
    joined = joined.drop(columns="_merge")
    if "recorded_rho" in joined:
        require(np.array_equal(joined[RHO].to_numpy(), joined.pop("recorded_rho").to_numpy()),
                label + " changed rho")
    return joined


def measure(df, target, column, reference):
    a, b = df[column].to_numpy(), df[reference].to_numpy()
    require(a.dtype.kind in "iuf" and b.dtype.kind in "iuf", "nonnumeric prediction")
    require(np.isfinite(a).all() and np.isfinite(b).all(), "nonfinite prediction")
    delta = np.abs(a - b)
    ok = np.isclose(a, b, atol=ATOL, rtol=RTOL)
    df[target + "_abs_diff"] = delta
    df[target + "_ok"] = ok
    return dict(max_abs_diff=float(delta.max()), n_unequal=int((a != b).sum()),
                n_over_tolerance=int((~ok).sum()))


def verify(level, folder):
    identity, protocol, receipt, fitted, methods = bind(level)
    spec = fitted["spec"]
    cols = spec["columns"]
    support, candidate = identity["support"], identity["candidate_id"]
    hist, grid = rebuild(level, protocol)
    cases = cases_from_file(folder, level, spec)
    # Build predictions for all requested rows before opening either answer source.
    h = hist[["pair_id", "split", "ref_paper_row_id", RHO]].copy()
    h["support"], h["candidate_id"] = support, candidate
    h["k_direct"] = methods.predict(fitted, hist[cols])
    grid_keys = ["paper_row_id", "grid_index"]
    g = grid[grid_keys + [RHO]].copy()
    g["k_direct"] = methods.predict(fitted, grid[cols])
    c = cases[["case", RHO]].copy()
    c["k_direct"] = methods.predict(fitted, cases[cols])
    c["k_manual"] = cross_check(level, fitted, cases[cols])

    actual = read_unique(folder / "actual.json")
    for key, value in identity.items():
        require(actual["identity"][key] == value, f"actual {key} mismatch")
    observed_cases = []
    for name, result in actual["cases"].items():
        for key, value in identity.items():
            if key in result:
                require(result[key] == value, f"{name} {key} mismatch")
        if RHO in result:
            require(result[RHO] == cases.loc[cases.case == name, RHO].item(), f"case {name} rho")
        require(type(result["k"]) in (int, float), "invalid case result")
        observed_cases.append({"case": name, "k": result["k"]})
    c = compare(c, pd.DataFrame(observed_cases), ["case"], "boundary")
    recorded = pd.read_parquet(folder / "history.parquet", columns=KEY + [RHO, "k"])
    h = compare(h, recorded.rename(columns={RHO: "recorded_rho"}), KEY, "history")
    scan = pd.read_parquet(folder / "grid.parquet", columns=grid_keys + [RHO, "k"])
    g = compare(g, scan.rename(columns={RHO: "recorded_rho"}), grid_keys, "grid")

    archived = verified("04_evaluation/predictions.parquet", receipt["predictions_sha256"])
    original = pd.read_parquet(io.BytesIO(archived),
                               columns=KEY + [RHO, "k_hat", "api_support_status"])
    original = original[(original.split == "confirmatory") & (original.support == support) &
                        (original.candidate_id == candidate)]
    h = compare(h, original.rename(columns={RHO: "recorded_rho"}), KEY, "archive")
    checks = {
        "history": measure(h, "archive", "k", "k_hat"),
        "history_direct": measure(h, "direct", "k", "k_direct"),
        "direct_archive": measure(h, "direct_archive", "k_direct", "k_hat"),
        "grid": measure(g, "direct", "k", "k_direct"),
        "cases": measure(c, "direct", "k", "k_direct"),
        "manual": measure(c, "manual", "k", "k_manual"),
        "direct_manual": measure(c, "direct_manual", "k_direct", "k_manual"),
    }
    h.to_csv(folder / "history_diff.csv", index=False, float_format="%.17g")
    g.to_parquet(folder / "grid_diff.parquet", index=False)
    save(folder / "cases_diff.json", c.set_index("case").to_dict(orient="index"))
    over = sum(d["n_over_tolerance"] for d in checks.values())
    report = dict(**identity, status="FAIL" if over else "PASS", all_finite=True,
                  n_history=len(h), n_grid=len(g), n_cases=len(c), n_over_tolerance=over,
                  n_grid_curves=g.paper_row_id.nunique(), n_grid_gt_one=int(g.k.gt(1).sum()),
                  n_grid_nonpositive=int(g.k.le(0).sum()), grid_min=float(g.k.min()),
                  grid_max=float(g.k.max()), n_manual=len(c),
                  archive_statuses=h.api_support_status.value_counts().to_dict(),
                  rtol=RTOL, atol=ATOL, details=checks, lock_sha256=LOCK, code_sha256=METHODS,
                  archive_sha256=receipt["predictions_sha256"], input_sha256=protocol["input_hash"],
                  protocol_sha256=receipt["protocol_sha256"],
                  sklearn=sklearn.__version__, columns=cols,
                  **{k + "_max_abs_diff": v["max_abs_diff"] for k, v in checks.items()})
    save(folder / "comparison.json", report)
    require(not over, f"{level}: {over} comparisons exceed tolerance")
    print(level, "PASS", len(h), len(g), len(c))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", choices=EXPECTED)
    args = parser.parse_args()
    output = HERE / "evidence" / args.level
    summary = output / "comparison.json"
    save(summary, {"status": "RUNNING", "level": args.level})
    try:
        verify(args.level, output)
    except Exception as exc:
        if read_unique(summary)["status"] == "RUNNING":
            save(summary, {"status": "FAIL", "level": args.level, "reason": str(exc)})
        raise
