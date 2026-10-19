"""Post-core supplementary isolation. Importing performs no analysis or fitting."""
import json
from pathlib import Path
import re
from datetime import datetime,timezone
from .sources import sha256,write_json


def require_core_pass(ctx):
    path=ctx.output_path('reports/core_gate_report.json')
    if not path.exists():raise ValueError('supplementary waits for real core PASS')
    record=json.loads(path.read_text(encoding='utf-8'))
    gates=record.get('gates',[])
    if (record.get('core_status')!='PASS' or record.get('tests_status')!='PASS' or record.get('review_status')!='PASS'
            or len(gates)!=14 or {g['gate'] for g in gates}!=set(range(1,15))
            or not all(g['status']=='PASS' for g in gates)):
        raise ValueError('supplementary waits for all14gates/tests/single-review core PASS')
    return record


def case_path(ctx,name):
    if not re.fullmatch(r'[a-z][a-z0-9_]*',name):raise ValueError('invalid supplementary case/output alias')
    return ctx.output_path('11_supplementary/'+name)


def exante_legal(provenance):
    return (provenance.get('known_before_execution') is True
            and provenance.get('uses_actual_output') is False
            and isinstance(provenance.get('source_sha256'),str)
            and bool(re.fullmatch('[a-f0-9]{64}',provenance['source_sha256']))
            and bool(provenance.get('semantics')))


def assert_core_identity(ctx,before):
    if any(sha256(ctx.output_path(name))!=digest for name,digest in before.items()):
        raise ValueError('supplementary attempted to change frozen core artifact')


def capture_case(ctx,name,operation,before):
    """Called only by a guarded runner; preserves failed cases, never core state."""
    root=case_path(ctx,name)
    assert_core_identity(ctx,before)
    try:
        result=operation()
    except (ValueError,RuntimeError,KeyError,FileNotFoundError) as error:
        result=dict(status='FAIL',error=type(error).__name__+': '+str(error))
    assert_core_identity(ctx,before)
    result=dict(result,case=name,created_at_utc=datetime.now(timezone.utc).isoformat(),core_artifacts_unchanged=True)
    write_json(root/'case_receipt.json',result)
    return result
