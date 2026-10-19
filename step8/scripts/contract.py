"""Self-contained canonical field contract and predictor legality gate."""
import json
from pathlib import Path
import pandas as pd
from .context import Context
from .sources import canonical_hash, resolve_source, sha256, write_json

LEVELS = ('L0', 'L0A', 'L1', 'L2', 'L3', 'L4')
FORMULAS = {
    'x_p5_precision_bits': ('x_model_benchmark_weight_precision', 'bfloat16=16; fp8=8; mxfp4=4', 'bits/parameter'),
    'x_p5_weight_bytes_total': ('x_model_benchmark_total_params_billions,x_p5_precision_bits', 'params_billions*1e9*bits/8', 'bytes'),
    'x_p5_active_weight_bytes_total': ('x_model_benchmark_activated_params_billions,x_p5_precision_bits', 'active_params_billions*1e9*bits/8', 'bytes'),
    'x_p5_active_param_ratio': ('x_model_benchmark_activated_params_billions,x_model_benchmark_total_params_billions', 'activated/total', 'dimensionless'),
    'x_p5_model_parallel_gpus_per_replica': ('x_hardware_num_gpus,x_deployment_data_parallel', 'N_GPU/DP; positive divisible integers', 'GPU/replica'),
    'x_p5_max_num_seqs_per_gpu': ('x_deployment_max_num_seqs,x_hardware_num_gpus', 'max_num_seqs/N_GPU; not per-replica concurrency', 'sequences/GPU'),
    'x_p5_weight_bytes_per_model_parallel_gpu': ('x_p5_weight_bytes_total,x_p5_model_parallel_gpus_per_replica', 'weight_bytes/model_parallel_GPUs', 'bytes/GPU'),
    'x_p5_active_weight_bytes_per_model_parallel_gpu': ('x_p5_active_weight_bytes_total,x_p5_model_parallel_gpus_per_replica', 'active_weight_bytes/model_parallel_GPUs', 'bytes/GPU'),
    'x_p5_weight_hbm_ratio': ('x_p5_weight_bytes_per_model_parallel_gpu,x_hardware_hbm_capacity_gb', 'weight_bytes_per_MP_GPU/(HBM_GB*1e9)', 'dimensionless'),
    'x_p5_active_weight_hbm_ratio': ('x_p5_active_weight_bytes_per_model_parallel_gpu,x_hardware_hbm_capacity_gb', 'active_weight_bytes_per_MP_GPU/(HBM_GB*1e9)', 'dimensionless'),
    'x_p5_ffn_expansion_ratio': ('x_model_intermediate_size,x_model_hidden_size', 'intermediate_size/hidden_size', 'dimensionless'),
    'x_p5_gqa_ratio': ('x_model_num_attention_heads,x_model_num_key_value_heads,x_model_attention_variant', 'Q_heads/KV_heads for GQA; structural0 with applicability0 for MLA/hybrid; unknown staysNaN', 'dimensionless'),
    'x_p5_gqa_ratio_applicable': ('x_model_attention_variant', 'GQA=1; MLA/hybrid=0; unknown=NaN', 'indicator'),
    'x_p5_transformer_composition_applicable': ('x_model_model_type,x_model_dense_layer_count,x_model_moe_layer_count', 'pure Transformer composition=1; Nemotron explicit hybrid schedule=0; unknown=NaN', 'indicator'),
    'x_p5_moe_layer_fraction': ('x_model_moe_layer_count,x_model_num_layers', 'moe_layers/all_layers for pure stack; hybrid structural0 with applicability0', 'dimensionless'),
    'x_p5_dense_layer_fraction': ('x_model_dense_layer_count,x_model_num_layers', 'dense_layers/all_layers for pure stack; hybrid structural0 with applicability0', 'dimensionless'),
    'x_p5_params_per_layer': ('x_model_benchmark_total_params_billions,x_model_num_layers', 'total_params_billions/layers', 'billion parameters/layer'),
    'x_p5_active_params_per_layer': ('x_model_benchmark_activated_params_billions,x_model_num_layers', 'activated_params_billions/layers', 'billion activated parameters/layer'),
    'x_hardware_aggregate_rated_power_w': ('rated_power_w,x_hardware_num_gpus', 'reference per-GPU rated power*N_GPU', 'W'),
    'x_hardware_precision_matched_peak_compute_tflops': ('peak_compute_{bf16,fp8,fp4}_dense_tflops,x_model_benchmark_weight_precision', 'reference dense tensor-core peak selected by benchmark weight bits; unsupported combination=NaN', 'TFLOP/s/GPU'),
    'x_workload_benchmark_input_tokens_second_moment': ('planned_sum_input_tokens_squared,planned_request_count', 'sum(input_length^2)/request_count from frozen pre-run planned statistics', 'tokens^2/request^2'),
    'x_workload_benchmark_input_tokens_rms': ('x_workload_benchmark_input_tokens_second_moment', 'sqrt(second_moment)', 'tokens/request'),
    'x_workload_benchmark_input_tokens_cv': ('planned_input_tokens_std,planned_input_tokens_mean', 'population_std/mean', 'dimensionless'),
    'x_p5_prefill_projection_flop_per_request': ('num_layers,hidden_size,num_attention_heads,num_key_value_heads,head_dim,planned_input_tokens_mean', '2*N*H*D*(2*A+2*K)*mean_length', 'FLOP/request'),
    'x_p5_prefill_attention_flop_per_request': ('num_layers,num_attention_heads,head_dim,x_workload_benchmark_input_tokens_second_moment', '4*N*A*D*E[length^2]; full-square proxy, not exact causal/sliding kernel', 'FLOP/request'),
    'x_p5_prefill_mlp_flop_per_request': ('num_layers,hidden_size,intermediate_size,dense_layer_count,moe_layer_count,moe_intermediate_size,active_expert_count,mlp_structure,planned_input_tokens_mean', '2*g*H*(dense_layers*I + moe_layers*I_expert*active_experts)*mean_length; g=3 gated else2; proven routed-only MoE', 'FLOP/request'),
    'x_p5_kv_mean_request_bytes': ('num_layers,num_key_value_heads,head_dim,static_deployment.dtype,static_deployment.kv-cache-dtype,config.torch_dtype,planned_input_tokens_mean', '2*N*K*D*known_KV_bytes*mean_length', 'bytes/request'),
    'x_p5_kv_p95_request_bytes': ('num_layers,num_key_value_heads,head_dim,static_deployment.dtype,static_deployment.kv-cache-dtype,config.torch_dtype,planned_input_tokens_p95', '2*N*K*D*known_KV_bytes*p95_length', 'bytes/request'),
    'x_p5_kv_max_request_bytes': ('num_layers,num_key_value_heads,head_dim,static_deployment.dtype,static_deployment.kv-cache-dtype,config.torch_dtype,planned_input_tokens_max', '2*N*K*D*known_KV_bytes*max_length', 'bytes/request'),
    'x_p5_decode_one_token_flop_mean_context': ('num_layers,hidden_size,num_attention_heads,num_key_value_heads,head_dim,MLP composition,planned_input_tokens_mean', 'projection_per_token+MLP_per_token+4*N*A*D*(mean_input_length+1)', 'FLOP/token'),
}


def validate_predictors(columns, contract, level):
    if len(set(columns)) != len(columns) or list(columns) != contract['levels'][level]['columns']:
        raise ValueError('predictor whitelist/order mismatch')
    for name in columns:
        if (name.startswith(('y_', 'prov_')) or name == 'P_total'
                or (name.startswith('diag_') and name != 'diag_architecture_class')
                or name in ('paper_row_id', 'run_key', 'model_id', 'x_protocol_task')
                or (name.startswith('x_workload_') and any(s in name for s in ('total_', 'request_count', 'repeats')))):
            raise ValueError(f'forbidden ex-ante predictor: {name}')


def definition(name, categorical):
    if name in FORMULAS:
        fields, formula, unit = FORMULAS[name]
        files = 'step3/analysis/model_architecture_features.parquet;step3/analysis/planned_workload_features.parquet;step3/analysis/master_feature_table.parquet;step5/config/gpu_hardware_specs.json'
        if name in ('x_p5_kv_mean_request_bytes', 'x_p5_kv_p95_request_bytes', 'x_p5_kv_max_request_bytes'):
            files += ';method_evidence_manifest static_deployment configs'
    elif name.startswith('x_hardware_') and name not in ('x_hardware_num_gpus', 'x_hardware_gpu_model'):
        fields, formula = name.removeprefix('x_hardware_'), 'frozen reference GPU profile lookup'
        files = 'step5/config/gpu_hardware_specs.json'
        unit = {'x_hardware_rated_power_w': 'W/GPU', 'x_hardware_hbm_capacity_gb': 'decimal GB/GPU',
                'x_hardware_hbm_bandwidth_gbps': 'decimal GB/s/GPU',
                'x_hardware_interconnect_bandwidth_gbps': 'bidirectional decimal GB/s/GPU'}[name]
    elif name.startswith('x_workload_'):
        fields = ('max_output_tokens' if name.endswith('max_output_tokens') else name.replace('x_workload_benchmark_', 'planned_', 1))
        files, formula, unit = 'step3/analysis/planned_workload_features.parquet', 'identity; frozen pre-run planned tokenizer statistics', 'tokens/request'
        if name == 'x_workload_max_output_tokens':
            unit = 'output-token cap/request'
    elif name.startswith('x_model_') and not name.startswith('x_model_benchmark_'):
        files, fields, formula = 'step3/analysis/model_architecture_features.parquet', name.removeprefix('x_model_'), 'identity from frozen canonical architecture with raw-field mapping'
        unit = 'category' if categorical else ('layers' if 'layer' in name else 'count')
        if name == 'x_model_context_length':
            unit = 'tokens'
        if name in ('x_model_dense_layer_count', 'x_model_moe_layer_count'):
            formula += '; hybrid pure-Transformer composition N/A encoded0 with applicability0'
    else:
        files, fields, formula = 'step3/analysis/master_feature_table.parquet', name, 'identity from published pre-run benchmark configuration'
        unit = 'category' if categorical else 'count'
        if name == 'diag_architecture_class':
            fields, formula = 'x_model_benchmark_architecture', 'alias for broad public Dense/MoE/Hybrid taxonomy, not HF architecture class or concrete identity'
        if name.endswith('params_billions'):
            unit = 'billion parameters'
    return fields, files, formula, unit


def main_hierarchy(hierarchy):
    names = ('L0-Basic', 'L0A-ActiveAware', 'L1-Deployment',
             'L2-StaticCore', 'L3-Workload', 'L4-CompactPhysics')
    result = {}
    for level, name in zip(LEVELS, names):
        source = hierarchy['levels'][name]
        if source['sensitivity_only']:
            raise ValueError('main hierarchy marked supplementary')
        result[level] = {key: source[key] for key in ('columns', 'numeric', 'categorical')}
        result[level]['eligibility'] = 'eligible_' + level
    return result


def freeze_contract(ctx):
    manifest = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
    hierarchy = json.loads(resolve_source(ctx, manifest, 'method_feature_hierarchy_phase5').read_text(encoding='utf-8-sig'))
    master = pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
    levels = main_hierarchy(hierarchy)
    features = []
    seen = set()
    for level in LEVELS:
        validate_predictors(levels[level]['columns'], {'levels': levels}, level)
        for name in levels[level]['columns']:
            if name in seen:
                continue
            seen.add(name)
            categorical = name in levels[level]['categorical']
            fields, files, formula, unit = definition(name, categorical)
            present = master[name].notna()
            structural = 'none; absent metadata remains unknown, never an implicit zero'
            applicability = 'all stable text models subject to documented source availability'
            if level == 'L2':
                applicability = 'detailed static config available; restricted Llama stays unknown'
            if level == 'L4':
                applicability = 'pure GQA stack, complete frozen planned lengths, known deployment KV dtype, supported dense/routed-only MoE structure'
            if name in ('x_p5_gqa_ratio', 'x_p5_gqa_ratio_applicable'):
                structural = 'MLA/hybrid ratio0 and applicability0; unknown attention gives NaN/NaN'
            if name in ('x_model_dense_layer_count', 'x_model_moe_layer_count', 'x_p5_moe_layer_fraction', 'x_p5_dense_layer_fraction', 'x_p5_transformer_composition_applicable'):
                structural = 'explicit Nemotron separate-block hybrid: pure Transformer dense/MoE composition0 and applicability0; raw source counts remain unknown'
            notes = 'No target/runtime field used; canonical NaN retained; fold-local preprocessing only.'
            if name.startswith('x_hardware_'):
                notes += ' Static reference SKU ambiguous H100/B200; not measured telemetry or configured power cap. GB/s is bytes, not bits.'
            features.append(dict(feature_name=name, level=level, kind='categorical' if categorical else 'numeric',
                                 raw_source_file=files, raw_source_fields=fields,
                                 formula=formula, canonical_unit=unit,
                                 dtype='string' if categorical else 'float64', ex_ante_legal=True,
                                 architecture_applicability=applicability, structural_na_rule=structural,
                                 unknown_rule='NaN for numeric / null for categorical; missing source is not structural absence',
                                 missing_rule='retain canonical unknown; median+indicator/most-frequent within training fold; physics-incomplete rows ineligibleL4',
                                 evidence_basis='registered source manifest + raw field mapping + feature_adjudication_evidence.md; deterministic prefit rule',
                                 support_rows=int(present.sum()), support_models=int(master.loc[present, 'diag_model_id'].nunique()),
                                 notes=notes))
    support = []
    for level in LEVELS:
        for split in ('development', 'confirmatory'):
            subset = master.loc[master['eligible_' + level] & master.split.eq(split)]
            support.append(dict(level=level, split=split, n_rows=len(subset), n_models=subset.diag_model_id.nunique()))
    contract = {'schema': 'canonical.contract.v1', 'levels': levels, 'features': features,
                'support': support, 'source_manifest_sha256': manifest['content_sha256'],
                'method_evidence_sha256': json.loads(ctx.output_path('01_data/06_manifests/method_evidence_manifest.json').read_text())['content_sha256'],
                'master_sha256': sha256(ctx.output_path('01_data/02_master/paper_master_all_features.parquet')),
                'adjudication_note_sha256': sha256(ctx.output_path('00_protocol/feature_adjudication_evidence.md')),
                'formal_training_started': False, 'global_primary_level': None}
    contract['content_sha256'] = canonical_hash(contract)
    outdir = ctx.output_path('02_feature_engineering')
    outdir.mkdir(parents=True, exist_ok=True)
    write_json(outdir / 'feature_contract.json', contract, immutable=True)
    pd.DataFrame(features).to_csv(outdir / 'feature_contract.csv', index=False, lineterminator='\n')
    pd.DataFrame(features)[['feature_name', 'raw_source_file', 'raw_source_fields', 'formula', 'canonical_unit', 'evidence_basis']].to_csv(outdir / 'raw_to_feature_lineage.csv', index=False, lineterminator='\n')
    decisions = []
    for feature in features:
        name = feature['feature_name']
        decisions.append(dict(feature_name=name, step7_reference='frozen method hierarchy; historical numeric results not read',
                              canonical_decision=feature['formula'],
                              change_class='unit-normalized' if name in ('x_p5_params_per_layer', 'x_p5_active_params_per_layer') else 'same-method_or_evidence-based-clarification',
                              rationale=feature['structural_na_rule'], source_evidence=feature['raw_source_file']))
    pd.DataFrame(decisions).to_csv(outdir / 'feature_decision_log.csv', index=False, lineterminator='\n')
    pd.DataFrame(support).to_csv(ctx.output_path('03_splits/level_support_summary.csv'), index=False, lineterminator='\n')
    rows = ['# Canonical feature formulas', '', 'Complete units/inputs/applicability in feature_contract.csv.', '']
    rows += [f'- {f["feature_name"]}: {f["formula"]}; unit={f["canonical_unit"]}' for f in features]
    (outdir / 'feature_formulas.md').write_text('\n'.join(rows) + '\n', encoding='utf-8')
    (outdir / 'feature_coverage_report.md').write_text('# Frozen level support\n\n' +
        '\n'.join(f'- {s["level"]} / {s["split"]}: {s["n_rows"]} rows, {s["n_models"]} models' for s in support) +
        '\n\nThese are ex-ante eligibility counts, not performance comparisons. Detailed-static access drives Llama exclusion; compact physics excludes MLA/hybrid and unresolved KV dtype.\n', encoding='utf-8')
    upstream = pd.read_parquet(resolve_source(ctx, manifest, 'upstream_master'))
    excluded = [{'field': name, 'reason': ('post-run target/runtime/diagnostic; never predictor' if name.startswith(('y_', 'diag_result_', 'diag_quality_')) else
                                         'not in frozen main predictor whitelist; metadata/provenance/extensive/supplementary only')}
                for name in upstream.columns if name not in seen]
    pd.DataFrame(excluded).to_csv(outdir / 'excluded_postrun_fields.csv', index=False, lineterminator='\n')
    (outdir / 'forbidden_feature_audit.md').write_text(
        '# Main predictor boundary\n\nAll six schemas pass validate_predictors. Metadata/targets never enter the whitelist. '
        'excluded_postrun_fields.csv also lists otherwise ex-ante fields excluded by scope; its reason column distinguishes them from runtime leakage. '
        'Task labels, model IDs, total requests/repeats/total tokens and old extensive physics are not main predictors.\n', encoding='utf-8')
    ctx.output_path('00_protocol/feature_hierarchy.md').write_text('# Frozen hierarchy\n\n' +
        '\n'.join(f'- {level}: {len(levels[level]["columns"])} predictors; eligibility={levels[level]["eligibility"]}' for level in LEVELS) +
        '\n\nNo global Primary. Full ordered schemas in feature_contract.json.\n', encoding='utf-8')
    return contract


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    result = freeze_contract(Context(root, root / 'step8'))
    print(json.dumps({'feature_count': len(result['features']), 'support': result['support'],
                      'contract_sha256': result['content_sha256']}, indent=2))
