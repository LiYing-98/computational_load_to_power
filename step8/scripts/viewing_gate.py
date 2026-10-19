"""Persist an explicit human/model visual inspection attestation, never infer it."""
import json
from datetime import datetime, timezone
from .sources import sha256, write_json


def record_review(ctx, export_path, qa_note, inspected_paths, output_path):
    source = ctx.output_path(export_path)
    export = json.loads(source.read_text(encoding='utf-8'))
    if export['status'] != 'ALL_CELLS_PASS_VISUAL_REVIEW_PENDING' or not export['all_cells_verified']:
        raise ValueError('full cell verification required before visual review')
    previews = export['previews']
    expected = [item['path'] for item in previews]
    if len(expected) != len(set(expected)) or len(inspected_paths) != len(set(inspected_paths)) or set(inspected_paths) != set(expected):
        raise ValueError('actual inspection coverage must include every authored preview')
    books = {item['sha256'] for item in export['workbooks']}
    for item in export['workbooks']:
        if sha256(ctx.output_path(item['path'])) != item['sha256']:
            raise ValueError('workbook hash changed after cell verification')
    if sum(item['cells_compared'] for item in export['workbooks']) != export['cells_compared']:
        raise ValueError('cell coverage count mismatch')
    for item in previews:
        if item['source_workbook_sha256'] not in books or sha256(ctx.output_path(item['path'])) != item['sha256']:
            raise ValueError('preview hash or source binding changed')
    note = ctx.output_path(qa_note)
    if not note.read_text(encoding='utf-8').strip():
        raise ValueError('actual review findings required')
    result = dict(status='PASS', visual_review_complete=True, all_cells_verified=True,
                  workbook_count=export['workbook_count'], cells_compared=export['cells_compared'],
                  inspected_preview_count=len(inspected_paths), inspected_paths=inspected_paths,
                  export_path=export_path, export_receipt_sha256=sha256(source), qa_note=qa_note, qa_note_sha256=sha256(note),
                  reviewed_at_utc=datetime.now(timezone.utc).isoformat(),
                  workbooks=export['workbooks'], previews=previews,
                  attestation='Explicit actual visual review of scoped entries and critical ranges; not every cell visually inspected',
                  xlsx_used_for_modeling=False)
    write_json(ctx.output_path(output_path), result, immutable=True)
    return result


def verify_review(ctx, relative_path):
    result=json.loads(ctx.output_path(relative_path).read_text(encoding='utf-8'))
    if result['status']!='PASS' or not result['visual_review_complete'] or not result['all_cells_verified']:
        raise ValueError('actual full-cell and visual review required')
    if sha256(ctx.output_path(result['export_path']))!=result['export_receipt_sha256'] or sha256(ctx.output_path(result['qa_note']))!=result['qa_note_sha256']:
        raise ValueError('review source/note hash changed')
    if set(result['inspected_paths'])!={p['path'] for p in result['previews']}:
        raise ValueError('inspection coverage mismatch')
    books={item['sha256'] for item in result['workbooks']}
    for item in result['workbooks']:
        if sha256(ctx.output_path(item['path']))!=item['sha256']:
            raise ValueError('reviewed workbook hash changed')
    for item in result['previews']:
        if sha256(ctx.output_path(item['path']))!=item['sha256'] or item['source_workbook_sha256'] not in books:
            raise ValueError('reviewed preview hash/source changed')
    return result
