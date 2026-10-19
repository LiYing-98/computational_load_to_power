"""Freeze original candidate values; validate every backend on synthetic data only."""
import importlib.metadata as metadata
import json
from pathlib import Path
import warnings
import argparse
import shutil
import numpy as np
import pandas as pd
from .context import Context
from .engine import ALGORITHMS, SEED, build_pipeline, fit_pipeline, fit_preprocessing_evidence, _backend_packages
from .sources import canonical_hash, resolve_source, sha256, write_json

FOLDERS = dict(zip(ALGORITHMS, ('dummy_mean', 'ridge', 'elastic_net', 'random_forest',
                               'extra_trees', 'hist_gradient_boosting', 'xgboost', 'catboost')))
CONTROLS = {
    'random_seed': SEED, 'pool_sampling_seed_original': 20261013, 'backend_threads': 1,
    'max_parallel_workers': 3, 'numeric_imputation': 'training-fold median; keep_empty_features; missing indicators',
    'numeric_allmissing': 'fold-local0 plus missing indicator; canonical unknown never rewritten',
    'categorical_imputation': 'training-fold most-frequent; all-empty retained0 placeholder cast to string only inside preprocessing',
    'onehot': 'dense float64, handle_unknown=ignore, fitted only on training fold',
    'Ridge': {'solver': 'svd'},
    'ElasticNet': {'max_iter': 200000, 'tol': 0.0001, 'selection': 'cyclic'},
    'RandomForest': {'criterion': 'absolute_error', 'n_jobs': 1},
    'ExtraTrees': {'criterion': 'absolute_error', 'n_jobs': 1},
    'HistGradientBoosting': {'loss': 'absolute_error', 'early_stopping': False},
    'XGBoost': {'objective': 'reg:absoluteerror', 'tree_method': 'hist', 'n_jobs': 1},
    'CatBoost': {'loss_function': 'MAE', 'thread_count': 1, 'allow_writing_files': False,
                 'verbose': False, 'sklearn_adapter': 'CatBoostCPU'},
    'selection_metric': 'pooled row-weighted restored-total-W MAE',
    'candidate_tie_order': ['mae_total_w', 'rmse_total_w', 'mae_model_equal_w', 'abs_bias_total_w', 'candidate_id'],
    'algorithm_target_tie_order': ['mae_total_w', 'rmse_total_w', 'mae_model_equal_w', 'abs_bias_total_w', 'algorithm', 'target_strategy'],
    'bootstrap': {'replicates': 2000, 'seed': SEED, 'cluster': 'model_id', 'interval': '95pct percentile'},
}


def validate_candidate_pools(pools):
    if set(pools) != set(ALGORITHMS):
        raise ValueError('missing/extra formal algorithm')
    for algorithm in ALGORITHMS:
        expected = 1 if algorithm == 'DummyMean' else 8
        if len(pools[algorithm]) != expected or len({canonical_hash(p) for p in pools[algorithm]}) != expected:
            raise ValueError(f'incomplete/duplicate frozen candidate budget: {algorithm}')
    if pools['DummyMean'] != [{}]:
        raise ValueError('Dummy baseline must remain unparameterized mean')


def versions():
    _backend_packages()
    import xgboost, catboost
    result = {name: metadata.version(name) for name in ('numpy', 'pandas', 'scikit-learn', 'scipy',
                                                       'pyarrow', 'joblib', 'threadpoolctl')}
    result.update(xgboost=xgboost.__version__, catboost=catboost.__version__)
    return result


def prepare_algorithms(ctx, correction_note=None):
    sources = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
    original = json.loads(resolve_source(ctx, sources, 'method_sampled_hyperparameter_candidates').read_text(encoding='utf-8-sig'))
    spaces = json.loads(resolve_source(ctx, sources, 'method_algorithm_search_spaces_phase5').read_text(encoding='utf-8-sig'))
    pools = original['algorithms']
    validate_candidate_pools(pools)
    write_json(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json'), original, immutable=True)
    write_json(ctx.output_path('00_protocol/estimator_controls.json'), CONTROLS, immutable=True)
    input_manifest = json.loads(ctx.output_path('01_data/06_manifests/input_manifest.json').read_text())
    for algorithm, folder in FOLDERS.items():
        base = ctx.output_path('04_algorithms/' + folder)
        base.mkdir(parents=True, exist_ok=True)
        write_json(base / 'candidate_pool.json', {'algorithm': algorithm, 'candidates': pools[algorithm],
                                                'sampling_seed': original['seed']}, immutable=True)
        write_json(base / 'search_space.json', spaces['algorithms'][algorithm], immutable=True)
        write_json(base / 'data_manifest.json', {'canonical_manifest': '01_data/06_manifests/input_manifest.json',
                                               'contract_sha256': input_manifest['contract_sha256'],
                                               'data_copied_here': False}, immutable=True)
        (base / 'model.py').write_text('"""Delegates to the shared fold-local pipeline; no local data copy."""\n'
            'from step8.scripts.engine import build_pipeline\n\n'
            'def build_model(parameters, level_spec, controls=None):\n'
            f'    return build_pipeline({algorithm!r}, parameters, level_spec, controls)\n', encoding='utf-8', newline='\n')
        (base / 'README.md').write_text(f'# {algorithm}\n\n'
            + ('Mean target baseline. Not eligible for per-level/comparator winner.\n' if algorithm == 'DummyMean' else
               'Independent algorithm within each level/target; eight frozen candidates, not a cross-algorithm inner search.\n')
            + '\nPredicts GPU-side steady-state aggregate power (or normalized perGPU target restored to totalW for selection). '
              'Does not claim node power or arbitrary-load extrapolation.\n', encoding='utf-8', newline='\n')
        (base / 'preprocessing.md').write_text('# Fold-local preprocessing\n\n'
            'Metadata excluded. Numeric median+missing indicators; empty numeric columns retained0 only inside the fold transformer. '
            + ('StandardScaler after imputation for this linear estimator. ' if algorithm in ('Ridge', 'ElasticNet') else 'No numeric scaling. ')
            + 'Categorical most-frequent imputation, empty-column placeholder cast to text, dense one-hot ignoring unseen categories. '
              'No validation/Confirmatory statistics used. Every fit emits actual train-row/matrix hash and fitted statistics/vocabularies.\n', encoding='utf-8', newline='\n')
        (base / 'training_protocol.md').write_text('# Fixed training protocol\n\n'
            'Independent5outer×3inner GroupKFold, group=concrete model_id. Every inner candidate compared by pooled restored-total-W MAE; '
            'ties RMSE/equal-modelMAE/absolute bias/candidateID. No hidden HGB early-stopping split. Backend threads1, parallel workers at most3. '
            'All original candidate parameters retained; no result-driven pool changes. Final grouped3fold tuning only after per-level/transition locks.\n', encoding='utf-8', newline='\n')
    # All fits below use a hand-authored synthetic table, never real Dev/Conf data.
    X = pd.DataFrame({'paper_row_id': [f'S{i:02}' for i in range(12)],
                      'run_key': [f'synthetic/{i}' for i in range(12)],
                      'diag_model_id': [f'synthetic-model-{i//2}' for i in range(12)],
                      'x_num': [float(i) if i % 3 else np.nan for i in range(12)],
                      'x_missing': [np.nan] * 12,
                      'x_category': ['a', None, 'b', 'a'] * 3})
    spec = {'columns': ['x_num', 'x_missing', 'x_category'],
            'numeric': ['x_num', 'x_missing'], 'categorical': ['x_category']}
    records = []
    for algorithm in ALGORITHMS:
        for candidate_id, parameters in enumerate(pools[algorithm]):
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter('always')
                pipe = build_pipeline(algorithm, parameters, spec, CONTROLS)
                fit_pipeline(pipe, X, np.arange(12, dtype=float) * 10 + 100)
                prediction = pipe.predict(X)
                if not np.isfinite(prediction).all():
                    raise ValueError('synthetic backend returned nonfinite predictions')
            records.append(dict(algorithm=algorithm, candidate_id=f'c{candidate_id:02}', status='PASS',
                                parameter_sha256=canonical_hash(parameters),
                                preprocessing_fit_sha256=fit_preprocessing_evidence(pipe, X.run_key.tolist())['fit_sha256'],
                                warnings=[type(w.message).__name__ + ': ' + str(w.message) for w in captured]))
        print(json.dumps({'synthetic_backend': algorithm, 'candidates_passed': len(pools[algorithm])}), flush=True)
    receipt = {'status': 'PASS', 'real_rows_used': 0, 'formal_training_started': False,
               'pool_sha256': canonical_hash(original), 'engine_sha256': sha256(Path(__file__).with_name('engine.py')),
               'controls_sha256': canonical_hash(CONTROLS), 'versions': versions(), 'candidates': records}
    smoke_path = ctx.output_path('04_algorithms/common/synthetic_backend_smoke.json')
    if correction_note is not None:
        if ctx.output_path('00_protocol/protocol_freeze.json').exists() or not ctx.output_path(correction_note).is_file():
            raise ValueError('prefit correction requires a saved note and must precede formal protocol freeze')
        previous = json.loads(smoke_path.read_text())
        if previous['pool_sha256'] != receipt['pool_sha256']:
            raise ValueError('this correction cannot alter candidate pools')
        old_sha = sha256(smoke_path)
        archived = ctx.output_path('reports/correction_notes/receipts/synthetic_smoke_' + old_sha + '.json')
        archived.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(smoke_path, archived)
        write_json(ctx.output_path('reports/correction_notes/catboost_thread_cap_regeneration.json'),
                   {'note': correction_note, 'preserved_old_receipt': archived.relative_to(ctx.work_root).as_posix(),
                    'old_sha256': old_sha, 'old_engine_sha256': previous['engine_sha256'],
                    'new_engine_sha256': receipt['engine_sha256'], 'all_57_synthetic_candidates_rerun': True,
                    'real_rows_used': 0}, immutable=True)
        write_json(smoke_path, receipt)
    else:
        write_json(smoke_path, receipt, immutable=True)
    write_json(ctx.output_path('12_reproducibility/modeling_package_versions.json'), receipt['versions'], immutable=True)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prefit-correction-note')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    receipt = prepare_algorithms(Context(root, root / 'step8'), args.prefit_correction_note)
    print(json.dumps({'synthetic_candidates_passed': len(receipt['candidates']),
                      'real_rows_used': 0, 'versions': receipt['versions']}, indent=2))
