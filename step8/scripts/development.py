"""Independent per-algorithm nested GroupCV with per-fit verified checkpoints."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import warnings
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .engine import build_pipeline, fit_pipeline, fit_preprocessing_evidence
from .metrics import metrics_from_predictions, restore_total
from .sources import canonical_hash, sha256, write_json
from .splits import group_folds, IDENTITY


def _keys(frame):
    return sorted(frame.run_key.tolist())


def _frame_hash(frame):
    return hashlib.sha256(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes()).hexdigest()


def _validate_prediction_keys(frame, keys):
    if len(frame) != len(keys) or frame.run_key.duplicated().any() or set(frame.run_key) != set(keys):
        raise ValueError('prediction membership incomplete/duplicated/extra')


def _rank(metrics, suffix):
    return (metrics['mae_total_w'], metrics['rmse_total_w'], metrics['mae_model_equal_w'],
            abs(metrics['bias_total_w']), suffix)


def select_candidate(predictions_by_id, parameter_pool, expected_validation_keys):
    expected = {f'c{i:02}' for i in range(len(parameter_pool))}
    if set(predictions_by_id) != expected:
        raise ValueError('incomplete independent-algorithm candidate pool')
    records = []
    for candidate_id in sorted(expected):
        frame = predictions_by_id[candidate_id]
        _validate_prediction_keys(frame, expected_validation_keys)
        metrics = metrics_from_predictions(frame)
        records.append(dict(candidate_id=candidate_id, **metrics))
    ranked = sorted(records, key=lambda row: _rank(row, row['candidate_id']))
    best = ranked[0]['candidate_id']
    tie = 'only_baseline_candidate'
    if len(ranked) > 1:
        left, right = _rank(ranked[0], best), _rank(ranked[1], ranked[1]['candidate_id'])
        names = ('mae_total_w', 'rmse_total_w', 'mae_model_equal_w', 'absolute_signed_bias', 'candidate_id')
        tie = next(name for name, a, b in zip(names, left, right) if a != b)
    for record in records:
        record['selected'] = record['candidate_id'] == best
        record['tie_break_reason'] = tie
        record['hyperparameters_json'] = json.dumps(parameter_pool[int(record['candidate_id'][1:])], sort_keys=True)
        record['undefined_reasons'] = json.dumps(record['undefined_reasons'], sort_keys=True)
    return best, records


def _check_checkpoint(directory, fingerprint):
    path = directory / 'completion_receipt.json'
    if not path.exists():
        return None
    receipt = json.loads(path.read_text(encoding='utf-8'))
    if receipt['fingerprint'] != fingerprint:
        raise ValueError(f'checkpoint fingerprint mismatch: {directory}')
    for name, digest in receipt['files'].items():
        target = directory / name
        if not target.resolve().is_relative_to(directory.resolve()):
            raise ValueError('checkpoint artifact path escapes directory')
        if not target.is_file() or sha256(target) != digest:
            raise ValueError(f'checkpoint artifact hash mismatch: {target}')
    if receipt.get('recursive_inventory'):
        actual = {p.relative_to(directory).as_posix() for p in directory.rglob('*')
                  if p.is_file() and p != path}
        if actual != set(receipt['files']):
            raise ValueError(f'checkpoint recursive inventory hash mismatch: {directory}')
    return receipt


def _seal(directory, fingerprint, names, recursive=False, **metadata):
    if recursive:
        names = sorted(p.relative_to(directory).as_posix() for p in directory.rglob('*')
                       if p.is_file() and p != directory / 'completion_receipt.json')
    receipt = dict(fingerprint=fingerprint, recursive_inventory=recursive,
                   files={name: sha256(directory / name) for name in names}, **metadata)
    write_json(directory / 'completion_receipt.json', receipt, immutable=True)
    return receipt


def _predictions(valid, prediction, definition, outer, candidate_id, parameters, inner=None):
    total = restore_total(prediction, valid.x_hardware_num_gpus.to_numpy(), definition['target_strategy'])
    frame = valid[IDENTITY].copy().reset_index(drop=True)
    frame['model_id'] = frame.diag_model_id
    frame['level'] = definition['level']
    frame['algorithm'] = definition['algorithm']
    frame['target_strategy'] = definition['target_strategy']
    frame['outer_fold'] = outer
    if inner is not None:
        frame['inner_fold'] = inner
    frame['num_gpus'] = valid.x_hardware_num_gpus.to_numpy(dtype=float)
    frame['y_true_total'] = valid.P_total.to_numpy(dtype=float)
    frame['y_pred_total'] = total
    frame['residual'] = frame.y_pred_total - frame.y_true_total
    frame['abs_error'] = frame.residual.abs()
    frame['y_true_per_gpu'] = frame.y_true_total / frame.num_gpus
    frame['y_pred_per_gpu'] = frame.y_pred_total / frame.num_gpus
    frame['selected_candidate_id'] = candidate_id
    frame['selected_hyperparameters_hash'] = canonical_hash(parameters)
    return frame


def _fit_checkpoint(directory, fingerprint, train, valid, spec, definition, parameters,
                    outer, candidate_id, inner, verify_only):
    cached = _check_checkpoint(directory, fingerprint)
    if cached is not None:
        return (pd.read_parquet(directory / 'prediction.parquet'),
                json.loads((directory / 'fit_report.json').read_text(encoding='utf-8')), 0)
    if verify_only:
        raise ValueError('verify-only cannot generate a missing fit checkpoint')
    if set(train.diag_model_id) & set(valid.diag_model_id):
        raise ValueError('inner/outer model-group overlap')
    directory.mkdir(parents=True, exist_ok=True)
    X_train, X_valid = (frame[IDENTITY + spec['columns']] for frame in (train, valid))
    y_train = train.P_total.to_numpy(dtype=float)
    if definition['target_strategy'] == 'G-perGPU':
        y_train = y_train / train.x_hardware_num_gpus.to_numpy(dtype=float)
    with (directory / 'fit_attempts.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps({'at_utc': datetime.now(timezone.utc).isoformat(), 'event': 'fit_started',
                              'fingerprint': fingerprint, 'algorithm': definition['algorithm']}) + '\n')
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter('always')
        pipe = build_pipeline(definition['algorithm'], parameters, spec)
        fit_pipeline(pipe, X_train, y_train)
        with threadpool_limits(limits=1):
            prediction = pipe.predict(X_valid)
    predictions = _predictions(valid, prediction, definition, outer, candidate_id, parameters, inner)
    metric = metrics_from_predictions(predictions)
    evidence = fit_preprocessing_evidence(pipe, train.run_key.tolist())
    write_json(directory / 'preprocessing_fit.json', evidence)
    report = dict(algorithm=definition['algorithm'], candidate_id=candidate_id,
                  hyperparameters=parameters, outer_fold=outer, inner_fold=inner,
                  train_models=sorted(train.diag_model_id.unique()),
                  validation_models=sorted(valid.diag_model_id.unique()),
                  train_run_keys_sha256=canonical_hash(_keys(train)),
                  validation_run_keys_sha256=canonical_hash(_keys(valid)),
                  n_train_rows=len(train), n_validation_rows=len(valid),
                  n_train_models=train.diag_model_id.nunique(), n_validation_models=valid.diag_model_id.nunique(),
                  metrics=metric, preprocessing_fit_sha256=evidence['fit_sha256'],
                  warnings=[type(w.message).__name__ + ': ' + str(w.message) for w in captured], failure=None)
    predictions.to_parquet(directory / 'prediction.parquet', index=False)
    write_json(directory / 'fit_report.json', report)
    _seal(directory, fingerprint, ['prediction.parquet', 'preprocessing_fit.json', 'fit_report.json'])
    return predictions, report, 1


def run_cell(ctx, definition, data, spec, pool, fingerprint, on_fit_complete=None, verify_only=False):
    data = data.sort_values('run_key').reset_index(drop=True)
    if data.run_key.duplicated().any() or data.diag_model_id.nunique() < 5:
        raise ValueError('invalid nestedCV input grain/groups')
    if definition.get('synthetic') and (not data.run_key.str.startswith('synthetic/').all()
                                       or not data.diag_model_id.str.startswith('synthetic-model-').all()):
        raise ValueError('synthetic bypass cannot consume real rows')
    root = ctx.output_path(definition['relative_dir'])
    outer_assignments = group_folds(data, 5)
    complete_fp = canonical_hash(dict(parent=fingerprint, definition=definition, data_sha256=_frame_hash(data),
                                      level_spec=spec, pool=pool, outer_folds_sha256=_frame_hash(outer_assignments)))
    existing = _check_checkpoint(root, complete_fp)
    if existing is not None:
        return dict(existing, new_fit_count=0)
    if verify_only:
        raise ValueError('verify-only cannot generate a missing experiment checkpoint')
    root.mkdir(parents=True, exist_ok=True)
    new_fits, outer_predictions, outer_metrics, choices = 0, [], [], []
    outer_assignments.to_csv(root / 'outer_fold_assignments.csv', index=False, lineterminator='\n')
    for outer in range(5):
        folder = root / f'outer_fold_{outer}'
        folder.mkdir(parents=True, exist_ok=True)
        test_keys = set(outer_assignments.loc[outer_assignments.fold.eq(outer), 'run_key'])
        train = data.loc[~data.run_key.isin(test_keys)].reset_index(drop=True)
        valid = data.loc[data.run_key.isin(test_keys)].reset_index(drop=True)
        outer_fp = canonical_hash([complete_fp, 'outer', outer])
        cached = _check_checkpoint(folder, outer_fp)
        if cached is not None:
            predictions = pd.read_parquet(folder / 'outer_test_predictions.parquet')
            choice = json.loads((folder / 'selected_candidate.json').read_text(encoding='utf-8'))
            metric = json.loads((folder / 'outer_metrics.json').read_text(encoding='utf-8'))
        else:
            inner_assignments = group_folds(train, 3)
            inner_assignments.to_csv(folder / 'inner_fold_assignments.csv', index=False, lineterminator='\n')
            candidate_predictions, inner_results = {}, []
            for index, parameters in enumerate(pool):
                candidate_id = f'c{index:02}'
                fragments = []
                for inner in range(3):
                    validation_keys = set(inner_assignments.loc[inner_assignments.fold.eq(inner), 'run_key'])
                    fit_rows = train.loc[~train.run_key.isin(validation_keys)].reset_index(drop=True)
                    validation_rows = train.loc[train.run_key.isin(validation_keys)].reset_index(drop=True)
                    leaf = folder / 'inner' / candidate_id / f'fold_{inner}'
                    leaf_fp = canonical_hash([outer_fp, candidate_id, parameters, inner,
                                              canonical_hash(_keys(fit_rows)), canonical_hash(_keys(validation_rows))])
                    piece, report, fitted = _fit_checkpoint(leaf, leaf_fp, fit_rows, validation_rows, spec,
                                                            definition, parameters, outer, candidate_id, inner, verify_only)
                    new_fits += fitted
                    fragments.append(piece)
                    row = dict(candidate_id=candidate_id, hyperparameters=json.dumps(parameters, sort_keys=True),
                               inner_fold=inner, outer_fold=outer, algorithm=definition['algorithm'],
                               inner_train_models=json.dumps(report['train_models']),
                               inner_validation_models=json.dumps(report['validation_models']),
                               n_train_rows=report['n_train_rows'], n_validation_rows=report['n_validation_rows'],
                               n_train_models=report['n_train_models'], n_validation_models=report['n_validation_models'],
                               restored_total_mae=report['metrics']['mae_total_w'], rmse=report['metrics']['rmse_total_w'],
                               per_gpu_mae=report['metrics']['mae_per_gpu_w'],
                               preprocessing_fit_hash=report['preprocessing_fit_sha256'],
                               warnings=json.dumps(report['warnings']), failure=report['failure'])
                    inner_results.append(row)
                    if fitted and on_fit_complete:
                        on_fit_complete(dict(experiment_id=definition['experiment_id'], phase='inner',
                                             outer_fold=outer, inner_fold=inner, candidate_id=candidate_id))
                candidate_predictions[candidate_id] = pd.concat(fragments, ignore_index=True)
            selected, summary = select_candidate(candidate_predictions, pool, train.run_key.tolist())
            index = int(selected[1:])
            choice = dict(candidate_id=selected, hyperparameters=pool[index],
                          selected_hyperparameters_hash=canonical_hash(pool[index]),
                          tie_break_reason=next(row['tie_break_reason'] for row in summary if row['selected']))
            pd.DataFrame(inner_results).to_csv(folder / 'inner_cv_results.csv', index=False, lineterminator='\n')
            pd.DataFrame(summary).to_csv(folder / 'candidate_summary.csv', index=False, lineterminator='\n')
            write_json(folder / 'selected_candidate.json', choice)
            pd.DataFrame({'model_id': sorted(train.diag_model_id.unique())}).to_csv(folder / 'outer_train_models.csv', index=False)
            pd.DataFrame({'model_id': sorted(valid.diag_model_id.unique())}).to_csv(folder / 'outer_test_models.csv', index=False)
            predictions, report, fitted = _fit_checkpoint(folder / 'outer_fit', canonical_hash([outer_fp, selected]),
                                                          train, valid, spec, definition, pool[index], outer, selected, None, verify_only)
            new_fits += fitted
            predictions.to_parquet(folder / 'outer_test_predictions.parquet', index=False)
            metric = report['metrics']
            write_json(folder / 'outer_metrics.json', metric)
            _seal(folder, outer_fp, ['inner_fold_assignments.csv', 'inner_cv_results.csv', 'candidate_summary.csv',
                                    'selected_candidate.json', 'outer_train_models.csv', 'outer_test_models.csv',
                                    'outer_test_predictions.parquet', 'outer_metrics.json'], recursive=True)
            if fitted and on_fit_complete:
                on_fit_complete(dict(experiment_id=definition['experiment_id'], phase='outer',
                                     outer_fold=outer, candidate_id=selected))
        _validate_prediction_keys(predictions, valid.run_key.tolist())
        outer_predictions.append(predictions)
        outer_metrics.append(dict(outer_fold=outer, **{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in metric.items()}))
        choices.append(dict(outer_fold=outer, candidate_id=choice['candidate_id'],
                            hyperparameters=json.dumps(choice['hyperparameters'], sort_keys=True),
                            selected_hyperparameters_hash=choice['selected_hyperparameters_hash'],
                            tie_break_reason=choice['tie_break_reason']))
    combined = pd.concat(outer_predictions, ignore_index=True).sort_values('paper_row_id').reset_index(drop=True)
    _validate_prediction_keys(combined, data.run_key.tolist())
    if combined.groupby('model_id').outer_fold.nunique().max() != 1:
        raise ValueError('OOF model appears in multiple outer folds')
    combined.to_parquet(root / 'oof_predictions.parquet', index=False)
    write_json(root / 'overall_metrics.json', metrics_from_predictions(combined))
    pd.DataFrame(outer_metrics).to_csv(root / 'outer_fold_metrics.csv', index=False, lineterminator='\n')
    pd.DataFrame(choices).to_csv(root / 'selected_candidates_by_outer_fold.csv', index=False, lineterminator='\n')
    write_json(root / 'experiment_manifest.json', dict(definition=definition, parent_fingerprint=fingerprint,
                                                      fingerprint=complete_fp, n_rows=len(data),
                                                      n_models=data.diag_model_id.nunique(), pool_size=len(pool),
                                                      outer_folds=5, inner_folds=3, predictor_columns=spec['columns']))
    receipt = _seal(root, complete_fp, ['outer_fold_assignments.csv', 'oof_predictions.parquet', 'overall_metrics.json',
                                       'outer_fold_metrics.csv', 'selected_candidates_by_outer_fold.csv', 'experiment_manifest.json'],
                    recursive=True, experiment_id=definition['experiment_id'],
                    n_rows=len(data), n_models=data.diag_model_id.nunique())
    return dict(receipt, new_fit_count=new_fits)
