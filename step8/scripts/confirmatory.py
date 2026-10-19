"""All final fits -> all label-free predictions frozen -> one fixed evaluation. No fitting."""
import argparse
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .context import Context
from .contract import LEVELS
from .registry import verify_stage
from .selection import verify_lock
from .sources import canonical_hash,sha256,write_json
from .splits import IDENTITY
from .metrics import metrics_from_predictions,restore_total
from .audit_development import audit_inventory,independent_metrics,assert_metrics
from .comparisons import (paired_delta,cluster_draws,percentile_linear,
                          verify_bootstrap_independently,_save_csv)
from .process_lock import ProcessLease


def _json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def verify_final_authority(ctx):
    registry,stage=verify_stage(ctx)
    lock=verify_lock(ctx)
    path=ctx.output_path('07_final_fit/all_final_fits_receipt.json')
    if not path.exists():
        raise ValueError('all final fits must complete before any Confirmatory prediction')
    final=_json(ctx.output_path('07_final_fit/final_fit_registry.json'))
    if canonical_hash({k:v for k,v in final.items() if k!='content_sha256'})!=final['content_sha256']:
        raise ValueError('final registry hash mismatch')
    if (final['stage_sha256']!=stage['content_sha256'] or
            final['lock_sha256']!=sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')) or
            final['code_sha256']!=sha256(ctx.output_path('scripts/final_fit.py'))):
        raise ValueError('final modeling code/lock/stage changed')
    for name,digest in final['dependencies'].items():
        if sha256(ctx.output_path(name))!=digest:
            raise ValueError('final modeling dependency changed')
    receipt=_json(path)
    if (receipt['status']!='PASS' or not receipt['all_predeclared_fits_complete'] or
            receipt['final_registry_sha256']!=final['content_sha256'] or
            {row['fit_id'] for row in receipt['results']}!={row['fit_id'] for row in final['fits']}):
        raise ValueError('missing/stale predeclared final model')
    if receipt['created_at_utc']<lock['created_at_utc']:
        raise ValueError('final fits receipt predates candidate locks')
    by_id={row['fit_id']:row for row in final['fits']}
    for row in receipt['results']:
        folder=ctx.output_path(by_id[row['fit_id']]['relative_dir'])
        if row['audit']['status']!='PASS' or row['audit']['completion_sha256']!=sha256(folder/'completion_receipt.json'):
            raise ValueError('final model audit/receipt changed')
        audit_inventory(folder)
        manifest=_json(folder/'full_fit/training_manifest.json')
        expected=registry['supports'][by_id[row['fit_id']]['support_id']]
        if (manifest['training_run_keys']!=sorted(item['run_key'] for item in expected['members']) or
                manifest['confirmatory_labels_used'] or manifest['parent']['final_registry_sha256']!=final['content_sha256']):
            raise ValueError('final model used incorrect training support/authority')
    return registry,stage,final,receipt


def prediction_requests(ctx,registry,final):
    candidates=_json(ctx.output_path('06_candidate_lock/per_level_candidates.json'))['candidates']
    comparators=_json(ctx.output_path('06_candidate_lock/transition_comparators.json'))['comparators']
    bindings={item['role']:item for item in final['bindings']}
    fits={item['fit_id']:item for item in final['fits']}
    requests=[]
    for candidate in candidates:
        role='Candidate_'+candidate['level']
        fit=fits[bindings[role]['fit_id']]
        if fit['source_experiment_id']!=bindings[role]['source_experiment_id']:
            # Exact dedup may bind a second identical original request; registry
            # identity is checked by signature below rather than origin name.
            original=next(d for d in registry['experiments'] if d['experiment_id']==bindings[role]['source_experiment_id'])
            if any(fit[key]!=original[key] for key in ('level','algorithm','target_strategy','support_id')):
                raise ValueError('final dedup source signature mismatch')
        requests.append(dict(role=role,fit_id=fit['fit_id'],level=candidate['level'],algorithm=candidate['algorithm'],
                             target_strategy=candidate['target_strategy'],development=candidate['support_id'],
                             confirmatory=registry['level_supports'][candidate['level']]['confirmatory']))
    for comparator in comparators:
        for side in ('A','B'):
            role=comparator['transition']+'/'+side
            fit=fits[bindings[role]['fit_id']]
            if fit['support_id']!=comparator['development'] or fit['algorithm']!=comparator['algorithm'] or fit['target_strategy']!=comparator['target_strategy']:
                raise ValueError('paired final support/algorithm/target mismatch')
            requests.append(dict(role=role,fit_id=fit['fit_id'],level=comparator['level_'+side.lower()],
                                 algorithm=comparator['algorithm'],target_strategy=comparator['target_strategy'],
                                 development=comparator['development'],confirmatory=comparator['confirmatory']))
    if len(requests)!=16 or len({item['role'] for item in requests})!=16:
        raise ValueError('six candidates and ten paired prediction requests required')
    for request in requests:
        fit=fits[request['fit_id']]
        if any(fit[key]!=request[key] for key in ('level','algorithm','target_strategy')) or fit['support_id']!=request['development']:
            raise ValueError('prediction request/final model signature mismatch')
        request['relative_path']='08_confirmatory/predictions/'+request['role'].replace('/','__')+'.parquet'
    return requests


def _validate_identity(frame,expected):
    if frame.run_key.duplicated().any() or len(frame)!=len(expected):
        raise ValueError('missing/extra/duplicate Confirmatory predictions')
    actual=frame.sort_values('run_key').reset_index(drop=True)[IDENTITY].astype('string')
    expected=expected.sort_values('run_key').reset_index(drop=True)[IDENTITY].astype('string')
    if not actual.equals(expected):
        raise ValueError('Confirmatory row/model identity mismatch')


def predict_confirmatory(ctx):
    with ProcessLease(ctx,'canonical label-free Confirmatory prediction'):
        registry,stage,final,fit_receipt=verify_final_authority(ctx)
        requests=prediction_requests(ctx,registry,final)
        authority=dict(stage_sha256=stage['content_sha256'],final_registry_sha256=final['content_sha256'],
                       all_fits_receipt_sha256=sha256(ctx.output_path('07_final_fit/all_final_fits_receipt.json')),
                       candidate_lock_sha256=sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')),
                       requests=requests,code_sha256=sha256(Path(__file__)),
                       dependencies={name:sha256(ctx.output_path(name)) for name in
                                     ('scripts/metrics.py','scripts/comparisons.py','scripts/audit_development.py','scripts/selection.py')},
                       confirmatory_y_used_for_prediction=False,historically_exposed_not_new_blind=True)
        authority['content_sha256']=canonical_hash(authority)
        write_json(ctx.output_path('00_protocol/confirmatory_stage_freeze.json'),authority,immutable=True)
        existing=ctx.output_path('08_confirmatory/predictions_frozen_receipt.json')
        if existing.exists():
            return verify_prediction_freeze(ctx)
        fit_by_id={row['fit_id']:row for row in final['fits']}
        records=[]
        for request in requests:
            level=request['level']
            spec=final['feature_specs'][level]
            manifest=_json(ctx.output_path(f'01_data/04_model_inputs/confirmatory/{level}/data_manifest.json'))
            X=pd.read_parquet(ctx.output_path(manifest['x_path']))  # no target table is opened here
            expected=pd.DataFrame(registry['supports'][request['confirmatory']]['members'],columns=IDENTITY)
            X=X.loc[X.run_key.isin(expected.run_key)].sort_values('run_key').reset_index(drop=True)
            _validate_identity(X,expected)
            if list(X.columns)!=IDENTITY+spec['columns']:
                raise ValueError('Confirmatory predictor schema mismatch')
            folder=ctx.output_path(fit_by_id[request['fit_id']]['relative_dir'])
            model=folder/'full_fit/model_pipeline.joblib'
            fingerprint=canonical_hash(dict(authority=authority['content_sha256'],request=request,
                                            x_sha256=manifest['x_sha256'],model_sha256=sha256(model)))
            path=ctx.output_path(request['relative_path'])
            checkpoint=path.with_suffix('.receipt.json')
            if checkpoint.exists():
                saved=_json(checkpoint)
                if saved['fingerprint']!=fingerprint or sha256(path)!=saved['prediction_sha256']:
                    raise ValueError('label-free prediction checkpoint hash mismatch')
            else:
                pipeline=joblib.load(model)  # verified self-produced local artifact only
                with threadpool_limits(limits=1):
                    prediction=pipeline.predict(X)
                total=restore_total(prediction,X.x_hardware_num_gpus.to_numpy(),request['target_strategy'])
                if not np.isfinite(total).all():
                    raise ValueError('nonfinite Confirmatory prediction')
                frame=X[IDENTITY].copy()
                frame['model_id']=frame.diag_model_id
                for name in ('role','fit_id','level','algorithm','target_strategy'):
                    frame[name]=request[name]
                frame['num_gpus']=X.x_hardware_num_gpus.to_numpy()
                frame['y_pred_native_target']=prediction
                frame['y_pred_total']=total
                path.parent.mkdir(parents=True,exist_ok=True)
                frame.to_parquet(path,index=False)
                write_json(checkpoint,dict(fingerprint=fingerprint,prediction_sha256=sha256(path),n_rows=len(frame),
                                           n_models=frame.model_id.nunique(),actual_y_read=False),immutable=True)
            frame=pd.read_parquet(path)
            _validate_identity(frame,expected)
            if any(name.startswith('y_true') or name=='P_total' for name in frame.columns):
                raise ValueError('labels entered label-free frozen predictions')
            records.append(dict(request,prediction_sha256=sha256(path),checkpoint_sha256=sha256(checkpoint),
                                n_rows=len(frame),n_models=frame.model_id.nunique()))
        receipt=dict(status='PASS',created_at_utc=datetime.now(timezone.utc).isoformat(),
                     confirmatory_stage_sha256=authority['content_sha256'],prediction_count=len(records),records=records,
                     all_final_fits_receipt_sha256=authority['all_fits_receipt_sha256'],
                     all_predictions_frozen_before_any_outcome_evaluation=True,actual_y_read=False)
        write_json(existing,receipt,immutable=True)
        return verify_prediction_freeze(ctx)


def verify_prediction_freeze(ctx):
    path=ctx.output_path('08_confirmatory/predictions_frozen_receipt.json')
    if not path.exists():
        raise ValueError('complete prediction freeze required before outcome read')
    receipt=_json(path)
    authority=_json(ctx.output_path('00_protocol/confirmatory_stage_freeze.json'))
    if (receipt['status']!='PASS' or receipt['prediction_count']!=16 or receipt['actual_y_read'] or
            receipt['confirmatory_stage_sha256']!=authority['content_sha256'] or
            canonical_hash({k:v for k,v in authority.items() if k!='content_sha256'})!=authority['content_sha256'] or
            authority['code_sha256']!=sha256(Path(__file__))):
        raise ValueError('prediction freeze authority/code mismatch')
    if sha256(ctx.output_path('07_final_fit/all_final_fits_receipt.json'))!=authority['all_fits_receipt_sha256']:
        raise ValueError('final fits receipt changed after prediction freeze')
    if sha256(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json'))!=authority['candidate_lock_sha256']:
        raise ValueError('candidate locks changed after prediction freeze')
    verify_lock(ctx)
    for name,digest in authority['dependencies'].items():
        if sha256(ctx.output_path(name))!=digest:
            raise ValueError('Confirmatory evaluation dependency changed')
    if len(receipt['records'])!=16 or {item['role'] for item in receipt['records']}!={item['role'] for item in authority['requests']}:
        raise ValueError('incomplete/extra prediction request')
    expected={item['role']:item for item in authority['requests']}
    for record in receipt['records']:
        if any(record.get(key)!=value for key,value in expected[record['role']].items()):
            raise ValueError('frozen prediction request metadata mismatch')
        item=ctx.output_path(record['relative_path'])
        if sha256(item)!=record['prediction_sha256'] or sha256(item.with_suffix('.receipt.json'))!=record['checkpoint_sha256']:
            raise ValueError('frozen prediction hash mismatch')
    return receipt


def evaluation_frame(predictions,labels,expected_identity):
    _validate_identity(predictions,expected_identity)
    if any(name.startswith('y_true') or name=='P_total' for name in predictions.columns):
        raise ValueError('evaluation expects genuinely label-free prediction input')
    if labels.run_key.duplicated().any() or predictions.model_id.isna().any() or not predictions.model_id.eq(predictions.diag_model_id).all():
        raise ValueError('target identity/duplicate mismatch')
    joined=predictions.merge(labels[IDENTITY+['P_total','x_hardware_num_gpus']],on=IDENTITY,how='left',validate='one_to_one')
    if joined.P_total.isna().any() or not joined.num_gpus.eq(joined.x_hardware_num_gpus).all():
        raise ValueError('evaluation target/GPU-count join incomplete or different')
    joined=joined.drop(columns='x_hardware_num_gpus').rename(columns={'P_total':'y_true_total'})
    joined['residual']=joined.y_pred_total-joined.y_true_total
    joined['abs_error']=joined.residual.abs()
    joined['y_true_per_gpu']=joined.y_true_total/joined.num_gpus
    joined['y_pred_per_gpu']=joined.y_pred_total/joined.num_gpus
    metrics_from_predictions(joined)  # validates finite values, preserves negative predictions
    return joined.sort_values('run_key').reset_index(drop=True)


def metric_uncertainty(frame):
    frame=frame.sort_values('run_key').reset_index(drop=True)
    models=sorted(frame.model_id.unique())
    indices=cluster_draws(models)
    error=frame.y_pred_total.to_numpy()-frame.y_true_total.to_numpy()
    n=frame.num_gpus.to_numpy()
    data=pd.DataFrame(dict(model=frame.model_id,absolute=abs(error),square=error**2,error=error,
                           per_abs=abs(error/n),per_square=(error/n)**2,per_error=error/n))
    sums=data.groupby('model',sort=True).sum(numeric_only=True)
    counts=data.groupby('model',sort=True).size().to_numpy()
    denominator=counts[indices].sum(axis=1)
    values={}
    for name,source in [('mae_total_w','absolute'),('rmse_total_w','square'),('bias_total_w','error'),
                         ('mae_per_gpu_w','per_abs'),('rmse_per_gpu_w','per_square'),('bias_per_gpu_w','per_error')]:
        result=sums[source].to_numpy()[indices].sum(axis=1)/denominator
        values[name]=np.sqrt(result) if name.startswith('rmse') else result
    values['mae_model_equal_w']=(sums.absolute.to_numpy()/counts)[indices].mean(axis=1)
    values['mae_per_gpu_model_equal_w']=(sums.per_abs.to_numpy()/counts)[indices].mean(axis=1)
    result=dict(n_models=len(models),bootstrap_replicates=len(indices),seed=20261015,
                 small_model_support_warning=len(models)<6,interval='95% percentile model-cluster, fixed predictions, no refitting',
                 conditional_on_fixed_historical_split_and_selected_model=True)
    for name,array in values.items():
        lower,upper=np.percentile(array,[2.5,97.5])
        if not math.isclose(lower,percentile_linear(array,2.5),abs_tol=1e-8,rel_tol=1e-10) or not math.isclose(upper,percentile_linear(array,97.5),abs_tol=1e-8,rel_tol=1e-10):
            raise ValueError('independent uncertainty percentile mismatch')
        result[name+'_lower']=float(lower);result[name+'_upper']=float(upper)
    return result,pd.DataFrame(dict(replicate=np.arange(len(indices)),**values))


def _save_parquet(ctx,name,frame):
    path=ctx.output_path(name);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        pd.testing.assert_frame_equal(pd.read_parquet(path),frame)
    else:
        frame.to_parquet(path,index=False)


def verify_metric_uncertainty(frame,values,summary):
    clusters={}
    for record in frame.itertuples(index=False):
        error=float(record.y_pred_total)-float(record.y_true_total)
        clusters.setdefault(record.model_id,[]).append((error,error/float(record.num_gpus)))
    models=sorted(clusters)
    indices=cluster_draws(models)
    saved={name:values[name].tolist() for name in values if name!='replicate'}
    if len(values)!=len(indices) or values.replicate.tolist()!=list(range(len(indices))):
        raise ValueError('uncertainty replicate coverage mismatch')
    mean=lambda data:math.fsum(data)/len(data)
    expected_columns={'mae_total_w','rmse_total_w','bias_total_w','mae_per_gpu_w','rmse_per_gpu_w',
                      'bias_per_gpu_w','mae_model_equal_w','mae_per_gpu_model_equal_w'}
    if set(saved)!=expected_columns:
        raise ValueError('uncertainty metric schema mismatch')
    for i,sample in enumerate(indices):
        selected=[clusters[models[int(index)]] for index in sample]
        errors=[item[0] for group in selected for item in group]
        per=[item[1] for group in selected for item in group]
        expected=dict(mae_total_w=mean([abs(v) for v in errors]),rmse_total_w=math.sqrt(mean([v*v for v in errors])),
                      bias_total_w=mean(errors),mae_per_gpu_w=mean([abs(v) for v in per]),
                      rmse_per_gpu_w=math.sqrt(mean([v*v for v in per])),bias_per_gpu_w=mean(per),
                      mae_model_equal_w=mean([mean([abs(item[0]) for item in group]) for group in selected]),
                      mae_per_gpu_model_equal_w=mean([mean([abs(item[1]) for item in group]) for group in selected]))
        for name,value in expected.items():
            if not math.isclose(value,saved[name][i],rel_tol=1e-10,abs_tol=1e-8):
                raise ValueError('independent scalar uncertainty replicate mismatch')
    for name,column in saved.items():
        for suffix,percent in [('lower',2.5),('upper',97.5)]:
            if not math.isclose(summary[name+'_'+suffix],percentile_linear(column,percent),rel_tol=1e-10,abs_tol=1e-8):
                raise ValueError('independent scalar uncertainty interval mismatch')


def evaluation_summary(record,metric,uncertainty,models):
    if metric['n_models']!=uncertainty['n_models'] or metric['n_models']!=len(models):
        raise ValueError('metric/uncertainty model counts disagree')
    result={key:record[key] for key in ('role','level','algorithm','target_strategy','fit_id')}
    result.update(development_support=record['development'],confirmatory_support=record['confirmatory'])
    result.update({k:json.dumps(v) if isinstance(v,dict) else v for k,v in metric.items()})
    result.update(uncertainty)
    result['model_ids_json']=json.dumps(models)
    return result


def evaluate_confirmatory(ctx):
    # This gate executes before any target read. This function never loads a
    # saved model, calls fit/tune, or selects any candidate.
    if not ctx.output_path('08_confirmatory/predictions_frozen_receipt.json').exists():
        raise ValueError('complete prediction freeze required before target read')
    with ProcessLease(ctx,'canonical fixed Confirmatory outcome evaluation'):
        frozen=verify_prediction_freeze(ctx)
        registry,stage=verify_stage(ctx)
        receipt_path=ctx.output_path('08_confirmatory/evaluation_receipt.json')
        if receipt_path.exists():
            receipt=_json(receipt_path)
            if receipt['prediction_freeze_sha256']!=sha256(ctx.output_path('08_confirmatory/predictions_frozen_receipt.json')):
                raise ValueError('evaluation/prediction freeze changed')
            for name,digest in receipt['outputs'].items():
                if sha256(ctx.output_path(name))!=digest:
                    raise ValueError('fixed evaluation output hash changed')
            return receipt
        labels_path=ctx.output_path('01_data/03_targets/confirmatory/y_total.parquet')
        labels=pd.read_parquet(labels_path)  # FIRST outcome read; all16predictions are already frozen
        metadata=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'),
                                 columns=['run_key','split','x_protocol_task','diag_architecture_class'])
        metadata=metadata.loc[metadata.split.eq('confirmatory')].drop(columns='split')
        metrics_rows,per_model,slices,outputs,frames=[],[],[],[],{}
        for record in frozen['records']:
            role=record['role'];slug=role.replace('/','__')
            expected=pd.DataFrame(registry['supports'][record['confirmatory']]['members'],columns=IDENTITY)
            prediction=pd.read_parquet(ctx.output_path(record['relative_path']))
            frame=evaluation_frame(prediction,labels,expected)
            metric=metrics_from_predictions(frame)
            assert_metrics(metric,independent_metrics(frame))
            uncertainty,draws=metric_uncertainty(frame)
            verify_metric_uncertainty(frame,draws,uncertainty)
            frames[role]=frame
            name=f'08_confirmatory/evaluated_predictions/{slug}.parquet'
            _save_parquet(ctx,name,frame);outputs.append(name)
            name=f'08_confirmatory/uncertainty/{slug}.csv'
            _save_csv(ctx,name,draws);outputs.append(name)
            name=f'08_confirmatory/metrics/{slug}.json'
            write_json(ctx.output_path(name),dict(role=role,metrics=metric,uncertainty=uncertainty,
                       models=sorted(frame.model_id.unique()),historically_exposed_not_new_blind=True),immutable=True);outputs.append(name)
            metrics_rows.append(evaluation_summary(record,metric,uncertainty,sorted(frame.model_id.unique())))
            for model,part in frame.groupby('model_id',sort=True):
                per_model.append(dict(role=role,model_id=model,**{k:json.dumps(v) if isinstance(v,dict) else v for k,v in metrics_from_predictions(part).items()}))
            described=frame.merge(metadata,on='run_key',how='left',validate='one_to_one')
            if described[['x_protocol_task','diag_architecture_class']].isna().any().any():
                raise ValueError('Confirmatory descriptive metadata join incomplete')
            for field in ('num_gpus','x_protocol_task','diag_architecture_class'):
                for value,part in described.groupby(field,sort=True,dropna=False):
                    slices.append(dict(role=role,slice_field=field,slice_value=str(value),model_ids_json=json.dumps(sorted(part.model_id.unique())),
                                       **{k:json.dumps(v) if isinstance(v,dict) else v for k,v in metrics_from_predictions(part).items()}))
        overall=pd.DataFrame(metrics_rows)
        for name,frame in [('08_confirmatory/metrics/all_request_metrics.csv',overall),
                           ('08_confirmatory/metrics/per_model_metrics.csv',pd.DataFrame(per_model)),
                           ('08_confirmatory/slices/descriptive_metrics.csv',pd.DataFrame(slices)),
                           ('08_confirmatory/metrics/six_level_metrics.csv',overall.loc[overall.role.str.startswith('Candidate_')].reset_index(drop=True))]:
            _save_csv(ctx,name,frame);outputs.append(name)
        comparators=_json(ctx.output_path('06_candidate_lock/transition_comparators.json'))['comparators']
        pairs=[]
        for comparator in comparators:
            transition=comparator['transition']
            a,b=frames[transition+'/A'],frames[transition+'/B']
            draws=cluster_draws(sorted(a.model_id.unique()))
            point,values=paired_delta(a,b,'feature',draws,require_outer=False)
            verify_bootstrap_independently(a,b,draws,values,point)
            name=f'08_confirmatory/matched_support/{transition}_bootstrap.csv'
            _save_csv(ctx,name,values);outputs.append(name)
            pairs.append(dict(transition=transition,algorithm=comparator['algorithm'],target_strategy=comparator['target_strategy'],
                              development_support=comparator['development'],confirmatory_support=comparator['confirmatory'],**point))
        name='08_confirmatory/matched_support/feature_increment_summary.csv'
        _save_csv(ctx,name,pd.DataFrame(pairs));outputs.append(name)
        candidates=_json(ctx.output_path('06_candidate_lock/per_level_candidates.json'))['candidates']
        gaps=[]
        for candidate in candidates:
            metric=metrics_from_predictions(frames['Candidate_'+candidate['level']])
            d,c=candidate['mae_total_w'],metric['mae_total_w']
            gaps.append(dict(level=candidate['level'],algorithm=candidate['algorithm'],target_strategy=candidate['target_strategy'],
                             development_oof_mae_w=d,confirmatory_mae_w=c,mae_gap_w=c-d,
                             relative_mae_gap=(c-d)/d if d else None,
                             relative_gap_undefined_reason=None if d else 'Development OOF MAE zero',
                             rmse_gap_w=metric['rmse_total_w']-candidate['rmse_total_w'],
                             comparison='nested development procedure vs locked final full-Development model; different populations'))
        name='09_final_evaluation/development_vs_confirmatory.csv'
        _save_csv(ctx,name,pd.DataFrame(gaps));outputs.append(name)
        receipt=dict(status='PASS',scope='fixed numerical evaluation only; workbook/figures/notebook/core gates pending',
                     created_at_utc=datetime.now(timezone.utc).isoformat(),request_count=16,main_candidates=6,paired_transitions=5,
                     prediction_freeze_sha256=sha256(ctx.output_path('08_confirmatory/predictions_frozen_receipt.json')),
                     labels_sha256=sha256(labels_path),outputs={name:sha256(ctx.output_path(name)) for name in outputs},
                     no_candidate_changes=True,no_refitting=True,no_clipping=True,no_row_removal=True,
                     historically_exposed_not_new_blind=True,viewing_complete=False,core_pass=False)
        write_json(receipt_path,receipt,immutable=True)
        return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['predict','evaluate','all'],default='all')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2];ctx=Context(root,root/'step8')
    if args.mode in ('predict','all'):
        result=predict_confirmatory(ctx)
        print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2),flush=True)
    if args.mode in ('evaluate','all'):
        result=evaluate_confirmatory(ctx)
        print(json.dumps({k:v for k,v in result.items() if k!='outputs'},indent=2),flush=True)
