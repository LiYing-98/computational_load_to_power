"""Pre-change tests of the original pipeline. No production wrapper imports."""
import io
from hashlib import sha256
import sys
import traceback
from pathlib import Path

import joblib
import pandas as pd
from threadpoolctl import threadpool_limits

from step8.scripts.engine import _backend_packages, fit_preprocessing_evidence
from step8.scripts.metrics import restore_total
from step8.scripts.sources import canonical_hash
from .inventory import HERE, ROOT, LEVELS, digest, read, save

SPECS = {
    'L0': ('XGBoost', 'G-perGPU', 10, 3),
    'L0A': ('CatBoost', 'G-perGPU', 13, 3),
    'L1': ('CatBoost', 'G-perGPU', 23, 3),
    'L2': ('RandomForest', 'G-perGPU', 40, 5),
    'L3': ('RandomForest', 'T-total', 51, 5),
    'L4': ('XGBoost', 'G-perGPU', 58, 5),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(level):
    pin = read(HERE/'pins.json')[level]
    role = 'Candidate_' + level
    lock_file = ROOT/'06_candidate_lock/candidate_lock_receipt.json'
    lock = read(lock_file)
    candidate_path = '06_candidate_lock/per_level_candidates.json'
    require(lock['status'] == 'PASS' and digest(ROOT/candidate_path) == lock['files'][candidate_path], 'lock')
    authority = read(ROOT/candidate_path)
    candidate, = [c for c in authority['candidates'] if c['candidate_name'] == role]
    registry = read(ROOT/'07_final_fit/final_fit_registry.json')
    reg_hash = registry.pop('content_sha256')
    require(canonical_hash(registry) == reg_hash and registry['lock_sha256'] == digest(lock_file), 'registry')
    require(registry['stage_sha256'] == authority['stage_sha256'], 'stage')
    binding, = [b for b in registry['bindings'] if b['role'] == role]
    fit, = [f for f in registry['fits'] if f['fit_id'] == binding['fit_id']]
    require(candidate['stage'] == 'main' and candidate['experiment_id'] ==
            binding['source_experiment_id'] == fit['source_experiment_id'], 'candidate')
    require(all(fit[k] == candidate[k] for k in ('level','algorithm','target_strategy','support_id')), 'target')
    require(fit['fit_id'] == pin['fit_id'] and fit['level'] == level, 'binding')
    folder = ROOT/'07_final_fit/unique_fits'/pin['fit_id']
    require(folder == ROOT/fit['relative_dir'], 'artifact path')
    final = read(ROOT/'07_final_fit/all_final_fits_receipt.json')
    require(final['status'] == 'PASS' and final['all_predeclared_fits_complete']
            and final['final_registry_sha256'] == reg_hash, 'all fits')
    result, = [r['audit'] for r in final['results'] if r['fit_id'] == pin['fit_id']]
    require(result['status'] == 'PASS' and result['fit_id'] == pin['fit_id'] and
            digest(folder/'completion_receipt.json') == result['completion_sha256'], 'fit audit')
    files = read(folder/'completion_receipt.json')['files']
    full = folder/'full_fit'
    require(digest(full/'completion_receipt.json') == files['full_fit/completion_receipt.json'], 'full fit')
    receipts = read(full/'completion_receipt.json')['files']
    for name in ('model_schema.json','preprocessing_fit.json','model_pipeline.joblib','training_manifest.json'):
        require(receipts[name] == files['full_fit/'+name] == digest(full/name), name)
    contract = ROOT/'02_feature_engineering/feature_contract.json'
    require(authority['contract_sha256'] == digest(contract), 'contract')
    spec = read(contract)['levels'][level]
    schema = read(full/'model_schema.json')
    require(schema['level'] == level and schema['feature_spec'] == spec == registry['feature_specs'][level], 'schema')
    require((fit['algorithm'],fit['target_strategy'],len(spec['numeric']),len(spec['categorical'])) ==
            SPECS[level], 'taskbook spec')
    meta = read(full/'training_manifest.json')
    require(meta['definition'] == fit and meta['parent']['final_registry_sha256'] == reg_hash
            and not meta['confirmatory_labels_used'], 'training authority')
    data = (full/'model_pipeline.joblib').read_bytes()
    require(sha256(data).hexdigest() == pin['sha256'] == meta['saved_pipeline_sha256'], 'joblib SHA')
    _backend_packages()
    pipeline = joblib.load(io.BytesIO(data))
    require(list(pipeline.named_steps) == ['select','preprocess','regressor'], 'pipeline stages')
    evidence = read(full/'preprocessing_fit.json')
    require(fit_preprocessing_evidence(pipeline, meta['training_run_keys']) == evidence, 'preprocessing evidence')
    transform = pipeline.named_steps['preprocess']
    require(list(transform.transformers_[0][2]) == spec['numeric']
            and list(transform.transformers_[1][2]) == spec['categorical']
            and evidence['feature_columns'] == spec['columns'], 'column order')
    numeric = transform.named_transformers_['numeric']
    category = transform.named_transformers_['categorical']
    require(numeric.named_steps['impute'].strategy == 'median'
            and numeric.named_steps['impute'].add_indicator
            and not evidence['numeric_scaler_fitted']
            and category.named_steps['impute'].strategy == 'most_frequent'
            and category.named_steps['strings'].func.__name__ == '_strings'
            and category.named_steps['onehot'].handle_unknown == 'ignore', 'preprocessor')
    regressor = pipeline.named_steps['regressor']
    backend = getattr(regressor,'model_',regressor)
    require(type(backend).__name__ == {'XGBoost':'XGBRegressor','CatBoost':'CatBoostRegressor',
            'RandomForest':'RandomForestRegressor'}[fit['algorithm']], 'regressor')
    n = len(transform.get_feature_names_out())
    require(n == regressor.n_features_in_, 'transformed dimension')
    return pipeline, dict(level=level,role=role,fit_id=pin['fit_id'],algorithm=fit['algorithm'],
                          target=fit['target_strategy'],path=fit['relative_dir']+'/full_fit/model_pipeline.joblib',
                          sha256=pin['sha256'],features=len(spec['columns']),transformed=n,
                          preprocess_sha256=receipts['preprocessing_fit.json'],estimator=type(backend).__name__,
                          indicators=evidence['numeric_missing_indicator_columns'],
                          categories=evidence['category_vocabulary'])


def probe(level):
    pipeline, info = verify(level)
    row = read(HERE/'examples'/f'{level}.json')
    tests = dict(new_combination=row, unseen_category=dict(row,x_hardware_gpu_model='Synthetic-BX'),
                 out_of_range=dict(row,x_hardware_gpu_model='Synthetic-9T',x_hardware_hbm_bandwidth_gbps=9000.),
                 invalid_bool=dict(row,x_hardware_num_gpus=True),
                 invalid_string=dict(row,x_hardware_num_gpus='2'),
                 wrong_rated_total=dict(row,x_hardware_aggregate_rated_power_w=1.),
                 zero_gpus=dict(row,x_hardware_num_gpus=0.), leakage=dict(row,P_total=500.))
    if 'x_deployment_data_parallel' in row:
        tests['invalid_dp'] = dict(row,x_deployment_data_parallel=3.)
    if 'x_p5_gqa_ratio_applicable' in row:
        tests['wrong_gqa'] = dict(row,x_p5_gqa_ratio_applicable=0.)
    if 'x_workload_benchmark_input_tokens_mean' in row:
        tests['bad_mean'] = dict(row,x_workload_benchmark_input_tokens_mean=-1.)
    if level == 'L4':
        tests['missing_physics'] = dict(row,x_p5_kv_mean_request_bytes=None)
    outcomes = {}
    for name, values in tests.items():
        frame = pd.DataFrame([values])
        try:
            native = pipeline.predict(frame)
            total = restore_total(native,frame.x_hardware_num_gpus,info['target'])
            outcomes[name] = dict(accepted=True,native=float(native[0]),total_w=float(total[0]))
        except (ValueError, TypeError) as error:
            outcomes[name] = dict(accepted=False,error=str(error))
    info['original_calls'] = outcomes
    info['decision'] = ('add input checks only; retain frozen pipeline and restore_total'
                        if outcomes['wrong_rated_total']['accepted'] else 'review')
    return info


if __name__ == '__main__':
    result = {}
    with threadpool_limits(limits=1):
        for level in LEVELS:
            try:
                result[level] = probe(level)
                print(level, result[level]['decision'], flush=True)
            except Exception:
                result[level] = {'error':traceback.format_exc()}
                print(level, result[level]['error'], flush=True)
    destination = HERE/'baseline/before.json' if len(sys.argv) == 1 else Path(sys.argv[1])
    if destination.exists() and len(sys.argv) == 1:
        raise SystemExit('Preserve the original baseline. Specify a different output file.')
    save(destination, result)
    sys.exit(int(any('error' in record for record in result.values())))
