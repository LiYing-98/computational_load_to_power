"""Synthetic standard inputs and explicit one-fault mutations for the acceptance tests."""
from .inventory import HERE, read


def cases(level):
    base = read(HERE/'examples'/f'{level}.json')
    valid = {
        'new_combination':base,
        'out_of_range':dict(base, x_hardware_gpu_model='Synthetic-9T', x_hardware_hbm_bandwidth_gbps=9000.),
        'unseen_category':dict(base, x_hardware_gpu_model='Synthetic-BX'),
        'missing_peak':dict(base, x_hardware_gpu_model='Synthetic-UnknownPeak',
                            x_hardware_precision_matched_peak_compute_tflops=None),
        'reversed_columns':dict(reversed(list(base.items()))),
        'no_tdp_clip':dict(base, x_hardware_gpu_model='Synthetic-LowRating',
                           x_hardware_rated_power_w=240., x_hardware_aggregate_rated_power_w=480.),
    }
    if level in ('L2','L3'):
        valid['unknown_attention'] = dict(base, x_model_attention_variant=None, x_p5_gqa_ratio=None,
                                           x_p5_gqa_ratio_applicable=None)
        valid['unknown_composition'] = dict(base, x_model_dense_layer_count=None, x_model_moe_layer_count=None,
                                            x_p5_transformer_composition_applicable=None,
                                            x_p5_dense_layer_fraction=None, x_p5_moe_layer_fraction=None)
        valid['hybrid_na'] = dict(base, diag_architecture_class='Mamba-Transformer Hybrid',
                                  x_model_attention_variant='hybrid', x_p5_gqa_ratio=0.,
                                  x_p5_gqa_ratio_applicable=0., x_model_dense_layer_count=0.,
                                  x_model_moe_layer_count=0., x_p5_transformer_composition_applicable=0.,
                                  x_p5_dense_layer_fraction=0., x_p5_moe_layer_fraction=0.)
    return valid


def faults(level):
    changes = {
        'invalid_bool':('x_hardware_num_gpus', True),
        'invalid_string':('x_hardware_num_gpus','2'),
        'zero_gpus':('x_hardware_num_gpus',0),
        'fractional':('x_hardware_num_gpus',1.5),
        'negative':('x_hardware_num_gpus',-1),
        'missing_count':('x_hardware_num_gpus',None),
        'infinity':('x_hardware_hbm_capacity_gb',float('inf')),
        'wrong_category_type':('x_hardware_gpu_model',55),
        'wrong_rated_total':('x_hardware_aggregate_rated_power_w',1.),
        'precision_mismatch':('x_p5_precision_bits',8),
        'wrong_weight':('x_p5_weight_bytes_total',10.),
        'leakage':('P_total',500.),
        'throughput':('actual_throughput',3.),
        'duration':('elapsed_s',2.),
        'energy':('energy_j',7.),
        'paper_row_id':('paper_row_id','forbidden'),
        'run_key':('run_key','forbidden'),
        'diag_model_id':('diag_model_id','forbidden'),
    }
    if level != 'L0':
        changes.update(missing_active=('x_model_benchmark_activated_params_billions',None),
                       wrong_ratio=('x_p5_active_param_ratio',1.5))
    if level in ('L0','L0A'):
        changes['extra_deployment'] = ('x_deployment_max_num_seqs',128)
    else:
        changes.update(invalid_dp=('x_deployment_data_parallel',3.),
                       wrong_partition=('x_p5_weight_bytes_per_model_parallel_gpu',8.),
                       wrong_concurrency=('x_p5_max_num_seqs_per_gpu',96.))
    if level in ('L2','L3','L4'):
        changes.update(wrong_gqa=('x_p5_gqa_ratio_applicable',0.),
                       moe_empty=('diag_architecture_class','MoE'),
                       wrong_composition=('x_p5_transformer_composition_applicable',0.),
                       inconsistent_layers=('x_model_moe_layer_count',1.),
                       missing_layer_count=('x_model_num_layers',None))
    if level in ('L3','L4'):
        changes.update(bad_mean=('x_workload_benchmark_input_tokens_mean',-1.),
                       missing_workload=('x_workload_benchmark_input_tokens_mean',None),
                       bad_moment=('x_workload_benchmark_input_tokens_second_moment',42.),
                       bad_quantile=('x_workload_benchmark_input_tokens_p95',400.))
    if level == 'L4':
        changes.update(missing_physics=('x_p5_kv_mean_request_bytes',None),
                       kv_mismatch=('x_p5_kv_max_request_bytes',100.),
                       invalid_mlp=('x_model_mlp_structure','unknown'),
                       wrong_prefill=('x_p5_prefill_projection_flop_per_request',11.),
                       wrong_decode=('x_p5_decode_one_token_flop_mean_context',100.))
    return changes
