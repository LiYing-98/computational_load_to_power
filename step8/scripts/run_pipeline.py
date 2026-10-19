"""Single-owner resumable canonical Development driver; no Confirmatory fitting/evaluation."""
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import json
import multiprocessing
import os
from pathlib import Path
import traceback
from .context import Context
from .sources import canonical_hash, sha256, write_json
from .process_lock import ProcessLease, identity
from .registry import freeze_registry, verify_stage, load_development
from .development import run_cell
from .audit_development import audit_cell, audit_matrix


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--stage', choices=['main', 'matched'], default='main')
    result.add_argument('--resume', action='store_true', help='all runs are fingerprint-verified resumable')
    result.add_argument('--verify-only', action='store_true', help='zero fit, verify completed cells and independently audit')
    result.add_argument('--prepare-only', action='store_true')
    result.add_argument('--baseline-smoke', action='store_true')
    result.add_argument('--workers', type=int, default=3)
    return result


def validate_options(args):
    if args.workers not in (1, 2, 3):
        raise ValueError('prefit resource budget permits only1–3 workers')
    if args.verify_only and (args.prepare_only or args.baseline_smoke):
        raise ValueError('verify-only cannot prepare missing state or run baseline smoke')
    if args.baseline_smoke and args.stage != 'main':
        raise ValueError('baseline smoke is a main experiment')


def select_definitions(definitions, stage, baseline):
    selected = [item for item in definitions if item['stage'] == stage]
    if baseline:
        selected = [item for item in selected if item['algorithm'] == 'DummyMean'
                    and item['level'] == 'L0' and item['target_strategy'] == 'T-total']
    return selected


def _now():
    return datetime.now(timezone.utc).isoformat()


def _context(repo):
    root = Path(repo)
    return Context(root, root / 'step8')


def _worker(repo, definition, expected_stage_hash, verify_only=False):
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    ctx = _context(repo)
    registry, stage = verify_stage(ctx, verify_upstream=False)
    if stage['content_sha256'] != expected_stage_hash or definition not in registry['experiments']:
        raise ValueError('worker registry/stage authority mismatch')
    spec = json.loads(ctx.output_path('02_feature_engineering/feature_contract.json').read_text(encoding='utf-8'))['levels'][definition['level']]
    pool = json.loads(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json').read_text(encoding='utf-8'))['algorithms'][definition['algorithm']]
    data = load_development(ctx, definition, registry)
    status_path = ctx.output_path('logs/fit_status/' + definition['experiment_id'] + '.json')
    count = 0
    def on_complete(event):
        nonlocal count
        count += 1
        write_json(status_path, dict(event, new_fit_count=count, at_utc=_now(), identity=identity()))
    return run_cell(ctx, definition, data, spec, pool,
                    {'protocol': stage['protocol_content_sha256'], 'stage': expected_stage_hash},
                    on_fit_complete=on_complete, verify_only=verify_only)


def _update_state(ctx, stage_name, completed, pending, failed, new_fits, running=True):
    progress = dict(stage=stage_name, completed_count=len(completed), completed=sorted(completed),
                    pending=sorted(pending), failures=failed, new_fits_this_driver=new_fits,
                    updated_at_utc=_now(), owner=identity(), status='running' if running else ('failed' if failed else 'complete'))
    write_json(ctx.output_path('reports/matrix_progress.json'), progress)
    write_json(ctx.output_path('reports/matrix_failures.json'), failed)
    path = ctx.output_path('reports/pipeline_state.json')
    state = json.loads(path.read_text(encoding='utf-8'))
    state.update(current_stage=f'task{6 if stage_name == "main" else 7}_{stage_name}_development',
                 formal_training_started=True, status='in_progress' if running or not failed else 'failed',
                 matrix_completed=len(completed), matrix_failed=len(failed), updated_at_utc=_now())
    write_json(path, state)


def run(ctx, args):
    validate_options(args)
    with ProcessLease(ctx, f'canonical Development {args.stage}'):
        if args.verify_only:
            registry, stage = verify_stage(ctx)
        else:
            registry, stage = freeze_registry(ctx)
        if args.prepare_only:
            return dict(status='PREFIT_REGISTRY_AND_ACTUAL_STAGE_CODE_FROZEN', real_fits=0,
                        experiment_count=len(registry['experiments']), stage_sha256=stage['content_sha256'])
        if args.stage == 'matched':
            gate = ctx.output_path('reports/main_development_audit.json')
            if not gate.exists() or json.loads(gate.read_text(encoding='utf-8'))['status'] != 'PASS':
                raise ValueError('matched analysis waits for main independent audit PASS')
        definitions = select_definitions(registry['experiments'], args.stage, args.baseline_smoke)
        if not definitions:
            raise ValueError('empty registered experiment stage')
        specs = json.loads(ctx.output_path('02_feature_engineering/feature_contract.json').read_text(encoding='utf-8'))['levels']
        pools = json.loads(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json').read_text(encoding='utf-8'))['algorithms']
        if args.verify_only:
            before = {item['experiment_id']: sha256(ctx.output_path(item['relative_dir'] + '/completion_receipt.json')) for item in definitions}
            for definition in definitions:
                result = _worker(str(ctx.repo_root), definition, stage['content_sha256'], True)
                if result['new_fit_count'] != 0:
                    raise ValueError('verify-only unexpectedly fitted')
            audit = audit_matrix(ctx, registry, args.stage, definitions, specs, pools)
            after = {item['experiment_id']: sha256(ctx.output_path(item['relative_dir'] + '/completion_receipt.json')) for item in definitions}
            if before != after:
                raise ValueError('verify-only changed scientific outputs')
            receipt = dict(status='PASS', real_fits=0, unchanged_scientific_receipts=True, n_experiments=len(definitions),
                           stage_sha256=stage['content_sha256'], at_utc=_now())
            write_json(ctx.output_path(f'reports/{args.stage}_resume_verify_only.json'), receipt)
            return receipt
        if args.baseline_smoke:
            definition = definitions[0]
            marker = ctx.output_path('reports/formal_training_started.json')
            if not marker.exists():
                write_json(marker, dict(at_utc=_now(), owner=identity(),
                                        first_experiment=definition['experiment_id'],
                                        protocol_sha256=stage['protocol_content_sha256'],
                                        stage_sha256=stage['content_sha256'],
                                        event='first_real_fit_authorized_after_all_prefit_freezes'), immutable=True)
            first = _worker(str(ctx.repo_root), definition, stage['content_sha256'])
            before = sha256(ctx.output_path(definition['relative_dir'] + '/completion_receipt.json'))
            second = _worker(str(ctx.repo_root), definition, stage['content_sha256'], True)
            after = sha256(ctx.output_path(definition['relative_dir'] + '/completion_receipt.json'))
            if second['new_fit_count'] != 0 or before != after:
                raise ValueError('baseline resume unexpectedly fitted/changed output')
            check = audit_cell(ctx, definition, load_development(ctx, definition, registry), specs[definition['level']], pools[definition['algorithm']])
            receipt = dict(status='PASS', first_run_new_fits=first['new_fit_count'], resume_new_fits=0,
                           scientific_artifacts_unchanged=True, audit=check, at_utc=_now())
            write_json(ctx.output_path('reports/real_baseline_resume_receipt.json'), receipt)
            return receipt
        baseline = ctx.output_path('reports/real_baseline_resume_receipt.json')
        if (not baseline.exists() or json.loads(baseline.read_text(encoding='utf-8'))['status'] != 'PASS'
                or not ctx.output_path('reports/formal_training_started.json').exists()):
            raise ValueError('main matrix requires actual baseline/resume evidence')
        completed, pending, failures, new_fits = [], {item['experiment_id'] for item in definitions}, {}, 0
        for definition in definitions:
            if ctx.output_path(definition['relative_dir'] + '/completion_receipt.json').exists():
                _worker(str(ctx.repo_root), definition, stage['content_sha256'], True)
                completed.append(definition['experiment_id']); pending.remove(definition['experiment_id'])
        _update_state(ctx, args.stage, completed, pending, failures, new_fits)
        with ProcessPoolExecutor(max_workers=args.workers, mp_context=multiprocessing.get_context('spawn')) as executor:
            futures = {executor.submit(_worker, str(ctx.repo_root), definition, stage['content_sha256']): definition
                       for definition in definitions if definition['experiment_id'] in pending}
            while futures:
                done, _ = wait(futures, timeout=30, return_when=FIRST_COMPLETED)
                for future in done:
                    definition = futures.pop(future)
                    eid = definition['experiment_id']
                    try:
                        result = future.result()
                        new_fits += result['new_fit_count']; completed.append(eid)
                        print(json.dumps(dict(event='experiment_complete', experiment_id=eid,
                                              completed=len(completed), total=len(definitions), new_fits=result['new_fit_count'])), flush=True)
                    except Exception as error:
                        failures[eid] = dict(type=type(error).__name__, message=str(error), traceback=traceback.format_exc(), at_utc=_now())
                        print(json.dumps(dict(event='experiment_failed', experiment_id=eid, message=str(error))), flush=True)
                    pending.remove(eid)
                _update_state(ctx, args.stage, completed, pending, failures, new_fits)
        _update_state(ctx, args.stage, completed, pending, failures, new_fits, running=False)
        if failures:
            raise RuntimeError('registered experiments failed; downstream selection prohibited; inspect matrix_failures.json')
        audit = audit_matrix(ctx, registry, args.stage, definitions, specs, pools)
        return dict(status='DEVELOPMENT_STAGE_PASS', stage=args.stage, experiment_count=len(completed),
                    independent_audited_fits=audit['fits_checked'], new_fits_this_driver=new_fits)


def main():
    args = parser().parse_args()
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(run(Context(root, root / 'step8'), args), indent=2), flush=True)


if __name__ == '__main__':
    main()
