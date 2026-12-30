"""Read-only audit of the six frozen pipelines and L3-G final CV. Never calls fit.

Run in a fresh process. The tested API and construction program are not imported.
Expected values come from the original partitions and deserialized pipeline steps.
Only after persisting those values does the audit open the replay and archive tables.
"""
import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE/'evidence/independent'
REPLAY = HERE/'evidence/replay'
sys.path.append(str(ROOT.parent/'step5/.packages'))
os.environ['MPLCONFIGDIR'] = str(OUT/'mpl')
ID = ['paper_row_id','run_key','diag_model_id']
N = 'x_hardware_num_gpus'
LEVELS = dict(L0=116,L0A=116,L1=116,L2=107,L3=107,L4=34)
G = 'G-perGPU'
FIT = 'F_50745942c01f83988fbb2ce1'
SIG = dict(level='L3',algorithm='RandomForest',target_strategy=G,support_id='D_62534407d65413d5')
SOURCE = 'D_62534407d65413d5__L3__random_forest__G-perGPU'
MODEL = HERE/'model'/FIT
# Anchor the completed build itself, independently of its runtime bindings.
PIPE_SHA = '37e67bd69edab243d6b760db5ba7f5d6d23f982479cd3c254074c80c9144ef42'
FIT_RECEIPT_SHA = '86e8ecdde4837ccfc59fe5ef2f97661dc911dd64c36b33db474b84c5baae7e68'
PINS = {
    '02_feature_engineering/feature_contract.json':'a8dfe71a3990ff07744f13a43042224ee13b20ff1525a60f34c9ffadc14f6624',
    '03_splits/core_experiment_registry.json':'b4d1d9ea9b25c8e09b04797ec54158af8fa89a9b65a7d6da60819521f05d0e36',
    '07_final_fit/final_fit_registry.json':'08bef07832525fd28b072eaeeba16e547db1a757eed10659f428d7d47311c303',
    '07_final_fit/all_final_fits_receipt.json':'5a70cfb5e5642fc308b664f87cc190c82149e4975a578b2ea5e434b3890a00e9',
    '00_protocol/sampled_hyperparameter_candidates.json':'e39898880aef6f0d836cd8207b8211b3699052363f8d057696fb00e2fdf9f854',
    '00_protocol/estimator_controls.json':'65abb7221f2970751160a9d7b592ca2f8ecc4fb7ffbec0a523e0532823e8daf7',
    '05_development/random_forest/L3/G-perGPU/experiment_manifest.json':'3fe6f3ec1a7f98f62a3cc314c03d50caae32317f46b914aab0d4bc450230a003',
    '01_data/04_model_inputs/development/L3/X_L3.parquet':'58d3e268939d2d2430b4ce6ece34f1ee84329048341f1d0d3a2beb584b306f8b',
    '01_data/03_targets/development/y_total.parquet':'6271ad609702a61f3266b8c25c3badfb699ef396954f7963b0fc3ba867aea300',
    '01_data/04_model_inputs/confirmatory/L3/X_L3.parquet':'6be9bca15464339771e1ac4a8fa457c619d870ad896a3083c8cba400c105453e',
    'scripts/splits.py':'0b316c90c954da6634e7697649c9460c697baf7ebd46ec35b00d99da0296be7f'
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def close(actual, expected, label):
    a, b = np.asarray(actual,dtype=float), np.asarray(expected,dtype=float)
    need(a.shape == b.shape and np.isfinite(a).all() and np.isfinite(b).all(), label+' shape/nonfinite')
    np.testing.assert_allclose(a,b,rtol=1e-12,atol=1e-10,err_msg=label)
    return float(np.max(np.abs(a-b),initial=0))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canonical(obj):
    return sha(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


def frame_hash(df):
    return sha(pd.util.hash_pandas_object(df,index=False).to_numpy().tobytes())


def verified(path, digest):
    data = path.read_bytes()
    need(sha(data)==digest, 'untrusted '+str(path))
    return data


def read(path, digest=None):
    path = ROOT/path
    digest = digest or PINS.get(path.relative_to(ROOT).as_posix())
    return json.loads(verified(path,digest) if digest else path.read_bytes())


def save(name, obj):
    p = OUT/name
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')


def one(items,key,value):
    matches = [item for item in items if item[key]==value]
    need(len(matches)==1, f'no unique {key}={value}')
    return matches[0]


def authority():
    contract = read('02_feature_engineering/feature_contract.json')
    registry = read('03_splits/core_experiment_registry.json')
    final = read('07_final_fit/final_fit_registry.json')
    all_fits = read('07_final_fit/all_final_fits_receipt.json')
    for d in (contract,registry,final):
        need(d['content_sha256']==canonical({k:v for k,v in d.items() if k!='content_sha256'}),'content hash')
    need(all_fits['status']=='PASS' and all_fits['all_predeclared_fits_complete']
         and all_fits['final_registry_sha256']==final['content_sha256'],'original final freeze')
    lock = read('06_candidate_lock/candidate_lock_receipt.json',final['lock_sha256'])
    need(lock['status']=='PASS' and not lock['confirmatory_outcomes_used'],'lock status')
    path = '06_candidate_lock/per_level_candidates.json'
    cand = read(path,lock['files'][path])
    need(cand['registry_sha256']==registry['content_sha256'] and
         cand['contract_sha256']==PINS['02_feature_engineering/feature_contract.json'],'candidate authority')
    verified(ROOT/'scripts/final_fit.py',final['code_sha256'])
    verified(ROOT/'scripts/splits.py',PINS['scripts/splits.py'])
    for file,digest in final['dependencies'].items():
        verified(ROOT/file,digest)
    original = one(registry['experiments'],'experiment_id',SOURCE)
    need(dict(original,**SIG)==original and original['stage']=='main' and
         read('05_development/random_forest/L3/G-perGPU/experiment_manifest.json')['definition']==original,
         'source definition')
    need('F_'+canonical(SIG)[:24]==FIT and not any(row['fit_id']==FIT for row in final['fits']),
         'unexpected original full model')
    need(registry['level_supports']['L3']==dict(development=SIG['support_id'],confirmatory='C_10ef066be4c4fe7c'),
         'support IDs')
    a, b = [registry['supports'][registry['level_supports']['L0'][s]]['members']
            for s in ('development','confirmatory')]
    for k in ID:
        need(not {i[k] for i in a}.intersection(i[k] for i in b),'cross-split leakage '+k)
    spec=contract['levels']['L3']
    need([len(spec[k]) for k in ('columns','numeric','categorical')]==[56,51,5],'L3 fields')
    return contract,registry,final,all_fits,cand['candidates']


def source_X(auth, split, level):
    contract,registry,final,_,_ = auth
    spec = contract['levels'][level]
    need(final['feature_specs'][level]==spec,'contract mismatch')
    folder = f'01_data/04_model_inputs/{split}/{level}'
    meta = read(folder+'/data_manifest.json')
    rel = folder+'/X_'+level+'.parquet'
    need(meta['x_path']==rel and meta['contract_sha256']==contract['content_sha256'] and
         meta['predictor_columns']==spec['columns'] and meta['metadata_columns']==ID,'input schema')
    need(meta['x_sha256']==PINS.get(rel,meta['x_sha256']),'X anchor')
    X = pd.read_parquet(io.BytesIO(verified(ROOT/rel,meta['x_sha256']))).sort_values('run_key').reset_index(drop=True)
    need(list(X)==ID+spec['columns'] and X.run_key.is_unique and X.paper_row_id.is_unique,'input keys')
    support = registry['supports'][registry['level_supports'][level][split]]
    need(X[ID].to_dict('records')==support['members'] and
         canonical(support['members'])==meta['row_identity_sha256']==support['identity_sha256'],'membership')
    need((X[N]>0).all() and (X[N]%1==0).all() and
         np.array_equal([json.loads(k)['num_gpus'] for k in X.run_key],X[N]),'identity count')
    return X


def labels(auth):
    X = source_X(auth,'development','L3')
    rel='01_data/03_targets/development/y_total.parquet'
    y=pd.read_parquet(io.BytesIO(verified(ROOT/rel,PINS[rel])))
    need(y.run_key.is_unique and len(y)==449,'development target grain')
    d=X.merge(y,on=ID,how='left',validate='1:1',suffixes=('','_label'))
    need(len(d)==341 and d.diag_model_id.nunique()==15 and (d.P_total>0).all()
         and d[N].equals(d[N+'_label'].astype(d[N].dtype)) and np.array_equal(d[N],d[N+'_label']),'L3 labels')
    d=d.drop(columns=N+'_label')
    t=d[ID+[N,'P_total']].copy()
    t['W_per_GPU']=t.P_total/t[N]
    supplied=pd.read_parquet(HERE/'model/labels.parquet').sort_values('run_key').reset_index(drop=True)
    pd.testing.assert_frame_equal(t,supplied[t.columns],check_exact=True,check_dtype=False)
    t.to_parquet(OUT/'labels_recomputed.parquet',index=False)
    return d


def verify_stats(f, train, spec):
    keys=sorted(train.run_key)
    need(f['training_run_keys']==keys and f['training_row_keys_sha256']==canonical(keys)
         and f['feature_columns']==spec['columns'] and not f['numeric_scaler_fitted']
         and f['actual_fit_X_sha256']==frame_hash(train[ID+spec['columns']]),'preprocessing members')
    need(canonical({k:v for k,v in f.items() if k!='fit_sha256'})==f['fit_sha256'],'preprocessing fingerprint')
    numeric=train[spec['numeric']]
    close(f['numeric_statistics'],numeric.median().fillna(0),'medians')
    need(f['numeric_missing_indicator_columns']==np.flatnonzero(numeric.isna().any()).tolist(),'indicators')
    for i,col in enumerate(spec['categorical']):
        vals=train[col].dropna()
        mode=str(vals.mode().iloc[0]) if len(vals) else '0'
        need(f['categorical_imputation_statistics'][i]==mode and
             f['category_vocabulary'][i]==sorted(set(vals.astype(str))|{mode}),'category fit '+col)


def cv(auth, train):
    spec=auth[0]['levels']['L3']
    pool=read('00_protocol/sampled_hyperparameter_candidates.json')['algorithms']['RandomForest']
    need(len(pool)==8 and len(set(map(canonical,pool)))==8,'pool')
    receipt=read(MODEL/'completion_receipt.json',FIT_RECEIPT_SHA)
    for name,digest in receipt['files'].items():
        verified(MODEL/name,digest)
    manifest=read(MODEL/'final_fit_manifest.json')
    definition=manifest['definition']
    freeze=read(HERE/'model/freeze.json')
    need(freeze['audit']['completion_sha256']==FIT_RECEIPT_SHA and freeze['audit']['status']=='PASS'
         and freeze['cv_fits']==24 and freeze['final_fits']==1,'new release counts and authority')
    for name,digest in freeze['hashes'].items():
        verified(HERE/name,digest)
    plan=read(HERE/'model/prefit.json',manifest['parent']['s8r2_prefit_sha256'])
    label=verified(HERE/'model/labels.parquet',manifest['parent']['label_file_sha256'])
    need(plan['definition']==definition and plan['pool']==pool and plan['features']==spec
         and plan['seed']==20261015 and plan['controls']=={'criterion':'absolute_error','n_jobs':1}
         and plan['labels_sha256']==canonical(pd.read_parquet(io.BytesIO(label)).to_dict('records')),
         'prior protocol and labels')
    for name,digest in plan['artifacts'].items():
        verified(ROOT/name,digest)
    need(all(definition[k]==v for k,v in SIG.items()) and definition['fit_id']==FIT
         and definition['source_experiment_id']==SOURCE and ROOT/definition['relative_dir']==MODEL,'fit definition')
    folds=train[ID].copy()
    folds['fold']=-1
    for fold,(_,v) in enumerate(GroupKFold(3).split(np.arange(len(train)),groups=train.diag_model_id)):
        folds.loc[v,'fold']=fold
    pd.testing.assert_frame_equal(folds,pd.read_csv(MODEL/'final_cv_fold_assignments.csv'),check_dtype=False)
    folds.to_csv(OUT/'folds.csv',index=False)
    fp=canonical(dict(parent=manifest['parent'],definition=definition,data_sha256=frame_hash(train),
                      spec=spec,pool=pool,folds_sha256=frame_hash(folds)))
    need(receipt['fingerprint']==manifest['fingerprint']==fp,'fit fingerprint')
    records=[]
    saved=pd.read_csv(MODEL/'final_candidate_summary.csv').set_index('candidate_id')
    need(saved.index.is_unique and set(saved.index)=={f'c{i:02}' for i in range(8)},'ranked pool')
    for i,hp in enumerate(pool):
        cid=f'c{i:02}'
        parts=[]
        for n in range(3):
            sub=MODEL/f'final_cv/{cid}/fold_{n}'
            t=train[folds.fold!=n].reset_index(drop=True)
            v=train[folds.fold==n].reset_index(drop=True)
            need(not set(t.diag_model_id)&set(v.diag_model_id),'fold model leakage')
            fit=read(sub/'fit_report.json')
            stats=read(sub/'preprocessing_fit.json')
            need(read(sub/'completion_receipt.json')['fingerprint']==canonical([fp,cid,hp,n]),'leaf fingerprint')
            need(fit['candidate_id']==cid and fit['algorithm']=='RandomForest' and fit['hyperparameters']==hp
                 and fit['failure'] is None and fit['inner_fold']==n and fit['outer_fold']==-1
                 and fit['preprocessing_fit_sha256']==stats['fit_sha256'],'validation fit')
            for key,chunk in [('train',t),('validation',v)]:
                need(fit[key+'_run_keys_sha256']==canonical(sorted(chunk.run_key))
                     and fit[key+'_models']==sorted(chunk.diag_model_id.unique()),'CV '+key+' membership')
            verify_stats(stats,t,spec)
            p=pd.read_parquet(sub/'prediction.parquet').sort_values('run_key').reset_index(drop=True)
            pd.testing.assert_frame_equal(p[ID],v[ID],check_dtype=False)
            need((p.level=='L3').all() and (p.algorithm=='RandomForest').all() and (p.target_strategy==G).all()
                 and (p.inner_fold==n).all() and (p.selected_candidate_id==cid).all()
                 and (p.selected_hyperparameters_hash==canonical(hp)).all(),'CV identity')
            close(p.num_gpus,v[N],'CV count')
            close(p.y_true_total,v.P_total,'CV labels')
            close(p.y_true_per_gpu,v.P_total/v[N],'CV G labels')
            pred=p.y_pred_per_gpu*v[N]
            close(p.y_pred_total,pred,'CV restoration')
            part=v[ID].assign(candidate_id=cid,fold=n,measured=v.P_total,total=pred,error=pred-v.P_total)
            close(fit['metrics']['mae_total_w'],part.error.abs().mean(),'fold MAE')
            parts.append(part)
        pooled=pd.concat(parts,ignore_index=True)
        need(len(pooled)==pooled.run_key.nunique()==341 and set(pooled.run_key)==set(train.run_key),'pooled keys')
        pooled.to_parquet(OUT/f'{cid}_recomputed.parquet',index=False)
        err=pooled.error
        m=dict(mae_total_w=float(err.abs().mean()),rmse_total_w=float(np.sqrt((err**2).mean())),
               mae_model_equal_w=float(err.abs().groupby(pooled.diag_model_id).mean().mean()),bias_total_w=float(err.mean()))
        for k,v in m.items():
            close(saved.at[cid,k],v,cid+' '+k)
        need(json.loads(saved.at[cid,'hyperparameters_json'])==hp,'candidate order')
        records.append(dict(candidate_id=cid,**m,abs_bias_total_w=abs(m['bias_total_w']),n_rows=len(err)))
    order=['mae_total_w','rmse_total_w','mae_model_equal_w','abs_bias_total_w','candidate_id']
    records.sort(key=lambda r:tuple(r[k] for k in order))
    ranked=pd.read_csv(HERE/'model/ranking.csv')
    need(ranked.candidate_id.tolist()==[r['candidate_id'] for r in records] and
         ranked['rank'].tolist()==list(range(1,9)), 'incorrect candidate ranking')
    winner=records[0]['candidate_id']
    chosen=read(MODEL/'selected_parameters.json')
    reason=next(k for k in order if records[0][k]!=records[1][k])
    need(saved.index[saved.selected].tolist()==[winner] and chosen['candidate_id']==winner and
         chosen['hyperparameters']==pool[int(winner[1:])] and chosen==manifest['selected_parameters']
         and chosen['tie_break_reason']==('absolute_signed_bias' if reason=='abs_bias_total_w' else reason),'CV winner')
    pd.DataFrame(records).assign(rank=range(1,9)).to_csv(OUT/'ranking.csv',index=False)
    return winner,definition,receipt


def original(auth,level):
    _,_,final,receipts,candidates=auth
    c=one(candidates,'level',level)
    link=one(final['bindings'],'role','Candidate_'+level)
    fit=one(final['fits'],'fit_id',link['fit_id'])
    signature={k:c[k] for k in SIG}
    need(all(signature[k]==fit[k] for k in SIG) and link['source_experiment_id']==c['experiment_id']
         and fit['fit_id']=='F_'+canonical(signature)[:24],'original signature')
    audit=one(receipts['results'],'fit_id',fit['fit_id'])['audit']
    need(audit['status']=='PASS','original final audit')
    folder=ROOT/fit['relative_dir']
    receipt=read(folder/'completion_receipt.json',audit['completion_sha256'])
    return fit,receipt


def load(auth, definition, receipt, pin):
    folder=ROOT/definition['relative_dir']
    root=folder/'full_fit'
    sub_digest=receipt['files']['full_fit/completion_receipt.json']
    sub=read(root/'completion_receipt.json',sub_digest)
    for name,digest in sub['files'].items():
        need(digest==receipt['files']['full_fit/'+name],'receipt mismatch '+name)
    manifest=read(root/'training_manifest.json',sub['files']['training_manifest.json'])
    schema=read(root/'model_schema.json',sub['files']['model_schema.json'])
    stats=read(root/'preprocessing_fit.json',sub['files']['preprocessing_fit.json'])
    model_digest=sub['files']['model_pipeline.joblib']
    level=definition['level']
    spec=auth[0]['levels'][level]
    X=source_X(auth,'development',level)
    keys=sorted(X.run_key)
    need(manifest['definition']==definition and manifest['saved_pipeline_sha256']==model_digest
         and not manifest['confirmatory_labels_used'] and manifest['training_run_keys']==keys
         and manifest['training_models']==sorted(X.diag_model_id.unique())
         and manifest['training_run_keys_sha256']==canonical(keys) and schema['feature_spec']==spec
         and schema['metadata_columns']==ID and manifest['actual_training_X_sha256']==frame_hash(X),'fit identity')
    verify_stats(stats,X,spec)
    if pin is not None:
        need(pin['fit_id']==definition['fit_id'] and pin['sha256']==model_digest
             and pin['target']==definition['target_strategy'] and pin['algorithm']==definition['algorithm']
             and pin['source']==definition['source_experiment_id'] and pin['support']==definition['support_id']
             and pin['contract_sha256']==PINS['02_feature_engineering/feature_contract.json']
             and pin['relative_dir']==definition['relative_dir'] and pin['receipt_sha256']==sub_digest,'new binding')
    if definition['fit_id']==FIT:
        need(model_digest==PIPE_SHA and manifest['selected_parameters']==read(folder/'selected_parameters.json')
             and manifest['fingerprint']==canonical([receipt['fingerprint'],'full-development-fit',manifest['selected_parameters']]),
             'new freeze')
    # Deserialization is last. None of the predictor or build functions are consulted.
    pipeline=joblib.load(io.BytesIO(verified(root/'model_pipeline.joblib',model_digest)))
    select,transform,model=(pipeline.named_steps[k] for k in ('select','preprocess','regressor'))
    need(select.training_X_sha256_==frame_hash(X) and select.training_run_keys_==keys and
         select.columns==spec['columns'] and list(transform.feature_names_in_)==spec['columns'],'serialized fit state')
    numeric=transform.named_transformers_['numeric'].named_steps['impute']
    categorical=transform.named_transformers_['categorical'].named_steps
    close(numeric.statistics_,stats['numeric_statistics'],'serialized medians')
    need(numeric.strategy=='median' and numeric.add_indicator and numeric.indicator_.features_.tolist()==stats['numeric_missing_indicator_columns']
         and categorical['impute'].strategy=='most_frequent'
         and list(map(str,categorical['impute'].statistics_))==stats['categorical_imputation_statistics']
         and categorical['onehot'].handle_unknown=='ignore'
         and [v.tolist() for v in categorical['onehot'].categories_]==stats['category_vocabulary'],'serialized imputation')
    if definition['algorithm']=='RandomForest':
        controls=read('00_protocol/estimator_controls.json')
        parameters=manifest['selected_parameters']['hyperparameters']
        expected=dict(**parameters,**controls['RandomForest'],random_state=controls['random_seed'])
        need(isinstance(model,RandomForestRegressor) and model.criterion=='absolute_error' and model.n_jobs==1
             and model.random_state==20261015 and len(model.estimators_)==parameters['n_estimators']
             and all(model.get_params()[k]==v for k,v in expected.items()),'RF controls')
    return pipeline,model_digest


def direct(pipeline, X, spec):
    frame=X[spec['columns']]
    s=pipeline.named_steps
    selected=s['select'].transform(frame)
    pd.testing.assert_frame_equal(selected,frame,check_exact=True)
    transformed=np.asarray(s['preprocess'].transform(selected),dtype=np.float64)
    native=np.asarray(s['regressor'].predict(transformed),dtype=float)
    need(np.isfinite(transformed).all() and np.isfinite(native).all() and
         native.shape==(len(X),),'direct nonfinite or wrong shape')
    return transformed,native


def check_leaf_labels(pipeline,train,spec):
    # Absolute-error trees store a weighted median. Re-create bootstrap multiplicities
    # and verify every terminal node against measured total W / GPU count.
    model=pipeline.named_steps['regressor']
    z,_=direct(pipeline,train,spec)
    y=(train.P_total/train[N]).to_numpy()
    reports=[]
    for i,(tree,draw) in enumerate(zip(model.estimators_,model.estimators_samples_,strict=True)):
        leaves=tree.apply(z[draw])
        pos=np.lexsort((y[draw],leaves))
        ids,start,size=np.unique(leaves[pos],return_index=True,return_counts=True)
        need(tree.tree_.n_leaves==len(ids) and np.array_equal(tree.tree_.weighted_n_node_samples[ids],size),
             'unexplained bootstrap multiplicities')
        sorted_labels=y[draw[pos]]
        low=sorted_labels[start+(size-1)//2]
        high=sorted_labels[start+size//2]
        actual=tree.tree_.value[ids,0,0]
        delta=float(np.maximum.reduce([low-actual,actual-high,np.zeros_like(low)]).max())
        need(np.isfinite(actual).all() and delta <= 1e-10, 'G labels not a median of bootstrap observations')
        reports.append(dict(tree=i,bootstrap_count=len(draw),leaves=len(ids),
                            max_median_interval_violation=delta,
                            midpoint_max_abs_diff=float(np.max(abs(actual-(low+high)/2)))))
    r=pd.DataFrame(reports)
    r.to_csv(OUT/'rf_bootstrap_leaf_audit.csv',index=False)
    return dict(trees=len(r),leaves=int(r.leaves.sum()),max_interval_violation=float(r.max_median_interval_violation.max()),
                max_midpoint_diff=float(r.midpoint_max_abs_diff.max()))


def evaluate_version(auth,version,level,definition,loaded):
    pipe,digest=loaded
    target=definition['target_strategy']
    X=source_X(auth,'confirmatory',level)
    need(len(X)==LEVELS[level] and (level!='L3' or X.diag_model_id.nunique()==5),'confirmatory rows/models')
    z,native=direct(pipe,X,auth[0]['levels'][level])
    total=native*X[N].to_numpy() if target==G else native.copy()
    need((target==G or (version=='old' and level=='L3' and target=='T-total'))
         and np.isfinite(total).all(),'invalid direct target')
    result=X[ID+[N]].assign(version=version,level=level,fit_id=definition['fit_id'],target=target,
                            sha256=digest,native=native,total_w=total)
    directory=OUT/version
    directory.mkdir(exist_ok=True)
    result.to_parquet(directory/(level+'.parquet'),index=False)
    np.save(directory/(level+'.npy'),z,allow_pickle=False)


def archived(auth,level):
    authority=read('00_protocol/confirmatory_stage_freeze.json')
    receipt=read('08_confirmatory/predictions_frozen_receipt.json')
    need(receipt['status']=='PASS' and not receipt['actual_y_read'] and
         receipt['all_predictions_frozen_before_any_outcome_evaluation'] and
         receipt['all_final_fits_receipt_sha256']==PINS['07_final_fit/all_final_fits_receipt.json'] and
         receipt['confirmatory_stage_sha256']==authority['content_sha256']==canonical(
             {k:v for k,v in authority.items() if k!='content_sha256'}),'archive authority')
    role='Candidate_'+level
    record=one(receipt['records'],'role',role)
    req=one(authority['requests'],'role',role)
    path=ROOT/f'08_confirmatory/predictions/{role}.parquet'
    need(record['fit_id']==one(auth[2]['bindings'],'role',role)['fit_id'] and
         record['n_rows']==LEVELS[level] and ROOT/req['relative_path']==path and
         all(record[k]==v for k,v in req.items()),'archive binding')
    check=read(path.with_suffix('.receipt.json'),record['checkpoint_sha256'])
    meta=read(f'01_data/04_model_inputs/confirmatory/{level}/data_manifest.json')
    definition,original_receipt=original(auth,level)
    expected=canonical(dict(authority=authority['content_sha256'],request=req,x_sha256=meta['x_sha256'],
                            model_sha256=original_receipt['files']['full_fit/model_pipeline.joblib']))
    need(not check['actual_y_read'] and check['prediction_sha256']==record['prediction_sha256']
         and check['fingerprint']==expected,'archive checkpoint')
    frame=pd.read_parquet(io.BytesIO(verified(path,check['prediction_sha256']))).sort_values('run_key').reset_index(drop=True)
    need(frame.run_key.is_unique and (frame.fit_id==definition['fit_id']).all() and
         (frame.target_strategy==definition['target_strategy']).all() and (frame.role==role).all(),'archive identity')
    return frame


def compare(auth,version,level,seal):
    key=version+'/'+level
    d=pd.read_parquet(OUT/(key+'.parquet'))
    z=np.load(OUT/(key+'.npy'),allow_pickle=False)
    def get(suffix):
        return io.BytesIO(verified(REPLAY/(key+suffix),seal['files'][key+suffix]))
    event=json.load(get('.json'))
    trace=event['trace']
    need(event['version']==version and event['level']==level and event['rows']==len(d)
         and event['sha256']==d.sha256.iloc[0] and event['fit_id']==d.fit_id.iloc[0]
         and event['target']==d.target.iloc[0] and not trace['fit_calls'] and not trace['denied_reads']
         and trace['pipeline_predict_calls']==trace['regressor_predict_calls']==1,'actual process trace')
    got=pd.read_parquet(get('.parquet'))
    rz=np.load(get('.npy'),allow_pickle=False)
    need(len(got)==len(d) and got.run_key.is_unique and len(rz)==len(d),'actual key coverage')
    idx=got.run_key.to_numpy().argsort()
    got=got.iloc[idx].reset_index(drop=True)
    rz=rz[idx]
    pd.testing.assert_frame_equal(got[ID+[N,'level','fit_id','target','sha256']],
                                  d[ID+[N,'level','fit_id','target','sha256']],check_exact=True,check_dtype=False)
    need(np.array_equal(got.physically_positive,got.native>0),'physical flag')
    d['actual_native'],d['actual_total_w']=got.native,got.total_w
    d['native_abs_diff']=(d.native-got.native).abs()
    d['total_abs_diff']=(d.total_w-got.total_w).abs()
    d['transform_max_abs_diff']=np.abs(z-rz).max(axis=1)
    archive=not(version=='new' and level=='L3')
    an=at=None
    if archive:
        a=archived(auth,level)
        pd.testing.assert_frame_equal(a[ID],d[ID],check_dtype=False)
        close(a.num_gpus,d[N],'archive N')
        d['archived_native'],d['archived_total_w']=a.y_pred_native_target,a.y_pred_total
        d['archive_native_abs_diff']=(d.archived_native-got.native).abs()
        d['archive_total_abs_diff']=(d.archived_total_w-got.total_w).abs()
    d.to_parquet(OUT/(key+'_comparison.parquet'),index=False)
    if archive:
        an=close(got.native,d.archived_native,'archive native')
        at=close(got.total_w,d.archived_total_w,'archive total')
        close(d.native,d.archived_native,'direct/archive native')
        close(d.total_w,d.archived_total_w,'direct/archive total')
    return dict(version=version,level=level,n_rows=len(d),fit_id=d.fit_id.iloc[0],sha256=d.sha256.iloc[0],
                native_max_abs_diff=close(got.native,d.native,'native'),
                total_max_abs_diff=close(got.total_w,d.total_w,'total'),
                transform_max_abs_diff=close(rz,z,'transform'),archive_native_max_abs_diff=an,
                archive_total_max_abs_diff=at)


def main(dev_only=False):
    OUT.mkdir(parents=True,exist_ok=True)
    scope='development_status.json' if dev_only else 'status.json'
    status=dict(status='RUNNING',scope='development' if dev_only else 'full',failures={},levels=[],
                rtol=1e-12,atol=1e-10,new_fit_count=0)
    save(scope,status)
    try:
        auth=authority()
        pins=read(HERE/'pins.json')
        g_model=None
        try:
            train=labels(auth)
            winner,definition,receipt=cv(auth,train)
            g_model=load(auth,definition,receipt,pins['L3'])
            check=check_leaf_labels(g_model[0],train,auth[0]['levels']['L3'])
            status.update(selected_candidate_id=winner,folds=3,candidate_count=8,
                          n_validation_fits_checked=24,n_training_rows=len(train),
                          native_training_labels_sha256=sha((train.P_total/train[N]).to_numpy('<f8').tobytes()),
                          rf_leaf_audit=check,model_sha256=g_model[1])
        except Exception as exc:
            status['failures']['L3-G development']=str(exc)
            if dev_only:
                raise
        if not dev_only:
            ready=[]
            # Persist all independent rows and actual transformed matrices first.
            for level in LEVELS:
                for version in ('old','new'):
                    try:
                        if version=='new' and level=='L3':
                            need(g_model is not None,'L3-G development audit failed')
                            model=g_model
                            fit=definition
                        else:
                            fit,old_receipt=original(auth,level)
                            model=load(auth,fit,old_receipt,pins[level] if version=='new' else None)
                        evaluate_version(auth,version,level,fit,model)
                        ready.append((version,level))
                    except Exception as exc:
                        status['failures'][version+'/'+level+' direct']=str(exc)
            status['direct_before_comparison']={
                f'{v}/{l}.{ext}':sha((OUT/v/(l+'.'+ext)).read_bytes())
                for v,l in ready for ext in ('parquet','npy')}
            save(scope,status)
            seal=read(REPLAY/'seal.json')
            need(not seal['labels_read'] and seal['rows']=={'old':596,'new':596}
                 and seal['fit_freeze_sha256']==sha((HERE/'model/freeze.json').read_bytes()),
                 'replay authority and counts')
            for name,digest in seal['code'].items():
                verified(HERE/name,digest)
            for version,level in ready:
                try:
                    status['levels'].append(compare(auth,version,level,seal))
                except Exception as exc:
                    status['failures'][version+'/'+level+' comparison']=str(exc)
            def count(v,levels):
                return sum(row['n_rows'] for row in status['levels']
                           if row['version']==v and row['level'] in levels)
            status.update(old_rows=count('old',LEVELS),new_rows=count('new',LEVELS),
                          unchanged_rows=count('new',set(LEVELS)-{'L3'}),l3_g_rows=count('new',{'L3'}))
            need(not status['failures'],str(status['failures']))
            need([status[k] for k in ('old_rows','new_rows','unchanged_rows','l3_g_rows')]==[596,596,489,107],
                 'incomplete comparison')
        status['files']={p.relative_to(OUT).as_posix():sha(p.read_bytes()) for p in sorted(OUT.rglob('*'))
                         if p.is_file() and p.suffix in ('.csv','.parquet','.npy')
                         and (not dev_only or p.parent==OUT)}
        status['status']='PASS'
        save(scope,status)
        print('Independent PASS',status['scope'],status['selected_candidate_id'],status['rf_leaf_audit'],
              status.get('old_rows'),status.get('new_rows'),flush=True)
    except Exception as exc:
        status.update(status='FAIL',reason=str(exc))
        save(scope,status)
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development-only',action='store_true')
    with threadpool_limits(limits=1):
        main(parser.parse_args().development_only)
