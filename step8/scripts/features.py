"""Pure ex-ante transformations: never inspect targets or historical metrics."""
import math

NAN = float('nan')
PHYSICS_COLUMNS = (
    'x_p5_prefill_projection_flop_per_request', 'x_p5_prefill_attention_flop_per_request',
    'x_p5_prefill_mlp_flop_per_request', 'x_p5_kv_mean_request_bytes',
    'x_p5_kv_p95_request_bytes', 'x_p5_kv_max_request_bytes',
    'x_p5_decode_one_token_flop_mean_context',
)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else NAN
    except (TypeError, ValueError):
        return NAN


def divide(numerator, denominator):
    a, b = number(numerator), number(denominator)
    return a / b if math.isfinite(a) and b > 0 else NAN


def mechanism_state(config, mechanism):
    if mechanism == 'sliding_window':
        if config.get('use_sliding_window') is False:
            return dict(state='structural_na', value=0, evidence='config.use_sliding_window=false')
        value = config.get('sliding_window')
        if number(value) > 0:
            return dict(state='present', value=number(value), evidence='config.sliding_window')
        # Null or absent window alone does not assert that all model attention is global.
    elif mechanism == 'shared_expert':
        value = config.get('n_shared_experts')
        if value is not None and number(value) >= 0:
            return dict(state='structural_na' if number(value) == 0 else 'present',
                        value=number(value), evidence='config.n_shared_experts')
    else:
        raise ValueError('unsupported mechanism')
    return dict(state='unknown', value=None, evidence='insufficient direct config evidence')


def derive_static(row):
    get = lambda key: number(row.get(key))
    layers = get('x_model_num_layers')
    out = {
        'x_p5_params_per_layer': divide(row.get('x_model_benchmark_total_params_billions'), layers),
        'x_p5_active_params_per_layer': divide(row.get('x_model_benchmark_activated_params_billions'), layers),
        'x_p5_ffn_expansion_ratio': divide(row.get('x_model_intermediate_size'), row.get('x_model_hidden_size')),
    }
    variant = row.get('x_model_attention_variant')
    if variant == 'gqa':
        out['x_p5_gqa_ratio_applicable'] = 1.
        out['x_p5_gqa_ratio'] = divide(row.get('x_model_num_attention_heads'), row.get('x_model_num_key_value_heads'))
    elif variant in ('mla', 'hybrid'):
        out['x_p5_gqa_ratio_applicable'] = 0.
        out['x_p5_gqa_ratio'] = 0.
    else:
        out['x_p5_gqa_ratio_applicable'] = NAN
        out['x_p5_gqa_ratio'] = NAN
    if row.get('x_model_model_type') == 'nemotron_h' and variant == 'hybrid':
        # Separate Mamba/attention/MLP block schedule, not an all-layer Transformer FFN split.
        out['x_p5_transformer_composition_applicable'] = 0.
        out['x_p5_moe_layer_fraction'] = 0.
        out['x_p5_dense_layer_fraction'] = 0.
    elif layers > 0 and all(math.isfinite(get(k)) for k in ('x_model_dense_layer_count', 'x_model_moe_layer_count')):
        if get('x_model_dense_layer_count') + get('x_model_moe_layer_count') != layers:
            raise ValueError('inconsistent Transformer layer composition')
        out['x_p5_transformer_composition_applicable'] = 1.
        out['x_p5_moe_layer_fraction'] = get('x_model_moe_layer_count') / layers
        out['x_p5_dense_layer_fraction'] = get('x_model_dense_layer_count') / layers
    else:
        out['x_p5_transformer_composition_applicable'] = NAN
        out['x_p5_moe_layer_fraction'] = NAN
        out['x_p5_dense_layer_fraction'] = NAN
    return out


def compact_physics(row, kv_bytes, shared_absence_proven):
    missing = {key: NAN for key in PHYSICS_COLUMNS}
    if row.get('x_model_attention_variant') != 'gqa' or not number(kv_bytes) > 0:
        return missing
    required = ('x_model_num_layers', 'x_model_hidden_size', 'x_model_num_attention_heads',
                'x_model_num_key_value_heads', 'x_model_head_dim', 'x_model_intermediate_size',
                'x_model_dense_layer_count', 'x_model_moe_layer_count',
                'x_workload_benchmark_input_tokens_mean', 'x_workload_benchmark_input_tokens_second_moment',
                'x_workload_benchmark_input_tokens_p95', 'x_workload_benchmark_input_tokens_max')
    values = [number(row.get(key)) for key in required]
    if not all(math.isfinite(v) and v >= 0 for v in values):
        return missing
    n, h, a, k, d, intermediate, dense, moe, mean, m2, p95, maximum = values
    if min(n, h, a, k, d, mean) <= 0 or dense + moe != n:
        return missing
    if row.get('x_model_mlp_structure') not in ('gated', 'non_gated'):
        return missing
    g = 3 if row['x_model_mlp_structure'] == 'gated' else 2
    if moe > 0:
        width, active = number(row.get('x_model_moe_intermediate_size')), number(row.get('x_model_active_expert_count'))
        if not shared_absence_proven or not width > 0 or not active > 0:
            return missing
    else:
        width, active = 0., 0.
    projection_one = 2 * n * h * d * (2 * a + 2 * k)
    mlp_one = 2 * g * h * (dense * intermediate + moe * width * active)
    kv_one = 2 * n * k * d * float(kv_bytes)
    return dict(zip(PHYSICS_COLUMNS, [
        projection_one * mean, 4 * n * a * d * m2, mlp_one * mean,
        kv_one * mean, kv_one * p95, kv_one * maximum,
        projection_one + mlp_one + 4 * n * a * d * (mean + 1),
    ]))
