"""Read-only visual ranges with unambiguous workbook/split provenance."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import pandas as pd
from .context import Context
from .workbooks import preview_existing, cell_name
from .sources import write_json, sha256


def scoped_previews(ctx):
    manifest = json.loads(ctx.output_path('reports/workbook_cell_verification.json').read_text())
    jobs = []
    for receipt in manifest['workbooks']:
        relative = receipt['path']
        if sha256(ctx.output_path(relative)) != receipt['sha256']:
            raise ValueError('viewing workbook changed after cell verification')
        if '/04_model_inputs/' not in relative:
            continue
        source = ctx.output_path(relative).with_suffix('.parquet')
        full = source.stem.endswith('_full_view')
        if full:
            source = source.with_name(source.stem.removesuffix('_full_view') + '.parquet')
        frame = pd.read_parquet(source)
        sheet = 'full_view' if full else 'X'
        ranges = [dict(sheet=sheet, range='A1:E6', tag='entry')]
        numeric = next(index for index, name in enumerate(frame.columns)
                       if pd.api.types.is_numeric_dtype(frame[name]))
        start, end = numeric + 1, min(numeric + 5, len(frame.columns))
        ranges.append(dict(sheet=sheet, range=f'{cell_name(1, start)}:{cell_name(6, end)}', tag='numeric'))
        if 'x_p5_params_per_layer' in frame.columns:
            start = frame.columns.get_loc('x_p5_params_per_layer') + 1
            ranges.append(dict(sheet=sheet, range=f'{cell_name(1, start)}:{cell_name(6, start + 1)}', tag='per_layer'))
        if 'x_p5_kv_mean_request_bytes' in frame.columns:
            start = frame.columns.get_loc('x_p5_prefill_projection_flop_per_request') + 1
            ranges.append(dict(sheet=sheet, range=f'{cell_name(1, start)}:{cell_name(6, len(frame.columns))}', tag='physics'))
        jobs.append((relative, ranges))
    jobs.append(('01_data/02_master/paper_master_all_features.xlsx',
                 [dict(sheet='level_support', range='A1:D13', tag='complete_support')]))
    contract = pd.read_csv(ctx.output_path('02_feature_engineering/feature_contract.csv'))
    row = int(contract.index[contract.feature_name.eq('x_p5_params_per_layer')][0]) + 2
    jobs.append(('02_feature_engineering/feature_contract.xlsx',
                 [dict(sheet='feature_contract', range='F1:H6', tag='unit_headers'),
                  dict(sheet='feature_contract', range=f'F{row}:H{row+1}', tag='billion_per_layer_units')]))
    output = []
    def run(job):
        return preview_existing(ctx, *job)
    with ThreadPoolExecutor(max_workers=3) as executor:
        for job, previews in zip(jobs, executor.map(run, jobs)):
            output.extend(previews)
            print(json.dumps({'readonly_preview': job[0], 'ranges': len(previews)}), flush=True)
    receipt = {'status': 'RENDERED_PENDING_VISUAL_REVIEW', 'previews': output,
               'xlsx_bytes_unchanged': True, 'reason': 'split-distinct entry/critical numeric ranges; no regenerated canonical data'}
    write_json(ctx.output_path('reports/workbook_scoped_previews.json'), receipt, immutable=True)
    return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    scoped_previews(Context(root, root / 'step8'))
