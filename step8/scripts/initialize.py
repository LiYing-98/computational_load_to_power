"""Task1 CLI: local sources only. It never invokes training or network clients."""
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import sys
from .context import Context, METHOD_FILES
from .sources import (canonical_hash, freeze_readonly, sha256, snapshot_sources,
                      verify_readonly, verify_sources, write_json)

PLANNING_FILES = {
    'README.md', '00_protocol/Codex_Step8_Canonical_Paper_Modeling_Taskbook.md',
    '00_protocol/taskbook_reference.json', 'docs/2026-10-15-step8-canonical-implementation-plan.md',
    'reports/execution_ledger.md', 'reports/pipeline_state.json', 'reports/progress.md',
    '__init__.py', 'scripts/__init__.py', 'scripts/context.py', 'scripts/sources.py',
    'scripts/initialize.py', 'tests/test_sources.py', '.gitignore', '.gitattributes',
}


def specifications(ctx):
    named = {
        'upstream_master': 'step3/analysis/master_feature_table.parquet',
        'feature_roles': 'step3/analysis/feature_role_manifest.json',
        'planned_provenance': 'step3/analysis/planned_workload_provenance.json',
        'effective_provenance': 'step3/analysis/effective_workload_provenance.json',
        'architecture': 'step3/analysis/model_architecture_features.parquet',
        'planned_features': 'step3/analysis/planned_workload_features.parquet',
        'effective_features': 'step3/analysis/effective_workload_features.parquet',
        'static_manifest': 'step3/analysis/source_manifest.json',
        'model_revisions': 'step3/config/model_revisions.json',
        'model_field_map': 'step3/config/canonical_model_field_map.json',
        'source_code_hashes': 'step3/config/source_hashes.json',
        'planned_chat_requests': 'step2/data/planned_requests/lm-arena-chat.json',
        'planned_code_requests': 'step2/data/planned_requests/sourcegraph-fim.json',
        'gpu_specs': 'step5/config/gpu_hardware_specs.json',
        'gpu_sources': 'step5/config/hardware_source_manifest.json',
        'holdout': 'step6/config/confirmatory_model_holdout.json',
        'lineage_taxonomy': 'step6/config/lineage_taxonomy.json',
    }
    specs = [dict(id=key, path=value, role='raw_data', policy='copied')
             for key, value in named.items()]
    # Task1 original five config sources remain unchanged. Further pre-fit method
    # evidence is separately registered by evidence.py, preserving this receipt.
    for name in sorted(p for p in METHOD_FILES if p.startswith('step7/config/')):
        specs.append(dict(id='method_' + Path(name).stem, path=name,
                          role='method_reference', policy='copied'))
    # Static source manifests establish revisions; no model weights are read.
    static = json.loads((ctx.repo_root / named['static_manifest']).read_text(encoding='utf-8-sig'))
    revisions = {item['source_id']: item.get('revision') for item in static['sources']
                 if item['source_type'] == 'model_static'}
    for path in sorted((ctx.repo_root / 'step3/data/static_models').glob('*/config.json')):
        model_id = path.parent.name.replace('--', '/', 1)
        specs.append(dict(id='config_' + path.parent.name, path=path.relative_to(ctx.repo_root).as_posix(),
                          role='static_model_config', policy='copied', revision=revisions.get(model_id),
                          model_id=model_id))
    for kind in ('planned', 'effective'):
        for path in sorted((ctx.repo_root / f'step3/data/{kind}_vectors').glob('*.json')):
            specs.append(dict(id=f'{kind}_vector_' + path.stem,
                              path=path.relative_to(ctx.repo_root).as_posix(),
                              role='frozen_token_lengths', policy='copied'))
    gpqa = ('step3/data/hf_cache/datasets--Idavidrein--gpqa/snapshots/'
            '633f5ee89ab8ad4522a9f850766b73f62147ffdd/gpqa_diamond.csv')
    specs.append(dict(id='gpqa_diamond', path=gpqa, role='restricted_request_reference',
                      policy='referenced', revision='633f5ee89ab8ad4522a9f850766b73f62147ffdd',
                      redistribution='local_reference_only'))
    return specs


def initialize(ctx):
    receipt_path = ctx.output_path('12_reproducibility/task1_receipt.json')
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        manifest = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
        baseline = json.loads(ctx.output_path('12_reproducibility/readonly_baseline.json').read_text())
        verify_sources(ctx, manifest)
        verify_readonly(ctx, baseline)
        if manifest['content_sha256'] != receipt['source_manifest_sha256']:
            raise ValueError('Task1 receipt/source mismatch')
        return receipt
    ctx.validate_initial_files(PLANNING_FILES)
    names = subprocess.check_output(['git', 'ls-files', '-z', '--',
                                    *[f'step{i}' for i in range(1, 8)]], cwd=ctx.repo_root).decode().split('\0')
    # Add untracked nonignored historical files; ignored caches are not exhaustively scanned.
    visible = subprocess.check_output(['rg', '--files', *[f'step{i}' for i in range(1, 8)]],
                                      cwd=ctx.repo_root).decode('utf-8').splitlines()
    names = sorted(set(name.replace('\\', '/') for name in names + visible if name))
    baseline = freeze_readonly(ctx, names)
    manifest = snapshot_sources(ctx, specifications(ctx))
    packages = {}
    for name in ('numpy', 'pandas', 'scikit-learn', 'pyarrow', 'matplotlib', 'nbclient', 'nbconvert',
                 'xgboost', 'catboost', 'openpyxl'):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = 'not_on_default_path; resolve locally before Task5'
    environment = {'python': sys.version, 'executable': sys.executable, 'platform': platform.platform(),
                   'packages': packages, 'pycache_policy': 'PYTHONDONTWRITEBYTECODE=1',
                   'existing_runtime_read_only': True, 'network_reads': 0}
    write_json(ctx.output_path('12_reproducibility/environment_snapshot.json'), environment)
    ctx.output_path('12_reproducibility/environment_snapshot.txt').write_text(
        json.dumps(environment, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    verify_sources(ctx, manifest)
    verify_readonly(ctx, baseline)
    receipt = {'task': 1, 'status': 'PASS', 'source_count': len(manifest['sources']),
               'source_manifest_sha256': manifest['content_sha256'],
               'readonly_file_count': len(baseline['files']), 'readonly_sha256': baseline['content_sha256'],
               'baseline_scope': 'all tracked plus nonignored Step1–7 files, actual referenced ignored sources separately hashed',
               'git_base': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ctx.repo_root).decode().strip(),
               'network_reads': 0, 'formal_training_started': False}
    write_json(receipt_path, receipt, immutable=True)
    return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(initialize(Context(root, root / 'step8')), ensure_ascii=False, indent=2))
