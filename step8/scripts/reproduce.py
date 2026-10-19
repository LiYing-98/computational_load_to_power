"""Source-forward staged orchestration and strict fingerprinted zero-fit verification."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import joblib
import pandas as pd
from .context import Context
from .sources import canonical_hash,sha256,write_json
from .orchestration_guard import assert_no_other_writers

PREFIT_ASSETS=tuple('00_protocol/'+name+'.md' for name in (
    'research_questions','study_boundary','ex_ante_rules','target_definitions',
    'modeling_protocol','confirmatory_protocol','feature_adjudication_evidence','metric_definitions'))


def require_prefit_assets(ctx):
    for name in PREFIT_ASSETS:
        if not ctx.output_path(name).is_file():raise ValueError('missing authored prefit asset: '+name)


def ensure_operational_state(ctx):
    path=ctx.output_path('reports/pipeline_state.json')
    if not path.exists():
        write_json(path,dict(schema_version='canonical-reproduction-1.0',status='in_progress',
                            current_stage='source_forward_prefit',global_primary_level=None,
                            core_status='PENDING',supplementary_status='not_started',
                            origin='explicit source-forward CLI; no automatic visual approval'))
    return json.loads(path.read_text(encoding='utf-8'))


def synthetic_smoke(ctx):
    if ctx.output_path('01_data/02_master/paper_master_all_features.parquet').exists():
        raise ValueError('synthetic smoke requires a separate clean synthetic repo/step8, never formal output')
    from .development import run_cell
    from .final_fit import run_final_cell,audit_final_cell
    from .metrics import restore_total,metrics_from_predictions
    from .audit_development import independent_metrics,assert_metrics
    from .splits import IDENTITY
    data=pd.DataFrame(dict(paper_row_id=[f'S{i:03}' for i in range(20)],run_key=[f'synthetic/{i:03}' for i in range(20)],
                           diag_model_id=[f'synthetic-model-{i//2}' for i in range(20)],x_num=[float(i) for i in range(20)],
                           x_category=['a','b']*10,x_hardware_num_gpus=[1.,4.]*10,P_total=[100.+3*i for i in range(20)]))
    raw=ctx.output_path('01_data/01_source_snapshot/synthetic.csv');raw.parent.mkdir(parents=True,exist_ok=True)
    data.to_csv(raw,index=False,lineterminator='\n')
    data=pd.read_csv(raw)  # real source-to-master forward read in a clean output
    master=ctx.output_path('01_data/02_master/synthetic_master.parquet');master.parent.mkdir(parents=True,exist_ok=True)
    data.to_parquet(master,index=False)
    spec=dict(columns=['x_num','x_hardware_num_gpus','x_category'],numeric=['x_num','x_hardware_num_gpus'],categorical=['x_category'])
    definition=dict(experiment_id='synthetic_ridge',relative_dir='05_development/synthetic_ridge',level='L0',
                    algorithm='Ridge',target_strategy='G-perGPU',synthetic=True,support_id='synthetic20')
    pool=[dict(alpha=.1),dict(alpha=1.)]
    parent=dict(source_sha256=sha256(raw),code_sha256=sha256(__file__),mode='bounded synthetic CLI, not full real candidate budget')
    nested=run_cell(ctx,definition,data,spec,pool,parent)
    lock=ctx.output_path('06_candidate_lock/synthetic_lock.json')
    write_json(lock,dict(algorithm='Ridge',target_strategy='G-perGPU',support='synthetic20',conf_used=False),immutable=True)
    final_definition=dict(definition,relative_dir='07_final_fit/synthetic_ridge')
    final=run_final_cell(ctx,final_definition,data,spec,pool,parent)
    audit_final_cell(ctx,final_definition,data,spec,pool)
    model=joblib.load(ctx.output_path(final_definition['relative_dir']+'/full_fit/model_pipeline.joblib'))
    X=data[IDENTITY+spec['columns']].iloc[:4].copy()
    X['paper_row_id']=[f'C{i}' for i in range(4)];X['run_key']=[f'synthetic/conf/{i}' for i in range(4)]
    X['diag_model_id']=[f'synthetic-conf-{i//2}' for i in range(4)]
    if set(X.diag_model_id)&set(data.diag_model_id):raise ValueError('synthetic heldout overlap')
    frame=X[IDENTITY].copy();frame['model_id']=frame.diag_model_id;frame['num_gpus']=X.x_hardware_num_gpus
    frame['y_pred_total']=restore_total(model.predict(X),X.x_hardware_num_gpus.to_numpy(),'G-perGPU')
    pred=ctx.output_path('08_confirmatory/predictions/synthetic.parquet');pred.parent.mkdir(parents=True,exist_ok=True)
    frame.to_parquet(pred,index=False)
    write_json(ctx.output_path('08_confirmatory/synthetic_prediction_freeze.json'),dict(prediction_sha256=sha256(pred),actual_y_read=False),immutable=True)
    frame['y_true_total']=[105.,110.,115.,120.]
    metric=metrics_from_predictions(frame);assert_metrics(metric,independent_metrics(frame))
    write_json(ctx.output_path('08_confirmatory/synthetic_metrics.json'),metric)
    before={p.relative_to(ctx.work_root).as_posix():sha256(p) for base in ('05_development','07_final_fit')
            for p in ctx.output_path(base).rglob('*') if p.is_file()}
    resumed=run_cell(ctx,definition,data,spec,pool,parent,verify_only=True)
    final_resumed=run_final_cell(ctx,final_definition,data,spec,pool,parent,verify_only=True)
    after={name:sha256(ctx.output_path(name)) for name in before}
    if before!=after:raise ValueError('synthetic checkpoint bytes changed on verify-only')
    result=dict(status='PASS',first_new_fit_count=nested['new_fit_count']+final['new_fit_count'],
                resume_new_fit_count=resumed['new_fit_count']+final_resumed['new_fit_count'],checkpoint_bytes_unchanged=before==after,
                rows=20,models=10,heldout_rows=4,heldout_models=2,source_sha256=sha256(raw),
                scope='one synthetic Ridge/two candidates; full8algorithms/original8budgets proven separately by real128cell audits',
                code_sha256=sha256(__file__))
    if result['first_new_fit_count']!=42 or result['resume_new_fit_count']!=0:
        raise ValueError('synthetic fresh/resume fit budget mismatch')
    write_json(ctx.output_path('reports/synthetic_forward_smoke.json'),result)
    return result


def run_module(ctx,module,*arguments):
    assert_no_other_writers(ctx)
    tag=module+'_'+('_'.join(arguments).replace('--','') or 'run')
    log=ctx.output_path('logs/reproduce_'+tag+'.log');log.parent.mkdir(parents=True,exist_ok=True)
    record=dict(module=module,arguments=list(arguments),started_at_utc=datetime.now(timezone.utc).isoformat(),log=log.relative_to(ctx.work_root).as_posix())
    write_json(ctx.output_path('reports/reproduction_process.json'),dict(status='starting',**record))
    environment=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
    with log.open('wb') as stream:
        process=subprocess.Popen([sys.executable,'-B','-m','step8.scripts.'+module,*arguments],cwd=ctx.repo_root,env=environment,
                                 stdout=stream,stderr=subprocess.STDOUT)
        import psutil
        actual=psutil.Process(process.pid)
        write_json(ctx.output_path('reports/reproduction_process.json'),dict(status='active',pid=process.pid,
                   create_time=actual.create_time(),cmdline=actual.cmdline(),**record))
        rc=process.wait()
    write_json(ctx.output_path('reports/reproduction_process.json'),dict(status='complete' if rc==0 else 'failed',returncode=rc,**record))
    if rc:
        raise RuntimeError(f'{module} failed rc={rc}; inspect {log}')
    return log


def result_fingerprints(ctx):
    """Bind immutable root receipts plus all numerical/presentation outputs and fit logs.

    The verify-only drivers additionally verify EVERY file named by the sealed
    cell receipts. This compact before/after identity is not a replacement for
    those full inventories.
    """
    from .registry import verify_stage
    registry,_=verify_stage(ctx)
    names=set()
    for receipt in ('00_protocol/protocol_freeze.json','00_protocol/development_stage_freeze.json',
                    '06_candidate_lock/candidate_lock_receipt.json','06_candidate_lock/per_level_candidates.json',
                    '06_candidate_lock/transition_comparators.json','07_final_fit/final_fit_registry.json',
                    '07_final_fit/all_final_fits_receipt.json','08_confirmatory/predictions_frozen_receipt.json',
                    '08_confirmatory/evaluation_receipt.json','10_paper_outputs/paper_source_receipt.json'):
        if ctx.output_path(receipt).exists():names.add(receipt)
    names.update(d['relative_dir']+'/completion_receipt.json' for d in registry['experiments'])
    final=json.loads(ctx.output_path('07_final_fit/final_fit_registry.json').read_text(encoding='utf-8'))
    names.update(d['relative_dir']+'/completion_receipt.json' for d in final['fits'])
    for root in ('01_data/04_model_inputs','01_data/03_targets','08_confirmatory','10_paper_outputs','notebooks'):
        names.update(p.relative_to(ctx.work_root).as_posix() for p in ctx.output_path(root).rglob('*') if p.is_file() and not p.name.endswith('.inspect.ndjson'))
    for root in ('05_development','07_final_fit'):
        names.update(p.relative_to(ctx.work_root).as_posix() for p in ctx.output_path(root).rglob('fit_attempts.jsonl'))
    return {name:sha256(ctx.output_path(name)) for name in sorted(names)}


def verify_only(ctx):
    # Missing authoritative receipt stops before dispatch, not an implicit fit.
    for name in ('07_final_fit/all_final_fits_receipt.json','08_confirmatory/evaluation_receipt.json','reports/notebook_execution_receipt.json'):
        if not ctx.output_path(name).exists():raise ValueError('verify-only incomplete real artifact: '+name)
    assert_no_other_writers(ctx)
    before=result_fingerprints(ctx)
    state_path=ctx.output_path('reports/pipeline_state.json')
    prior_state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else None
    for stage in ('main','matched'):
        run_module(ctx,'run_pipeline','--stage',stage,'--resume','--verify-only')
    run_module(ctx,'final_fit','--resume','--verify-only')
    proof=json.loads(ctx.output_path('reports/final_fit_resume_verify_only.json').read_text(encoding='utf-8'))
    if proof['new_fits']!=0:raise ValueError('real final verify-only fitted a model')
    after=result_fingerprints(ctx)
    if before!=after:raise ValueError('real verify-only changed canonical artifact/fit-attempt identity')
    if prior_state is not None:write_json(state_path,prior_state)
    # Separate real subprocess and clean synthetic output, never mixed with real
    # model registry or claimed as a second full fresh scientific experiment.
    target=ctx.output_path('.runtime/forward_smoke')
    target.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as temporary:
        repo=Path(temporary);(repo/'step8').mkdir()
        entry=Path(__file__).resolve().parents[1]/'12_reproducibility/run_all.py'
        command=[sys.executable,'-B',str(entry),'--repo-root',str(repo),'--synthetic-smoke']
        completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        if completed.returncode:raise RuntimeError('fresh synthetic CLI failed: '+completed.stderr[-2500:])
        smoke=json.loads((repo/'step8/reports/synthetic_forward_smoke.json').read_text(encoding='utf-8'))
        write_json(ctx.output_path('12_reproducibility/synthetic_forward_smoke.json'),smoke)
    stages=['12_reproducibility/task1_receipt.json','03_splits/split_freeze.json',
            '02_feature_engineering/master_build_receipt.json','02_feature_engineering/feature_contract.json',
            '01_data/06_manifests/input_manifest.json','00_protocol/protocol_freeze.json',
            'reports/main_development_audit.json','reports/matched_development_audit.json',
            'reports/development_comparisons_receipt.json','reports/development_viewing_verification.json',
            '06_candidate_lock/candidate_lock_receipt.json','07_final_fit/all_final_fits_receipt.json',
            '08_confirmatory/predictions_frozen_receipt.json','08_confirmatory/evaluation_receipt.json',
            '10_paper_outputs/paper_source_receipt.json','reports/paper_figures_export_receipt.json']
    result=dict(status='PASS',created_at_utc=datetime.now(timezone.utc).isoformat(),new_fit_count=0,
                canonical_artifacts_unchanged=True,canonical_identity_file_count=len(before),canonical_identity_sha256=canonical_hash(before),
                full_cell_inventory_checked_by_verify_only_drivers=True,fresh_cli_smoke=smoke,
                forward_stage_receipts={name:sha256(ctx.output_path(name)) for name in stages},
                scope='historical actual zero-fit run; initial source-to-core stable scientific/paper receipts + separate bounded fresh synthetic CLI; current Notebook code/input/output/visual QA independently required by Gate14; not a second full real retraining',
                code_sha256=sha256(__file__))
    write_json(ctx.output_path('reports/reproducibility_receipt.json'),result)
    return result


def marker(ctx,count):
    from .workbooks import NODE
    path=Path(r'C:\Users\CPECC\.codex\plugins\cache\openai-primary-runtime\spreadsheets\26.1011.11113\skills\spreadsheets\container_tools\mark_artifact_operation_started.mjs')
    subprocess.run([str(NODE),str(path),'--operation-kind','create','--expected-output-count',str(count),'--output-format','xlsx'],check=True,cwd=ctx.repo_root)


def staged(ctx,stage):
    """Strict staged forward path. Actual manual visual attestations are barriers."""
    from .viewing_gate import verify_review
    if stage=='prepare':
        if ctx.output_path('00_protocol/protocol_freeze.json').exists():
            from .protocol import verify_protocol
            verify_protocol(ctx);return dict(status='PREFIT_ALREADY_FROZEN_UNCHANGED')
        require_prefit_assets(ctx)
        initialize_registered_package(ctx)
        ensure_operational_state(ctx)
        for module in ('evidence','splits','master','contract','levels'):run_module(ctx,module)
        if not ctx.output_path('reports/workbook_cell_verification.json').exists():
            marker(ctx,28);run_module(ctx,'workbooks');run_module(ctx,'qa_workbooks')
        return dict(status='NEEDS_ACTUAL_INPUT_VISUAL_QA',next='record source-bound Task4 verification, then --stage development')
    if stage=='development':
        if not ctx.output_path('reports/task4_verification.json').exists():raise ValueError('actual input visual QA required, not automatic approval')
        if ctx.output_path('00_protocol/protocol_freeze.json').exists():
            from .protocol import verify_protocol
            verify_protocol(ctx)
        else:
            for module in ('prepare_algorithms','protocol'):run_module(ctx,module)
        ensure_operational_state(ctx)
        baseline=ctx.output_path('reports/real_baseline_resume_receipt.json')
        if baseline.exists():
            if (json.loads(baseline.read_text(encoding='utf-8')).get('status')!='PASS'
                    or not ctx.output_path('reports/formal_training_started.json').exists()):
                raise ValueError('existing baseline evidence incomplete/failed; refuse implicit authorization')
        else:
            run_module(ctx,'run_pipeline','--stage','main','--baseline-smoke')
        for name in ('main','matched'):run_module(ctx,'run_pipeline','--stage',name,'--resume')
        if not ctx.output_path('reports/development_comparisons_receipt.json').exists():run_module(ctx,'comparisons')
        if not ctx.output_path('reports/development_workbook_export_receipt.json').exists():
            marker(ctx,9);run_module(ctx,'result_views')
        return dict(status='NEEDS_ACTUAL_DEVELOPMENT_VISUAL_QA',next='source-bound manual review, then --stage final')
    if stage=='final':
        verify_review(ctx,'reports/development_viewing_verification.json')
        run_module(ctx,'selection');run_module(ctx,'final_fit','--resume');run_module(ctx,'confirmatory','--mode','all')
        if not ctx.output_path('reports/confirmatory_workbook_export_receipt.json').exists():
            marker(ctx,2);run_module(ctx,'confirmatory_views')
        return dict(status='NEEDS_ACTUAL_CONFIRMATORY_VISUAL_QA',next='source-bound manual review, then --stage paper')
    if stage=='paper':
        verify_review(ctx,'reports/confirmatory_viewing_verification.json')
        if not ctx.output_path('reports/paper_figures_export_receipt.json').exists():run_module(ctx,'paper_figures')
        if not ctx.output_path('reports/paper_report_generation_receipt.json').exists():run_module(ctx,'paper_report')
        return dict(status='NEEDS_ACTUAL_PAPER_VISUAL_QA',next='actual8figure review, then --stage notebook')
    if stage=='notebook':
        qa=json.loads(ctx.output_path('reports/paper_visual_verification.json').read_text(encoding='utf-8'))
        if qa['status']!='PASS' or not qa['visual_review_complete']:raise ValueError('actual paper figure QA required')
        if not ctx.output_path('reports/notebook_execution_receipt.json').exists():run_module(ctx,'notebook')
        return dict(status='NEEDS_ACTUAL_HTML_VISUAL_QA_AND_FINAL_VALIDATION',next='manual HTML review; --resume --verify-only; tests;14gates;one independent wholebranch review')
    raise ValueError('unsupported canonical stage')


def verify_bootstrap_package(ctx):
    from .initialize import PLANNING_FILES
    manifest_path=ctx.output_path('12_reproducibility/bootstrap_package_manifest.json')
    if not manifest_path.exists():raise ValueError('fresh code package needs explicit bootstrap_package_manifest.json; never accept unknown results')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    for name,digest in manifest['files'].items():
        p=Path(name)
        valid=name in PREFIT_ASSETS or (name in PLANNING_FILES and not name.startswith('reports/')) or (
            p.parts[0] in ('scripts','tests') and p.suffix in ('.py','.mjs')) or (
            p.parts[0]=='docs' and p.suffix=='.md') or name in (
                '12_reproducibility/run_all.py','12_reproducibility/README.md',
                '12_reproducibility/requirements_frozen.txt')
        if not valid:raise ValueError('bootstrap permits registered code/asset paths only, not results: '+name)
        if sha256(ctx.output_path(name))!=digest:raise ValueError('bootstrap code/asset hash mismatch')
    ctx.validate_initial_files(set(manifest['files'])|{'12_reproducibility/bootstrap_package_manifest.json'})
    return manifest


def initialize_registered_package(ctx):
    from .initialize import initialize
    if ctx.output_path('12_reproducibility/task1_receipt.json').exists():return initialize(ctx)
    manifest=verify_bootstrap_package(ctx)
    class RegisteredCodeContext(Context):
        def validate_initial_files(self,owned_paths):
            super().validate_initial_files(set(owned_paths)|set(manifest['files'])|{'12_reproducibility/bootstrap_package_manifest.json'})
    return initialize(RegisteredCodeContext(ctx.repo_root,ctx.work_root))


def main(package_repo):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root',type=Path,default=package_repo)
    parser.add_argument('--stage',choices=['prepare','development','final','paper','notebook'])
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--verify-only',action='store_true')
    parser.add_argument('--synthetic-smoke',action='store_true')
    args=parser.parse_args();ctx=Context(args.repo_root,args.repo_root/'step8')
    if args.synthetic_smoke:result=synthetic_smoke(ctx)
    elif args.verify_only:result=verify_only(ctx)
    elif args.stage:
        if Path(__file__).resolve()!=ctx.output_path('scripts/reproduce.py'):
            raise ValueError('forward stages require the registered code package inside the target new step8; refusing cross-directory module writes')
        result=staged(ctx,args.stage)
    else:raise ValueError('choose an explicit forward stage or --resume --verify-only; no silent all-stage or visual-gate bypass')
    print(json.dumps(result,indent=2),flush=True)
