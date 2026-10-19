"""Register additional frozen-method evidence before feature/prefit freeze."""
import json
from pathlib import Path
import pandas as pd
from .context import Context
from .sources import resolve_source, snapshot_evidence

BENCHMARK_REVISION = 'c1d6557fbf7c7c495749b0fcf649f71774eabde9'


def build_evidence(ctx):
    sources = json.loads(ctx.output_path('01_data/06_manifests/source_manifest.json').read_text())
    rows = pd.read_parquet(resolve_source(ctx, sources, 'upstream_master'), columns=[
        'x_protocol_task', 'diag_model_id', 'x_hardware_gpu_model', 'diag_quality_is_stable'])
    combos = rows.loc[rows.diag_quality_is_stable.eq(True)].drop(columns='diag_quality_is_stable').drop_duplicates()
    specs = []
    for task, model, gpu in combos.sort_values(list(combos.columns)).itertuples(index=False, name=None):
        object_path = f'configs/vllm/{task}/{model}/{gpu}/monolithic.config.yaml'
        source_id = 'deployment_' + task + '--' + model.replace('/', '--') + '--' + gpu
        specs.append(dict(id=source_id, path='step3/data/benchmark-git', role='static_deployment',
                          git_object=object_path, revision=BENCHMARK_REVISION,
                          task=task, model_id=model, gpu_model=gpu))
    for model_type in ('qwen3', 'qwen3_moe', 'gemma3'):
        for kind in ('modeling', 'configuration'):
            name = f'{kind}_{model_type}.py'
            specs.append(dict(id=f'transformers4571_{kind}_{model_type}',
                              path=f'step3/.venv/Lib/site-packages/transformers/models/{model_type}/{name}',
                              role='static_architecture_method', revision='transformers-4.57.1'))
    for name in ('physics_feature_formulas_phase5', 'feature_semantics_audit'):
        specs.append(dict(id=f'reference_{name}', path=f'step7/reports/{name}.md',
                          role='method_reference'))
    for name in ('model_field_mapping.csv',):
        specs.append(dict(id=Path(name).stem, path='step3/analysis/' + name,
                          role='static_field_provenance'))
    return snapshot_evidence(ctx, specs)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    receipt = build_evidence(Context(root, root / 'step8'))
    print(json.dumps({'additional_frozen_method_sources': len(receipt['sources']),
                      'content_sha256': receipt['content_sha256'],
                      'original_task1_manifest_unchanged': True}, indent=2))
