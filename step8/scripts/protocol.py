"""Write-once prefit scientific rules and component/input integrity gate."""
from datetime import datetime, timezone
import json
from pathlib import Path
from .context import Context
from .sources import (canonical_hash, sha256, verify_sources, verify_evidence,
                      verify_readonly, write_json)
from .prepare_algorithms import ALGORITHMS, CONTROLS, validate_candidate_pools, versions

SCIENTIFIC_CODE = ('context.py', 'sources.py', 'splits.py', 'features.py', 'master.py',
                   'contract.py', 'levels.py', 'engine.py', 'metrics.py',
                   'prepare_algorithms.py', 'protocol.py')


def verify_fingerprints(ctx, fingerprints):
    for name, digest in fingerprints.items():
        path = ctx.output_path(name)
        if not path.is_file() or sha256(path) != digest:
            raise ValueError(f'frozen component/input hash mismatch: {name}')


def verify_protocol(ctx, verify_upstream=True):
    path = ctx.output_path('00_protocol/protocol_freeze.json')
    if not path.is_file():
        raise ValueError('formal fits prohibited: complete prefit protocol absent')
    protocol = json.loads(path.read_text(encoding='utf-8'))
    digest = protocol['content_sha256']
    if canonical_hash({key: value for key, value in protocol.items() if key != 'content_sha256'}) != digest:
        raise ValueError('prefit protocol content hash mismatch')
    verify_fingerprints(ctx, protocol['immutable_artifacts'])
    verify_fingerprints(ctx, protocol['scientific_code'])
    if versions() != protocol['modeling_package_versions']:
        raise ValueError('modeling package versions changed after freeze')
    if verify_upstream:
        verify_sources(ctx, json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text()))
        verify_evidence(ctx, json.loads(ctx.output_path('01_data/06_manifests/method_evidence_manifest.json').read_text()))
        verify_readonly(ctx, json.loads(ctx.output_path('12_reproducibility/readonly_baseline.json').read_text()))
    return protocol


def freeze_protocol(ctx):
    path = ctx.output_path('00_protocol/protocol_freeze.json')
    if path.exists():
        return verify_protocol(ctx)
    for forbidden in ('06_candidate_lock/candidate_lock_receipt.json',
                      '08_confirmatory/evaluation_receipt.json'):
        if ctx.output_path(forbidden).exists():
            raise ValueError('downstream model artifacts exist before prefit freeze')
    qa = json.loads(ctx.output_path('reports/task4_verification.json').read_text())
    if qa['status'] != 'PASS' or qa['xlsx_training_input'] or qa['formal_training_started']:
        raise ValueError('input/viewing gates not complete')
    pool = json.loads(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json').read_text())
    validate_candidate_pools(pool['algorithms'])
    smoke = json.loads(ctx.output_path('04_algorithms/common/synthetic_backend_smoke.json').read_text())
    if (smoke['status'] != 'PASS' or smoke['real_rows_used'] != 0 or len(smoke['candidates']) != 57
            or any(item['status'] != 'PASS' for item in smoke['candidates'])
            or smoke['pool_sha256'] != canonical_hash(pool)
            or smoke['controls_sha256'] != canonical_hash(CONTROLS)
            or smoke['engine_sha256'] != sha256(ctx.output_path('scripts/engine.py'))):
        raise ValueError('synthetic candidate compatibility evidence invalid')
    input_manifest = json.loads(ctx.output_path('01_data/06_manifests/input_manifest.json').read_text())
    artifacts = [
        '01_data/06_manifests/source_manifest.json', '01_data/06_manifests/method_evidence_manifest.json',
        '01_data/06_manifests/input_manifest.json', '01_data/02_master/paper_master_all_features.parquet',
        '02_feature_engineering/feature_contract.json', '02_feature_engineering/feature_contract.csv',
        '02_feature_engineering/raw_to_feature_lineage.csv', '02_feature_engineering/feature_decision_log.csv',
        '03_splits/development_confirmatory_split.csv', '03_splits/split_freeze.json',
        '03_splits/level_support_summary.csv', '03_splits/confirmatory_models.json', '03_splits/development_models.json',
        '00_protocol/sampled_hyperparameter_candidates.json', '00_protocol/estimator_controls.json',
        '04_algorithms/common/synthetic_backend_smoke.json', '12_reproducibility/modeling_package_versions.json',
        '00_protocol/research_questions.md', '00_protocol/study_boundary.md', '00_protocol/ex_ante_rules.md',
        '00_protocol/target_definitions.md', '00_protocol/modeling_protocol.md', '00_protocol/confirmatory_protocol.md',
        '00_protocol/feature_hierarchy.md', '00_protocol/feature_adjudication_evidence.md', '00_protocol/metric_definitions.md',
        'reports/task4_verification.json',
    ]
    for dataset in input_manifest['datasets']:
        artifacts.extend([dataset['x_path'], dataset['y_total_path'], dataset['y_pergpu_path'],
                          str(Path(dataset['x_path']).parent / 'data_manifest.json').replace('\\', '/')])
    protocol = dict(
        schema='canonical.prefit-protocol.v1', status='PREFIT_SCIENTIFIC_RULES_FROZEN',
        created_at_utc=datetime.now(timezone.utc).isoformat(), main_levels=['L0', 'L0A', 'L1', 'L2', 'L3', 'L4'],
        global_primary_level=None, main_experiments=96, algorithms=list(ALGORITHMS),
        targets=['T-total', 'G-perGPU'], heldout_is_historically_exposed=True,
        dataset_counts={'full': [565, 27], 'development': [449, 21], 'confirmatory': [116, 6]},
        outer_cv={'type': 'GroupKFold', 'n_splits': 5, 'group': 'diag_model_id', 'shuffle': False,
                  'input_order': 'run_key lexical', 'same_support_same_folds': True},
        inner_cv={'type': 'GroupKFold', 'n_splits': 3, 'independent_algorithm': True,
                  'candidate_budget_nonbaseline': 8, 'selection': 'pooled row-weighted restored-totalW MAE'},
        final_cv={'n_splits': 3, 'group': 'diag_model_id', 'original_pool_only': True},
        selection_tie_order=CONTROLS['algorithm_target_tie_order'],
        candidate_tie_order=CONTROLS['candidate_tie_order'], controls=CONTROLS,
        transition_comparators={'count': 5, 'selection': 'B optimum on D_AB only',
                                'A_B_training_support': 'identical D_AB', 'A_B_evaluation_support': 'identical C_AB',
                                'same_algorithm_target': True, 'independent_original_pool_parameters': True},
        confirmatory_policy={'all_locks_then_all_final_fits_then_all_prediction_freeze_then_one_evaluation': True,
                             'feature_or_candidate_adaptation': False, 'clip_negative': False},
        modeling_package_versions=versions(),
        code_policy='scientific components immutable now; Task6 orchestration gets additional immutable stage fingerprint before first real fit; all checkpoint reuse binds both',
        immutable_artifacts={name: sha256(ctx.output_path(name)) for name in sorted(set(artifacts))},
        scientific_code={'scripts/' + name: sha256(ctx.output_path('scripts/' + name)) for name in SCIENTIFIC_CODE},
        formal_real_fit_started_at_freeze=False)
    protocol['content_sha256'] = canonical_hash(protocol)
    # Validate all local source originals/snapshots/baselines before writing the first freeze.
    verify_sources(ctx, json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text()))
    verify_evidence(ctx, json.loads(ctx.output_path('01_data/06_manifests/method_evidence_manifest.json').read_text()))
    verify_readonly(ctx, json.loads(ctx.output_path('12_reproducibility/readonly_baseline.json').read_text()))
    write_json(path, protocol, immutable=True)
    verify_protocol(ctx)
    write_json(ctx.output_path('00_protocol/protocol_freeze_receipt.json'), {
        'status': 'PASS', 'content_sha256': protocol['content_sha256'],
        'protocol_file_sha256': sha256(path), 'before_first_real_fit': True}, immutable=True)
    return protocol


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    protocol = freeze_protocol(Context(root, root / 'step8'))
    print(json.dumps({'prefit_freeze': protocol['status'], 'sha256': protocol['content_sha256'],
                      'main_experiments': protocol['main_experiments'], 'formal_real_fit_started': False}, indent=2))
