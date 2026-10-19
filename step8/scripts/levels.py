"""Typed canonical X/y only; workbooks are downstream readers, never inputs."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .context import Context
from .contract import LEVELS, validate_predictors
from .sources import canonical_hash, sha256, write_json
from .splits import IDENTITY


def validate_input_frame(frame, contract, level, expected_identity):
    spec = contract['levels'][level]
    validate_predictors(spec['columns'], contract, level)
    if list(frame.columns) != IDENTITY + spec['columns']:
        raise ValueError('X columns/order must be identity then exact predictors, no labels/extra fields')
    if frame[IDENTITY].isna().any().any() or any(frame[key].duplicated().any() for key in ('paper_row_id', 'run_key')):
        raise ValueError('invalid input identity')
    if not frame[IDENTITY].astype('string').reset_index(drop=True).equals(
            expected_identity[IDENTITY].astype('string').reset_index(drop=True)):
        raise ValueError('input row/model identity differs from frozen eligibility')
    for name in spec['numeric']:
        if str(frame[name].dtype) != 'float64' or np.isinf(frame[name].to_numpy()).any():
            raise ValueError(f'numeric dtype/finite-value contract mismatch: {name}')
    for name in spec['categorical']:
        if not pd.api.types.is_string_dtype(frame[name].dtype):
            raise ValueError(f'categorical dtype mismatch: {name}')


def validate_input_manifest(manifest, contract, level):
    features = {f['feature_name']: f for f in contract['features']}
    expected = {name: {key: features[name][key] for key in ('canonical_unit', 'dtype')}
                for name in contract['levels'][level]['columns']}
    if manifest['feature_schema'] != expected:
        raise ValueError('input manifest unit/dtype/schema mismatch')


def save_frame(path, frame):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        pd.testing.assert_frame_equal(pd.read_parquet(path), frame)
    else:
        frame.to_parquet(path, index=False)


def build_inputs(ctx):
    contract_path = ctx.output_path('02_feature_engineering/feature_contract.json')
    contract = json.loads(contract_path.read_text())
    if canonical_hash({key: value for key, value in contract.items() if key != 'content_sha256'}) != contract['content_sha256']:
        raise ValueError('feature contract hash changed')
    master_path = ctx.output_path('01_data/02_master/paper_master_all_features.parquet')
    if sha256(master_path) != contract['master_sha256']:
        raise ValueError('canonical master differs from frozen contract')
    master = pd.read_parquet(master_path)
    features = {f['feature_name']: f for f in contract['features']}
    manifests = []
    for split in ('development', 'confirmatory'):
        split_rows = master.loc[master.split.eq(split)].sort_values('paper_row_id').reset_index(drop=True)
        target = split_rows[IDENTITY + ['P_total', 'x_hardware_num_gpus']].copy()
        target[IDENTITY] = target[IDENTITY].astype('string')
        target[['P_total', 'x_hardware_num_gpus']] = target[['P_total', 'x_hardware_num_gpus']].astype('float64')
        base = f'01_data/03_targets/{split}'
        save_frame(ctx.output_path(base + '/y_total.parquet'), target)
        per_gpu = target.drop(columns='P_total').copy()
        per_gpu['P_per_gpu'] = target.P_total / target.x_hardware_num_gpus
        save_frame(ctx.output_path(base + '/y_pergpu.parquet'), per_gpu)
        for level in LEVELS:
            spec = contract['levels'][level]
            rows = split_rows.loc[split_rows[spec['eligibility']]].reset_index(drop=True)
            frame = rows[IDENTITY + spec['columns']].copy()
            frame[IDENTITY] = frame[IDENTITY].astype('string')
            for name in spec['numeric']:
                frame[name] = pd.to_numeric(frame[name], errors='raise').astype('float64')
            for name in spec['categorical']:
                frame[name] = frame[name].astype('string')
            validate_input_frame(frame, contract, level, rows[IDENTITY])
            folder = f'01_data/04_model_inputs/{split}/{level}'
            path = ctx.output_path(folder + f'/X_{level}.parquet')
            save_frame(path, frame)
            manifest = dict(split=split, level=level, x_path=path.relative_to(ctx.work_root).as_posix(),
                            x_sha256=sha256(path), n_rows=len(frame), n_models=frame.diag_model_id.nunique(),
                            metadata_columns=IDENTITY, predictor_columns=spec['columns'],
                            contract_sha256=contract['content_sha256'],
                            master_sha256=sha256(master_path),
                            row_identity_sha256=canonical_hash(frame[IDENTITY].to_dict('records')),
                            y_total_path=base + '/y_total.parquet', y_total_sha256=sha256(ctx.output_path(base + '/y_total.parquet')),
                            y_pergpu_path=base + '/y_pergpu.parquet', y_pergpu_sha256=sha256(ctx.output_path(base + '/y_pergpu.parquet')),
                            feature_schema={name: {key: features[name][key] for key in ('canonical_unit', 'dtype')}
                                            for name in spec['columns']})
            validate_input_manifest(manifest, contract, level)
            write_json(ctx.output_path(folder + '/data_manifest.json'), manifest, immutable=True)
            manifests.append(manifest)
    receipt = {'status': 'CANONICAL_INPUTS_PASS_VIEWING_QA_PENDING', 'datasets': manifests,
               'contract_sha256': contract['content_sha256'], 'formal_training_started': False}
    write_json(ctx.output_path('01_data/06_manifests/input_manifest.json'), receipt, immutable=True)
    return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    result = build_inputs(Context(root, root / 'step8'))
    print(json.dumps({'dataset_count': len(result['datasets']), 'formal_training_started': False,
                      'viewing_workbooks_complete': False}, indent=2))
