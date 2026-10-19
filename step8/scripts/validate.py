"""Core acceptance policy; status never follows merely from a finished matrix."""
import json
import math
import pandas as pd
from .sources import sha256,write_json
from datetime import datetime,timezone
from pathlib import Path
import ast
import inspect
import re


def core_status(gates, review, tests):
    complete=(len(gates)==14 and {g['gate'] for g in gates}==set(range(1,15))
              and all(g['status']=='PASS' for g in gates))
    if not complete:
        return 'PENDING'
    if tests.get('status')!='PASS' or tests.get('required_categories_covered')!=20:
        return 'PENDING'
    if (review.get('status')!='PASS' or review.get('independent_review_completed') is not True
            or review.get('unresolved_important')!=0 or review.get('unresolved_critical')!=0):
        return 'NEEDS_REVIEW'
    return 'PASS'


def require_generator_code(ctx,record,path):
    if record.get('code_sha256')!=sha256(ctx.output_path(path)):
        raise ValueError('stale generator code receipt: '+path)


def validate_engineering_evidence(table,candidates,confirmatory,matched):
    """Independent literal joins, not a second call to the table generator."""
    if table.level.duplicated().any() or set(table.level)!={c['level'] for c in candidates}:
        raise ValueError('engineering levels missing/duplicate')
    def check(actual,expected):
        if pd.isna(actual) and pd.isna(expected):return
        if isinstance(expected,(int,float)):
            if pd.isna(actual) or not math.isclose(float(actual),float(expected),rel_tol=1e-10,abs_tol=1e-8):
                raise ValueError('engineering canonical numerical join mismatch')
        elif actual!=expected:raise ValueError('engineering canonical categorical join mismatch')
    for candidate in candidates:
        level=candidate['level'];row=table.loc[table.level.eq(level)].iloc[0]
        conf=confirmatory.loc[confirmatory.level.eq(level)].iloc[0]
        expected=dict(development_rows=candidate['n_rows'],development_models=candidate['n_models'],
                      development_oof_mae_w=candidate['mae_total_w'],development_oof_mdape_pct=candidate['mdape_pct'],
                      development_oof_r2=candidate['r2_total'],confirmatory_rows=conf.n_rows,
                      confirmatory_models=conf.n_models,confirmatory_mae_w=conf.mae_total_w,
                      confirmatory_mdape_pct=conf.mdape_pct,confirmatory_r2=conf.r2_total,
                      confirmatory_model_equal_mae_w=conf.mae_model_equal_w,
                      development_to_confirmatory_mae_gap_w=conf.mae_total_w-candidate['mae_total_w'])
        if level=='L0':expected['adjacent_transition']='NOT_APPLICABLE: no preceding level'
        else:
            pair=matched.loc[matched.transition.str.endswith('_to_'+level)]
            if len(pair)!=1:raise ValueError('engineering canonical pair missing/duplicate')
            pair=pair.iloc[0]
            expected.update(adjacent_transition=pair.transition,adjacent_algorithm=pair.algorithm,
                            adjacent_target_strategy=pair.target_strategy,adjacent_development_support=pair.development,
                            adjacent_confirmatory_support=pair.confirmatory)
            for split in ('development','confirmatory'):
                for destination,source in (('delta_mae','delta_mae_row'),('ci_lower','row_ci_lower'),('ci_upper','row_ci_upper')):
                    expected[f'adjacent_{split}_{destination}_w']=pair[f'{split}_{source}_w']
        if not set(expected).issubset(row.index):raise ValueError('engineering required decision columns missing')
        if 'input_availability_burden' not in row or not row.input_availability_burden:
            raise ValueError('engineering information burden missing')
        for name,value in expected.items():check(row[name],value)


def independent_choice(records,level,support_id):
    from .engine import ALGORITHMS
    records=list(records)
    if any(r['level']!=level or r['support_id']!=support_id for r in records):
        raise ValueError('independent selection support/level mismatch')
    nonbaseline=[r for r in records if r['algorithm']!='DummyMean']
    expected={(a,t) for a in ALGORITHMS if a!='DummyMean' for t in ('T-total','G-perGPU')}
    if len(nonbaseline)!=14 or {(r['algorithm'],r['target_strategy']) for r in nonbaseline}!=expected:
        raise ValueError('independent selection budget mismatch')
    def ordering(r):
        numbers=tuple(float(r[k]) for k in ('mae_total_w','rmse_total_w','mae_model_equal_w','bias_total_w'))
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError('nonfinite independent selection metric')
        return numbers[:3]+(abs(numbers[3]),r['algorithm'],r['target_strategy'])
    return min(nonbaseline,key=ordering)


def reconstruct_locked_choices(ctx):
    from .selection import verify_lock
    verify_lock(ctx)
    read=lambda name:json.loads(ctx.output_path(name).read_text(encoding='utf-8'))
    comparison=read('reports/development_comparisons_receipt.json')
    name='05_development/development_experiment_summary.csv'
    if sha256(ctx.output_path(name))!=comparison['outputs'][name]:
        raise ValueError('independent selection summary hash changed')
    summary=pd.read_csv(ctx.output_path(name)).to_dict('records')
    candidates=read('06_candidate_lock/per_level_candidates.json')['candidates']
    comparators=read('06_candidate_lock/transition_comparators.json')['comparators']
    for lock in candidates:
        expected=independent_choice([r for r in summary if r['level']==lock['level'] and r['support_id']==lock['support_id']],lock['level'],lock['support_id'])
        if any(lock[k]!=expected[k] for k in ('experiment_id','algorithm','target_strategy')):
            raise ValueError('locked candidate differs from independent Development reconstruction')
        for key in ('mae_total_w','rmse_total_w','mae_model_equal_w','bias_total_w'):
            if not math.isclose(lock[key],expected[key],rel_tol=1e-10,abs_tol=1e-8):
                raise ValueError('locked candidate metric evidence changed')
    for lock in comparators:
        expected=independent_choice([r for r in summary if r['level']==lock['level_b'] and r['support_id']==lock['development']],lock['level_b'],lock['development'])
        if any(lock[k]!=expected[k] for k in ('algorithm','target_strategy')) or lock['experiment_b']!=expected['experiment_id']:
            raise ValueError('locked comparator differs from independent Development reconstruction')
    result=dict(status='PASS',independent_level_choices=len(candidates),independent_transition_choices=len(comparators),
                summary_sha256=sha256(ctx.output_path(name)),
                candidate_lock_sha256=sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')),
                method='independent literal ranking of frozen comparison summary; no selection.select_winner call')
    write_json(ctx.output_path('reports/independent_candidate_lock_reconstruction.json'),result)
    return result


def validate_core(ctx):
    """Execute14 read-only evidence checks; missing artifacts produceFAIL, neverPASS."""
    read=lambda name:json.loads(ctx.output_path(name).read_text(encoding='utf-8'))
    cache={}
    def stage():
        if 'stage' not in cache:
            from .registry import verify_stage
            cache['stage']=verify_stage(ctx)
        return cache['stage']
    def contract():return read('02_feature_engineering/feature_contract.json')
    def master():
        if 'master' not in cache:
            cache['master']=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
        return cache['master']
    def verified_outputs(record):
        for name,digest in record['outputs'].items():
            if sha256(ctx.output_path(name))!=digest:
                raise ValueError('artifact output changed: '+name)
    def g1():
        registry,frozen=stage()
        return dict(stage_sha256=frozen['content_sha256'],source_originals_and_snapshots_and_readonly_baseline='verified by verify_stage/verify_protocol')
    def g2():
        frame=master()
        if len(frame)!=565 or frame.run_key.nunique()!=565 or frame.paper_row_id.nunique()!=565 or frame.diag_model_id.nunique()!=27 or not frame.diag_quality_is_stable.eq(True).all():
            raise ValueError('master grain/count/stable scope mismatch')
        return dict(rows=565,models=27,unique_keys=True)
    def g3():
        stage();c=contract()
        fields={'feature_name','canonical_unit','dtype','ex_ante_legal','raw_source_file','formula','structural_na_rule','unknown_rule','missing_rule'}
        if any(not fields.issubset(f) or f['ex_ante_legal'] is not True for f in c['features']):
            raise ValueError('incomplete prefit feature contract')
        protocol=read('00_protocol/protocol_freeze.json')
        # First fit is read from actual attempt logs, not a file mtime.
        registry,_=stage();first=[]
        for d in registry['experiments']:
            path=ctx.output_path(d['relative_dir']+'/outer_fold_0/inner_cv/c00/fold_0/fit_attempts.jsonl')
            if not path.exists():
                attempts=next(ctx.output_path(d['relative_dir']).rglob('fit_attempts.jsonl'))
            else:attempts=path
            first.append(json.loads(attempts.read_text(encoding='utf-8').splitlines()[0])['at_utc'])
        if min(first)<protocol['created_at_utc']:
            raise ValueError('fit predates scientific prefit freeze')
        return dict(contract_sha256=c['content_sha256'],first_formal_fit_at_utc=min(first))
    def g4():
        from .levels import validate_input_frame,validate_input_manifest
        from .splits import IDENTITY
        manifest=read('01_data/06_manifests/input_manifest.json');c=contract();m=master()
        if len(manifest['datasets'])!=12:
            raise ValueError('missing level/split input')
        for item in manifest['datasets']:
            validate_input_manifest(item,c,item['level'])
            X=pd.read_parquet(ctx.output_path(item['x_path']))
            expected=m.loc[m.split.eq(item['split'])&m['eligible_'+item['level']].eq(True),IDENTITY]
            validate_input_frame(X,c,item['level'],expected)
        return dict(datasets=12,metadata_excluded=True,task_and_runtime_and_targets_excluded=True)
    def g5():
        from .splits import HELDOUT
        m=master();development=set(m.loc[m.split.eq('development'),'diag_model_id']);conf=set(m.loc[m.split.eq('confirmatory'),'diag_model_id'])
        if conf!=set(HELDOUT) or development&conf or len(development)!=21 or len(conf)!=6:
            raise ValueError('permanent model isolation mismatch')
        registry,_=stage();checked=0
        for sid,support in registry['supports'].items():
            if not sid.startswith('D_'):continue
            outer=pd.read_csv(ctx.output_path('03_splits/outer_folds/'+sid+'.csv'))
            if outer.groupby('diag_model_id').fold.nunique().max()!=1 or outer.run_key.duplicated().any():
                raise ValueError('outer model-group crossing')
            for fold in range(5):
                inner=pd.read_csv(ctx.output_path(f'03_splits/inner_folds/{sid}/outer_{fold}.csv'))
                outer_test=set(outer.loc[outer.fold.eq(fold),'run_key'])
                if set(inner.run_key)!=set(outer.run_key)-outer_test or inner.groupby('diag_model_id').fold.nunique().max()!=1:
                    raise ValueError('inner model/outer-test crossing')
                checked+=1
        return dict(development_models=21,confirmatory_models=6,inner_fold_sets=checked)
    def g6():
        registry,_=stage();count=0
        for name in ('main','matched'):
            record=read('reports/'+name+'_development_audit.json')
            if record['status']!='PASS':raise ValueError('independent fit audit failed')
            definitions={d['experiment_id']:d for d in registry['experiments'] if d['stage']==name}
            if set(definitions)!={r['experiment_id'] for r in record['results']}:
                raise ValueError('fit audit coverage mismatch')
            for r in record['results']:
                if sha256(ctx.output_path(definitions[r['experiment_id']]['relative_dir']+'/completion_receipt.json'))!=r['completion_receipt_sha256']:
                    raise ValueError('audited completion changed')
            count+=record['fits_checked']
        if count!=14320:raise ValueError('fit/preprocessing audit count mismatch')
        return dict(independently_audited_fits=count,fold_local_preprocessing='all training statistics/keys/categories checked by frozen audit code')
    def g7():
        from .audit_development import audit_inventory
        registry,_=stage()
        if len(registry['experiments'])!=128 or sum(d['stage']=='main' for d in registry['experiments'])!=96:
            raise ValueError('matrix missing/extra experiment')
        for d in registry['experiments']:audit_inventory(ctx.output_path(d['relative_dir']))
        cache['inventory_complete']=True
        return dict(main=96,matched=32,all_completion_inventory_hashes_verified=True)
    def g8():
        from .audit_development import assert_metrics,independent_metrics
        from .comparisons import read_oof
        from .confirmatory import verify_metric_uncertainty
        registry,_=stage();count=0
        for d in registry['experiments']:
            frame=read_oof(ctx,d)
            assert_metrics(read(d['relative_dir']+'/overall_metrics.json'),independent_metrics(frame));count+=1
        evaluation=read('08_confirmatory/evaluation_receipt.json');verified_outputs(evaluation)
        frozen=read('08_confirmatory/predictions_frozen_receipt.json')
        for r in frozen['records']:
            slug=r['role'].replace('/','__')
            frame=pd.read_parquet(ctx.output_path('08_confirmatory/evaluated_predictions/'+slug+'.parquet'))
            saved=read('08_confirmatory/metrics/'+slug+'.json')
            assert_metrics(saved['metrics'],independent_metrics(frame))
            verify_metric_uncertainty(frame,pd.read_csv(ctx.output_path('08_confirmatory/uncertainty/'+slug+'.csv')),saved['uncertainty'])
        comparison=read('reports/development_comparisons_receipt.json');verified_outputs(comparison)
        if comparison['feature_pairs']!=80 or comparison['target_pairs']!=64 or not comparison['independent_all_bootstrap_draws']:
            raise ValueError('paired bootstrap verification incomplete')
        return dict(oof_experiments=count,confirmatory_requests=len(frozen['records']),all_confidence_draws_and_percentiles_independent=True)
    def g9():return reconstruct_locked_choices(ctx)
    def g10():
        from . import confirmatory
        confirmatory.verify_final_authority(ctx);frozen=confirmatory.verify_prediction_freeze(ctx)
        lock=read('06_candidate_lock/candidate_lock_receipt.json');fit=read('07_final_fit/all_final_fits_receipt.json');evaluation=read('08_confirmatory/evaluation_receipt.json')
        if not (lock['created_at_utc']<=fit['created_at_utc']<=frozen['created_at_utc']<=evaluation['created_at_utc']):
            raise ValueError('lock/fit/prediction/evaluation chronology violated')
        tree=ast.parse(inspect.getsource(confirmatory.evaluate_confirmatory))
        forbidden={'fit','fit_transform','fit_pipeline','build_pipeline','select_candidate','select_winner','tune'}
        calls={n.func.attr if isinstance(n.func,ast.Attribute) else n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,(ast.Attribute,ast.Name))}
        if calls&forbidden:raise ValueError('evaluator contains tuning/fitting/selection path')
        return dict(all_predictions=16,chronology='lock <= allfinalfits <= allpredictions <= evaluation',evaluator_forbidden_calls=[])
    def g11():
        from .comparisons import align_pair,read_oof
        registry,_=stage();by_id={d['experiment_id']:d for d in registry['experiments']}
        frames={eid:read_oof(ctx,d) for eid,d in by_id.items()}
        for p in registry['feature_pairs']:align_pair(frames[p['experiment_a']],frames[p['experiment_b']],'feature')
        for p in registry['target_pairs']:align_pair(frames[p['experiment_total']],frames[p['experiment_pergpu']],'target')
        comparators=read('06_candidate_lock/transition_comparators.json')['comparators']
        for p in comparators:
            sides=[pd.read_parquet(ctx.output_path('08_confirmatory/evaluated_predictions/'+p['transition']+'__'+side+'.parquet')) for side in ('A','B')]
            align_pair(*sides,'feature',require_outer=False)
        return dict(development_feature_pairs=80,target_pairs=64,confirmatory_pairs=5,identical_rows_models_folds_algorithms_targets=True)
    def g12():
        from .viewing_gate import verify_review
        old=read('reports/workbook_cell_verification.json')
        for item in old['workbooks']:
            if sha256(ctx.output_path(item['path']))!=item['sha256']:raise ValueError('input workbook changed')
        task4=read('reports/task4_verification.json')
        if task4['status']!='PASS' or not task4['all_worksheet_entries_visually_inspected']:
            raise ValueError('input workbook actual visual acceptance absent')
        dev=verify_review(ctx,'reports/development_viewing_verification.json')
        conf=verify_review(ctx,'reports/confirmatory_viewing_verification.json')
        return dict(input_workbooks=len(old['workbooks']),development_workbooks=dev['workbook_count'],confirmatory_workbooks=conf['workbook_count'],saved_cells=task4['saved_cells_independently_compared']+dev['cells_compared']+conf['cells_compared'])
    def visual_attestation(name,export_name):
        record=read(name);export=read(export_name)
        if record['status']!='PASS' or not record['visual_review_complete'] or record['export_receipt_sha256']!=sha256(ctx.output_path(export_name)):
            raise ValueError('actual source-bound visual attestation missing/stale')
        verified_outputs(export)
        if sha256(ctx.output_path(record['qa_note']))!=record['qa_note_sha256']:
            raise ValueError('visual note changed')
    def g13():
        from .paper_outputs import verify_lineage
        source=read('10_paper_outputs/paper_source_receipt.json');verify_lineage(ctx,source)
        if source['table_families']!=7 or source['figure_source_families']!=8:raise ValueError('paper families incomplete')
        if source['code_sha256']!=sha256(ctx.output_path('scripts/paper_outputs.py')):raise ValueError('paper source generator changed')
        figures=read('reports/paper_figures_export_receipt.json')
        if figures['code_sha256']!=sha256(ctx.output_path('scripts/paper_figures.py')):raise ValueError('paper renderer changed')
        visual_attestation('reports/paper_visual_verification.json','reports/paper_figures_export_receipt.json')
        actual=pd.read_csv(ctx.output_path('10_paper_outputs/tables/table4_locked_confirmatory.csv'))
        expected=pd.read_csv(ctx.output_path('08_confirmatory/metrics/six_level_metrics.csv'))
        pd.testing.assert_frame_equal(actual,expected)
        validate_engineering_evidence(pd.read_csv(ctx.output_path('10_paper_outputs/tables/table7_engineering_tradeoff.csv')),
                read('06_candidate_lock/per_level_candidates.json')['candidates'],expected,
                pd.read_csv(ctx.output_path('10_paper_outputs/tables/table5_matched_increments.csv')))
        narrative=read('reports/paper_report_generation_receipt.json')
        require_generator_code(ctx,narrative,'scripts/paper_report.py')
        if (narrative['source_receipt_sha256']!=sha256(ctx.output_path('10_paper_outputs/paper_source_receipt.json'))
                or figures['source_receipt_sha256']!=sha256(ctx.output_path('10_paper_outputs/paper_source_receipt.json'))):
            raise ValueError('stale paper generation source receipt')
        verified_outputs(narrative)
        return dict(table_families=7,figure_families=8,source_rows_and_hashes_verified=True)
    def g14():
        notebook=read('reports/notebook_execution_receipt.json');verified_outputs(notebook)
        require_generator_code(ctx,notebook,'scripts/notebook.py')
        if not notebook['canonical_inputs_unchanged'] or notebook['new_fit_count']!=0:
            raise ValueError('notebook trained or changed canonical input')
        for name,digest in notebook['inputs'].items():
            if sha256(ctx.output_path(name))!=digest:raise ValueError('Notebook input changed')
        visual_attestation('reports/notebook_visual_verification.json','reports/notebook_execution_receipt.json')
        reproducibility=read('reports/reproducibility_receipt.json')
        require_generator_code(ctx,reproducibility,'scripts/reproduce.py')
        if (reproducibility['status']!='PASS' or reproducibility['new_fit_count']!=0 or not reproducibility['canonical_artifacts_unchanged']
                or reproducibility['fresh_cli_smoke']['status']!='PASS'):
            raise ValueError('forward/resume verification incomplete')
        for name,digest in reproducibility['forward_stage_receipts'].items():
            if sha256(ctx.output_path(name))!=digest:raise ValueError('forward-stage evidence changed')
        if len(reproducibility['forward_stage_receipts'])<10:raise ValueError('initial forward stages incomplete')
        return dict(notebook_executed=True,resume_new_fits=0,fresh_cli_smoke='PASS',actual_forward_execution='source-to-core initial stage receipts, not a second fresh full retraining claim')
    names=['Source integrity','Data grain','Prefit contract','Ex-ante boundary','Split and CV isolation','Fold-local preprocessing',
           'Development completeness','Independent metrics and intervals','Candidate locks','Confirmatory non-adaptivity',
           'Matched-support integrity','XLSX consistency and visual QA','Paper lineage','Reproducibility and Notebook']
    gates=[]
    for i,(name,check) in enumerate(zip(names,[g1,g2,g3,g4,g5,g6,g7,g8,g9,g10,g11,g12,g13,g14]),1):
        print(json.dumps(dict(event='core_gate_started',gate=i,name=name)),flush=True)
        try:
            evidence=check();gates.append(dict(gate=i,name=name,status='PASS',evidence=evidence))
        except (ValueError,KeyError,FileNotFoundError,AssertionError,StopIteration) as error:
            gates.append(dict(gate=i,name=name,status='FAIL',error=type(error).__name__+': '+str(error)))
    tests,review={},{}
    test_path=ctx.output_path('reports/final_test_receipt.json')
    if test_path.exists():
        tests=read('reports/final_test_receipt.json')
        log=ctx.output_path(tests['log_path'])
        contents=log.read_text(encoding='utf-8')
        matches=re.findall(r'Ran (\d+) tests? in',contents)
        if sha256(log)!=tests['log_sha256'] or not matches or int(matches[-1])!=tests['tests_total'] or '\nOK' not in contents:
            tests=dict(status='FAIL')
        elif len(tests.get('categories',[]))!=20 or any(c['status']!='PASS' for c in tests['categories']):
            tests=dict(status='FAIL')
    review_path=ctx.output_path('reports/final_review_resolution.json')
    if review_path.exists():
        review=read('reports/final_review_resolution.json')
        if (sha256(ctx.output_path(review['review_path']))!=review['review_sha256'] or
                review['tests_receipt_sha256']!=sha256(test_path)):
            review=dict(status='FAIL')
    result=dict(core_status=core_status(gates,review,tests),gates=gates,
                tests_status=tests.get('status','PENDING'),review_status=review.get('status','PENDING'),
                updated_at_utc=datetime.now(timezone.utc).isoformat(),code_sha256=sha256(__file__),
                supplementary_started=False,historically_exposed_not_new_blind=True)
    write_json(ctx.output_path('reports/core_gate_report.json'),result)
    return result


if __name__=='__main__':
    from .context import Context
    root=Path(__file__).resolve().parents[2]
    result=validate_core(Context(root,root/'step8'))
    print(json.dumps(result,indent=2))
