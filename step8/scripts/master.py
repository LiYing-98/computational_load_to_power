"""Reconstruct canonical rows from registered upstream sources, not old results."""
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import re
from .context import Context
from .features import derive_static, compact_physics, divide, number, PHYSICS_COLUMNS
from .sources import (resolve_source, verify_sources, verify_evidence, sha256,
                      canonical_hash, write_json)
from .splits import assign_split, HELDOUT


def checked_join(left, right, key):
    if right[key].isna().any() or right[key].duplicated().any():
        raise ValueError(f'nonunique/missing right-hand join key: {key}')
    result = left.merge(right, on=key, how='left', validate='many_to_one', indicator=True)
    if len(result) != len(left) or not result['_merge'].eq('both').all():
        raise ValueError(f'join lost or duplicated runs: {key}')
    return result.drop(columns='_merge')


def resolve_kv_bytes(deployment, model_config):
    mapping = {'bfloat16': 2, 'float16': 2, 'half': 2, 'float32': 4,
               'fp8': 1, 'fp8_e4m3': 1, 'fp8_e5m2': 1}
    cache = deployment.get('kv-cache-dtype', 'auto')
    if cache != 'auto':
        return mapping.get(cache)
    dtype = deployment.get('dtype', 'auto')
    if dtype == 'auto':
        dtype = model_config.get('torch_dtype') or model_config.get('text_config', {}).get('torch_dtype')
        # Float32-to-FP16 auto conversions are deliberately not inferred here.
        if dtype not in ('bfloat16', 'float16'):
            return None
    return mapping.get(dtype)


def parse_deployment_dtype(text):
    """Only consume two top-level simple scalar keys, not a generic YAML parser.

    Frozen configs contain nested/quoted compilation values irrelevant to dtype.
    Refuse duplicates or complex dtype syntax instead of guessing its meaning.
    """
    result = {}
    for line in text.splitlines():
        match = re.match(r'^(dtype|kv-cache-dtype):\s*(.*?)\s*$', line)
        if not match:
            continue
        key, value = match.groups()
        value = value.split('#', 1)[0].strip()
        if value[:1] in ('"', "'") and value[-1:] == value[:1]:
            value = value[1:-1]
        if key in result or not re.fullmatch(r'[A-Za-z0-9_]+', value):
            raise ValueError('ambiguous or complex deployment dtype scalar')
        result[key] = value
    return result


def build_master(ctx):
    sources = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
    evidence = json.loads(ctx.output_path('01_data/06_manifests/method_evidence_manifest.json').read_text())
    verify_sources(ctx, sources)
    verify_evidence(ctx, evidence)
    upstream = pd.read_parquet(resolve_source(ctx, sources, 'upstream_master'))
    assignment = assign_split(upstream, HELDOUT)
    frozen_split = pd.read_csv(ctx.output_path('03_splits/development_confirmatory_split.csv'))
    pd.testing.assert_frame_equal(assignment, frozen_split)
    base_columns = ['run_key', 'diag_model_id', 'x_protocol_task', 'x_protocol_seed',
                    'x_protocol_num_request_repeats', 'x_hardware_gpu_model', 'x_hardware_num_gpus',
                    'x_model_benchmark_architecture', 'x_model_benchmark_total_params_billions',
                    'x_model_benchmark_activated_params_billions', 'x_model_benchmark_weight_precision',
                    'x_deployment_max_num_seqs', 'x_deployment_tensor_parallel',
                    'x_deployment_data_parallel', 'x_deployment_expert_parallel',
                    'diag_model_family', 'diag_quality_is_stable', 'prov_results_path',
                    'y_gpu_avg_power_watts']
    master = checked_join(assignment.drop(columns='x_protocol_task'), upstream[base_columns], 'run_key')
    # The identity from the fixed assignment must equal the original row identity.
    if not master.diag_model_id_x.equals(master.diag_model_id_y):
        raise ValueError('run/model identity mismatch')
    master = master.drop(columns='diag_model_id_y').rename(columns={'diag_model_id_x': 'diag_model_id',
                                                                  'y_gpu_avg_power_watts': 'P_total'})
    architecture = pd.read_parquet(resolve_source(ctx, sources, 'architecture'))
    architecture = architecture.rename(columns={c: ('diag_model_id' if c == 'model_id' else
                                                   ('prov_config_' + c if c in ('config_status', 'config_revision', 'config_sha256', 'resolved_config_status', 'restricted_feature_reason') else 'x_model_' + c))
                                               for c in architecture.columns})
    # Drop duplicate benchmark summaries: original run benchmark fields control size/precision.
    master = checked_join(master, architecture, 'diag_model_id')
    planned = pd.read_parquet(resolve_source(ctx, sources, 'planned_features'))
    planned_names = ['max_output_tokens', 'planned_base_request_count', 'planned_request_count',
                     'planned_sum_input_tokens_squared', 'planned_input_tokens_mean',
                     'planned_input_tokens_p50', 'planned_input_tokens_p90', 'planned_input_tokens_p95',
                     'planned_input_tokens_min', 'planned_input_tokens_max', 'planned_input_tokens_std',
                     'tokenization_status', 'base_input_lengths_sha256', 'prompt_length_semantics',
                     'tokenizer_revision', 'request_list_sha256', 'benchmark_commit']
    rename = {'max_output_tokens': 'x_workload_max_output_tokens'}
    rename.update({name: name.replace('planned_', 'x_workload_benchmark_', 1)
                   for name in planned_names if name.startswith('planned_')})
    rename.update({name: 'prov_planned_' + name for name in planned_names if name not in rename})
    master = checked_join(master, planned[['run_key'] + planned_names].rename(columns=rename), 'run_key')
    master['x_workload_benchmark_input_tokens_second_moment'] = (
        master.x_workload_benchmark_sum_input_tokens_squared / master.x_workload_benchmark_request_count)
    master['x_workload_benchmark_input_tokens_rms'] = np.sqrt(master.x_workload_benchmark_input_tokens_second_moment)
    master['x_workload_benchmark_input_tokens_cv'] = (
        master.x_workload_benchmark_input_tokens_std / master.x_workload_benchmark_input_tokens_mean)
    hardware = json.loads(resolve_source(ctx, sources, 'gpu_specs').read_text(encoding='utf-8-sig'))['profiles']
    configs = {item['model_id']: json.loads(resolve_source(ctx, sources, item['id']).read_text(encoding='utf-8-sig'))
               for item in sources['sources'] if item['id'].startswith('config_')}
    deployment = {}
    for entry in evidence['sources']:
        if entry['role'] == 'static_deployment':
            deployment[(entry['task'], entry['model_id'], entry['gpu_model'])] = (
                parse_deployment_dtype(ctx.output_path(entry['snapshot_path']).read_text(encoding='utf-8')),
                entry['sha256'])
    rows = []
    for raw in master.to_dict('records'):
        row = dict(raw)
        row['diag_architecture_class'] = row['x_model_benchmark_architecture']
        bits = {'bfloat16': 16, 'fp8': 8, 'mxfp4': 4}.get(row['x_model_benchmark_weight_precision'])
        if bits is None:
            raise ValueError('unknown benchmark weight precision')
        profile = hardware.get(row['x_hardware_gpu_model'])
        if profile is None:
            raise ValueError('unregistered GPU profile')
        for key in ('rated_power_w', 'hbm_capacity_gb', 'hbm_bandwidth_gbps', 'interconnect_bandwidth_gbps'):
            row['x_hardware_' + key] = profile[key]
        row['prov_hardware_source_status'] = profile['hardware_source_status']
        row['prov_hardware_profile_id'] = profile['gpu_profile_id']
        row['x_hardware_precision_matched_peak_compute_tflops'] = profile.get(
            f'peak_compute_{ {16: "bf16", 8: "fp8", 4: "fp4"}[bits]}_dense_tflops', float('nan'))
        row['x_p5_precision_bits'] = float(bits)
        row['x_p5_weight_bytes_total'] = row['x_model_benchmark_total_params_billions'] * 1e9 * bits / 8
        row['x_p5_active_weight_bytes_total'] = row['x_model_benchmark_activated_params_billions'] * 1e9 * bits / 8
        row['x_p5_active_param_ratio'] = divide(row['x_model_benchmark_activated_params_billions'], row['x_model_benchmark_total_params_billions'])
        n, dp = number(row['x_hardware_num_gpus']), number(row['x_deployment_data_parallel'])
        if n <= 0 or dp <= 0 or n != int(n) or dp != int(dp) or n % dp:
            raise ValueError('invalid static GPU/DP deployment')
        mp = n / dp
        row['x_p5_model_parallel_gpus_per_replica'] = mp
        row['x_p5_max_num_seqs_per_gpu'] = row['x_deployment_max_num_seqs'] / n
        row['x_hardware_aggregate_rated_power_w'] = profile['rated_power_w'] * n
        row['x_p5_weight_bytes_per_model_parallel_gpu'] = row['x_p5_weight_bytes_total'] / mp
        row['x_p5_active_weight_bytes_per_model_parallel_gpu'] = row['x_p5_active_weight_bytes_total'] / mp
        row['x_p5_weight_hbm_ratio'] = row['x_p5_weight_bytes_per_model_parallel_gpu'] / (profile['hbm_capacity_gb'] * 1e9)
        row['x_p5_active_weight_hbm_ratio'] = row['x_p5_active_weight_bytes_per_model_parallel_gpu'] / (profile['hbm_capacity_gb'] * 1e9)
        row.update(derive_static(row))
        if row.get('x_model_model_type') == 'nemotron_h':
            # N/A encodings for the pure-Transformer count concept, never raw claims.
            row['x_model_dense_layer_count'] = 0.
            row['x_model_moe_layer_count'] = 0.
        deploy, deploy_hash = deployment[(row['x_protocol_task'], row['diag_model_id'], row['x_hardware_gpu_model'])]
        row['prov_deployment_config_sha256'] = deploy_hash
        row['prov_kv_bytes_per_element'] = resolve_kv_bytes(deploy, configs.get(row['diag_model_id'], {}))
        model_type = row.get('x_model_model_type')
        shared_absent = model_type == 'qwen3_moe'  # architecture implementation, not GQA/absent config
        row['prov_compact_shared_absence_basis'] = ('transformers4571_modeling_qwen3_moe' if shared_absent else 'not_asserted')
        row.update(compact_physics(row, row['prov_kv_bytes_per_element'], shared_absent))
        rows.append(row)
    master = pd.DataFrame(rows).sort_values('paper_row_id').reset_index(drop=True)
    # Eligibility is based only on static/workload completeness, never target.
    master['eligible_L0'] = True
    master['eligible_L0A'] = master.x_model_benchmark_activated_params_billions.notna()
    master['eligible_L1'] = master.eligible_L0A
    master['eligible_L2'] = (master.eligible_L1 & master.prov_config_config_status.eq('available') & master.x_model_num_layers.notna())
    master['eligible_L3'] = master.eligible_L2 & master.prov_planned_tokenization_status.eq('available')
    master['eligible_L4'] = master.eligible_L3 & master[list(PHYSICS_COLUMNS)].notna().all(axis=1)
    if master.run_key.duplicated().any() or len(master) != 565 or master.diag_model_id.nunique() != 27:
        raise ValueError('canonical master grain mismatch')
    outpath = ctx.output_path('01_data/02_master/paper_master_all_features.parquet')
    outpath.parent.mkdir(parents=True, exist_ok=True)
    receipt_path = ctx.output_path('02_feature_engineering/master_build_receipt.json')
    code_hash = canonical_hash({name: sha256(Path(__file__).with_name(name)) for name in ('master.py', 'features.py')})
    dependencies = {'source': sources['content_sha256'], 'evidence': evidence['content_sha256'], 'code': code_hash,
                    'split': sha256(ctx.output_path('03_splits/development_confirmatory_split.csv'))}
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt['dependencies'] != dependencies or sha256(outpath) != receipt['master_sha256']:
            raise ValueError('master checkpoint changed; correction/amendment required')
        pd.testing.assert_frame_equal(pd.read_parquet(outpath), master)
        return master
    master.to_parquet(outpath, index=False)
    write_json(receipt_path, {'status': 'BUILT_NOT_CONTRACT_FROZEN', 'dependencies': dependencies,
                             'master_sha256': sha256(outpath), 'rows': 565, 'models': 27,
                             'formal_training_started': False}, immutable=True)
    return master


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    table = build_master(Context(root, root / 'step8'))
    print(json.dumps({'rows': len(table), 'models': table.diag_model_id.nunique(),
                      'support': {level: {'rows': int(table[f'eligible_{level}'].sum()),
                                         'models': int(table.loc[table[f'eligible_{level}'], 'diag_model_id'].nunique())}
                                  for level in ('L0', 'L0A', 'L1', 'L2', 'L3', 'L4')}}, indent=2))
