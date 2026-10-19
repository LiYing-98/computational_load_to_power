"""Permanent concrete-model holdout and deterministic label-free group folds."""
import json
from pathlib import Path
import pandas as pd
from sklearn.model_selection import GroupKFold
from .context import Context
from .sources import resolve_source, sha256, write_json, verify_sources

HELDOUT = (
    'deepseek-ai/DeepSeek-R1-0528', 'openai/gpt-oss-120b', 'google/gemma-3-27b-it',
    'meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8',
    'nvidia/NVIDIA-Nemotron-Nano-9B-v2', 'Qwen/Qwen3-235B-A22B-Thinking-2507',
)
IDENTITY = ['paper_row_id', 'run_key', 'diag_model_id']
TASKS = {'gpqa', 'lm-arena-chat', 'sourcegraph-fim'}


def assign_split(upstream, heldout):
    if len(heldout) != 6 or len(set(heldout)) != 6 or set(heldout) != set(HELDOUT):
        raise ValueError('literal fixed six-model holdout mismatch')
    if upstream.run_key.isna().any() or upstream.run_key.duplicated().any():
        raise ValueError('duplicate or missing run_key')
    if upstream.diag_model_id.isna().any():
        raise ValueError('missing model_id')
    flags = upstream.diag_quality_is_stable
    if flags.isna().any() or not flags.isin([True, False]).all():
        raise ValueError('stability flag is not boolean')
    rows = upstream.loc[flags.eq(True) & upstream.x_protocol_task.isin(TASKS),
                        ['run_key', 'diag_model_id', 'x_protocol_task']].copy()
    rows = rows.sort_values('run_key', kind='stable').reset_index(drop=True)
    rows.insert(0, 'paper_row_id', [f'P{i:04}' for i in range(1, len(rows) + 1)])
    rows['split'] = rows.diag_model_id.map(lambda x: 'confirmatory' if x in heldout else 'development')
    for name, count in [('all', (565, 27)), ('development', (449, 21)), ('confirmatory', (116, 6))]:
        subset = rows if name == 'all' else rows.loc[rows.split.eq(name)]
        if (len(subset), subset.diag_model_id.nunique()) != count:
            raise ValueError(f'{name} rows/models mismatch; STOP before modeling')
    if set(rows.loc[rows.split.eq('confirmatory'), 'diag_model_id']) != set(heldout):
        raise ValueError('confirmatory membership mismatch')
    return rows


def group_folds(rows, n_splits):
    rows = rows.sort_values('run_key').reset_index(drop=True)
    if rows.run_key.duplicated().any() or rows.diag_model_id.nunique() < n_splits:
        raise ValueError('invalid group fold input')
    assignments = rows[IDENTITY].copy()
    assignments['fold'] = -1
    # No y or feature values are supplied to the splitter.
    for fold, (train, test) in enumerate(GroupKFold(n_splits=n_splits).split(
            rows[IDENTITY], groups=rows.diag_model_id)):
        if set(rows.iloc[train].diag_model_id) & set(rows.iloc[test].diag_model_id):
            raise ValueError('group overlap')
        assignments.loc[test, 'fold'] = fold
    if assignments.fold.lt(0).any() or assignments.groupby('diag_model_id').fold.nunique().max() != 1:
        raise ValueError('incomplete or leaking group folds')
    return assignments


def build_split(ctx):
    manifest = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
    verify_sources(ctx, manifest)
    holdout = json.loads(resolve_source(ctx, manifest, 'holdout').read_text(encoding='utf-8-sig'))
    # Read only metadata for split decisions. Labels stay outside this module.
    metadata = pd.read_parquet(resolve_source(ctx, manifest, 'upstream_master'), columns=[
        'run_key', 'diag_model_id', 'diag_quality_is_stable', 'x_protocol_task'])
    rows = assign_split(metadata, holdout['held_out_model_ids'])
    path = ctx.output_path('03_splits/development_confirmatory_split.csv')
    receipt_path = ctx.output_path('03_splits/split_freeze.json')
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if sha256(path) != receipt['assignment_sha256']:
            raise ValueError('frozen split artifact changed')
        pd.testing.assert_frame_equal(pd.read_csv(path), rows)
        return receipt
    path.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(path, index=False, lineterminator='\n')
    summary = []
    for split in ('development', 'confirmatory'):
        subset = rows.loc[rows.split.eq(split)]
        models = sorted(subset.diag_model_id.unique())
        write_json(ctx.output_path(f'03_splits/{split}_models.json'), models, immutable=True)
        summary.append({'split': split, 'n_rows': len(subset), 'n_models': len(models)})
    pd.DataFrame(summary).to_csv(ctx.output_path('03_splits/split_summary.csv'), index=False)
    receipt = {'status': 'PASS', 'all_rows': 565, 'all_models': 27,
               'development_rows': 449, 'development_models': 21,
               'confirmatory_rows': 116, 'confirmatory_models': 6, 'model_overlap': 0,
               'assignment_sha256': sha256(path),
               'source_manifest_sha256': manifest['content_sha256'],
               'historically_exposed': True, 'not_a_new_blind_test': True,
               'target_used_for_split': False}
    write_json(receipt_path, receipt, immutable=True)
    return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(build_split(Context(root, root / 'step8')), indent=2))
