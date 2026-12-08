"""Pure relative-power candidates and training-only support domains."""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "01_data"
MODELS = ROOT / "03_modeling"
EVAL = ROOT / "04_evaluation"
PROTOCOL = ROOT / "00_protocol/model_protocol.json"
LOCK = MODELS / "candidate_lock.json"
RHO = "rho_request"
CAP = "x_deployment_max_num_seqs"
GPU = "x_hardware_gpu_model"
COUNT = "x_hardware_num_gpus"
KNOTS = [.10, .25, .50, .75, .90]
SEED = 20261208
TREES = dict(n_estimators=128, min_samples_leaf=6, max_features=1.0, n_jobs=1, random_state=SEED)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contract_spec():
    contract = read_json(ROOT.parent / "step8/02_feature_engineering/feature_contract.json")["levels"]
    levels = {"B0":[], "B1":[RHO], "B2":[RHO,CAP],
              "B3":[RHO,CAP,GPU,COUNT,"x_model_benchmark_total_params_billions",
                    "x_model_benchmark_activated_params_billions","x_model_benchmark_weight_precision",
                    "diag_architecture_class"],
              "B4":[RHO]+contract["L1"]["columns"],"B5":[RHO]+contract["L3"]["columns"]}
    cats=set(contract["L3"]["categorical"])
    return {name:dict(columns=cols,categorical=[c for c in cols if c in cats],
                      numeric=[c for c in cols if c not in cats and c!=RHO]) for name,cols in levels.items()}


def hierarchical_weights(df):
    groups = df.groupby("model_id").scan_group_id.transform("nunique")
    refs = df.groupby(["model_id","scan_group_id"]).reference_curve_id.transform("nunique")
    points = df.groupby(["model_id","scan_group_id","reference_curve_id"]).pair_id.transform("size")
    return 1 / (df.model_id.nunique()*groups*refs*points)


def encoder(spec,standardize):
    transforms=[]
    if spec["numeric"]:
        steps=[SimpleImputer(strategy="median",add_indicator=True,keep_empty_features=True)]
        if standardize:
            steps.append(StandardScaler())
        transforms.append(("numeric",make_pipeline(*steps),spec["numeric"]))
    if spec["categorical"]:
        cats=make_pipeline(SimpleImputer(strategy="most_frequent",keep_empty_features=True),
                           OneHotEncoder(handle_unknown="ignore",sparse_output=False))
        transforms.append(("category",cats,spec["categorical"]))
    return ColumnTransformer(transforms,sparse_threshold=0) if transforms else None


def numeric_design(X, level, algorithm):
    frame=X.copy()
    if algorithm=="ridge" and CAP in frame:
        frame[CAP]=np.log2(frame[CAP])
    return frame


def design(X,context,algorithm):
    rho=X[RHO].to_numpy(dtype=float)[:,None]
    if algorithm=="extra_trees":
        return np.column_stack((rho,context)) if context is not None else rho
    basis=np.column_stack([rho]+[np.maximum(0,rho-k) for k in KNOTS])
    if context is None:
        return basis
    # Condition the intercept and load slope on reference features.
    return np.column_stack((basis,context,context*(1-rho)))


def fit(candidate,X,y,w,spec):
    level,algorithm=candidate.split("_",1)
    fitted=dict(candidate=candidate,spec=spec,context=None,regressor=None)
    if algorithm=="constant":
        return fitted
    row=numeric_design(X,level,algorithm)
    prep=encoder(spec,algorithm=="ridge")
    z=prep.fit_transform(row) if prep is not None else None
    model=Ridge(alpha=1,solver="cholesky") if algorithm=="ridge" else ExtraTreesRegressor(**TREES)
    model.fit(design(row,z,algorithm),y,sample_weight=w.to_numpy()*len(w))
    return dict(candidate=candidate,spec=spec,context=prep,regressor=model)


def predict(fitted,X):
    level,algorithm=fitted["candidate"].split("_",1)
    if algorithm=="constant":
        return np.ones(len(X))
    row=numeric_design(X,level,algorithm)
    prep=fitted["context"]
    z=prep.transform(row) if prep is not None else None
    return fitted["regressor"].predict(design(row,z,algorithm))


class SupportDomain:
    """Per-fold marginal feature envelope plus observed cap/hardware-local rho support."""
    def __init__(self,X,spec):
        self.spec=spec
        self.numeric={c:(X[c].min(),X[c].max(),X[c].isna().any()) for c in spec["numeric"]}
        self.categorical={c:set(X[c].dropna()) for c in spec["categorical"]}
        self.null_categories={c:X[c].isna().any() for c in spec["categorical"]}
        self.keys=[c for c in [CAP,GPU,COUNT] if c in spec["columns"]]
        self.ranges={}
        if self.keys:
            for key,g in X.groupby(self.keys,dropna=False):
                self.ranges[key if isinstance(key,tuple) else (key,)]=np.sort(g[RHO].unique())
        else:
            self.ranges[()]=np.sort(X[RHO].unique())

    def assess(self,X):
        status=pd.Series("observed_neighbourhood",index=X.index)
        for c,(lo,hi,allow_null) in self.numeric.items():
            values=X[c].to_numpy(dtype=float,na_value=np.nan)
            bad=((values<lo)&~np.isclose(values,lo))|((values>hi)&~np.isclose(values,hi))
            if pd.isna(lo):  # All available training references have a canonical unknown.
                bad |= ~np.isnan(values)
            if not allow_null:
                bad |= np.isnan(values)
            status.loc[bad]="outside_reference_feature_support"
        for c,allowed in self.categorical.items():
            bad=~X[c].isin(allowed)
            if self.null_categories[c]:
                bad &= X[c].notna()
            status.loc[bad]="outside_reference_feature_support"
        keys=X[self.keys].itertuples(index=False,name=None) if self.keys else [()] * len(X)
        for (i,rho),key in zip(X[RHO].items(),keys):
            if status.at[i]!="observed_neighbourhood":
                continue
            local=self.ranges.get(tuple(key))
            if local is None:
                status.at[i]="unobserved_reference_configuration"
            elif rho<local[0] or rho>local[-1]:
                status.at[i]="outside_observed_rho_range"
            elif np.abs(local-rho).min()>.05:
                status.at[i]="sparse_rho_neighbourhood"
        return status

