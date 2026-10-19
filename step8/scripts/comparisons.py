"""Paired same-support comparisons with multiplicity-preserving model bootstrap."""
import argparse
import json
from pathlib import Path
import math
import numpy as np
import pandas as pd
from .context import Context
from .metrics import metrics_from_predictions
from .sources import canonical_hash, sha256, write_json
from .registry import verify_stage
from .process_lock import ProcessLease

BOOTSTRAP_SEED = 20261015
REPLICATES = 2000


def align_pair(a, b, kind, require_outer=True):
    if kind not in ('feature', 'target'):
        raise ValueError('unknown comparison type')
    frames = []
    for frame in (a, b):
        if frame.empty or frame.run_key.duplicated().any() or frame.run_key.isna().any():
            raise ValueError('invalid paired prediction grain')
        frames.append(frame.sort_values('run_key').reset_index(drop=True))
    a, b = frames
    exact = ['run_key', 'paper_row_id', 'model_id', 'algorithm', 'num_gpus', 'y_true_total']
    if require_outer:
        exact.append('outer_fold')
    exact += ['target_strategy'] if kind == 'feature' else ['level']
    for column in exact:
        if column not in a or column not in b or not a[column].equals(b[column]):
            raise ValueError(f'unfair paired membership/folds/algorithm/target/truth: {column}')
    for column in ('algorithm', 'level', 'target_strategy'):
        if a[column].nunique() != 1 or b[column].nunique() != 1:
            raise ValueError('paired experiment provenance is not unique')
    if kind == 'feature' and a.level.iloc[0] == b.level.iloc[0]:
        raise ValueError('feature transition must change information level')
    if kind == 'target' and (a.target_strategy.iloc[0], b.target_strategy.iloc[0]) != ('T-total', 'G-perGPU'):
        raise ValueError('target comparison must be G(restored total) minus T')
    if require_outer and a.groupby('model_id').outer_fold.nunique().max() != 1:
        raise ValueError('paired model crossed outer folds')
    for frame in (a, b):
        metrics_from_predictions(frame)  # finite values and exact GPU-count contract, not CI computation
    return a, b


def cluster_draws(models, replicates=REPLICATES, seed=BOOTSTRAP_SEED):
    if len(models) < 1:
        raise ValueError('no bootstrap model clusters')
    return np.random.default_rng(seed).integers(0, len(models), size=(replicates, len(models)))


def paired_delta(a, b, kind, draws=None, require_outer=True):
    a, b = align_pair(a, b, kind, require_outer)
    models = sorted(a.model_id.unique())
    draws = cluster_draws(models) if draws is None else np.asarray(draws)
    if (draws.ndim != 2 or draws.shape[1] != len(models) or len(draws) < 1 or
            not np.issubdtype(draws.dtype, np.integer) or draws.min() < 0 or draws.max() >= len(models)):
        raise ValueError('invalid model-cluster draw indices')
    diff = np.abs(b.y_pred_total.to_numpy()-b.y_true_total.to_numpy()) - np.abs(a.y_pred_total.to_numpy()-a.y_true_total.to_numpy())
    groups = pd.DataFrame({'model': a.model_id, 'delta': diff}).groupby('model', sort=True).agg(['sum','count','mean'])['delta']
    sums, counts, means = (groups[column].to_numpy() for column in ('sum','count','mean'))
    row = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    equal = means[draws].mean(axis=1)
    row_ci, equal_ci = np.percentile(row, [2.5,97.5]), np.percentile(equal, [2.5,97.5])
    result = dict(n_rows=len(a), n_models=len(models), delta_mae_row_w=float(diff.mean()),
                  delta_mae_model_equal_w=float(means.mean()), row_ci_lower_w=float(row_ci[0]), row_ci_upper_w=float(row_ci[1]),
                  equal_ci_lower_w=float(equal_ci[0]), equal_ci_upper_w=float(equal_ci[1]),
                  bootstrap_replicates=len(draws), bootstrap_seed=BOOTSTRAP_SEED,
                  sign='higher-information minus lower; negative improves' if kind == 'feature' else 'G restored-total minus T; negative improves')
    return result, pd.DataFrame({'replicate': np.arange(len(draws)), 'delta_row_w': row, 'delta_model_equal_w': equal})


def percentile_linear(values,percent):
    ordered=sorted(float(value) for value in values)
    if not ordered or not 0<=percent<=100 or not all(math.isfinite(value) for value in ordered):
        raise ValueError('invalid scalar percentile input')
    position=(len(ordered)-1)*percent/100
    lower,upper=math.floor(position),math.ceil(position)
    return ordered[lower]+(ordered[upper]-ordered[lower])*(position-lower)


def verify_bootstrap_independently(a, b, draws, values, summary=None):
    # Deliberately no shared aggregate arrays or percentile helper with paired_delta.
    a, b = (frame.sort_values('run_key').reset_index(drop=True) for frame in (a,b))
    models = sorted(a.model_id.unique())
    delta_by_model = {model: [abs(float(pb)-float(y))-abs(float(pa)-float(y))
                              for pa,pb,y,m in zip(a.y_pred_total,b.y_pred_total,a.y_true_total,a.model_id) if m == model]
                      for model in models}
    for i, sample in enumerate(draws):
        selected = [delta_by_model[models[int(index)]] for index in sample]
        row = math.fsum(v for cluster in selected for v in cluster) / sum(len(cluster) for cluster in selected)
        equal = math.fsum(math.fsum(cluster)/len(cluster) for cluster in selected) / len(selected)
        if not math.isclose(row, values.delta_row_w.iloc[i], rel_tol=1e-10, abs_tol=1e-8) or not math.isclose(equal, values.delta_model_equal_w.iloc[i], rel_tol=1e-10, abs_tol=1e-8):
            raise ValueError('independent scalar cluster bootstrap mismatch')
    if summary is not None:
        all_deltas=[value for model in models for value in delta_by_model[model]]
        expected={'delta_mae_row_w':math.fsum(all_deltas)/len(all_deltas),
                  'delta_mae_model_equal_w':math.fsum(math.fsum(v)/len(v) for v in delta_by_model.values())/len(models)}
        for prefix,column in [('row',values.delta_row_w),('equal',values.delta_model_equal_w)]:
            expected[prefix+'_ci_lower_w']=percentile_linear(column,2.5)
            expected[prefix+'_ci_upper_w']=percentile_linear(column,97.5)
        for key,value in expected.items():
            if not math.isclose(summary[key],value,rel_tol=1e-10,abs_tol=1e-8):
                raise ValueError('independent point estimate/percentile interval mismatch')


def require_audited(ctx, name, definitions):
    path = ctx.output_path(f'reports/{name}_development_audit.json')
    audit = json.loads(path.read_text(encoding='utf-8'))
    if audit['status'] != 'PASS' or set(item['experiment_id'] for item in audit['results']) != {d['experiment_id'] for d in definitions}:
        raise ValueError('full independent Development audit required')
    by_id = {d['experiment_id']: d for d in definitions}
    for item in audit['results']:
        definition = by_id[item['experiment_id']]
        if sha256(ctx.output_path(definition['relative_dir'] + '/completion_receipt.json')) != item['completion_receipt_sha256']:
            raise ValueError('audited experiment receipt changed')
    return audit


def read_oof(ctx, definition):
    root = ctx.output_path(definition['relative_dir'])
    receipt = json.loads((root / 'completion_receipt.json').read_text(encoding='utf-8'))
    if sha256(root / 'oof_predictions.parquet') != receipt['files']['oof_predictions.parquet']:
        raise ValueError('audited OOF hash changed')
    return pd.read_parquet(root / 'oof_predictions.parquet')


def _save_csv(ctx, name, frame):
    path = ctx.output_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = frame.to_csv(index=False, lineterminator='\n')
    if path.exists() and path.read_text(encoding='utf-8') != data:
        raise ValueError(f'comparison output differs; correction note required: {name}')
    if not path.exists():
        path.write_text(data, encoding='utf-8', newline='\n')


def run_comparisons(ctx):
    with ProcessLease(ctx, 'canonical Development paired comparisons'):
        registry, stage = verify_stage(ctx)
        for name in ('main', 'matched'):
            require_audited(ctx, name, [d for d in registry['experiments'] if d['stage'] == name])
        inputs = {d['relative_dir'] + '/completion_receipt.json': sha256(ctx.output_path(d['relative_dir'] + '/completion_receipt.json'))
                  for d in registry['experiments']}
        freeze = dict(stage_sha256=stage['content_sha256'], registry_sha256=registry['content_sha256'],
                      code_sha256=sha256(Path(__file__)), inputs=inputs, seed=BOOTSTRAP_SEED, replicates=REPLICATES,
                      bootstrap_unit='model_id, same paired draws, retain repeated cluster multiplicities')
        freeze['content_sha256'] = canonical_hash(freeze)
        write_json(ctx.output_path('00_protocol/comparison_stage_freeze.json'), freeze, immutable=True)
        by_id = {d['experiment_id']: d for d in registry['experiments']}
        predictions = {eid: read_oof(ctx, definition) for eid, definition in by_id.items()}
        summary, slices = [], []
        for eid, frame in predictions.items():
            definition = by_id[eid]
            metric = metrics_from_predictions(frame)
            summary.append(dict(definition, **{key: json.dumps(value) if isinstance(value,dict) else value for key,value in metric.items()}))
            for count in (1,2,4,8):
                selected = frame.loc[frame.num_gpus.eq(count)]
                base = dict(experiment_id=eid, level=definition['level'], algorithm=definition['algorithm'],
                            target_strategy=definition['target_strategy'], support_id=definition['support_id'], num_gpus=count,
                            n_rows=len(selected), n_models=selected.model_id.nunique(),
                            model_ids_json=json.dumps(sorted(selected.model_id.unique())))
                if not selected.empty:
                    base.update({key: json.dumps(value) if isinstance(value,dict) else value for key,value in metrics_from_predictions(selected).items()})
                else:
                    base['undefined_reasons'] = json.dumps({'all_metrics':'no eligible rows in this GPU-count slice'})
                slices.append(base)
        outputs = ['05_development/development_experiment_summary.csv', '05_development/target_comparison/gpu_count_slices.csv']
        _save_csv(ctx, outputs[0], pd.DataFrame(summary))
        _save_csv(ctx, outputs[1], pd.DataFrame(slices))
        for kind, pairs in [('feature', registry['feature_pairs']), ('target', registry['target_pairs'])]:
            rows = []
            for pair in pairs:
                if kind == 'feature':
                    left, right, sid = pair['experiment_a'], pair['experiment_b'], pair['development']
                else:
                    left, right, sid = pair['experiment_total'], pair['experiment_pergpu'], pair['support_id']
                a,b = predictions[left], predictions[right]
                models = sorted(a.model_id.unique())
                draws = cluster_draws(models)
                draw_path = f'05_development/matched_support/bootstrap_draws/{sid}.json'
                write_json(ctx.output_path(draw_path), dict(support_id=sid, models=models, seed=BOOTSTRAP_SEED,
                                                          generator='numpy.default_rng.PCG64 integers', indices=draws.tolist()), immutable=True)
                outputs.append(draw_path)
                result, values = paired_delta(a,b,kind,draws)
                verify_bootstrap_independently(a,b,draws,values,result)
                draw_values_path = f'05_development/matched_support/paired_bootstrap/{kind}/{pair["pair_id"]}.csv'
                _save_csv(ctx, draw_values_path, values)
                outputs.append(draw_values_path)
                rows.append(dict(pair, **result, experiment_a=left, experiment_b=right,
                                 paired_membership_sha256=canonical_hash(a.sort_values('run_key')[['paper_row_id','run_key','model_id','outer_fold']].to_dict('records')),
                                 bootstrap_draws_path=draw_path, bootstrap_values_path=draw_values_path,
                                 independent_all_replicates='PASS'))
            path = ('05_development/matched_support/feature_increment_summary.csv' if kind == 'feature' else
                    '05_development/target_comparison/target_comparison_summary.csv')
            _save_csv(ctx, path, pd.DataFrame(rows)); outputs.append(path)
        receipt = dict(status='PASS', feature_pairs=len(registry['feature_pairs']), target_pairs=len(registry['target_pairs']),
                       independent_all_bootstrap_draws=True, compared_experiments=len(predictions),
                       comparison_stage_sha256=freeze['content_sha256'],
                       outputs={name: sha256(ctx.output_path(name)) for name in sorted(set(outputs))},
                       viewing_workbook_complete=False, locks_created=False)
        write_json(ctx.output_path('reports/development_comparisons_receipt.json'), receipt, immutable=True)
        return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    result = run_comparisons(Context(root, root/'step8'))
    print(json.dumps({k:v for k,v in result.items() if k != 'outputs'}, indent=2))
