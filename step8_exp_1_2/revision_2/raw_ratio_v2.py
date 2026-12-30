"""Explicit, original B0–B5 k(ρ,X). Does not implement a power or support policy."""
import argparse
from decimal import Decimal
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import sys
from types import ModuleType

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.utils.validation import check_is_fitted

if __package__:
    from .standard import check, rho, validate
else:
    from standard import check, rho, validate

BASE = Path(__file__).resolve().parents[1]
ARTIFACTS = BASE/"03_modeling/artifacts"
RHO = "rho_request"
LEVELS = ("B0", "B1", "B2", "B3", "B4", "B5")
LOCK = "3a26bf5730f7dd2f7899b94d38bbe919f4b7c0b94189ce01bb120aa4dc24b609"
PROTOCOL = "f50a7f51e2387a4dc940cff9bade9ec4e7f516ec3c44a87605a076b3004c24a9"
CODE = "24163298ca8937e9e2afca18ba40f46c144423c30d8ec85300ecc34352ce7128"
CONTRACT = "a8dfe71a3990ff07744f13a43042224ee13b20ff1525a60f34c9ffadc14f6624"


def _verified(path, expected):
    b = path.read_bytes()
    check(hashlib.sha256(b).hexdigest() == expected, "sha256 mismatch: "+path.name)
    return b


@lru_cache(maxsize=1)
def _compile(source):
    # The pickled domain class refers to ratio_methods. Use a private module
    # for the predictor so a legacy caller's cached policy cannot replace it.
    mod = ModuleType("ratio_methods")
    mod.__file__ = str(BASE/"scripts/ratio_methods.py")
    exec(compile(source, mod.__file__, "exec"), mod.__dict__)
    sys.modules.setdefault("ratio_methods", mod)
    return mod


def _methods():
    mod = _compile(_verified(BASE/"scripts/ratio_methods.py", CODE))
    other = sys.modules.get("ratio_methods")
    if other is not mod:
        check(bool(getattr(other, "__file__", None)), "conflicting ratio_methods")
        _verified(Path(other.__file__), CODE)
    return mod


def _structure(model, identity):
    spec = identity["spec"]
    name = identity["candidate_id"]
    check(model["candidate"] == name and model["spec"] == spec, "artifact candidate/spec mismatch")
    ctx, reg = model["context"], model["regressor"]
    if name == "B0_constant":
        check(ctx is None and reg is None and not spec["columns"], "B0 constant structure")
    elif name == "B1_ridge":
        check(ctx is None and isinstance(reg, Ridge) and reg.alpha == 1 and reg.solver == "cholesky"
              and reg.coef_.shape == (6,) and reg.n_features_in_ == 6
              and _methods().KNOTS == [.10,.25,.50,.75,.90], "B1 hinge Ridge structure")
        check_is_fitted(reg)
    else:
        check(isinstance(ctx, ColumnTransformer) and isinstance(reg, ExtraTreesRegressor)
              and len(reg.estimators_) == 128 and list(ctx.feature_names_in_) == spec["columns"]
              and reg.n_features_in_ == 1+len(ctx.get_feature_names_out()), "forest structure")
        check_is_fitted(ctx)
        check_is_fitted(reg)
        numeric = ctx.named_transformers_["numeric"][0]
        check(numeric.strategy == "median" and numeric.add_indicator and
              list(numeric.feature_names_in_) == spec["numeric"], "numeric transformer")
        if spec["categorical"]:
            mode, onehot = ctx.named_transformers_["category"].steps
            check(mode[1].strategy == "most_frequent" and onehot[1].handle_unknown == "ignore"
                  and list(mode[1].feature_names_in_) == spec["categorical"], "category transformer")
            check_is_fitted(onehot[1])


@lru_cache(maxsize=6)
def _deserialize(level, digest, content):
    return joblib.load(io.BytesIO(content))


def _binding(level):
    check(isinstance(level, str) and level in LEVELS, "invalid level: expected B0..B5")
    check(sklearn.__version__ == "1.7.2", "requires scikit-learn 1.7.2")
    lock = json.loads(_verified(BASE/"03_modeling/candidate_lock.json", LOCK))
    protocol = json.loads(_verified(BASE/"00_protocol/model_protocol.json", PROTOCOL))
    check(lock["protocol_sha256"] == PROTOCOL and protocol["algorithm_code_sha256"]["ratio_methods.py"] == CODE,
          "protocol binding")
    methods = _methods()
    support = "L3_reference" if level == "B5" else "full"
    candidate = lock["level_winners"][support][level]
    file = support+"__"+candidate+".joblib"
    digest = lock["artifact_hashes"][file]
    spec = protocol["levels"][level]
    check(candidate.startswith(level+"_") and candidate in protocol["candidates"][support], "wrong winner")
    if level in ("B4","B5"):
        contract = json.loads(_verified(BASE.parent/"step8/02_feature_engineering/feature_contract.json", CONTRACT))
        tier = "L1" if level == "B4" else "L3"
        check(spec["columns"] == [RHO]+contract["levels"][tier]["columns"], "external column contract")
    identity = dict(level=level, support=support, candidate_id=candidate, sha256=digest, spec=spec,
                    policy_version="raw_ratio_v2", protocol_sha256=PROTOCOL, lock_sha256=LOCK,
                    code_sha256=CODE, locked_utc=lock["locked_utc"], transfer_validation_status="not_yet_validated")
    # Check the exact bytes before a cache hit as well as before unpickling.
    model = _deserialize(level, digest, _verified(ARTIFACTS/file, digest))
    _structure(model, identity)
    return model, identity


def _execute(level, groups):
    """Groups of (iterable of rho, reference mapping), in input order. Fail the entire call on error."""
    model, identity = _binding(level)
    spec = identity["spec"]
    rows, values = [], []
    for requests, features in groups:
        row = validate(features, spec)
        check(not isinstance(requests, (str, bytes, dict)), "invalid rho batch")
        xs = [rho(v) for v in requests]
        check(len(xs) > 0, "empty batch")
        values.extend(xs)
        rows.extend([row]*len(xs))
    check(values, "empty batch")
    # Building a frame from {} records alone would drop B0's row count.
    frame = pd.DataFrame.from_records(rows, columns=spec["columns"][1:], index=pd.RangeIndex(len(values)))
    if level != "B0":
        frame.insert(0, RHO, np.asarray(values, dtype=np.float64))
    for col in spec["categorical"]:
        frame[col] = frame[col].astype(object)
    k = np.asarray(_methods().predict(model, frame), dtype=np.float64)
    check(k.shape == (len(values),), "wrong output length")
    check(np.isfinite(k).all(), "nonfinite model output")
    return identity, values, k


def predict_many(level, rhos, reference_pre_features=None):
    identity, values, outputs = _execute(level, [(rhos, reference_pre_features)])
    identity.pop("spec")
    return [dict(**identity, rho_request=x, k=float(k), prediction_available=True, unavailable_reason=None,
                 physical_warning=None if k > 0 else "nonpositive raw response from frozen model; inspect input and model")
            for x,k in zip(values, outputs, strict=True)]


def predict(level, rho_request, reference_pre_features=None):
    return predict_many(level, [rho_request], reference_pre_features)[0]


def _unique(pairs):
    d = dict(pairs)
    check(len(d) == len(pairs), "duplicate JSON key")
    return d


def _illegal(token):
    raise ValueError("nonfinite JSON literal: "+token)


def request(text):
    obj = json.loads(text, parse_float=Decimal, parse_constant=_illegal, object_pairs_hook=_unique)
    check(isinstance(obj, dict) and {"level","rho_request"} <= obj.keys()
          and obj.keys() <= {"level","rho_request","reference_pre_features"}, "invalid request keys")
    return predict(**obj)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 JSON request")
    try:
        print(json.dumps(request(parser.parse_args().input.read_text(encoding="utf-8-sig")), allow_nan=False, indent=2))
    except Exception as exc:
        print(json.dumps(dict(prediction_available=False, unavailable_reason=f"{type(exc).__name__}: {exc}",
                              transfer_validation_status="not_yet_validated", k=None)), file=sys.stderr)
        sys.exit(1)
