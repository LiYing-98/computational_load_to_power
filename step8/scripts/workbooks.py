"""One-way static viewing exports with independent OOXML cell verification."""
import json
import math
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime, timezone
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd
from .context import Context
from .sources import write_json, sha256
from .splits import IDENTITY

NODE = Path(r'C:\Users\CPECC\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe')
MODULE_WORK = Path(__file__).resolve().parents[1]
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def scalar(value):
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if pd.isna(value):
        return None
    if hasattr(value, 'item'):
        value = value.item()
    if isinstance(value, str) and len(value) > 32767:
        raise ValueError('Excel text exceeds limit; use a complete canonical membership reference, never truncate')
    return value


def read_workbook_cells(path):
    """Read saved OOXML independently of the exporting JS library."""
    result = {}
    with zipfile.ZipFile(path) as archive:
        shared = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            for element in ET.fromstring(archive.read('xl/sharedStrings.xml')).findall('m:si', NS):
                shared.append(''.join(t.text or '' for t in element.iterfind('.//m:t', NS)))
        relationships = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        targets = {element.attrib['Id']: element.attrib['Target'] for element in relationships}
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        for sheet in workbook.find('m:sheets', NS):
            target = targets[sheet.attrib['{' + NS['r'] + '}id']]
            target = target.lstrip('/') if target.startswith('/') else 'xl/' + target
            cells = {}
            for cell in ET.fromstring(archive.read(target)).findall('.//m:sheetData/m:row/m:c', NS):
                if cell.find('m:f', NS) is not None:
                    raise ValueError('viewing-only workbook contains a formula')
                value = cell.find('m:v', NS)
                kind = cell.attrib.get('t')
                if kind == 'inlineStr':
                    parsed = ''.join(t.text or '' for t in cell.iterfind('.//m:t', NS))
                elif value is None or value.text is None:
                    parsed = None
                elif kind == 's':
                    parsed = shared[int(value.text)]
                elif kind == 'b':
                    parsed = value.text == '1'
                elif kind in ('str', 'e'):
                    parsed = value.text
                else:
                    parsed = float(value.text)
                cells[cell.attrib['r']] = parsed
            result[sheet.attrib['name']] = cells
    return result


def cell_name(row, column):
    letters = ''
    while column:
        column, remainder = divmod(column - 1, 26)
        letters = chr(65 + remainder) + letters
    return f'{letters}{row}'


def verify_workbook(path, frames):
    cells = read_workbook_cells(path)
    if set(cells) != set(frames):
        raise ValueError('workbook sheet set mismatch')
    compared = 0
    for name, frame in frames.items():
        expected = [list(frame.columns)] + [[scalar(v) for v in row] for row in frame.itertuples(index=False, name=None)]
        for ri, row in enumerate(expected, 1):
            for ci, want in enumerate(row, 1):
                actual = cells[name].get(cell_name(ri, ci))
                if isinstance(want, (int, float)) and not isinstance(want, bool):
                    equal = isinstance(actual, (float, int)) and math.isclose(want, actual, rel_tol=1e-12, abs_tol=1e-10)
                else:
                    equal = actual == want
                if not equal:
                    raise ValueError(f'workbook/canonical cell mismatch: {name}!{cell_name(ri, ci)} expected={want!r}, actual={actual!r}')
                compared += 1
    return {'status': 'CELL_CONSISTENCY_PASS', 'cells_compared': compared}


def verify_export_completion(result, destination, frames):
    """A Windows post-export renderer fault is not treated as a clean process.

    Only the known abort code may be recovered, with an exact end-of-export
    receipt AND independent full saved-file cell verification. Everything else
    remains an error. The original nonzero exit is retained in the QA receipt.
    """
    receipt = None
    for line in result.stdout.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and 'output' in item:
            receipt = item
    valid_receipt = (receipt is not None and Path(receipt['output']).resolve() == destination.resolve()
                     and receipt.get('sheets') == len(frames) and destination.is_file())
    known_native_abort = result.returncode in (3221226505, -1073740791)
    if not valid_receipt or (result.returncode and not known_native_abort):
        raise RuntimeError(f'export incomplete rc={result.returncode}; stdout={result.stdout[-1200:]}; stderr={result.stderr[-2000:]}')
    verified = verify_workbook(destination, frames)
    verified['export_returncode'] = result.returncode
    verified['export_process_status'] = ('native_render_teardown_abort_after_verified_export'
                                          if known_native_abort else 'clean_exit')
    return verified


def write_view_workbook(ctx, relative_path, frames, render=True):
    destination = ctx.output_path(relative_path)
    if destination.exists():
        return verify_workbook(destination, frames)
    scratch = MODULE_WORK / '.runtime' / 'workbooks'
    scratch.mkdir(parents=True, exist_ok=True)
    payload = {'workRoot': str(ctx.work_root), 'output': str(destination), 'render': render,
               'previewRoot': str(ctx.output_path('reports/workbook_previews')),
               'sheets': [{'name': name, 'columns': list(frame.columns),
                           'rows': [[scalar(value) for value in row] for row in frame.itertuples(index=False, name=None)]}
                          for name, frame in frames.items()]}
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', suffix='.json', dir=scratch, delete=False) as stream:
        json.dump(payload, stream, ensure_ascii=False, allow_nan=False)
        payload_path = Path(stream.name)
    try:
        result = subprocess.run([str(NODE), str(Path(__file__).with_name('workbook_export.mjs')), str(payload_path)],
                                cwd=ctx.work_root, capture_output=True, text=True, encoding='utf-8')
        with (scratch / 'export_processes.jsonl').open('a', encoding='utf-8') as log:
            log.write(json.dumps({'at_utc': datetime.now(timezone.utc).isoformat(),
                                  'output': str(destination), 'returncode': result.returncode,
                                  'stdout': result.stdout[-2000:], 'stderr': result.stderr[-4000:]},
                                 ensure_ascii=False) + '\n')
        verification = verify_export_completion(result, destination, frames)
        if render:
            from PIL import Image
            for name in frames:
                preview = ctx.output_path('reports/workbook_previews') / (
                    destination.stem + '--' + name + '--' + destination.parent.name + '.png')
                with Image.open(preview) as picture:
                    picture.verify()
        return verification
    finally:
        payload_path.unlink(missing_ok=True)


def preview_existing(ctx, relative_path, ranges):
    """Read-only scoped rendering; unique names keep split/sheet provenance."""
    from PIL import Image
    source = ctx.output_path(relative_path)
    before = sha256(source)
    preview_root = ctx.output_path('reports/workbook_previews/scoped')
    prefix = Path(relative_path).with_suffix('').as_posix().replace('/', '__')
    requests = []
    for item in ranges:
        name = prefix + '__' + item['sheet'] + '__' + item['tag'] + '.png'
        requests.append(dict(item, path=str(preview_root / name)))
    payload = dict(mode='read_only_preview', workRoot=str(ctx.work_root), output=str(source),
                   previewRoot=str(preview_root), ranges=requests)
    scratch = MODULE_WORK / '.runtime/workbooks'
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', suffix='.json', dir=scratch, delete=False) as stream:
        json.dump(payload, stream, ensure_ascii=False)
        jobfile = Path(stream.name)
    try:
        process = subprocess.run([str(NODE), str(Path(__file__).with_name('workbook_export.mjs')), str(jobfile)],
                                 capture_output=True, text=True, encoding='utf-8', cwd=ctx.work_root)
        receipt = None
        for line in process.stdout.splitlines():
            try:
                candidate = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict) and candidate.get('mode') == 'read_only_preview':
                receipt = candidate
        if (process.returncode not in (0, 3221226505, -1073740791) or not receipt
                or Path(receipt['output']).resolve() != source.resolve()
                or receipt['previews'] != len(ranges) or sha256(source) != before):
            raise RuntimeError(f'read-only workbook preview failed rc={process.returncode}: {process.stderr[-2000:]}')
        results = []
        for item in requests:
            png = ctx.output_path(item['path'])
            with Image.open(png) as picture:
                picture.verify()
            results.append(dict(sheet=item['sheet'], range=item['range'], path=png.relative_to(ctx.work_root).as_posix(),
                                sha256=sha256(png), source_workbook_sha256=before,
                                render_returncode=process.returncode))
        return results
    finally:
        jobfile.unlink(missing_ok=True)


def build_workbooks(ctx):
    master = pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
    contract = pd.read_csv(ctx.output_path('02_feature_engineering/feature_contract.csv')).astype(object).where(lambda x: x.notna(), None)
    lineage = pd.read_csv(ctx.output_path('02_feature_engineering/raw_to_feature_lineage.csv')).astype(object).where(lambda x: x.notna(), None)
    support = pd.read_csv(ctx.output_path('03_splits/level_support_summary.csv'))
    summary = pd.read_csv(ctx.output_path('03_splits/split_summary.csv'))
    sources = []
    for name in ('source_manifest', 'method_evidence_manifest'):
        sources += json.loads(ctx.output_path(f'01_data/06_manifests/{name}.json').read_text())['sources']
    excluded = pd.read_csv(ctx.output_path('02_feature_engineering/excluded_postrun_fields.csv'))
    tasks = [
        ('01_data/02_master/paper_master_all_features.xlsx', {
            'runs_all': master, 'feature_contract': contract, 'raw_to_feature_lineage': lineage,
            'level_support': support, 'split_summary': summary, 'source_manifest': pd.DataFrame(sources),
            'excluded_fields': excluded}),
        ('02_feature_engineering/feature_contract.xlsx', {'feature_contract': contract}),
        ('02_feature_engineering/raw_to_feature_lineage.xlsx', {'raw_to_feature_lineage': lineage}),
        ('03_splits/split_summary.xlsx', {'split_summary': summary,
                                         'assignment': pd.read_csv(ctx.output_path('03_splits/development_confirmatory_split.csv'))}),
    ]
    inputs = json.loads(ctx.output_path('01_data/06_manifests/input_manifest.json').read_text())
    for item in inputs['datasets']:
        path = ctx.output_path(item['x_path'])
        frame = pd.read_parquet(path)
        tasks.append((path.with_suffix('.xlsx').relative_to(ctx.work_root).as_posix(), {'X': frame}))
        additional = master[IDENTITY + ['P_total', 'split', 'x_protocol_task', 'diag_model_family']]
        view = frame.merge(additional, on=IDENTITY, how='left', validate='one_to_one')
        tasks.append((path.with_name(path.stem + '_full_view.xlsx').relative_to(ctx.work_root).as_posix(), {'full_view': view}))
    receipts = []
    for relative, frames in tasks:
        check = write_view_workbook(ctx, relative, frames)
        receipts.append(dict(path=relative, sha256=sha256(ctx.output_path(relative)), **check))
        print(json.dumps({'workbook': relative, **check}), flush=True)
    receipt = {'status': 'CELLS_PASS_VISUAL_REVIEW_PENDING', 'workbooks': receipts,
               'workbook_count': len(receipts), 'cells_compared': sum(r['cells_compared'] for r in receipts),
               'training_reads_xlsx': False}
    write_json(ctx.output_path('reports/workbook_cell_verification.json'), receipt, immutable=True)
    return receipt


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    build_workbooks(Context(root, root / 'step8'))
