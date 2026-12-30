"""Validate supplied standard features. Never derive replacements or infer a level."""
from math import isclose, isfinite, isnan, sqrt
from numbers import Real

import numpy as np
import pandas as pd

from step8.scripts.features import PHYSICS_COLUMNS, derive_static

COUNTS = {
    'x_hardware_num_gpus', 'x_deployment_max_num_seqs', 'x_deployment_tensor_parallel',
    'x_deployment_data_parallel', 'x_deployment_expert_parallel', 'x_model_num_layers',
    'x_model_hidden_size', 'x_model_intermediate_size', 'x_model_head_dim', 'x_model_context_length',
    'x_model_num_attention_heads', 'x_model_num_key_value_heads', 'x_model_dense_layer_count',
    'x_model_moe_layer_count', 'x_workload_max_output_tokens', 'x_workload_benchmark_input_tokens_min',
    'x_workload_benchmark_input_tokens_max',
}
ZERO_ALLOWED = {
    'x_model_dense_layer_count', 'x_model_moe_layer_count', 'x_p5_moe_layer_fraction',
    'x_p5_dense_layer_fraction', 'x_p5_gqa_ratio', 'x_p5_gqa_ratio_applicable',
    'x_p5_transformer_composition_applicable', 'x_hardware_interconnect_bandwidth_gbps',
    'x_p5_kv_p95_request_bytes',
}
TOKENS = 'x_workload_benchmark_input_tokens_'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def same(row, key, expected):
    value = row[key]
    check((isnan(value) and isnan(expected)) or
          (isfinite(expected) and isclose(value, expected, rel_tol=1e-10, abs_tol=1e-12)),
          f'inconsistent {key}')


def number(value, name):
    if value is None or value is pd.NA:
        return np.nan
    check(isinstance(value, Real) and not isinstance(value, (bool, np.bool_)), f'expected numeric {name}')
    value = float(value)
    if isnan(value):
        return value
    check(isfinite(value), f'nonfinite {name}')
    check(value > 0 or (value == 0 and (name in ZERO_ALLOWED or name.startswith(TOKENS))),
          f'invalid sign {name}')
    if name in COUNTS:
        check(value.is_integer(), f'integer required for {name}')
    if name.endswith('_applicable'):
        check(value in (0, 1), f'non-binary applicability flag {name}')
    return value


def validate_row(row, spec):
    for name in spec['categorical']:
        value = row[name]
        if value is None or value is pd.NA or (isinstance(value, Real) and isnan(value)):
            row[name] = None
        else:
            check(isinstance(value, str) and value.strip(), f'expected nonempty category {name}')
    for name in spec['numeric']:
        row[name] = number(row[name], name)

    n = row['x_hardware_num_gpus']
    check(isfinite(n), 'missing GPU count')
    check(any(isfinite(row[k]) for k in spec['numeric'] if k != 'x_hardware_num_gpus')
          or any(row[k] is not None for k in spec['categorical']), 'only GPU count supplied')
    bits = row['x_p5_precision_bits']
    precision = row['x_model_benchmark_weight_precision']
    known = {'bfloat16': 16, 'fp8': 8, 'mxfp4': 4}
    if precision in known:
        same(row, 'x_p5_precision_bits', known[precision])
    params = row['x_model_benchmark_total_params_billions']
    same(row, 'x_p5_weight_bytes_total', params * 1e9 * bits / 8)
    same(row, 'x_hardware_aggregate_rated_power_w', n * row['x_hardware_rated_power_w'])

    if 'x_p5_active_param_ratio' not in row:
        return
    active = row['x_model_benchmark_activated_params_billions']
    check(isfinite(active) and (isnan(params) or active <= params), 'missing or excessive activated parameters')
    same(row, 'x_p5_active_param_ratio', active / params)
    same(row, 'x_p5_active_weight_bytes_total', active * 1e9 * bits / 8)

    if 'x_deployment_data_parallel' not in row:
        return
    dp = row['x_deployment_data_parallel']
    check(isfinite(dp) and n % dp == 0, 'DP must divide GPU count')
    mp = n / dp
    for field, limit in [('x_deployment_tensor_parallel', mp), ('x_deployment_expert_parallel', n)]:
        check(isnan(row[field]) or row[field] <= limit, f'{field} exceeds available GPUs')
    same(row, 'x_p5_model_parallel_gpus_per_replica', mp)
    same(row, 'x_p5_max_num_seqs_per_gpu', row['x_deployment_max_num_seqs'] / n)
    for prefix in ('x_p5_', 'x_p5_active_'):
        per_gpu = row[prefix + 'weight_bytes_total'] / mp
        same(row, prefix + 'weight_bytes_per_model_parallel_gpu', per_gpu)
        same(row, prefix + 'weight_hbm_ratio', per_gpu / (row['x_hardware_hbm_capacity_gb'] * 1e9))

    if 'x_model_num_layers' in row:
        architecture(row)
    if 'x_workload_max_output_tokens' in row:
        workload(row)
    if PHYSICS_COLUMNS[0] in row:
        physics(row)


def architecture(row):
    layers = row['x_model_num_layers']
    check(isfinite(layers), 'missing layer count')
    composition = row['x_p5_transformer_composition_applicable']
    counts = [row['x_model_dense_layer_count'], row['x_model_moe_layer_count']]
    check(all(isnan(count) or count <= layers for count in counts), 'layer count exceeds depth')
    variant = row['x_model_attention_variant']
    kind = row['diag_architecture_class']
    if kind == 'Mamba-Transformer Hybrid':
        check(composition != 1 and variant != 'gqa', 'hybrid declared as a pure Transformer stack')
    if kind == 'Dense Transformer':
        check(composition != 0 and not counts[1] > 0, 'dense architecture with hybrid or MoE layers')
    if kind == 'MoE' and composition == 1:
        check(counts[1] > 0, 'MoE stack without MoE layers')
    if composition == 0:
        check(variant == 'hybrid' and counts == [0, 0], 'invalid hybrid composition')
        same(row, 'x_p5_dense_layer_fraction', 0)
        same(row, 'x_p5_moe_layer_fraction', 0)
        # The model type itself is not an input. Validate only the declared structural encoding.
        static = derive_static(dict(row, x_model_dense_layer_count=np.nan, x_model_moe_layer_count=np.nan))
        for field in ('x_p5_transformer_composition_applicable', 'x_p5_dense_layer_fraction',
                      'x_p5_moe_layer_fraction'):
            static.pop(field)
    else:
        static = derive_static(row)
    for field, expected in static.items():
        same(row, field, expected)
    if variant == 'gqa':
        q, kv = row['x_model_num_attention_heads'], row['x_model_num_key_value_heads']
        if isfinite(q) and isfinite(kv):
            check(q % kv == 0, 'GQA groups require divisible head counts')


def workload(row):
    stats = {name[len(TOKENS):]: value for name, value in row.items() if name.startswith(TOKENS)}
    check(all(isfinite(v) for v in stats.values()) and isfinite(row['x_workload_max_output_tokens']),
          'missing planned workload statistics')
    lo, hi, mean, std = (stats[k] for k in ('min', 'max', 'mean', 'std'))
    check(lo <= stats['p50'] <= stats['p90'] <= stats['p95'] <= hi and lo <= mean <= hi
          and mean > 0, 'invalid input-token distribution')
    check((lo == hi and std == 0) or (lo < mean < hi and std > 0), 'range and variance disagree')
    check(std**2 <= (hi - mean) * (mean - lo) * (1 + 1e-10) + 1e-10, 'infeasible variance')
    same(row, TOKENS+'second_moment', mean**2 + std**2)
    same(row, TOKENS+'rms', sqrt(stats['second_moment']))
    same(row, TOKENS+'cv', std / mean)


def physics(row):
    check(all(isfinite(row[k]) for k in PHYSICS_COLUMNS), 'all seven L4 quantities required')
    check(row['x_model_attention_variant'] == 'gqa' and row['x_p5_transformer_composition_applicable'] == 1
          and row['x_model_mlp_structure'] in ('gated', 'non_gated'), 'unsupported compact physics')
    layers, hidden, heads, kv_heads, dim, width = (row['x_model_'+name] for name in
        ('num_layers', 'hidden_size', 'num_attention_heads', 'num_key_value_heads', 'head_dim', 'intermediate_size'))
    check(all(isfinite(v) for v in (layers,hidden,heads,kv_heads,dim,width)), 'incomplete L4 structure')
    mean = row[TOKENS+'mean']
    attention = 4 * layers * heads * dim
    projection = 2 * layers * hidden * dim * (2 * heads + 2 * kv_heads)
    same(row, PHYSICS_COLUMNS[0], projection * mean)
    same(row, PHYSICS_COLUMNS[1], attention * row[TOKENS+'second_moment'])
    gate = 3 if row['x_model_mlp_structure'] == 'gated' else 2
    dense = 2 * gate * hidden * row['x_model_dense_layer_count'] * width
    mlp = row[PHYSICS_COLUMNS[2]] / mean
    if row['x_model_moe_layer_count'] == 0:
        same(row, PHYSICS_COLUMNS[2], dense * mean)
    else:
        check(mlp > dense, 'missing routed-expert contribution')
    same(row, PHYSICS_COLUMNS[6], projection + mlp + attention * (mean + 1))
    kv_unit = 2 * layers * kv_heads * dim
    size = row[PHYSICS_COLUMNS[3]] / (kv_unit * mean)
    check(any(isclose(size, v, rel_tol=1e-10) for v in (1, 2, 4)), 'unknown KV element size')
    same(row, PHYSICS_COLUMNS[4], kv_unit * size * row[TOKENS+'p95'])
    same(row, PHYSICS_COLUMNS[5], kv_unit * size * row[TOKENS+'max'])


def validate(frame, spec):
    check(isinstance(frame, pd.DataFrame) and len(frame) > 0, 'expected nonempty named DataFrame')
    check(frame.columns.is_unique, 'duplicate columns')
    columns = spec['columns']
    check(set(frame.columns) == set(columns),
          f'wrong predictors: {set(frame.columns).symmetric_difference(columns)}')
    for row in frame[columns].to_dict('records'):
        validate_row(row, spec)
