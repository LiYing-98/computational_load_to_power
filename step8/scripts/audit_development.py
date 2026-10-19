"""Independent scalar metric/fold/preprocessing audit; never fits a model."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import numpy as np
import pandas as pd
from .sources import canonical_hash, sha256, write_json
from .splits import IDENTITY


def independent_metrics(frame):
    if frame.empty:
        raise ValueError('empty predictions')
    rows = frame[['model_id', 'y_true_total', 'y_pred_total', 'num_gpus']].to_dict('records')
    errors, counts, ys, ps, by_model = [], [], [], [], {}
    for row in rows:
        y, p, n = (float(row[key]) for key in ('y_true_total', 'y_pred_total', 'num_gpus'))
        if not all(math.isfinite(v) for v in (y, p, n)) or n < 1 or n != int(n):
            raise ValueError('invalid prediction values')
        e = p-y
        ys.append(y); ps.append(p); counts.append(n); errors.append(e)
        by_model.setdefault(row['model_id'], []).append((abs(e), abs(e/n)))
    mean = lambda values: math.fsum(values) / len(values)
    absolute = [abs(e) for e in errors]
    per = [e/n for e, n in zip(errors, counts)]
    ybar, pbar = mean(ys), mean(ps)
    ss = math.fsum((y-ybar)**2 for y in ys)
    undefined = {}
    if ss == 0 or len(ys) < 2:
        r2 = slope = intercept = None
        for key in ('r2_total', 'calibration_slope', 'calibration_intercept'):
            undefined[key] = 'constant observed target or fewer than two rows'
    else:
        r2 = 1 - math.fsum(e*e for e in errors) / ss
        slope = math.fsum((y-ybar)*(p-pbar) for y, p in zip(ys, ps)) / ss
        intercept = pbar - slope*ybar
    if any(y == 0 for y in ys):
        mdape = None
        undefined['mdape_pct'] = 'at least one observed target is zero; no selective row removal'
    else:
        mdape = statistics.median([e/abs(y)*100 for e, y in zip(absolute, ys)])
    return dict(n_rows=len(rows), n_models=len(by_model), mae_total_w=mean(absolute),
                rmse_total_w=math.sqrt(mean([e*e for e in errors])), r2_total=r2, mdape_pct=mdape,
                smape_pct=mean([200*abs(p-y)/(abs(y)+abs(p)) if abs(y)+abs(p) else 0 for y,p in zip(ys,ps)]),
                bias_total_w=mean(errors), calibration_slope=slope, calibration_intercept=intercept,
                mae_model_equal_w=mean([mean([v[0] for v in values]) for values in by_model.values()]),
                mae_per_gpu_w=mean([abs(e) for e in per]), rmse_per_gpu_w=math.sqrt(mean([e*e for e in per])),
                bias_per_gpu_w=mean(per),
                mae_per_gpu_model_equal_w=mean([mean([v[1] for v in values]) for values in by_model.values()]),
                negative_prediction_count=sum(p < 0 for p in ps), undefined_reasons=undefined)


def assert_metrics(saved, actual):
    if set(saved) != set(actual):
        raise ValueError('metric schema incomplete/extra')
    for key, value in actual.items():
        other = saved[key]
        if value is None or isinstance(value, dict):
            if other != value:
                raise ValueError(f'undefined metric mismatch: {key}')
        elif not math.isclose(float(other), float(value), rel_tol=1e-9, abs_tol=1e-8):
            raise ValueError(f'independent metric mismatch: {key}')


def audit_inventory(root):
    path = root / 'completion_receipt.json'
    if not path.exists():
        raise ValueError('experiment/fit incomplete')
    receipt = json.loads(path.read_text(encoding='utf-8'))
    for name, digest in receipt['files'].items():
        item = (root / name).resolve()
        if not item.is_relative_to(root.resolve()) or not item.is_file() or sha256(item) != digest:
            raise ValueError(f'artifact hash mismatch: {name}')
    if receipt.get('recursive_inventory'):
        actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p != path}
        if set(receipt['files']) != actual:
            raise ValueError('extra/missing experiment artifact')
    return receipt


def audit_preprocessing(evidence, train, spec, algorithm):
    if evidence['training_run_keys'] != sorted(train.run_key.tolist()):
        raise ValueError('preprocessor actual fit membership mismatch')
    if evidence['training_row_keys_sha256'] != canonical_hash(sorted(train.run_key.tolist())):
        raise ValueError('preprocessor fit-key hash mismatch')
    expected = hashlib.sha256(pd.util.hash_pandas_object(train[IDENTITY + spec['columns']], index=False).to_numpy().tobytes()).hexdigest()
    if evidence['actual_fit_X_sha256'] != expected or evidence['feature_columns'] != spec['columns']:
        raise ValueError('preprocessor fit X/schema mismatch')
    numeric = train[spec['numeric']].to_numpy(dtype=float)
    stats = [statistics.median([v for v in column if not math.isnan(v)]) if np.isfinite(column).any() else 0.
             for column in numeric.T]
    np.testing.assert_allclose(evidence['numeric_statistics'], stats, rtol=1e-12, atol=1e-12)
    indicators = np.flatnonzero(np.isnan(numeric).any(axis=0)).tolist()
    if evidence['numeric_missing_indicator_columns'] != indicators:
        raise ValueError('preprocessing missing indicator mismatch')
    imputed = np.where(np.isnan(numeric), np.asarray(stats), numeric)
    if algorithm in ('Ridge', 'ElasticNet'):
        transformed = np.column_stack([imputed, np.isnan(numeric[:, indicators]).astype(float)]) if indicators else imputed
        np.testing.assert_allclose(evidence['numeric_scaler_mean'], transformed.mean(axis=0), rtol=1e-10, atol=1e-10)
        scale = transformed.std(axis=0)
        # sklearn treats numerically constant dimensions as scale1 (roundoff guard).
        bound = len(train)*np.finfo(float).eps*transformed.var(axis=0) + (len(train)*transformed.mean(axis=0)*np.finfo(float).eps)**2
        scale[transformed.var(axis=0) <= bound] = 1.
        np.testing.assert_allclose(evidence['numeric_scaler_scale'], scale, rtol=1e-8, atol=1e-10)
    if evidence['numeric_scaler_fitted'] != (algorithm in ('Ridge', 'ElasticNet')):
        raise ValueError('linear-only scaling mismatch')
    vocab, categorical_stats = [], []
    for name in spec['categorical']:
        values = train[name].dropna().astype(str).tolist()
        counts = Counter(values)
        chosen = sorted(counts, key=lambda value: (-counts[value], value))[0] if counts else '0'
        categorical_stats.append(chosen)
        vocab.append(sorted(set(values + ([chosen] if train[name].isna().any() else []))))
    if evidence['categorical_imputation_statistics'] != categorical_stats or evidence['category_vocabulary'] != vocab:
        raise ValueError('categorical fit statistics/vocabulary mismatch')
    if evidence['fit_sha256'] != canonical_hash({k: v for k, v in evidence.items() if k != 'fit_sha256'}):
        raise ValueError('preprocessor evidence self hash mismatch')


def _predictions(path, valid, definition, outer, candidate_id, parameters, inner=None):
    predictions = pd.read_parquet(path)
    required = IDENTITY + ['model_id', 'level', 'algorithm', 'target_strategy', 'outer_fold', 'y_true_total',
                          'y_pred_total', 'residual', 'abs_error', 'num_gpus', 'y_true_per_gpu', 'y_pred_per_gpu',
                          'selected_candidate_id', 'selected_hyperparameters_hash']
    if not set(required).issubset(predictions) or predictions.run_key.duplicated().any():
        raise ValueError('prediction schema/duplicates mismatch')
    predictions = predictions.sort_values('run_key').reset_index(drop=True)
    truth = valid.sort_values('run_key').reset_index(drop=True)
    if not predictions[IDENTITY].astype('string').equals(truth[IDENTITY].astype('string')):
        raise ValueError('OOF/inner prediction identity mismatch')
    for column, expected in [('model_id', predictions.diag_model_id), ('level', definition['level']),
                             ('algorithm', definition['algorithm']), ('target_strategy', definition['target_strategy']),
                             ('outer_fold', outer), ('selected_candidate_id', candidate_id),
                             ('selected_hyperparameters_hash', canonical_hash(parameters))]:
        if not predictions[column].eq(expected).all():
            raise ValueError(f'prediction provenance mismatch: {column}')
    if inner is not None and not predictions.inner_fold.eq(inner).all():
        raise ValueError('inner prediction fold mismatch')
    for column, expected in [('y_true_total', truth.P_total), ('num_gpus', truth.x_hardware_num_gpus),
                             ('residual', predictions.y_pred_total-predictions.y_true_total),
                             ('abs_error', abs(predictions.y_pred_total-predictions.y_true_total)),
                             ('y_true_per_gpu', predictions.y_true_total/predictions.num_gpus),
                             ('y_pred_per_gpu', predictions.y_pred_total/predictions.num_gpus)]:
        np.testing.assert_allclose(predictions[column], expected, rtol=1e-12, atol=1e-12)
    return predictions


def audit_cell(ctx, definition, data, spec, pool, expected_outer=None, expected_inner=None):
    root = ctx.output_path(definition['relative_dir'])
    receipt = audit_inventory(root)
    outer = pd.read_csv(root / 'outer_fold_assignments.csv')
    if expected_outer is not None:
        pd.testing.assert_frame_equal(outer, expected_outer, check_dtype=False)
    if set(outer.run_key) != set(data.run_key) or len(outer) != len(data) or set(outer.fold) != set(range(5)):
        raise ValueError('outer membership/coverage mismatch')
    if outer.groupby('diag_model_id').fold.nunique().max() != 1:
        raise ValueError('outer model leakage')
    fits, outer_predictions = 0, []
    for fold in range(5):
        folder = root / f'outer_fold_{fold}'
        audit_inventory(folder)
        valid_keys = set(outer.loc[outer.fold.eq(fold), 'run_key'])
        train = data.loc[~data.run_key.isin(valid_keys)].sort_values('run_key').reset_index(drop=True)
        valid = data.loc[data.run_key.isin(valid_keys)].sort_values('run_key').reset_index(drop=True)
        inner = pd.read_csv(folder / 'inner_fold_assignments.csv')
        if expected_inner is not None:
            pd.testing.assert_frame_equal(inner, expected_inner[fold], check_dtype=False)
        if (set(inner.run_key) != set(train.run_key) or len(inner) != len(train) or
                inner.run_key.duplicated().any() or inner.groupby('diag_model_id').fold.nunique().max() != 1 or
                set(inner.fold) != set(range(3)) or set(train.diag_model_id) & set(valid.diag_model_id)):
            raise ValueError('inner/outer group leakage or membership mismatch')
        summary, candidate_metrics = pd.read_csv(folder / 'candidate_summary.csv'), {}
        inner_table = pd.read_csv(folder / 'inner_cv_results.csv')
        if len(inner_table) != len(pool)*3 or len(summary) != len(pool):
            raise ValueError('incomplete independent candidate budget')
        for i, parameters in enumerate(pool):
            cid, pieces = f'c{i:02}', []
            for inner_fold in range(3):
                keys = set(inner.loc[inner.fold.eq(inner_fold), 'run_key'])
                fit_rows = train.loc[~train.run_key.isin(keys)].reset_index(drop=True)
                val_rows = train.loc[train.run_key.isin(keys)].reset_index(drop=True)
                leaf = folder / 'inner' / cid / f'fold_{inner_fold}'
                audit_inventory(leaf)
                predictions = _predictions(leaf / 'prediction.parquet', val_rows, definition, fold, cid, parameters, inner_fold)
                report = json.loads((leaf / 'fit_report.json').read_text(encoding='utf-8'))
                actual = independent_metrics(predictions)
                assert_metrics(report['metrics'], actual)
                _audit_fit_report(report, fit_rows, val_rows, cid, parameters)
                evidence = json.loads((leaf / 'preprocessing_fit.json').read_text(encoding='utf-8'))
                audit_preprocessing(evidence, fit_rows, spec, definition['algorithm'])
                if report['preprocessing_fit_sha256'] != evidence['fit_sha256']:
                    raise ValueError('fit report/preprocessor hash mismatch')
                table_row = inner_table.loc[inner_table.candidate_id.eq(cid) & inner_table.inner_fold.eq(inner_fold)]
                if len(table_row) != 1 or not math.isclose(table_row.iloc[0].restored_total_mae, actual['mae_total_w'], rel_tol=1e-9):
                    raise ValueError('inner table inconsistent with predictions')
                pieces.append(predictions); fits += 1
            pooled = pd.concat(pieces, ignore_index=True)
            if len(pooled) != len(train) or pooled.run_key.nunique() != len(train):
                raise ValueError('inner pooled predictions not once per outer-train row')
            candidate_metrics[cid] = independent_metrics(pooled)
            row = summary.loc[summary.candidate_id.eq(cid)]
            if len(row) != 1 or json.loads(row.iloc[0].hyperparameters_json) != parameters:
                raise ValueError('candidate summary parameters mismatch')
            for name, value in candidate_metrics[cid].items():
                if isinstance(value, (int, float)) and not math.isclose(float(row.iloc[0][name]), value, rel_tol=1e-9, abs_tol=1e-8):
                    raise ValueError('candidate pooled metrics mismatch')
        rank = lambda cid: (candidate_metrics[cid]['mae_total_w'], candidate_metrics[cid]['rmse_total_w'],
                            candidate_metrics[cid]['mae_model_equal_w'], abs(candidate_metrics[cid]['bias_total_w']), cid)
        best = min(candidate_metrics, key=rank)
        choice = json.loads((folder / 'selected_candidate.json').read_text(encoding='utf-8'))
        if choice['candidate_id'] != best or choice['hyperparameters'] != pool[int(best[1:])]:
            raise ValueError('candidate chosen by incorrect inner metric/budget')
        outer_fit = folder / 'outer_fit'
        audit_inventory(outer_fit)
        prediction = _predictions(outer_fit / 'prediction.parquet', valid, definition, fold, best, choice['hyperparameters'])
        report = json.loads((outer_fit / 'fit_report.json').read_text(encoding='utf-8'))
        _audit_fit_report(report, train, valid, best, choice['hyperparameters'])
        audit_preprocessing(json.loads((outer_fit / 'preprocessing_fit.json').read_text(encoding='utf-8')), train, spec, definition['algorithm'])
        assert_metrics(report['metrics'], independent_metrics(prediction))
        assert_metrics(json.loads((folder / 'outer_metrics.json').read_text(encoding='utf-8')), independent_metrics(prediction))
        pd.testing.assert_frame_equal(pd.read_parquet(folder / 'outer_test_predictions.parquet').sort_values('run_key').reset_index(drop=True), prediction)
        outer_predictions.append(prediction); fits += 1
    expected = pd.concat(outer_predictions, ignore_index=True).sort_values('paper_row_id').reset_index(drop=True)
    oof = pd.read_parquet(root / 'oof_predictions.parquet')
    pd.testing.assert_frame_equal(oof, expected)
    assert_metrics(json.loads((root / 'overall_metrics.json').read_text(encoding='utf-8')), independent_metrics(oof))
    return dict(status='PASS', experiment_id=definition['experiment_id'], fits_checked=fits,
                oof_rows=len(oof), oof_models=oof.model_id.nunique(),
                completion_receipt_sha256=sha256(root / 'completion_receipt.json'))


def _audit_fit_report(report, train, valid, cid, parameters):
    for name, rows in [('train', train), ('validation', valid)]:
        if (report[name + '_models'] != sorted(rows.diag_model_id.unique()) or
                report[name + '_run_keys_sha256'] != canonical_hash(sorted(rows.run_key)) or
                report['n_' + name + '_rows'] != len(rows) or report['n_' + name + '_models'] != rows.diag_model_id.nunique()):
            raise ValueError('fit report group/row membership mismatch')
    if report['candidate_id'] != cid or report['hyperparameters'] != parameters or report['failure'] is not None:
        raise ValueError('fit failure/candidate mismatch')


def audit_matrix(ctx, registry, stage_name, definitions, spec_by_level, pools):
    from .registry import load_development
    results = []
    for definition in definitions:
        sid = definition['support_id']
        results.append(audit_cell(ctx, definition, load_development(ctx, definition, registry),
                                  spec_by_level[definition['level']], pools[definition['algorithm']],
                                  pd.read_csv(ctx.output_path(f'03_splits/outer_folds/{sid}.csv')),
                                  {fold: pd.read_csv(ctx.output_path(f'03_splits/inner_folds/{sid}/outer_{fold}.csv')) for fold in range(5)}))
    receipt = dict(status='PASS', stage=stage_name, experiment_count=len(results),
                   fits_checked=sum(row['fits_checked'] for row in results), results=results,
                   method='independent scalar metrics, direct training statistics, all folds/budgets/rows/hash inventories')
    write_json(ctx.output_path(f'reports/{stage_name}_development_audit.json'), receipt)
    return receipt
