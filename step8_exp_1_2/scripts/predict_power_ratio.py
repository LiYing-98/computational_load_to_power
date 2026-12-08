"""Independent relative-power API and JSON CLI; all artifacts are local to this stage."""
import argparse
import json
from functools import lru_cache
from pathlib import Path
from numbers import Real

import joblib
import numpy as np
import pandas as pd

from ratio_methods import CAP, COUNT, LOCK, MODELS, RHO, digest, read_json, predict


@lru_cache(maxsize=4)
def _load(filename,sha256):
    path=MODELS/"artifacts"/filename
    if digest(path)!=sha256:
        raise ValueError("Candidate artifact differs from the registered lock.")
    return joblib.load(path)


def _number(value,name):
    if isinstance(value,(bool,np.bool_)) or not isinstance(value,Real) or not np.isfinite(value):
        raise ValueError(f"{name} requires a finite number.")
    return float(value)


def predict_power_ratio(relative_request_load=None, reference_pre_features=None,
                        measured_reference_power_W=None, regime="variable_load"):
    """Return a unitless ratio; any optional caller-supplied measured W enters only the final multiplication."""
    lock=read_json(LOCK)
    result=dict(candidate_id=lock["primary"],predicted_power_ratio=None,predicted_power_W=None,
                support_status=None,warnings=["真实固定部署改变外部到达率的响应尚待验证。"],
                transfer_validation_status="not_yet_validated")
    watts=None if measured_reference_power_W is None else _number(measured_reference_power_W,"measured_reference_power_W")
    if watts is not None and watts<=0:
        raise ValueError("measured_reference_power_W must be positive.")
    if regime=="backlogged_reference":
        if relative_request_load is not None and _number(relative_request_load,"relative_request_load")!=1:
            raise ValueError("Explicit backlogged_reference takes rho=1 or omitted.")
        result.update(predicted_power_ratio=1.,predicted_power_W=watts,support_status="defined_reference_anchor")
        return result
    if regime!="variable_load":
        raise ValueError("Unknown regime.")
    rho=_number(relative_request_load,"relative_request_load")
    if not 0<rho<1:
        result["support_status"]="outside_study_load_definition"
        result["warnings"].append("变需求代理的研究范围为 0<ρ<1，返回空预测。")
        return result
    candidate=lock["primary"]
    filename="full__"+candidate+".joblib"
    model=_load(filename,lock["artifact_hashes"][filename])
    spec=model["spec"]
    row=dict(reference_pre_features or {})
    expected=set(spec["columns"])-{RHO}
    if row.keys()!=expected:
        raise ValueError(f"Reference schema mismatch. Missing {sorted(expected-row.keys())}, excess {sorted(row.keys()-expected)}.")
    for col in spec["numeric"]:
        row[col]=np.nan if row[col] is None or pd.isna(row[col]) else _number(row[col],col)
    for col in spec["categorical"]:
        if row[col] is None:
            row[col]=np.nan
    if CAP in row and COUNT in row and "x_p5_max_num_seqs_per_gpu" in row:
        if not(row[CAP]>0 and row[COUNT]>0 and np.isclose(row["x_p5_max_num_seqs_per_gpu"],row[CAP]/row[COUNT])):
            raise ValueError("Invalid C_ref, GPU count or reference cap per GPU.")
    row[RHO]=rho
    frame=pd.DataFrame([row])
    status=model["domain"].assess(frame).iat[0]
    result["support_status"]=status
    if status!="observed_neighbourhood":
        result["warnings"].append("参考配置或负荷缺乏训练数据支持，返回空预测。")
        return result
    k_hat=float(predict(model,frame[spec["columns"]])[0])
    if not np.isfinite(k_hat) or k_hat<=0:
        result.update(support_status="invalid_model_output")
        result["warnings"].append("模型输出无效，返回空预测。")
        return result
    result["predicted_power_ratio"]=k_hat
    result["predicted_power_W"]=None if watts is None else watts*k_hat
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request",type=Path,help="UTF-8 JSON object containing predict_power_ratio keyword arguments")
    print(json.dumps(predict_power_ratio(**read_json(parser.parse_args().request)),ensure_ascii=False,indent=2))

