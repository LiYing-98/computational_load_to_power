"""Validate, never synthesize, the caller's ex-ante reference vector."""
import math
from collections.abc import Mapping
from decimal import Decimal
from numbers import Real

import numpy as np
import pandas as pd

C = "x_deployment_max_num_seqs"
N = "x_hardware_num_gpus"
A = "x_model_benchmark_activated_params_billions"
T = "x_model_benchmark_total_params_billions"
D = "x_deployment_data_parallel"
TOK = "x_workload_benchmark_input_tokens_"
INT = {N, C, D, "x_deployment_tensor_parallel", "x_deployment_expert_parallel",
       "x_p5_model_parallel_gpus_per_replica",
       "x_workload_max_output_tokens", TOK+"min", TOK+"max"} | {
    "x_model_"+k for k in ("num_layers", "hidden_size", "intermediate_size", "head_dim",
                           "context_length", "num_attention_heads", "num_key_value_heads",
                           "dense_layer_count", "moe_layer_count")}
ZERO = {"x_hardware_interconnect_bandwidth_gbps", "x_model_dense_layer_count",
        "x_model_moe_layer_count", "x_p5_gqa_ratio", "x_p5_moe_layer_fraction",
        "x_p5_dense_layer_fraction"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(v, name):
    check(isinstance(v, (Real, Decimal)) and not isinstance(v, (bool, np.bool_)),
          "expected number: "+name)
    try:
        x = float(v)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid number: "+name) from exc
    check(math.isfinite(x), "nonfinite: "+name)
    return x


def rho(v):
    x = scalar(v, "rho_request")
    if (x == 0 and v != 0) or (x == 1 and v != 1):
        raise ValueError("rho_request precision loss at endpoint")
    check(0 <= x <= 1, "rho_request outside [0,1]")
    return x


def clean(v, name, category):
    null = v is None or v is pd.NA or isinstance(v, (float, np.floating)) and np.isnan(v)
    if null:
        check(name not in (C, N), "required: "+name)
        return np.nan
    if category:
        check(isinstance(v, str) and v.strip(), "expected nonblank category: "+name)
        return v
    x = scalar(v, name)
    if name.endswith("_applicable"):
        check(x in (0, 1) and v == int(x), "non-binary: "+name)
    else:
        check(x > 0 or x == 0 and v == 0 and (name in ZERO or name.startswith(TOK)), "sign: "+name)
    if name in INT:
        check(x.is_integer() and v == int(x), "not an exact integer: "+name)
    if name in {"x_p5_active_param_ratio", "x_p5_moe_layer_fraction", "x_p5_dense_layer_fraction"}:
        check(v <= 1, "fraction exceeds one: "+name)
    return x


def same(row, key, expected):
    x = row[key]
    check((math.isnan(x) and math.isnan(expected)) or
          (math.isfinite(expected) and math.isclose(x, expected, rel_tol=1e-10, abs_tol=0)),
          "inconsistent: "+key)


def architecture(r):
    depth = r["x_model_num_layers"]
    dense, moe = r["x_model_dense_layer_count"], r["x_model_moe_layer_count"]
    kind, variant = r["diag_architecture_class"], r["x_model_attention_variant"]
    comp, gqa = r["x_p5_transformer_composition_applicable"], r["x_p5_gqa_ratio_applicable"]
    same(r, "x_p5_params_per_layer", r[T]/depth)
    same(r, "x_p5_active_params_per_layer", r[A]/depth)
    same(r, "x_p5_ffn_expansion_ratio", r["x_model_intermediate_size"]/r["x_model_hidden_size"])
    if variant == "gqa":
        check(gqa == 1, "GQA flag required")
    elif variant in ("mla", "hybrid"):
        check(gqa == 0, "MLA/hybrid GQA flag must be zero")
    elif pd.isna(variant):
        check(math.isnan(gqa), "unknown attention requires unknown applicability")
    if gqa == 1:
        q, kv = r["x_model_num_attention_heads"], r["x_model_num_key_value_heads"]
        if math.isfinite(q/kv):
            check(q % kv == 0, "invalid GQA grouping")
        same(r, "x_p5_gqa_ratio", q/kv)
    else:
        same(r, "x_p5_gqa_ratio", gqa)  # structural 0 or unknown NaN
    check(not (dense > depth or moe > depth or dense + moe > depth), "layer count exceeds depth")
    if kind == "Mamba-Transformer Hybrid":
        check(comp != 1 and variant != "gqa", "hybrid contradicts transformer fields")
    if kind == "Dense Transformer":
        check(comp != 0 and not moe > 0, "dense contradicts MoE/hybrid")
    if comp == 0:
        check(variant == "hybrid" and dense == moe == 0, "structural zero requires hybrid encoding")
        fractions = (0, 0)
    elif math.isfinite(depth+dense+moe):
        check(comp == 1 and dense+moe == depth and (kind != "MoE" or moe > 0), "layer composition")
        fractions = (dense/depth, moe/depth)
    else:
        check(math.isnan(comp), "unknown composition flag required")
        fractions = (math.nan, math.nan)
    for name, value in zip(("dense", "moe"), fractions):
        same(r, "x_p5_"+name+"_layer_fraction", value)


def workload(r):
    v = {k[len(TOK):]: x for k,x in r.items() if k.startswith(TOK)}
    known = [v[k] for k in ("min","p50","p90","p95","max") if math.isfinite(v[k])]
    lo, hi, m, std = (v[k] for k in ("min","max","mean","std"))
    check(known == sorted(known) and not (m < lo or m > hi or m == 0), "input-token bounds")
    if math.isfinite(lo+hi+m+std):
        check((lo == hi and std == 0) or (lo < m < hi and std > 0), "input-token range/variance")
        check(std*std <= (hi-m)*(m-lo)*(1+1e-10)+1e-10, "impossible variance")
    same(r, TOK+"second_moment", m*m+std*std)
    same(r, TOK+"rms", math.sqrt(v["second_moment"]))
    same(r, TOK+"cv", std/m)


def validate(features, spec):
    cols = spec["columns"][1:]
    if features is None:
        features = {}
    if isinstance(features, pd.Series):
        check(features.index.is_unique, "duplicate field")
        features = features.to_dict()
    check(isinstance(features, Mapping), "expected named reference features")
    check(len(features) == len(set(features)), "duplicate field")
    bad = set(cols).symmetric_difference(features)
    check(not bad, "missing or extra reference fields: "+repr(bad))
    r = {k:clean(features[k], k, k in spec["categorical"]) for k in cols}
    if T not in r:
        return r
    check(not r[A] > r[T], "activated parameters exceed total")
    if D not in r:
        return r
    n, dp, bits = r[N], r[D], r["x_p5_precision_bits"]
    precision = r["x_model_benchmark_weight_precision"]
    known_bits = {"bfloat16":16, "fp8":8, "mxfp4":4}
    if precision in known_bits:
        same(r, "x_p5_precision_bits", known_bits[precision])
    check(math.isnan(dp) or n % dp == 0, "DP must divide GPU count")
    mp = n/dp
    tp, ep = r["x_deployment_tensor_parallel"], r["x_deployment_expert_parallel"]
    check(not (tp > mp or tp > n or ep > n), "parallelism exceeds available devices")
    same(r, "x_hardware_aggregate_rated_power_w", r["x_hardware_rated_power_w"]*n)
    same(r, "x_p5_model_parallel_gpus_per_replica", mp)
    same(r, "x_p5_max_num_seqs_per_gpu", r[C]/n)
    same(r, "x_p5_active_param_ratio", r[A]/r[T])
    for prefix, key in (("x_p5_", T), ("x_p5_active_", A)):
        size = r[key]*1e9*bits/8
        same(r, prefix+"weight_bytes_total", size)
        same(r, prefix+"weight_bytes_per_model_parallel_gpu", size/mp)
        same(r, prefix+"weight_hbm_ratio", size/mp/(r["x_hardware_hbm_capacity_gb"]*1e9))
    if "x_model_num_layers" in r:
        architecture(r)
        workload(r)
    return r
