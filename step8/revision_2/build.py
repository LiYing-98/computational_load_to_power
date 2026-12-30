"""Only trainable command. Explicitly confined to the newly authorized RF/G final cell."""
import argparse
import json
import os
import platform
import re
import sys
import traceback

from .core import HERE,ROOT,REPO,E,FIT,F,D,C,N,EX,LEVELS,sha,check,save,read,utc
from step8.scripts.sources import canonical_hash
from step8.scripts.context import Context
from step8.scripts.splits import IDENTITY
from step8.scripts.registry import load_development
from step8.scripts.engine import _backend_packages
from step8.scripts.final_fit import run_final_cell,audit_final_cell
import pandas as pd
import numpy as np

CONTRACT='02_feature_engineering/feature_contract.json'
POOL='00_protocol/sampled_hyperparameter_candidates.json'
REG='07_final_fit/final_fit_registry.json'
DEV='03_splits/core_experiment_registry.json'
MANIFEST='01_data/04_model_inputs/development/L3/data_manifest.json'
PROTOCOL='00_protocol/protocol_freeze.json'
STAGE='00_protocol/development_stage_freeze.json'
EXP='05_development/random_forest/L3/G-perGPU/experiment_manifest.json'
HOLDOUT='03_splits/confirmatory_models.json'
CONTROLS='00_protocol/estimator_controls.json'
BASE=HERE/'model'
PLAN=BASE/'prefit.json'


def environment():
    _backend_packages()
    import numpy,pandas,sklearn,scipy,pyarrow,joblib,threadpoolctl,xgboost,catboost
    packages=[numpy,pandas,sklearn,scipy,pyarrow,joblib,threadpoolctl,xgboost,catboost]
    actual={p.__name__.replace('sklearn','scikit-learn'):p.__version__ for p in packages}
    expected=read(ROOT/'12_reproducibility/modeling_package_versions.json')
    check(expected==actual,dict(expected=expected,actual=actual))
    return dict(python=platform.python_version(),platform=platform.platform(),packages=actual,
                expected=expected)


def guard(event,args):
    if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
        f=os.fsdecode(args[0]).replace('\\','/').lower()
        if ('/08_confirmatory/' in f or 'oof_predictions' in f or '/confirmatory/' in f or '/09_final_evaluation/' in f):
            raise RuntimeError('forbidden during selection: '+f)


def frozen(path):
    d=read(ROOT/path)
    check(canonical_hash({k:v for k,v in d.items() if k!='content_sha256'})==d['content_sha256'],path)
    return d


def prepare():
    ctx=Context(REPO,ROOT)
    inv=read(E/'original_sha256.json')
    hashes=dict(re.findall(r'^(\S+)\s+([a-f0-9]{64})$',(HERE/'S8R2.md').read_text(encoding='utf-8-sig'),re.M))
    check(len(hashes)==7 and all(inv.get(k)==v for k,v in hashes.items()),'taskbook byte SHA mismatch')
    # Confirmatory entries above are compared only to the initial byte inventory.
    for k,v in hashes.items():
        if '/confirmatory/' not in k:
            check(sha(ROOT/k)==v,k)
    final,reg,ct,protocol,stage=map(frozen,[REG,DEV,CONTRACT,PROTOCOL,STAGE])
    check(reg['content_sha256']==stage['registry_content_sha256'] and stage['content_sha256']==final['stage_sha256']
          and protocol['content_sha256']==stage['protocol_content_sha256'],'freeze chain')
    sources={**protocol['scientific_code'],**stage['code'],**final['dependencies'],
             'scripts/final_fit.py':final['code_sha256'],CONTROLS:protocol['immutable_artifacts'][CONTROLS]}
    for k in [REG,DEV,CONTRACT,POOL,MANIFEST,EXP,HOLDOUT,PROTOCOL,STAGE]:
        sources[k]=inv[k]
    for k,v in sources.items():
        check(sha(ROOT/k)==v,'frozen source changed '+k)
    src,=[r for r in reg['experiments'] if r['experiment_id']==EX]
    exp=read(ROOT/EXP)
    spec=ct['levels']['L3']
    check(src==exp['definition'] and src['stage']=='main' and exp['n_rows']==341 and exp['n_models']==15
          and exp['predictor_columns']==spec['columns'] and spec==final['feature_specs']['L3'],'main experiment')
    check([len(spec[k]) for k in ('columns','numeric','categorical')]==[56,51,5],'L3 width')
    mask=reg['level_supports']['L3']
    check(mask=={'development':D,'confirmatory':C},'support')
    check([(reg['supports'][s]['n_rows'],reg['supports'][s]['n_models']) for s in [D,C]]==[(341,15),(107,5)],'support size')
    sig={k:src[k] for k in ('level','algorithm','target_strategy','support_id')}
    check('F_'+canonical_hash(sig)[:24]==F and not any(f['fit_id']==F for f in final['fits']),'signature')
    definition=dict(sig,fit_id=F,experiment_id=F,source_experiment_id=EX,relative_dir=FIT.relative_to(ROOT).as_posix())
    check(ctx.output_path(definition['relative_dir'])==FIT and FIT.resolve().is_relative_to(HERE),'isolated fit')
    pool=read(ROOT/POOL)['algorithms']['RandomForest']
    ctrl=read(ROOT/CONTROLS)
    check(len(pool)==8 and ctrl['random_seed']==20261015 and ctrl['RandomForest']=={'criterion':'absolute_error','n_jobs':1},'controls')
    data=load_development(ctx,src,reg).sort_values('run_key').reset_index(drop=True)
    m=read(ROOT/MANIFEST)
    check(m['contract_sha256']==ct['content_sha256'] and m['predictor_columns']==spec['columns']
          and hashes[m['x_path']]==m['x_sha256'] and hashes[m['y_total_path']]==m['y_total_sha256'],'manifest')
    y=pd.read_parquet(ROOT/m['y_total_path'])[IDENTITY+[N,'P_total']]
    X=pd.read_parquet(ROOT/m['x_path'])
    check(list(X.columns)==IDENTITY+spec['columns'] and len(X)==341 and X.run_key.is_unique and y.run_key.is_unique,'X or y keys')
    joined=X[IDENTITY+[N]].merge(y,on=IDENTITY,validate='1:1',how='left',suffixes=('','_y')).sort_values('run_key').reset_index(drop=True)
    check(len(joined)==341 and joined.diag_model_id.nunique()==15 and joined[N].eq(joined[N+'_y']).all()
          and joined.run_key.equals(data.run_key) and joined.P_total.equals(data.P_total)
          and joined[N].gt(0).all() and joined[N].mod(1).eq(0).all() and np.isfinite(joined.P_total).all(),'card or label alignment')
    check(not set(joined.diag_model_id)&set(read(ROOT/HOLDOUT)),'holdout contamination')
    labels=joined[IDENTITY+['P_total',N]].copy()
    labels['W_per_GPU']=labels.P_total/labels[N]
    sources.update({m['x_path']:m['x_sha256'],m['y_total_path']:m['y_total_sha256']})
    plan=dict(schema='S8R2.L3-G.1',definition=definition,controls=ctrl['RandomForest'],seed=ctrl['random_seed'],
              artifacts=sources,contract_content_sha256=ct['content_sha256'],environment=environment(),
              search=sha(E/'search.json'),adjudication=sha(E/'search_decision.json'),task=sha(HERE/'S8R2.md'),
              signature=sig,pool=pool,support=mask,features=spec,group='diag_model_id',sort='run_key',
              selection='GroupKFold(3) pooled 341 rows; multiply by N exactly once before ranking',
              order=ctrl['candidate_tie_order'],labels_sha256=canonical_hash(labels.to_dict('records')),
              evaluation='freeze 107 label-free rows then score paired uncapped totals: MAE, RMSE, MdAPE, MAPE, signed prediction minus actual, equal-model MAE, per-device MAE, over-rated and nonpositive counts by GPU count and model. No reselection.',
              tolerance=dict(rtol=1e-12,atol=1e-10))
    if PLAN.exists():
        check(read(PLAN)==plan,'prefit plan changed')
    else:
        save(PLAN,plan)
    label_file=BASE/'labels.parquet'
    if label_file.exists():
        pd.testing.assert_frame_equal(pd.read_parquet(label_file),labels,check_exact=True)
    else:
        labels.to_parquet(label_file,index=False)
    return ctx,definition,data,spec,pool,dict(s8r2_prefit_sha256=sha(PLAN),label_file_sha256=sha(label_file))


def make_pins():
    old=read(ROOT/'revision/pins.json')
    reg=read(ROOT/REG)
    all_receipts=read(ROOT/'07_final_fit/all_final_fits_receipt.json')
    check(all_receipts['final_registry_sha256']==reg['content_sha256'],'original registry receipt')
    result={}
    for level in LEVELS:
        if level=='L3':
            f=read(FIT/'final_fit_manifest.json')['definition']
            digest=sha(FIT/'full_fit/model_pipeline.joblib')
        else:
            fit_id,=[b['fit_id'] for b in reg['bindings'] if b['role']=='Candidate_'+level]
            f,=[f for f in reg['fits'] if f['fit_id']==fit_id]
            digest=old[level]['sha256']
            rec,=[v['audit'] for v in all_receipts['results'] if v['fit_id']==fit_id]
            check(sha(ROOT/f['relative_dir']/'completion_receipt.json')==rec['completion_sha256'] and old[level]['fit_id']==fit_id,'old lock')
        folder=ROOT/f['relative_dir']/'full_fit'
        receipt=folder/'completion_receipt.json'
        check(f['level']==level and f['target_strategy']=='G-perGPU' and sha(folder/'model_pipeline.joblib')==
              read(receipt)['files']['model_pipeline.joblib']==digest,'weights '+level)
        result[level]=dict(fit_id=f['fit_id'],sha256=digest,relative_dir=f['relative_dir'],algorithm=f['algorithm'],
                           support=f['support_id'],target=f['target_strategy'],receipt_sha256=sha(receipt),
                           source=f['source_experiment_id'],contract_sha256=sha(ROOT/CONTRACT),version='S8R2.1')
    return result


def run(allow_fit):
    sys.addaudithook(guard)
    decision=read(E/'search_decision.json')
    check(decision['allow_missing_fit_only']==F and decision['search_sha256']==sha(E/'search.json'),'search required')
    ctx,defn,data,spec,pool,parent=prepare()
    already=(BASE/'freeze.json').exists()
    if already:
        for k,v in read(BASE/'freeze.json')['hashes'].items():
            check(sha(HERE/k)==v,'previously frozen artifact differs '+k)
    check(not (HERE/'pins.json').exists() or (FIT/'completion_receipt.json').exists(),'no refit of released model')
    if not already and not allow_fit:
        print('PREFIT checks passed, no fitting enabled',sha(PLAN))
        return
    result=run_final_cell(ctx,defn,data,spec,pool,parent,verify_only=already or not allow_fit)
    audit=audit_final_cell(ctx,defn,data,spec,pool)
    check(not already or result['new_fit_count']==0,'unexpected fit')
    pins=make_pins()
    if not already:
        ranks=pd.read_csv(FIT/'final_candidate_summary.csv',float_precision='round_trip')
        ranks['abs_bias_total_w']=ranks.bias_total_w.abs()
        ranks=ranks.sort_values(read(PLAN)['order'])
        ranks.insert(0,'rank',range(1,9))
        check(ranks.iloc[0]['candidate_id']==read(FIT/'selected_parameters.json')['candidate_id'],'rank')
        ranks.to_csv(BASE/'ranking.csv',index=False)
        save(HERE/'pins.json',pins)
        attempts=sum(len(p.read_text().splitlines()) for p in FIT.rglob('fit_attempts.jsonl'))
        files=[FIT/'completion_receipt.json',FIT/'full_fit/completion_receipt.json',FIT/'full_fit/model_pipeline.joblib',
               HERE/'pins.json',BASE/'ranking.csv',BASE/'labels.parquet',PLAN]
        save(BASE/'freeze.json',dict(frozen_utc=utc(),audit=audit,original_registry_changed=False,attempts=attempts,
             cv_fits=24,final_fits=1,failed_or_interrupted=attempts-25,final_invocation_new_fits=result['new_fit_count'],
             resumed_checkpoints=25-result['new_fit_count'],hashes={p.relative_to(HERE).as_posix():sha(p) for p in files}))
    else:
        check(read(HERE/'pins.json')==pins,'registration changed')
        save(E/'reuse.json',dict(verified_at=utc(),new_fits=result['new_fit_count'],audit=audit))
    print('new fits',result['new_fit_count'],'selection',read(FIT/'selected_parameters.json'),'registration',sha(HERE/'pins.json'),
          'weights',pins['L3']['sha256'],'root receipt',audit['completion_sha256'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--build',action='store_true',help='Only run missing, authorized RF/G final selection and full fit')
    try:
        run(parser.parse_args().build)
    except Exception:
        save(E/'issues'/('build_'+str(__import__('time').time_ns())+'.json'),dict(error=traceback.format_exc()))
        raise
