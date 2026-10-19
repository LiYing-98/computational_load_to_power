"""Frozen post-core Development-only sensitivities and fixed-parameter stress."""
import json
import argparse
from pathlib import Path
from datetime import datetime,timezone
import pandas as pd
from .context import Context
from .sources import sha256,canonical_hash,write_json
from .supplementary import require_core_pass,capture_case,assert_core_identity
from .supplementary_features import stress_splits
from .development import run_cell,_fit_checkpoint,_frame_hash
from .audit_development import audit_cell,audit_inventory,independent_metrics,assert_metrics
from .metrics import metrics_from_predictions
from .registry import verify_stage,load_development
from .comparisons import paired_delta,cluster_draws,verify_bootstrap_independently
from .process_lock import ProcessLease


def _scope(ctx,definition):
    path=ctx.output_path(definition['relative_dir'])
    if not path.is_relative_to(ctx.output_path('11_supplementary')):
        raise ValueError('supplementary output outside isolated subtree')
    return path


def nested_fit(ctx,definition,data,spec,pool,parent):
    _scope(ctx,definition)
    if not spec['categorical']:raise ValueError('canonical supplementary schemas retain GPU/model categorical predictors')
    result=run_cell(ctx,definition,data,spec,pool,parent)
    audit=audit_cell(ctx,definition,data,spec,pool)
    return dict(result,audit=audit)


def stress_fit(ctx,definition,train,test,spec,parameters,parent):
    path=_scope(ctx,definition)
    if not spec['categorical']:raise ValueError('canonical stress schemas retain GPU/model categorical predictors')
    if set(train.diag_model_id)&set(test.diag_model_id):raise ValueError('stress model overlap')
    if train.diag_model_id.nunique()<2 or test.empty:raise ValueError('insufficient stress groups')
    fingerprint=canonical_hash(dict(parent=parent,definition=definition,train=_frame_hash(train),
                                   test=_frame_hash(test),spec=spec,fixed_parameters=parameters))
    predictions,report,count=_fit_checkpoint(path,fingerprint,train,test,spec,definition,parameters,-1,'fixed',None,False)
    metrics=metrics_from_predictions(predictions);assert_metrics(metrics,independent_metrics(predictions))
    return dict(new_fit_count=count,metrics=metrics,train_models=report['train_models'],test_models=report['validation_models'])


def _save_frame(path,frame):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():pd.testing.assert_frame_equal(pd.read_parquet(path),frame)
    else:frame.to_parquet(path,index=False)


def canonical_training_frame(frame,spec):
    result=frame.copy()
    for name in ('paper_row_id','run_key','diag_model_id',*spec['categorical']):result[name]=result[name].astype('string')
    for name in spec['numeric']:result[name]=pd.to_numeric(result[name],errors='raise').astype(float)
    return result


def _read(ctx,name):return json.loads(ctx.output_path(name).read_text(encoding='utf-8'))


def build_registry(ctx,core_registry,stage):
    root=ctx.output_path('11_supplementary')
    if not (root/'source_audit.json').exists():raise ValueError('supplementary source audit/contracts required first')
    contracts=_read(ctx,'02_feature_engineering/feature_contract.json')['levels']
    candidates=_read(ctx,'06_candidate_lock/per_level_candidates.json')['candidates']
    by_level={c['level']:c for c in candidates};definitions={d['experiment_id']:d for d in core_registry['experiments']}
    pool=_read(ctx,'00_protocol/sampled_hyperparameter_candidates.json')['algorithms']
    case_records=[]
    for item in _read(ctx,'11_supplementary/source_audit.json')['cases']:
        if item['status']!='READY':case_records.append(item);continue
        contract=_read(ctx,item['contract'])
        if sha256(ctx.output_path(item['contract']))!=item['contract_sha256']:raise ValueError('supp feature contract changed')
        if sha256(ctx.output_path(contract['source_features']))!=contract['feature_sha256']:raise ValueError('supp feature inputs changed')
        candidate=by_level[contract['base_level']];original=definitions[candidate['experiment_id']]
        base_data=canonical_training_frame(load_development(ctx,original,core_registry),contracts[contract['base_level']])
        feature=pd.read_parquet(ctx.output_path(contract['source_features']))
        base=base_data.loc[base_data.run_key.isin(feature.run_key)].reset_index(drop=True)
        if set(base.run_key)!=set(contract['keys']) or base.diag_model_id.nunique()!=contract['n_models']:
            raise ValueError('supplementary support/source key mismatch')
        augmented=base.drop(columns=contract['removed_main_columns']).merge(feature,on='run_key',validate='one_to_one')
        spec=contract['level_spec']
        augmented=augmented[[n for n in base.columns if n not in contract['removed_main_columns']]+[n for n in feature if n!='run_key']]
        augmented=canonical_training_frame(augmented,spec)
        folder=root/item['case']
        paths={side:(folder/('training_rows_'+side+'.parquet')).relative_to(ctx.work_root).as_posix() for side in ('A','B')}
        for side,frame in (('A',base),('B',augmented)):_save_frame(ctx.output_path(paths[side]),frame)
        anchor=dict(algorithm=candidate['algorithm'],target_strategy=candidate['target_strategy'],support_id=original['support_id'])
        a=dict(anchor,level=contract['base_level'],experiment_id='SUPP_'+item['case']+'_A',relative_dir='11_supplementary/'+item['case']+'/nested_A')
        b=dict(anchor,level='SUPP_'+item['case'],experiment_id='SUPP_'+item['case']+'_B',relative_dir='11_supplementary/'+item['case']+'/nested_B')
        reference=len(base)==len(base_data) and base.equals(base_data)
        if len(pool[candidate['algorithm']])!=8:raise ValueError('supplementary original8candidate budget changed')
        case_records.append(dict(item,contract_data=contract,definition_A=a,definition_B=b,
                pool=pool[candidate['algorithm']],data_paths=paths,data_sha256={k:sha256(ctx.output_path(v)) for k,v in paths.items()},
                reuse_core_A=reference,core_reference=original if reference else None,
                base_spec=contracts[contract['base_level']],augmented_spec=spec))
    master=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
    meta=master.loc[master.split.eq('development')].copy()
    taxonomy=_read(ctx,'01_data/01_source_snapshot/step6/config/lineage_taxonomy.json')
    meta['diag_parent_lineage']=meta.diag_model_family.map(taxonomy['subfamily_to_parent_lineage'])
    if meta.diag_parent_lineage.isna().any():raise ValueError('unknown parent lineage, never guess')
    finals=_read(ctx,'07_final_fit/final_fit_registry.json')['fits'];stress=[]
    for candidate in candidates:
        definition=definitions[candidate['experiment_id']];data=load_development(ctx,definition,core_registry)
        membership=meta.loc[meta.run_key.isin(data.run_key)]
        final=next(d for d in finals if d['source_experiment_id']==candidate['experiment_id'])
        parameters_path=final['relative_dir']+'/selected_parameters.json';parameters=_read(ctx,parameters_path)['hyperparameters']
        for case in stress_splits(membership):
            name=candidate['level']+'_'+canonical_hash([case['kind'],case['value']])[:16]
            stress.append(dict(case,case_id=name,level=candidate['level'],algorithm=candidate['algorithm'],
                target_strategy=candidate['target_strategy'],parameters=parameters,parameters_path=parameters_path,
                parameters_sha256=sha256(ctx.output_path(parameters_path)),source_experiment=definition,
                hyperparameters_seen_all_Development=True,post_hoc_not_new_blind=True,
                relative_dir='11_supplementary/generalization_stress/'+name))
    code_names=['supplementary.py','supplementary_features.py','prepare_supplementary.py','run_supplementary.py']
    registry=dict(schema='postcore.supplementary.v1',core_stage=stage['content_sha256'],
        core_lock_sha256=sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')),
        source_audit_sha256=sha256(root/'source_audit.json'),cases=case_records,stress_cases=stress,
        code={n:sha256(ctx.output_path('scripts/'+n)) for n in code_names},
        sensitivity_scope='Development-only; frozen per-level main algorithm/target; original8candidates; paired5x3; no Conf feedback',
        stress_scope='Development-only posthoc diagnostics; fixed final full-Development parameters, no case tuning; previously selected using allDev labels',
        core_status_before='PASS')
    registry['content_sha256']=canonical_hash(registry)
    write_json(root/'experiment_registry.json',registry,immutable=True)
    return registry


def _sensitivity(ctx,item,parent):
    frames={s:pd.read_parquet(ctx.output_path(p)) for s,p in item['data_paths'].items()}
    for s,path in item['data_paths'].items():
        if sha256(ctx.output_path(path))!=item['data_sha256'][s]:raise ValueError('supplementary training inputs changed')
    audits={};counts={}
    if item['reuse_core_A']:
        reference=item['core_reference'];audit_inventory(ctx.output_path(reference['relative_dir']))
        a=pd.read_parquet(ctx.output_path(reference['relative_dir']+'/oof_predictions.parquet'))
        audits['A']=dict(reused_core_reference=reference,completion_sha256=sha256(ctx.output_path(reference['relative_dir']+'/completion_receipt.json')))
        counts['A']=0
    else:
        result=nested_fit(ctx,item['definition_A'],frames['A'],item['base_spec'],item['pool'],parent)
        audits['A']=result['audit'];counts['A']=result['new_fit_count']
        a=pd.read_parquet(ctx.output_path(item['definition_A']['relative_dir']+'/oof_predictions.parquet'))
    result=nested_fit(ctx,item['definition_B'],frames['B'],item['augmented_spec'],item['pool'],parent)
    audits['B']=result['audit'];counts['B']=result['new_fit_count']
    b=pd.read_parquet(ctx.output_path(item['definition_B']['relative_dir']+'/oof_predictions.parquet'))
    # Canonical string identity for DERIVED comparison copies, not relaxed
    # predictor/target dtypes and never an edit of frozen core OOF files.
    for frame in (a,b):
        for name in ('paper_row_id','run_key','model_id'):frame[name]=frame[name].astype('string')
    draws=cluster_draws(sorted(a.model_id.unique()));summary,replicates=paired_delta(a,b,'feature',draws)
    verify_bootstrap_independently(a,b,draws,replicates,summary)
    metric_a=metrics_from_predictions(a);metric_b=metrics_from_predictions(b)
    assert_metrics(metric_a,independent_metrics(a));assert_metrics(metric_b,independent_metrics(b))
    root=ctx.output_path('11_supplementary/'+item['case'])
    replicates.to_parquet(root/'paired_bootstrap.parquet',index=False)
    return dict(status='PASS',registry_sha256=parent['registry_sha256'],new_fit_count=sum(counts.values()),
        reference_new_fits=counts['A'],augmented_new_fits=counts['B'],reference_reused=item['reuse_core_A'],
        reference_metrics=metric_a,augmented_metrics=metric_b,paired=summary,audits=audits,
        paired_bootstrap_sha256=sha256(root/'paired_bootstrap.parquet'),posthoc_sensitivity=True,main_candidate_changed=False)


def run(ctx,prepare_only=False):
    require_core_pass(ctx)
    with ProcessLease(ctx,'post-core isolated supplementary'):
        core_registry,stage=verify_stage(ctx)
        registry=build_registry(ctx,core_registry,stage)
        if prepare_only:
            return dict(status='SUPPLEMENTARY_REGISTRY_FROZEN_NO_FITS',cases=registry['cases'],stress_cases=registry['stress_cases'])
        from .reproduce import result_fingerprints
        identity_path=ctx.output_path('11_supplementary/core_identity.json')
        full_identity=result_fingerprints(ctx)
        for name in ('reports/core_gate_report.json','reports/final_review_resolution.json','reports/final_test_receipt.json',
                     'reports/reproducibility_receipt.json','reports/notebook_execution_receipt.json','12_reproducibility/verification_receipt.json'):
            full_identity[name]=sha256(ctx.output_path(name))
        write_json(identity_path,full_identity,immutable=True)
        compact={n:d for n,d in full_identity.items() if not n.endswith('fit_attempts.jsonl')}
        parent=dict(registry_sha256=registry['content_sha256'])
        case_results=[]
        for item in registry['cases']:
            if item['status']!='READY':case_results.append(item);continue
            result=capture_case(ctx,item['case'],lambda item=item:_sensitivity(ctx,item,parent),compact)
            case_results.append(result)
            print(json.dumps(dict(event='sensitivity_complete',case=item['case'],status=result['status'],new_fits=result.get('new_fit_count'))),flush=True)
        stress_results=[];cache={}
        specs=_read(ctx,'02_feature_engineering/feature_contract.json')['levels']
        for case in registry['stress_cases']:
            if case['status']!='READY':stress_results.append(case);continue
            level=case['level']
            if level not in cache:cache[level]=load_development(ctx,case['source_experiment'],core_registry)
            data=cache[level];train=data.loc[data.run_key.isin(case['train_keys'])].reset_index(drop=True)
            test=data.loc[data.run_key.isin(case['test_keys'])].reset_index(drop=True)
            definition=dict(experiment_id='STRESS_'+case['case_id'],relative_dir=case['relative_dir'],
                level=level,algorithm=case['algorithm'],target_strategy=case['target_strategy'])
            try:
                if sha256(ctx.output_path(case['parameters_path']))!=case['parameters_sha256']:raise ValueError('fixed stress parameters changed')
                result=stress_fit(ctx,definition,train,test,specs[level],case['parameters'],parent)
                record=dict(case_id=case['case_id'],kind=case['kind'],value=case['value'],level=level,status='PASS',**result,
                            post_hoc_not_new_blind=True,hyperparameters_seen_all_Development=True)
            except (ValueError,RuntimeError) as error:
                record=dict(case_id=case['case_id'],level=level,kind=case['kind'],value=case['value'],status='FAIL',reason=str(error))
            write_json(ctx.output_path(case['relative_dir']+'/case_result.json'),record)
            stress_results.append(record)
            print(json.dumps(dict(event='stress_complete',case=case['case_id'],status=record['status'])),flush=True)
        assert_core_identity(ctx,full_identity)
        result=dict(status='COMPLETED_WITH_CASE_STATUSES',sensitivity_cases=case_results,stress_cases=stress_results,
                    core_artifacts_unchanged=True,registry_sha256=registry['content_sha256'],
                    core_status_preserved='PASS',created_at_utc=datetime.now(timezone.utc).isoformat())
        write_json(ctx.output_path('11_supplementary/execution_receipt.json'),result)
        return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--resume',action='store_true',help='verify immutable registry/fingerprints and reuse completed fits')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    result=run(Context(root,root/'step8'),args.prepare_only)
    print(json.dumps(dict(status=result['status'],sensitivity_cases=len(result.get('sensitivity_cases',result.get('cases',[]))),stress_cases=len(result['stress_cases'])),indent=2))
