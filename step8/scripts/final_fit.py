"""Original-pool3-fold full-Development selection, serialization and independent audit."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime,timezone
import json
import multiprocessing
from pathlib import Path
import warnings
import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .context import Context
from .development import (_check_checkpoint,_seal,_fit_checkpoint,_frame_hash,select_candidate)
from .engine import build_pipeline,fit_pipeline,fit_preprocessing_evidence
from .audit_development import independent_metrics,assert_metrics,audit_inventory,audit_preprocessing,_audit_fit_report,_predictions
from .registry import verify_stage,load_development
from .selection import verify_lock
from .sources import canonical_hash,sha256,write_json
from .splits import IDENTITY,group_folds
from .process_lock import ProcessLease


def make_final_definitions(registry,candidates,comparators):
    by_id={d['experiment_id']:d for d in registry['experiments']}
    unique,bindings={},[]
    requests=[('Candidate_'+row['level'],row['experiment_id']) for row in candidates]
    for row in comparators:
        sides=[by_id[row['experiment_'+side]] for side in ('a','b')]
        if sides[0]['algorithm']!=sides[1]['algorithm'] or sides[0]['target_strategy']!=sides[1]['target_strategy']:
            raise ValueError('paired final comparator must use same algorithm/target')
        for side in ('a','b'):
            definition=by_id[row['experiment_'+side]]
            if definition['support_id']!=row['development']:
                raise ValueError('paired final fits must both train identical D_AB')
            requests.append((row['transition']+'/'+side.upper(),row['experiment_'+side]))
    for role,eid in requests:
        original=by_id[eid]
        # All global source/contract/pool/code and per-fit data/fold fingerprints
        # are additionally bound by final-stage freeze and run_final_cell.
        signature={key:original[key] for key in ('level','algorithm','target_strategy','support_id')}
        fit_id='F_'+canonical_hash(signature)[:24]
        if fit_id not in unique:
            unique[fit_id]=dict(signature,fit_id=fit_id,experiment_id=fit_id,
                                source_experiment_id=eid,relative_dir='07_final_fit/unique_fits/'+fit_id)
        bindings.append(dict(role=role,fit_id=fit_id,source_experiment_id=eid))
    return list(unique.values()),bindings


def run_final_cell(ctx,definition,data,spec,pool,parent,verify_only=False):
    data=data.sort_values('run_key').reset_index(drop=True)
    if data.run_key.duplicated().any() or data.diag_model_id.nunique()<3:
        raise ValueError('invalid full-Development group/row grain')
    if definition.get('synthetic') and (not data.run_key.str.startswith('synthetic/').all() or
                                       not data.diag_model_id.str.startswith('synthetic-model-').all()):
        raise ValueError('synthetic final-fit bypass cannot read real rows')
    folds=group_folds(data,3)
    fp=canonical_hash(dict(parent=parent,definition=definition,data_sha256=_frame_hash(data),
                           spec=spec,pool=pool,folds_sha256=_frame_hash(folds)))
    root=ctx.output_path(definition['relative_dir'])
    cached=_check_checkpoint(root,fp)
    if cached is not None:
        return dict(cached,new_fit_count=0)
    if verify_only:
        raise ValueError('verify-only final fit incomplete')
    root.mkdir(parents=True,exist_ok=True)
    folds.to_csv(root/'final_cv_fold_assignments.csv',index=False,lineterminator='\n')
    predictions,reports,new_fits={},[],0
    for index,parameters in enumerate(pool):
        cid,fragments=f'c{index:02}',[]
        for fold in range(3):
            keys=set(folds.loc[folds.fold.eq(fold),'run_key'])
            train=data.loc[~data.run_key.isin(keys)].reset_index(drop=True)
            valid=data.loc[data.run_key.isin(keys)].reset_index(drop=True)
            leaf=root/'final_cv'/cid/f'fold_{fold}'
            leaf_fp=canonical_hash([fp,cid,parameters,fold])
            piece,report,fitted=_fit_checkpoint(leaf,leaf_fp,train,valid,spec,definition,
                                                parameters,-1,cid,fold,False)
            fragments.append(piece);new_fits+=fitted
            reports.append(dict(candidate_id=cid,cv_fold=fold,hyperparameters_json=json.dumps(parameters,sort_keys=True),
                                train_models_json=json.dumps(report['train_models']),validation_models_json=json.dumps(report['validation_models']),
                                n_train_rows=report['n_train_rows'],n_validation_rows=report['n_validation_rows'],
                                total_mae_w=report['metrics']['mae_total_w'],rmse_total_w=report['metrics']['rmse_total_w'],
                                per_gpu_mae_w=report['metrics']['mae_per_gpu_w'],preprocessing_fit_sha256=report['preprocessing_fit_sha256'],
                                warnings_json=json.dumps(report['warnings']),failure=report['failure']))
        predictions[cid]=pd.concat(fragments,ignore_index=True)
    selected,summary=select_candidate(predictions,pool,data.run_key.tolist())
    parameters=pool[int(selected[1:])]
    choice=dict(candidate_id=selected,hyperparameters=parameters,parameters_sha256=canonical_hash(parameters),
                selection='full Development3fold pooled restored-total-W MAE',
                tie_break_reason=next(row['tie_break_reason'] for row in summary if row['selected']))
    pd.DataFrame(reports).to_csv(root/'final_cv_results.csv',index=False,lineterminator='\n')
    pd.DataFrame(summary).to_csv(root/'final_candidate_summary.csv',index=False,lineterminator='\n')
    write_json(root/'selected_parameters.json',choice)
    full_fp=canonical_hash([fp,'full-development-fit',choice])
    full=root/'full_fit'
    full_cached=_check_checkpoint(full,full_fp)
    if full_cached is None:
        full.mkdir(parents=True,exist_ok=True)
        X=data[IDENTITY+spec['columns']]
        y=data.P_total.to_numpy(dtype=float)
        if definition['target_strategy']=='G-perGPU':
            y=y/data.x_hardware_num_gpus.to_numpy(dtype=float)
        with (full/'fit_attempts.jsonl').open('a',encoding='utf-8') as log:
            log.write(json.dumps(dict(event='full_development_fit_started',at_utc=datetime.now(timezone.utc).isoformat(),fingerprint=full_fp))+'\n')
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter('always')
            pipeline=build_pipeline(definition['algorithm'],parameters,spec)
            fit_pipeline(pipeline,X,y)
            with threadpool_limits(limits=1):
                original=pipeline.predict(X)
        joblib.dump(pipeline,full/'model_pipeline.joblib')
        reloaded=joblib.load(full/'model_pipeline.joblib')
        with threadpool_limits(limits=1):
            np.testing.assert_allclose(reloaded.predict(X),original,rtol=1e-12,atol=1e-10)
        native=None
        regressor=pipeline.named_steps['regressor']
        if definition['algorithm'] in ('XGBoost','CatBoost'):
            from .engine import _backend_packages
            _backend_packages()
            with threadpool_limits(limits=1):
                transformed=pipeline.named_steps['preprocess'].transform(pipeline.named_steps['select'].transform(X))
            if definition['algorithm']=='XGBoost':
                from xgboost import XGBRegressor
                native='model_native.json'
                regressor.save_model(str(full/native))
                other=XGBRegressor(n_jobs=1)
                other.load_model(str(full/native))
                with threadpool_limits(limits=1):
                    native_predictions=other.predict(transformed)
            else:
                from catboost import CatBoostRegressor
                native='model_native.cbm'
                regressor.save_model(full/native)
                other=CatBoostRegressor(thread_count=1,allow_writing_files=False)
                other.load_model(str(full/native))
                with threadpool_limits(limits=1):
                    native_predictions=other.predict(transformed,thread_count=1)
            np.testing.assert_allclose(native_predictions,original,rtol=1e-7,atol=1e-7)
        evidence=fit_preprocessing_evidence(pipeline,data.run_key.tolist())
        audit_preprocessing(evidence,data,spec,definition['algorithm'])
        write_json(full/'preprocessing_fit.json',evidence)
        write_json(full/'model_schema.json',dict(level=definition['level'],feature_spec=spec,metadata_columns=IDENTITY,
                                                predictor_dtypes={column:str(X[column].dtype) for column in spec['columns']}))
        write_json(full/'training_manifest.json',dict(definition=definition,parent=parent,fingerprint=full_fp,
                    selected_parameters=choice,n_rows=len(data),n_models=data.diag_model_id.nunique(),
                    training_models=sorted(data.diag_model_id.unique()),training_run_keys=sorted(data.run_key),
                    training_run_keys_sha256=canonical_hash(sorted(data.run_key)),
                    actual_training_X_sha256=evidence['actual_fit_X_sha256'],
                    saved_pipeline_sha256=sha256(full/'model_pipeline.joblib'),native_model=native,
                    serialization_roundtrip='PASS on training X only; not a generalization performance estimate',
                    warnings=[type(w.message).__name__+': '+str(w.message) for w in captured],
                    confirmatory_labels_used=False))
        _seal(full,full_fp,[],recursive=True)
        new_fits+=1
    write_json(root/'final_fit_manifest.json',dict(definition=definition,parent=parent,fingerprint=fp,
                                                 n_rows=len(data),n_models=data.diag_model_id.nunique(),
                                                 pool_size=len(pool),cv_folds=3,selected_parameters=choice))
    receipt=_seal(root,fp,[],recursive=True,fit_id=definition.get('fit_id',definition['experiment_id']),
                  n_rows=len(data),n_models=data.diag_model_id.nunique())
    return dict(receipt,new_fit_count=new_fits)


def audit_final_cell(ctx,definition,data,spec,pool):
    root=ctx.output_path(definition['relative_dir'])
    audit_inventory(root)
    folds=pd.read_csv(root/'final_cv_fold_assignments.csv')
    pd.testing.assert_frame_equal(folds,group_folds(data,3),check_dtype=False)
    results={}
    for index,parameters in enumerate(pool):
        cid,pieces=f'c{index:02}',[]
        for fold in range(3):
            keys=set(folds.loc[folds.fold.eq(fold),'run_key'])
            train=data.loc[~data.run_key.isin(keys)].sort_values('run_key').reset_index(drop=True)
            valid=data.loc[data.run_key.isin(keys)].sort_values('run_key').reset_index(drop=True)
            leaf=root/'final_cv'/cid/f'fold_{fold}'
            audit_inventory(leaf)
            prediction=_predictions(leaf/'prediction.parquet',valid,definition,-1,cid,parameters,fold)
            report=json.loads((leaf/'fit_report.json').read_text(encoding='utf-8'))
            _audit_fit_report(report,train,valid,cid,parameters)
            assert_metrics(report['metrics'],independent_metrics(prediction))
            audit_preprocessing(json.loads((leaf/'preprocessing_fit.json').read_text(encoding='utf-8')),train,spec,definition['algorithm'])
            pieces.append(prediction)
        combined=pd.concat(pieces,ignore_index=True)
        if len(combined)!=len(data) or combined.run_key.nunique()!=len(data):
            raise ValueError('incomplete final pooled candidate validation')
        results[cid]=independent_metrics(combined)
    rank=lambda cid:(results[cid]['mae_total_w'],results[cid]['rmse_total_w'],results[cid]['mae_model_equal_w'],abs(results[cid]['bias_total_w']),cid)
    best=min(results,key=rank)
    saved=json.loads((root/'selected_parameters.json').read_text(encoding='utf-8'))
    if saved['candidate_id']!=best or saved['hyperparameters']!=pool[int(best[1:])]:
        raise ValueError('full-Development final selected candidate mismatch')
    full=root/'full_fit'
    audit_inventory(full)
    evidence=json.loads((full/'preprocessing_fit.json').read_text(encoding='utf-8'))
    audit_preprocessing(evidence,data.sort_values('run_key').reset_index(drop=True),spec,definition['algorithm'])
    manifest=json.loads((full/'training_manifest.json').read_text(encoding='utf-8'))
    if manifest['training_run_keys']!=sorted(data.run_key) or manifest['confirmatory_labels_used']:
        raise ValueError('final training membership/label leakage')
    return dict(status='PASS',fit_id=definition.get('fit_id',definition['experiment_id']),
                cv_fits=len(pool)*3,full_fits=1,completion_sha256=sha256(root/'completion_receipt.json'))


def freeze_final_registry(ctx,verify_upstream=True):
    registry,stage=verify_stage(ctx,verify_upstream=verify_upstream)
    lock=verify_lock(ctx)
    candidates=json.loads(ctx.output_path('06_candidate_lock/per_level_candidates.json').read_text(encoding='utf-8'))['candidates']
    comparators=json.loads(ctx.output_path('06_candidate_lock/transition_comparators.json').read_text(encoding='utf-8'))['comparators']
    from .contract import LEVELS
    if len(candidates)!=6 or {row['level'] for row in candidates}!=set(LEVELS) or len(comparators)!=5:
        raise ValueError('all six candidates and five comparators required before final fits')
    fits,bindings=make_final_definitions(registry,candidates,comparators)
    contract=json.loads(ctx.output_path('02_feature_engineering/feature_contract.json').read_text(encoding='utf-8'))
    final=dict(schema='canonical.final-fit-registry.v1',fits=fits,bindings=bindings,
               stage_sha256=stage['content_sha256'],lock_sha256=sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')),
               candidate_lock_at_utc=lock['created_at_utc'],
               code_sha256=sha256(Path(__file__)),
               dependencies={name:sha256(ctx.output_path(name)) for name in
                             ('scripts/development.py','scripts/engine.py','scripts/registry.py','scripts/audit_development.py',
                              'scripts/selection.py','scripts/metrics.py','scripts/process_lock.py')},
               feature_specs={level:contract['levels'][level] for level in sorted({item['level'] for item in fits})},
               all_final_fits_before_any_confirmatory_prediction=True)
    final['content_sha256']=canonical_hash(final)
    write_json(ctx.output_path('07_final_fit/final_fit_registry.json'),final,immutable=True)
    return registry,stage,final


def _worker(repo,definition,expected,verify_only):
    root=Path(repo);ctx=Context(root,root/'step8')
    registry,stage,final=freeze_final_registry(ctx,verify_upstream=False)
    if final['content_sha256']!=expected or definition not in final['fits']:
        raise ValueError('final worker registry/code changed')
    original=next(d for d in registry['experiments'] if d['experiment_id']==definition['source_experiment_id'])
    data=load_development(ctx,original,registry)
    pool=json.loads(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json').read_text(encoding='utf-8'))['algorithms'][definition['algorithm']]
    result=run_final_cell(ctx,definition,data,final['feature_specs'][definition['level']],pool,{'final_registry_sha256':expected},verify_only)
    audit=audit_final_cell(ctx,definition,data,final['feature_specs'][definition['level']],pool)
    return dict(fit_id=definition['fit_id'],new_fit_count=result['new_fit_count'],audit=audit)


def run_final_fits(ctx,verify_only=False,workers=3):
    if workers not in (1,2,3):
        raise ValueError('maximum3final workers')
    with ProcessLease(ctx,'canonical full-Development final fits'):
        if verify_only and not ctx.output_path('07_final_fit/all_final_fits_receipt.json').exists():
            raise ValueError('verify-only requires all completed final-fit artifacts')
        registry,stage,final=freeze_final_registry(ctx)
        results=[]
        # Sequential worker body is also supported for verify-only; no fits then.
        if verify_only or workers==1:
            results=[_worker(str(ctx.repo_root),d,final['content_sha256'],verify_only) for d in final['fits']]
        else:
            with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as executor:
                futures={executor.submit(_worker,str(ctx.repo_root),d,final['content_sha256'],False):d for d in final['fits']}
                for future in as_completed(futures):
                    result=future.result();results.append(result)
                    print(json.dumps(dict(event='final_fit_complete',fit_id=result['fit_id'],completed=len(results),total=len(final['fits']))),flush=True)
        if {row['fit_id'] for row in results}!={d['fit_id'] for d in final['fits']}:
            raise ValueError('missing predeclared final fit')
        for binding in final['bindings']:
            role=binding['role']
            relative=('07_final_fit/'+role.replace('Candidate_','')+'/fit_reference.json' if role.startswith('Candidate_') else
                      '07_final_fit/transition_comparators/'+role+'/fit_reference.json')
            if verify_only and not ctx.output_path(relative).exists():
                raise ValueError('verify-only cannot generate missing fit reference')
            write_json(ctx.output_path(relative),binding,immutable=True)
        receipt=dict(status='PASS',created_at_utc=datetime.now(timezone.utc).isoformat(),
                     final_registry_sha256=final['content_sha256'],unique_fit_count=len(results),binding_count=len(final['bindings']),
                     results=sorted(results,key=lambda row:row['fit_id']),all_predeclared_fits_complete=True,
                     confirmatory_predictions_started=False)
        if verify_only:
            if any(row['new_fit_count'] for row in results):
                raise ValueError('verify-only final fitting occurred')
            write_json(ctx.output_path('reports/final_fit_resume_verify_only.json'),dict(status='PASS',new_fits=0,unique_fits=len(results)))
        else:
            existing=ctx.output_path('07_final_fit/all_final_fits_receipt.json')
            if existing.exists():
                prior=json.loads(existing.read_text(encoding='utf-8'))
                if prior['final_registry_sha256']!=final['content_sha256'] or {r['fit_id']:r['audit']['completion_sha256'] for r in prior['results']}!={r['fit_id']:r['audit']['completion_sha256'] for r in results}:
                    raise ValueError('completed final-fit receipt changed')
            else:
                write_json(existing,receipt,immutable=True)
        return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    result=run_final_fits(Context(root,root/'step8'),args.verify_only)
    print(json.dumps({key:value for key,value in result.items() if key!='results'},indent=2))
