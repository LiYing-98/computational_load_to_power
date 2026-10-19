"""Label-free complete core registry, group folds and actual orchestration freeze."""
import json
import platform
from pathlib import Path
import psutil
import pandas as pd
from .contract import LEVELS
from .prepare_algorithms import ALGORITHMS, FOLDERS
from .protocol import verify_protocol, verify_fingerprints
from .sources import canonical_hash, sha256, write_json
from .splits import IDENTITY, group_folds

TARGETS = ('T-total', 'G-perGPU')
STAGE_CODE = ('registry.py', 'development.py', 'process_lock.py', 'run_pipeline.py', 'audit_development.py')


def make_registry(frames):
    if set(frames) != {(split, level) for split in ('development', 'confirmatory') for level in LEVELS}:
        raise ValueError('incomplete six-level split metadata')
    normalized = {}
    for key, frame in frames.items():
        if list(frame.columns) != IDENTITY or frame.isna().any().any():
            raise ValueError('registry accepts identity metadata only, never labels')
        frame = frame.sort_values('run_key').reset_index(drop=True).astype('string')
        if frame.run_key.duplicated().any() or frame.paper_row_id.duplicated().any():
            raise ValueError('duplicate registry identity')
        normalized[key] = frame
    if set(normalized[('development', 'L0')].diag_model_id) & set(normalized[('confirmatory', 'L0')].diag_model_id):
        raise ValueError('permanent Development/Confirmatory model overlap')
    for split in ('development', 'confirmatory'):
        base = normalized[(split, 'L0')].set_index('run_key')
        for level in LEVELS:
            frame = normalized[(split, level)].set_index('run_key')
            if not set(frame.index).issubset(base.index) or not frame.equals(base.loc[frame.index]):
                raise ValueError('cross-level identity conflict')
    supports, experiments, signatures = {}, [], {}

    def support(frame, split):
        records = frame.sort_values('run_key')[IDENTITY].to_dict('records')
        digest = canonical_hash(records)
        name = ('D' if split == 'development' else 'C') + '_' + digest[:16]
        value = dict(support_id=name, split=split, n_rows=len(records),
                     n_models=frame.diag_model_id.nunique(), identity_sha256=digest, members=records)
        if name in supports and supports[name] != value:
            raise ValueError('support digest collision')
        supports[name] = value
        return name

    def experiment(level, algorithm, target, sid, stage):
        signature = (level, algorithm, target, sid)
        if signature in signatures:
            return signatures[signature]
        eid = f'{sid}__{level}__{FOLDERS[algorithm]}__{target}'
        relative = (f'05_development/{FOLDERS[algorithm]}/{level}/{target}' if stage == 'main' else
                    f'05_development/matched_support/{sid}/{FOLDERS[algorithm]}/{level}/{target}')
        experiments.append(dict(experiment_id=eid, relative_dir=relative, stage=stage,
                                level=level, algorithm=algorithm, target_strategy=target, support_id=sid))
        signatures[signature] = eid
        return eid

    level_supports = {}
    for level in LEVELS:
        level_supports[level] = {split: support(normalized[(split, level)], split)
                                 for split in ('development', 'confirmatory')}
        for algorithm in ALGORITHMS:
            for target in TARGETS:
                experiment(level, algorithm, target, level_supports[level]['development'], 'main')
    transitions, pairs = [], []
    for a, b in zip(LEVELS, LEVELS[1:]):
        cohort = {}
        for split in ('development', 'confirmatory'):
            left, right = normalized[(split, a)], normalized[(split, b)]
            intersection = left.loc[left.run_key.isin(right.run_key)]
            if intersection.empty:
                raise ValueError('empty matched support')
            cohort[split] = support(intersection, split)
        name = f'{a}_to_{b}'
        transitions.append(dict(transition=name, level_a=a, level_b=b, **cohort))
        for algorithm in ALGORITHMS:
            for target in TARGETS:
                ids = [experiment(level, algorithm, target, cohort['development'], 'matched') for level in (a, b)]
                pairs.append(dict(pair_id=f'{name}__{FOLDERS[algorithm]}__{target}', transition=name,
                                  level_a=a, level_b=b, algorithm=algorithm, target_strategy=target,
                                  experiment_a=ids[0], experiment_b=ids[1], **cohort))
    target_pairs = []
    for (level, algorithm, target, sid), eid in sorted(signatures.items()):
        if target == 'T-total':
            target_pairs.append(dict(pair_id=f'{sid}__{level}__{FOLDERS[algorithm]}', level=level,
                                     algorithm=algorithm, support_id=sid, experiment_total=eid,
                                     experiment_pergpu=signatures[(level, algorithm, 'G-perGPU', sid)]))
    return dict(schema='canonical.core-registry.v1', support_definition_uses_y=False,
                main_levels=list(LEVELS), level_supports=level_supports,
                supports=supports, experiments=experiments, transitions=transitions,
                feature_pairs=pairs, target_pairs=target_pairs)


def save_csv_immutable(path, frame):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = frame.to_csv(index=False, lineterminator='\n')
    if path.exists():
        if path.read_text(encoding='utf-8') != data:
            raise ValueError(f'frozen membership/folds changed: {path}')
    else:
        path.write_text(data, encoding='utf-8', newline='\n')


def freeze_registry(ctx):
    protocol = verify_protocol(ctx)
    path = ctx.output_path('03_splits/core_experiment_registry.json')
    if ctx.output_path('00_protocol/development_stage_freeze.json').exists():
        return verify_stage(ctx)
    if ctx.output_path('reports/formal_training_started.json').exists():
        raise ValueError('registry cannot be newly frozen after formal training started')
    frames = {(split, level): pd.read_parquet(ctx.output_path(
        f'01_data/04_model_inputs/{split}/{level}/X_{level}.parquet'), columns=IDENTITY)
        for split in ('development', 'confirmatory') for level in LEVELS}
    registry = make_registry(frames)
    artifacts = []
    for sid, item in registry['supports'].items():
        rows = pd.DataFrame(item['members'], columns=IDENTITY)
        member_path = f'03_splits/support_memberships/{sid}.csv'
        save_csv_immutable(ctx.output_path(member_path), rows)
        artifacts.append(member_path)
        if item['split'] == 'development':
            outer = group_folds(rows, 5)
            outer_path = f'03_splits/outer_folds/{sid}.csv'
            save_csv_immutable(ctx.output_path(outer_path), outer)
            artifacts.append(outer_path)
            for fold in range(5):
                train = rows.loc[~rows.run_key.isin(outer.loc[outer.fold.eq(fold), 'run_key'])]
                inner_path = f'03_splits/inner_folds/{sid}/outer_{fold}.csv'
                save_csv_immutable(ctx.output_path(inner_path), group_folds(train, 3))
                artifacts.append(inner_path)
    registry['protocol_content_sha256'] = protocol['content_sha256']
    registry['content_sha256'] = canonical_hash(registry)
    write_json(path, registry, immutable=True)
    artifacts.append('03_splits/core_experiment_registry.json')
    stage = dict(schema='canonical.development-stage-freeze.v1',
                 protocol_content_sha256=protocol['content_sha256'], registry_content_sha256=registry['content_sha256'],
                 artifacts={name: sha256(ctx.output_path(name)) for name in artifacts},
                 code={'scripts/' + name: sha256(ctx.output_path('scripts/' + name)) for name in STAGE_CODE},
                 orchestration_versions={'python': platform.python_version(), 'psutil': psutil.__version__},
                 before_first_real_fit=True)
    stage['content_sha256'] = canonical_hash(stage)
    write_json(ctx.output_path('00_protocol/development_stage_freeze.json'), stage, immutable=True)
    return verify_stage(ctx)


def verify_stage(ctx, verify_upstream=True):
    protocol = verify_protocol(ctx, verify_upstream=verify_upstream)
    stage = json.loads(ctx.output_path('00_protocol/development_stage_freeze.json').read_text(encoding='utf-8'))
    if canonical_hash({key: value for key, value in stage.items() if key != 'content_sha256'}) != stage['content_sha256']:
        raise ValueError('stage freeze hash mismatch')
    if stage['protocol_content_sha256'] != protocol['content_sha256']:
        raise ValueError('stage/protocol mismatch')
    if stage['orchestration_versions'] != {'python': platform.python_version(), 'psutil': psutil.__version__}:
        raise ValueError('orchestration version mismatch')
    verify_fingerprints(ctx, stage['code'])
    verify_fingerprints(ctx, stage['artifacts'])
    registry = json.loads(ctx.output_path('03_splits/core_experiment_registry.json').read_text(encoding='utf-8'))
    if registry['content_sha256'] != stage['registry_content_sha256']:
        raise ValueError('registry/stage mismatch')
    return registry, stage


def load_development(ctx, definition, registry):
    level = definition['level']
    manifest = json.loads(ctx.output_path(f'01_data/04_model_inputs/development/{level}/data_manifest.json').read_text(encoding='utf-8'))
    for name, digest in [(manifest['x_path'], manifest['x_sha256']),
                         (manifest['y_total_path'], manifest['y_total_sha256'])]:
        if sha256(ctx.output_path(name)) != digest:
            raise ValueError('Development input hash mismatch')
    X = pd.read_parquet(ctx.output_path(manifest['x_path']))
    y = pd.read_parquet(ctx.output_path(manifest['y_total_path']))
    members = registry['supports'][definition['support_id']]['members']
    expected = pd.DataFrame(members, columns=IDENTITY).astype('string').sort_values('run_key').reset_index(drop=True)
    X = X.loc[X.run_key.isin(expected.run_key)].sort_values('run_key').reset_index(drop=True)
    if not X[IDENTITY].astype('string').equals(expected):
        raise ValueError('Development membership/identity mismatch')
    forbidden = json.loads(ctx.output_path('03_splits/confirmatory_models.json').read_text(encoding='utf-8'))
    if set(X.diag_model_id) & set(forbidden):
        raise ValueError('Confirmatory model entered Development')
    target = y[IDENTITY + ['P_total', 'x_hardware_num_gpus']].copy()
    if 'x_hardware_num_gpus' in X:
        target = target.drop(columns='x_hardware_num_gpus')
    data = X.merge(target, on=IDENTITY, how='left', validate='one_to_one')
    if len(data) != len(expected) or data.P_total.isna().any():
        raise ValueError('Development target join incomplete')
    return data
