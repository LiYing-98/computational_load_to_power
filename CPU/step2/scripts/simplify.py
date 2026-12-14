"""CPU step 2 / E. Freeze groups without labels, condition on recorded scope, then score."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / '01_data'
B = ROOT / '02_state_power'
C = ROOT / '03_mean_power_association'
D = ROOT / '04_temporal_analysis'
E = ROOT / '05_simplification'
P = ROOT / '00_protocol'
SPL = E / 'splits'
PAR = E / 'parameters'
REPORT = ROOT / 'reports/task_E_simplification.md'
SEED = 20261214
CUTS = {'absolute_W': (5, 10, 20, 50), 'relative': (.01, .02, .05, .10), 'delta': (.01, .02, .03, .05)}
TERMS = {'M0': (), 'M0_cpu': (), 'B_group': (), 'M2': ('lambda_config',),
         'M3': ('gpu_W',), 'M3_group': ('gpu_W',), 'M3_adjusted': ('lambda_config','gpu_W')}
CONTROL = {'M3':'M0','B_group':'M0','M2':'B_group','M3_group':'B_group','M3_adjusted':'M2'}
MODES = {'rate':'steady_candidate','finite':'inference_active','offline':'inference_active'}
LABELS = {'proxy_only','verified_partial_cpu','verified_full_cpu'}
NO_LABEL = {'cpu_W','target_W','error_W','abs_error_W','ape','delta','true_W','cpu_J'}
NA = float('nan')


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def stamp():
    return datetime.now(timezone.utc).isoformat()


def plain(x):
    if isinstance(x, dict):
        return {k:plain(v) for k,v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    if isinstance(x,np.generic):
        return plain(x.item())
    if isinstance(x,float) and not math.isfinite(x):
        return None
    return x


def save(path, content):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(plain(content),ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')


def seal(path, content):
    content=plain(content)
    if path.is_file():
        old=read(path)
        require({k:v for k,v in old.items() if k!='frozen_utc'} == content, f'{path.name} differs from frozen record')
    else:
        save(path,dict(**content,frozen_utc=stamp()))


def publish(frame,path,lock=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.suffix=='.parquet':
        data=frame.to_parquet(index=False,engine='pyarrow')
    else:
        data=frame.to_csv(index=False,lineterminator='\n').encode('utf-8-sig')
    if lock and path.exists():
        require(path.read_bytes()==data, f'{path.name} differs from frozen record')
    else:
        path.write_bytes(data)


def clustered_weight(keys):
    keys=pd.Series(keys).reset_index(drop=True)
    require(not keys.isna().any() and len(keys)>0, 'Empty group identity')
    raw=1/keys.groupby(keys,sort=False).transform('size').to_numpy(float)
    return raw/raw.sum()


def weights(d,weighting):
    if weighting=='run':
        return np.full(len(d),1/len(d))
    require(weighting=='session','Unknown weighting')
    return clustered_weight(d.session_id)


def quantile(values,w,p):
    values=np.asarray(values,float)
    w=np.asarray(w,float)
    require(0<=p<=1 and len(values)==len(w) and len(w)>0 and np.isfinite(values).all()
            and np.isfinite(w).all() and (w>=0).all() and w.sum()>0,'Invalid weighted quantile')
    ix=np.argsort(values,kind='stable')
    return float(values[ix[np.searchsorted(np.cumsum(w[ix]),max(0,p-1e-13)*w.sum())]])


def normalization(cpu,metric,*,label,reference=None,idle=None,compatible=False,sockets_confirmed=False):
    """Reference keys must be checked independently before compatible may be True."""
    if metric=='alpha_TDP' and (label!='verified_full_cpu' or not sockets_confirmed):
        return NA,NA,NA,'package_identity_or_coverage_unconfirmed'
    if not compatible:
        return NA,NA,NA,'no_compatible_reference'
    if reference is None or not np.isfinite(reference) or reference<=0:
        return NA,NA,NA,'invalid_reference'
    if not np.isfinite(cpu) or cpu<0:
        return NA,NA,NA,'invalid_measurement'
    numerator, denominator=cpu,reference
    if metric in ('beta_system','beta_loaded'):
        if idle is None or not np.isfinite(idle) or idle<0:
            return NA,NA,NA,'invalid_idle_reference'
        numerator-=idle
        denominator-=idle
        if denominator<=max(1.,.01*abs(reference)):
            return NA,numerator,denominator,'small_or_nonpositive_reference_span'
    elif metric not in ('alpha_TDP','alpha_stress'):
        raise ValueError(metric)
    return numerator/denominator,numerator,denominator,'computed'


def validate_split(train,test,unit):
    require(len(train)>0 and len(test)>0,'Empty training or holdout')
    for field in ('run_id',unit, *(['window_id'] if 'window_id' in train else [])):
        require(not set(train[field]).intersection(test[field]),f'{field} overlaps')
    if unit in ('cluster_id','session_id'):
        require(not set(train.session_id).intersection(test.session_id),'Session overlap')
    if unit=='cluster_id':
        left=set(train.host_id.dropna())-{'unknown','unresolved',''}
        right=set(test.host_id.dropna())-{'unknown','unresolved',''}
        require(not left.intersection(right),'Host overlap')


def train_model(d,candidate):
    """Session-equal L1 in the training fold only. No clipping or automatic fallback."""
    terms=TERMS[candidate]
    require(d.run_id.is_unique,'One row per run required for this fit')
    params=dict(candidate=candidate,terms=terms,n_train=len(d),n_train_sessions=d.session_id.nunique(),
                train_runs_sha256=hashlib.sha256('\n'.join(sorted(d.run_id)).encode()).hexdigest(),
                trained_with_GPU='gpu_W' in terms,fit_status='unsupported_no_training_rows')
    if len(d)==0:
        return params
    for f in ('family','label_status','hardware_key'):
        require(d[f].nunique(dropna=False)==1,'Scope mismatch: '+f)
        params[f]=d[f].iloc[0]
    y=d.cpu_W.to_numpy(float)
    require(np.isfinite(y).all() and np.min(y)>=0,'Bad training target')
    w=weights(d,'session')
    if not terms:
        return dict(params,fit_status='fit',intercept_W=quantile(y,w,.5),slopes={})
    min_rows=6 if len(terms)==2 else 4
    if len(d)<min_rows:
        return dict(params,fit_status='unsupported_training_rows')
    if 'lambda_config' in terms and np.ptp(y)<max(1.,.01*np.median(y)):
        return dict(params,fit_status='unsupported_small_training_response')
    X=d[list(terms)].to_numpy(float)
    require(np.isfinite(X).all() and (X>=0).all(),'Bad training input')
    ranges={}
    for i,t in enumerate(terms):
        x=X[:,i]
        levels=np.unique(x)
        if len(levels)<3 or (t=='gpu_W' and np.ptp(x)<max(1.,.01*np.median(x))):
            return dict(params,fit_status='unsupported_training_span')
        ranges[t]=dict(low=levels.min(),high=levels.max(),n_levels=len(levels),levels=levels.tolist())
    center=X.mean(axis=0)
    scale=np.ptp(X,axis=0)
    z=np.column_stack([np.ones(len(X)),(X-center)/scale])
    if np.linalg.cond(z)>1e6:
        return dict(params,fit_status='unsupported_ill_conditioned')
    # Weighted absolute loss on every observed training row.
    neg=-sparse.eye(len(y),format='csr')
    A= sparse.bmat([[sparse.csr_matrix(z),neg],[sparse.csr_matrix(-z),neg]],format='csr')
    k=z.shape[1]
    fit=linprog(np.r_[np.zeros(k),w], A_ub=A,b_ub=np.r_[y,-y],bounds=[(None,None)]*k+[(0,None)]*len(y),
                method='highs')
    require(fit.success, 'L1 optimizer failed')
    slopes=fit.x[1:k]/scale
    b=fit.x[0]-center@slopes
    return dict(params,fit_status='fit',intercept_W=float(b),slopes=dict(zip(terms,slopes)),ranges=ranges)


def predict(params,row):
    require(not NO_LABEL.intersection(row), 'Holdout target or error in input')
    out=dict(prediction_W=NA,support_status=params['fit_status'],nearest_lambda_req_s=NA,nearest_gpu_W=NA,
             lambda_status='unused',gpu_status='unused',sparse_train=params['n_train_sessions']<2,
             negative_prediction=False)
    if params['fit_status']!='fit':
        return out
    for k in ('hardware_key','family','label_status','state','context_key'):
        if k in params and row.get(k)!=params[k]:
            return dict(out,support_status='unsupported_'+k)
    value=params['intercept_W']
    outside=False
    for term,beta in params['slopes'].items():
        value_x=row.get(term)
        if value_x is None or not np.isfinite(value_x) or value_x<0:
            return dict(out,support_status='unsupported_'+term)
        r=params['ranges'][term]
        distance=np.min(np.abs(np.asarray(r['levels'])-value_x))
        ext=value_x<r['low'] or value_x>r['high']
        outside|=ext
        key='gpu' if term=='gpu_W' else 'lambda'
        out[key+'_status']='extrapolation' if ext else ('observed' if distance==0 else 'interpolation')
        out['nearest_gpu_W' if key=='gpu' else 'nearest_lambda_req_s']=float(distance)
        out['sparse_train']|=r['n_levels']<4
        value+=beta*value_x
    return dict(out,prediction_W=float(value),negative_prediction=bool(value<0),
                support_status='extrapolation' if outside else 'in_range')


def plan_roles(d):
    """Deterministic metadata-only assignment. Subsequent evaluations exclude the primary holdout."""
    require(not NO_LABEL.intersection(d.columns) and 'gpu_W' not in d,'Power in design table')
    require(d.run_id.is_unique,'Duplicate run in design')
    allroles=[]
    for family,x in d.groupby('family',sort=True):
        if family not in MODES:
            continue
        x=x.copy()
        require(x.session_id.nunique(dropna=False)==1,'Unexpected multiple sessions: review design')
        require(x.host_id.nunique(dropna=False)==1,'Unexpected multiple hosts: review design')
        x['level']=pd.to_numeric(x.batch_size if family=='offline' else x.lambda_config,errors='coerce')
        x['level']=x.level.where(np.isfinite(x.level)&x.level.ge(0))
        x['level_rank']=x.level.rank(method='dense').astype('Int64')
        x['scan_set']=x.dataset.fillna('unknown').astype(str)+'|'+x.max_output_tokens.astype('string').fillna('unknown')
        x['role']='development'
        x.loc[x.level_rank.mod(5).eq(3).fillna(False),'role']='holdout'
        x.loc[x.level.isna(),'role']='excluded_setting'
        x.loc[~np.isfinite(x.start_s)|~np.isfinite(x.end_s)|x.start_s.ge(x.end_s),'role']='missing_event_window'
        x['evaluation']='condition'
        allroles.append(x)
        dev=x[x.role=='development'].sort_values(['start_s','run_id']).copy()
        if len(dev)<2:
            continue
        later=dev.copy()
        later['evaluation']='forward'
        split_start=dev.iloc[-math.ceil(.2*len(dev))].start_s
        later.loc[later.start_s.ge(split_start),'role']='holdout'
        later.loc[later.start_s.lt(split_start)&later.end_s.gt(split_start),'role']='overlap_excluded'
        allroles.append(later)
        scans=dev.copy()
        scans['evaluation']='scan'
        last=dev.groupby('scan_set',sort=False).start_s.min().sort_values(kind='stable').index[-1]
        scans.loc[scans.scan_set.eq(last),'role']='holdout'
        allroles.append(scans)
    roles=pd.concat(allroles,ignore_index=True)
    require(not roles.duplicated(['evaluation','run_id']).any(),'Role duplication')
    for (evaluation,family),g in roles.groupby(['evaluation','family']):
        train=g[g.role=='development']
        test=g[g.role=='holdout']
        if train.empty or test.empty:
            continue
        unit={'condition':'level','forward':'run_id','scan':'scan_set'}[evaluation]
        validate_split(train,test,unit)
        if evaluation=='forward':
            require(train.end_s.max()<=test.start_s.min(),'Future data in chronological fit')
        else:
            require(not set(train.config_id).intersection(test.config_id), 'Repeated condition crosses split')
        if evaluation=='scan':
            require(not set(train.scan_group_id).intersection(test.scan_group_id),'Incomplete scan holdout')
        if evaluation!='condition':
            require(not set(g.run_id).intersection(
                roles.loc[(roles.evaluation=='condition')&(roles.role=='holdout'),'run_id']),'Primary holdout leakage')
    return roles.sort_values(['family','evaluation','start_s','run_id']).reset_index(drop=True)


def load_design():
    columns=['run_id','session_id','host_id','family','scan_group_id','config_id','start_s','end_s','dataset',
             'lambda_config','batch_size','max_output_tokens','window_id','primary_identified']
    d=pd.read_csv(A/'design.csv',usecols=columns,dtype={k:'string' for k in columns[:6]})
    d=d[d.family.isin(MODES)].copy()
    for col in ['start_s','end_s','lambda_config','batch_size']:
        d[col]=pd.to_numeric(d[col],errors='coerce').astype(float)
    require(d.primary_identified.eq(np.isfinite(d.start_s)&np.isfinite(d.end_s)&d.end_s.gt(d.start_s)).all(),
            'Primary window and event status mismatch')
    return d


def candidates(family):
    return ['M0','M3','B_group','M3_group']+([] if family=='offline' else ['M2','M3_adjusted'])


def lock_inputs():
    return [P/'model_protocol.json',P/'feature_contract.json',E/'candidate_registry.json',
            A/'design.csv',SPL/'assignment.csv',SPL/'assignment.parquet',SPL/'design_counts.csv']


def register():
    d=load_design()
    roles=plan_roles(d)
    publish(roles,SPL/'assignment.csv',True)
    publish(roles,SPL/'assignment.parquet',True)
    totals=roles.groupby(['evaluation','family','role'],as_index=False).agg(
        n_runs=('run_id','size'),n_sessions=('session_id','nunique'),n_scan_groups=('scan_group_id','nunique'),
        n_scan_sets=('scan_set','nunique'),n_settings=('level','nunique'),n_conditions=('config_id','nunique'))
    publish(totals,SPL/'design_counts.csv',True)
    seal(E/'candidate_registry.json',dict(
        definitions=read(P/'model_protocol.json')['candidates'],
        planned={f:candidates(f) for f in MODES},
        M0_cpu='Auxiliary constant on all authorized CPU rows only when pairing reduces coverage.',
        M1='not_applicable: only one primary protocol window per family and no independently paired state anchors.',
        M4='not_applicable: only record minimum information requirements after checking failures.',
        primary_windows=MODES,feature_contract_sha256=sha(P/'feature_contract.json'),
        support='Only recorded conditions within the session; scan-held-out deployment-conditioned fits unsupported.',
        contrasts=CONTROL,
        pair_design='B_group vs M0 estimates the change in scope of calibration. All slope increments have identical training sets to their control.',
        policy='No holdout ranking or engineering approval. No GPU predictor. No alternate post-hoc tuning.'))
    seal(E/'candidate_lock.json',dict(status='registered_before_power_labels',
                sha256={p.relative_to(ROOT).as_posix():sha(p) for p in lock_inputs()}))
    print(totals.to_string(index=False))


def check_lock():
    lock=read(E/'candidate_lock.json')
    for p in lock_inputs():
        require(sha(p)==lock['sha256'][p.relative_to(ROOT).as_posix()],'Locked dependency changed: '+p.name)
    return lock


def assignments():
    check_lock()
    return pd.read_parquet(SPL/'assignment.parquet')


def selected_rows():
    """Obtain only window identity, gate decisions, and authorized GPU inputs. No CPU-label columns."""
    d=assignments()
    for path in [A/'measurement_gate.json',A/'cohort_manifest.json']:
        require(path.stat().st_size>0,'Missing data gate')
    cols=['run_id','window_id','family','session_id','window_type','is_primary','label_status',
          'eligible_cpu','eligible_pair','gpu_W','delta_allowed']
    p=pd.read_parquet(A/'window_power.parquet',columns=cols)
    p=p[p.is_primary & p.family.isin(MODES)].copy()
    require(p.run_id.is_unique and p.window_id.is_unique,'Duplicate primary run or window')
    require(set(p.run_id).issubset(d.run_id),'Primary window unknown to frozen design')
    p['hardware_key']='Kestrel_recorded_platform'
    p['context_key']=d.loc[d.evaluation=='condition'].set_index('run_id').scan_group_id.reindex(p.run_id).to_numpy()
    p['state']=p.window_type
    r=d.merge(p,on=['run_id','window_id','family','session_id'],how='left',validate='many_to_one')
    require(r.loc[r.primary_identified,'window_type'].notna().all(),'Frozen primary window missing from audit')
    gate=pd.read_parquet(A/'run_master.parquet',columns=['run_id','eligible_E'])
    require(gate.run_id.is_unique,'E authorization is not one-to-one')
    r['admitted']=r.run_id.map(gate.set_index('run_id').eligible_E).eq(True)&r.eligible_cpu.eq(True)&r.label_status.isin(LABELS)&r.state.eq(r.family.map(MODES))
    r['paired']=r.admitted&r.eligible_pair.eq(True)
    require(r.paired.eq(r.admitted).all(),'Separate CPU-only scope requires independent own-time labels')
    require((np.isfinite(r.loc[r.paired,'gpu_W'])&r.loc[r.paired,'gpu_W'].ge(0)).all(),'Pair with invalid G')
    r.loc[~r.paired,'gpu_W']=NA
    r['delta_allowed']=r.delta_allowed.eq(True)&r.paired
    r['scope_reason']=np.select(
        [r.role.isin(['missing_event_window','excluded_setting','overlap_excluded']),
         r.window_id.isna(),~r.admitted,~r.paired],
        [r.role,'missing_primary','gate_not_passed','CPU_only'],default='paired')
    return r


def training_labels(ids):
    if not ids:
        return {}
    p=pd.read_parquet(A/'window_power.parquet',columns=['window_id','cpu_W'],filters=[('window_id','in',ids)])
    require(len(p)==len(ids) and p.window_id.is_unique and set(ids)==set(p.window_id),'Window label identity mismatch')
    require((np.isfinite(p.cpu_W)&p.cpu_W.ge(0)).all(),'Invalid authorized label')
    return p.set_index('window_id').cpu_W.to_dict()


def digest_map(paths):
    return {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(paths)}


def estimate_fold(train,test,*,include_cpu=False):
    """Fit only on training labels and make predictions on an independent metadata projection."""
    require(not NO_LABEL.intersection(test.columns),'Target passed to held-out prediction')
    require(test.family.nunique()==test.evaluation.nunique()==1,'Fold scope')
    mode=test.family.iloc[0]
    scope=test.evaluation.iloc[0]
    validate_split(train,test,{'condition':'level','scan':'scan_set','forward':'run_id'}[scope])
    outputs=[]
    details=[]
    members=[]
    for candidate in candidates(mode)+(['M0_cpu'] if include_cpu else []):
        block=candidate not in ('M0','M0_cpu','M3')
        fields=['hardware_key','family','state','label_status']+(['context_key'] if block else [])
        available='admitted' if candidate=='M0_cpu' else 'paired'
        pool=train[train[available]].copy()
        held=test[test[available]].copy()
        for target_key,part in held.groupby(fields,observed=True,dropna=False,sort=True):
            key=dict(zip(fields,target_key))
            fit_id=f"{scope}.{mode}.{candidate}.{len(details):03d}"
            subset=pool.copy()
            for f,v in key.items():
                subset=subset[subset[f].eq(v)]
            params=train_model(subset,candidate)
            params.update(**key,fit_id=fit_id,evaluation=scope,n_eval=len(part),input_class='measured_GPU' if params['trained_with_GPU'] else 'conditional_baseline')
            if subset.empty:
                params['fit_status']='unsupported_unseen_scan' if block else 'unsupported_unseen_scope'
            details.append(params)
            for rid in subset.run_id:
                members.append(dict(fit_id=fit_id,run_id=rid))
            basecols=['evaluation','family','run_id','window_id','session_id','host_id','hardware_key','label_status',
                      'state','context_key','scan_group_id','config_id','level','lambda_config','gpu_W','delta_allowed',
                      'dataset','batch_size','max_output_tokens','start_s','end_s']
            use=part[basecols].copy()
            use['candidate']=candidate
            use['fit_id']=fit_id
            use['used_measured_gpu']=params['trained_with_GPU']
            use['repeated_condition_in_training']=use.config_id.isin(set(pool.config_id))
            use['new_scan']=~use.scan_group_id.isin(set(pool.scan_group_id))
            use['real_holdout']=True
            use['independent_session']=False
            outputs.append(pd.concat([use.reset_index(drop=True),pd.DataFrame(
                [predict(params,row) for row in use.to_dict('records')])],axis=1))
    return outputs,details,members


def forecast():
    r=selected_rows()
    publish(r.drop(columns='gpu_W'),SPL/'qualification.csv',True)
    primary=r[(r.evaluation=='condition')&(r.role=='development')&r.admitted].copy()
    require(not primary.empty,'No legal development rows')
    labels=training_labels(primary.window_id.tolist())
    primary['cpu_W']=primary.window_id.map(labels)
    summary=primary.groupby(['family','state','label_status','session_id','scan_group_id'],as_index=False).agg(
        n_runs=('run_id','size'),n_conditions=('config_id','nunique'),training_median_W=('cpu_W','median'),
        training_mean_W=('cpu_W','mean'),training_min_W=('cpu_W','min'),training_max_W=('cpu_W','max'))
    publish(summary,E/'development_only.csv',True)
    frozen=[]
    parameters=[]
    members=[]
    for (ev,fam),part in r[r.admitted].groupby(['evaluation','family']):
        train=part[part.role=='development'].copy()
        held=part[part.role=='holdout'].copy()
        if train.empty or held.empty:
            continue
        require(set(train.window_id).issubset(labels),'Primary holdout labels would enter training')
        train['cpu_W']=train.window_id.map(labels)
        out,params,links=estimate_fold(train,held,include_cpu=not part.paired.all())
        frozen.extend(out)
        parameters.extend(params)
        members.extend(links)
    require(len(frozen)>0,'No legal held-out prediction rows')
    z=pd.concat(frozen,ignore_index=True)
    require(not NO_LABEL.intersection(z.columns) and not z.duplicated(['evaluation','candidate','run_id']).any(),'Frozen table integrity')
    frozen_file=E/'holdout_predictions_frozen.parquet'
    publish(z,frozen_file,True)
    path=PAR/'training_parameters.json'
    seal(path,{'models':parameters})
    publish(pd.DataFrame(members),SPL/'training_membership.csv',True)
    files=[path,frozen_file,E/'development_only.csv',E/'candidate_lock.json',SPL/'qualification.csv',
           SPL/'training_membership.csv',A/'window_power.parquet',A/'run_master.parquet',A/'measurement_gate.json',A/'cohort_manifest.json']
    seal(E/'prediction_receipt.json',dict(sha256=digest_map(files),n_rows=len(z),n_fits=len(parameters),
         n_supported=int(z.prediction_W.notna().sum()),target_included=False,primary_training_windows=len(primary),
         earliest_registration=check_lock()['frozen_utc'],scope='same session conditional evaluation only'))
    print(z.groupby(['evaluation','family','candidate']).prediction_W.agg(['size','count']).to_string())


def verify_predictions():
    lock=check_lock()
    pre=read(E/'prediction_receipt.json')
    require(pre['frozen_utc']>=lock['frozen_utc'] and not pre['target_included'],'Invalid order or prediction scope')
    for item,h in pre['sha256'].items():
        require(sha(ROOT/item)==h,'Prediction dependency changed: '+item)
    z=pd.read_parquet(E/'holdout_predictions_frozen.parquet')
    require(not NO_LABEL.intersection(z) and len(z)==pre['n_rows'],'Frozen prediction mismatch')
    return z


def score_rows(z,y):
    require(not NO_LABEL.intersection(z),'Only label-free predictions may be scored')
    part=z.copy()
    part['cpu_W']=part.window_id.map(y)
    require((np.isfinite(part.cpu_W)&part.cpu_W.ge(0)).all(),'Invalid or mismatched target')
    part['error_W']=part.prediction_W-part.cpu_W
    part['abs_error_W']=part.error_W.abs()
    part['ape']=part.abs_error_W/part.cpu_W.where(part.cpu_W.ge(1))
    den=part.cpu_W+part.gpu_W
    part['delta']=part.abs_error_W/den.where(part.delta_allowed&den.gt(0))
    return part


def valid_average(d,name,weighting):
    q=d[d[name].notna()]
    return float(weights(q,weighting)@q[name].to_numpy(float)) if len(q) else NA


def metrics(d,weighting):
    q=d[d.prediction_W.notna()]
    m=q[q.ape.notna()]
    out=dict(n_eval=len(d),n_scored=len(q),n_sessions=q.session_id.nunique(),n_hosts=q.host_id.nunique(),
             n_scans=q.scan_group_id.nunique(),n_conditions=q.config_id.nunique(),n_ape=len(m),n_delta=q.delta.notna().sum(),
             n_extrapolated=q.support_status.eq('extrapolation').sum(),n_new_scan=q.new_scan.sum(),
             n_negative=q.negative_prediction.sum(),n_sparse=q.sparse_train.sum(),
             coverage=weights(d,weighting)@d.prediction_W.notna().to_numpy(float) if len(d) else NA)
    if not len(q):
        return dict(out,status='unsupported')
    w=weights(q,weighting)
    e=q.error_W.to_numpy(float)
    a=np.abs(e)
    delta=q[q.delta.notna()]
    return dict(out,status='scored',mae_W=w@a,rmse_W=np.sqrt(w@(e**2)),bias_W=w@e,
                mdape=quantile(m.ape,weights(m,weighting),.5) if len(m) else NA,
                mape=valid_average(q,'ape',weighting),abs_p90_W=quantile(a,w,.90),
                abs_p95_W=quantile(a,w,.95),max_abs_W=a.max(),
                delta_mean=valid_average(q,'delta',weighting),
                delta_p95=quantile(delta.delta,weights(delta,weighting),.95) if len(delta) else NA)


def threshold_rows(key,d,values):
    rows=[]
    for what,column in values.items():
        valid=d[d[column].notna()]
        for threshold in CUTS[what]:
            good=valid[column].le(threshold)
            rows.append(dict(**key,metric=what,threshold=threshold,n_runs=len(d),n_valid=len(valid),
                    n_sessions=valid.session_id.nunique(),n_groups=valid.scan_group_id.nunique(),
                    n_pass=int(good.sum()),run_fraction=good.mean() if len(valid) else NA,
                    session_fraction=weights(valid,'session')@good.to_numpy(float) if len(valid) else NA,
                    status='scored' if len(valid) else 'no_valid_denominator_or_fit'))
    return rows


def evaluate(z):
    lookup=['evaluation','family','state','label_status']
    aggregate=[]
    limits=[]
    worst=[]
    slices=[]
    for names,d in z.groupby(lookup+['candidate']):
        key=dict(zip(lookup+['candidate'],names))
        for support,group in [('full',d),('in_range',d[d.support_status=='in_range']),
                              ('extrapolation',d[d.support_status=='extrapolation'])]:
            if group.empty:
                continue
            for wt in ['run','session']:
                aggregate.append(dict(**key,support=support,weighting=wt,**metrics(group,wt)))
        limits.extend(threshold_rows(dict(**key,scale='window'),d,
                                     {'absolute_W':'abs_error_W','relative':'ape','delta':'delta'}))
        for scan,g in d.groupby('scan_group_id'):
            slices.append(dict(**key,scan_group_id=scan,**metrics(g,'run')))
        for field in ['abs_error_W','ape','delta']:
            if d[field].notna().any():
                item=d.loc[d[field].idxmax()].to_dict()
                worst.append(dict(**item,criterion=field))
    publish(pd.DataFrame(aggregate),E/'evaluation_metrics.csv')
    publish(pd.DataFrame(slices),E/'per_scan_metrics.csv')
    publish(pd.DataFrame(worst),E/'failure_cases.csv')
    return limits


def paired_evaluation(z):
    mats=[]
    aggregate=[]
    dims=['evaluation','family','state','label_status']
    for keys,d in z.groupby(dims):
        for candidate,baseline in CONTROL.items():
            c=d[d.candidate==candidate]
            b=d[d.candidate==baseline]
            if not len(c):
                continue
            k=dict(zip(dims,keys),candidate=candidate,baseline=baseline)
            cols=['run_id','window_id','abs_error_W','support_status','fit_id']
            p=c.merge(b[cols],on=['run_id','window_id'],how='left',suffixes=('','_ref'),validate='one_to_one')
            require(len(c)==len(b)==len(p) and p.support_status_ref.notna().all(),'Comparison domains differ')
            p['baseline']=baseline
            p['paired_change_W']=p.abs_error_W-p.abs_error_W_ref
            p['common_in_range']=p.support_status.eq('in_range') & p.support_status_ref.eq('in_range')
            p['old_absolute_W']=p.abs_error_W_ref
            p['same_training_scope']=candidate!='B_group'
            mats.append(p[dims+['candidate','baseline','run_id','window_id','session_id','scan_group_id','fit_id','fit_id_ref',
                         'support_status','support_status_ref','common_in_range','same_training_scope',
                         'abs_error_W','old_absolute_W','paired_change_W']])
            for scope,subset in [('full',p),('common_in_range',p[p.common_in_range]),
                                 ('any_extrapolation',p[~p.common_in_range&p.paired_change_W.notna()])]:
                if scope!='full' and not len(subset):
                    continue
                g=subset[subset.paired_change_W.notna()]
                changes=g.groupby('scan_group_id').paired_change_W.mean()
                for wt in ('run','session'):
                    aggregate.append(dict(**k,weighting=wt,support=scope,n_eval=len(p),n_paired=len(g),
                     n_sessions=g.session_id.nunique(),n_scans=len(changes),n_improved_scans=(changes<0).sum(),
                     n_improved_runs=g.paired_change_W.lt(0).sum(),coverage=len(g)/len(p),
                     mae_W=valid_average(g,'abs_error_W',wt),baseline_mae_W=valid_average(g,'abs_error_W_ref',wt),
                     delta_mae_W=valid_average(g,'paired_change_W',wt),min_scan_change_W=changes.min(),
                     max_scan_change_W=changes.max(),same_training_scope=candidate!='B_group',
                     uncertainty='one_session_no_CI',status='paired' if len(g) else 'unsupported'))
    if mats:
        publish(pd.concat(mats,ignore_index=True),E/'paired_run_errors.parquet')
        publish(pd.DataFrame(aggregate),E/'paired_contrasts.csv')


def references():
    ref=[
        ('TDP','CPU nominal SKU','platform_document_only',360.,'AMD EPYC 9554 nominal default, W per CPU. No run-linked physical domain confirmation.'),
        ('stress','CPU workload stress','no_compatible_raw_anchor',NA,'Independent stress reference with same hardware and measurement coverage not established.'),
        ('system_idle','No service or workload','no_compatible_raw_anchor',NA,'No run-level matching idle measurement.'),
        ('loaded_idle','Ready with empty queue','no_compatible_raw_anchor',NA,'No independent no-request proof or paired stress measurement.')]
    rr=pd.DataFrame(ref,columns=['reference_id','scope','evidence_level','nominal_per_socket_W','reason'])
    rr['source_ref']='../reports/external_evidence.md'
    rr['admissible_for_scaling']=False
    rr['actual_cTDP_PPT_cap']='unknown'
    rr['reference_used_W']=NA
    rr['platform']='Kestrel'
    rr['platform_cpus_reported']=2
    rr['socket_coverage_verified']=False
    publish(rr,E/'reference_power_registry.csv')
    return rr


def normalize_table(admitted,labels):
    q=admitted[admitted.admitted & admitted.evaluation.eq('condition')].copy()
    q['cpu_W']=q.window_id.map(labels)
    require(q.cpu_W.notna().all(),'Missing authorized observation')
    refs=references().set_index('reference_id')
    chunks=[]
    for name,formula,ref,idle in [('alpha_TDP','CPU / sum(TDP)','TDP',None),
            ('alpha_stress','CPU / stress','stress',None),
            ('beta_system','(CPU - system_idle) / (stress - system_idle)','stress','system_idle'),
            ('beta_loaded','(CPU - loaded_idle) / (stress - loaded_idle)','stress','loaded_idle')]:
        anchor=refs.loc[ref]
        r=q[['family','state','label_status','session_id','run_id','window_id','scan_group_id','config_id','level','cpu_W']].copy()
        r['metric']=name
        r['formula']=formula
        r['reference_id']=ref
        r['idle_reference_id']=idle
        r['evidence_level']=anchor.evidence_level
        r['idle_reference_W']=NA
        r['primary_reference_W']=anchor.reference_used_W
        val=[normalization(v.cpu_W,name,label=v.label_status,reference=anchor.reference_used_W,
                           compatible=anchor.admissible_for_scaling,sockets_confirmed=anchor.socket_coverage_verified)
             for v in q.itertuples()]
        r[['ratio','numerator_W','denominator_W','reason']]=pd.DataFrame(val,index=r.index)
        if idle is None:
            r['numerator_W']=r.cpu_W
        chunks.append(r)
    out=pd.concat(chunks,ignore_index=True)
    keys=['family','state','label_status','metric','reason']
    agg=out.groupby(keys,as_index=False).agg(n_windows=('window_id','size'),n_sessions=('session_id','nunique'),
            n_scans=('scan_group_id','nunique'),n_conditions=('config_id','nunique'),n_computed=('ratio','count'),
            median=('ratio','median'),minimum=('ratio','min'),maximum=('ratio','max'))
    publish(out,E/'normalized_power.parquet')
    publish(agg,E/'normalization_summary.csv')


def shape_summary(z):
    """A single prediction per run. Bins have duration mass, never replication weight."""
    z=z[z.evaluation.eq('condition') & z.prediction_W.notna()].copy()
    wanted=list(z.window_id.unique())
    path=D/'multiscale_profiles/paired.parquet'
    if not path.is_file() or not wanted:
        return [], 'no_authorized_profiles'
    cols=['window_id','run_id','scale','covered_s','cpu_W','gpu_W','valid','eligible_distribution','delta_allowed','label_status']
    bins=pd.read_parquet(path,columns=cols,filters=[('window_id','in',wanted),('eligible_distribution','==',True)])
    if bins.empty:
        return [],'no_sufficient_bins'
    require(bins.valid.all() and bins.covered_s.gt(0).all(),'Invalid profile interval')
    require(np.isfinite(bins[['cpu_W','gpu_W']]).all().all(),'Invalid paired profile')
    predictions={k:g for k,g in z.groupby('window_id')}
    out=[]
    for (wid,scale),df in bins.groupby(['window_id','scale'],observed=True):
        require(len(df)>=5, 'At least five complete bins required')
        cases=predictions[wid]
        require(df.run_id.eq(cases.run_id.iloc[0]).all() and df.label_status.eq(cases.label_status.iloc[0]).all(),
                'Profile run or domain mismatch')
        y=df.cpu_W.to_numpy(float)
        denom=y+df.gpu_W.to_numpy(float)
        duration=df.covered_s.to_numpy(float)
        w=duration/duration.sum()
        ape_ok=y>=1
        valid_delta=df.delta_allowed.to_numpy(bool)&(denom>0)
        for r in cases.itertuples():
            e=r.prediction_W-y
            a=np.abs(e)
            out.append(dict(family=r.family,state=r.state,label_status=r.label_status,evaluation=r.evaluation,
                candidate=r.candidate,session_id=r.session_id,scan_group_id=r.scan_group_id,
                run_id=r.run_id,window_id=wid,scale=str(scale),prediction_W=r.prediction_W,
                support_status=r.support_status,n_bins=len(df),covered_s=duration.sum(),
                mae_W=w@a,rmse_W=np.sqrt(w@(e**2)),bias_W=w@e,abs_p95_W=quantile(a,w,.95),
                oracle_mean_on_bins_W=w@y,oracle_mae_W=w@np.abs(y-w@y),
                mape=np.average(a[ape_ok]/y[ape_ok],weights=w[ape_ok]) if ape_ok.any() else NA,
                delta_mean=np.average(a[valid_delta]/denom[valid_delta],weights=w[valid_delta])
                            if r.delta_allowed and valid_delta.any() else NA,
                n_delta_bins=int(valid_delta.sum()) if r.delta_allowed else 0))
    shape=pd.DataFrame(out)
    publish(shape,E/'heldout_scale_errors.parquet')
    rows=[]
    cuts=[]
    dims=['family','state','label_status','evaluation','candidate','scale']
    for name,g in shape.groupby(dims):
        key=dict(zip(dims,name))
        cuts.extend(threshold_rows(key,g,{'absolute_W':'mae_W','relative':'mape','delta':'delta_mean'}))
        for weighting in ['run','session']:
            rows.append(dict(**key,weighting=weighting,n_runs=len(g),n_sessions=g.session_id.nunique(),
                n_scans=g.scan_group_id.nunique(),n_bins=g.n_bins.sum(),n_extrapolated=g.support_status.eq('extrapolation').sum(),
                mean_run_mae_W=valid_average(g,'mae_W',weighting),mean_oracle_mae_W=valid_average(g,'oracle_mae_W',weighting),
                p95_run_mae_W=quantile(g.mae_W,weights(g,weighting),.95),max_run_mae_W=g.mae_W.max(),
                mean_run_mape=valid_average(g,'mape',weighting),mean_run_delta=valid_average(g,'delta_mean',weighting)))
    publish(pd.DataFrame(rows),E/'scale_evaluation.csv')
    return cuts,'evaluated'


def score():
    z=verify_predictions()
    assigned=selected_rows()
    used=assigned[(assigned.evaluation=='condition')&assigned.admitted]
    labels=training_labels(used.window_id.tolist())
    p=score_rows(z,labels)
    publish(p,E/'predictions.parquet')
    cuts=evaluate(p)
    paired_evaluation(p)
    normalize_table(assigned,labels)
    scales,state=shape_summary(p)
    publish(pd.DataFrame(cuts+scales),E/'support_and_thresholds.csv')
    refs=[E/k for k in ['prediction_receipt.json','predictions.parquet','evaluation_metrics.csv',
                       'paired_contrasts.csv','support_and_thresholds.csv','failure_cases.csv','normalization_summary.csv']]
    if scales:
        refs+= [E/'scale_evaluation.csv',E/'heldout_scale_errors.parquet',D/'multiscale_profiles/paired.parquet']
    seal(E/'scoring_receipt.json',dict(sha256=digest_map(refs),n_rows=len(p),scale_status=state,
                prediction_frozen_utc=read(E/'prediction_receipt.json')['frozen_utc'],
                target_included=True,engineering_approval=False,independent_new_session=False))
    print('Scored',len(p),'rows;',state)


def dictionary():
    definitions=[
        ('run_id, window_id','key','One recorded run and its single predeclared event window. Auxiliary and nested windows excluded.'),
        ('evaluation','code','condition primary, forward and scan on development only; no independent host test.'),
        ('role','code','development for training, holdout for evaluation, missing_event_window and excluded statuses unused.'),
        ('level, level_rank','req/s or batch','Observed planned finite rate in online protocols or offline batch. Rank is one-based within family.'),
        ('scan_group_id, context_key','key','Within-group comparator or slope stratum. Not evidence of all deployment parameters.'),
        ('scan_set','key','Dataset times maximum output setting, holding out all associated seeds in the scan sensitivity.'),
        ('label_status','code','CPU gate scope. proxy_only remains proxy_only after scoring.'),
        ('hardware_key','category','Recorded Kestrel platform, conditioned on a single session per family.'),
        ('state','category','Protocol window, not a power-selected state or a known full demand or idle regime.'),
        ('candidate, fit_id','key','Model class and specific training fit. Join parameters and training_membership by fit_id.'),
        ('n_train, train_runs_sha256','count, SHA256','Number of authorized training runs and hash of sorted IDs separated by LF.'),
        ('intercept_W, slopes','W, W per unit','Intercept and coefficients on unscaled columns. Negative values preserved.'),
        ('nearest_lambda_req_s, nearest_gpu_W','req/s, W','Absolute distance from test coordinate to closest training observation. NA when unused.'),
        ('lambda_status, gpu_status','category','observed, interpolation, extrapolation or unused. Coordinate-wise only.'),
        ('support_status','code','in_range or extrapolation for fitted outputs. unsupported_* rows retain null predictions.'),
        ('cpu_W, gpu_W','W','Valid common-time window means of the authorized proxy and observed GPU device sum.'),
        ('prediction_W, error_W, abs_error_W','W','Prediction, signed error (prediction minus observation) and magnitude.'),
        ('ape, delta','fraction','Absolute error divided by CPU (at least 1 W) or authorized positive CPU+GPU sum. Missing if invalid.'),
        ('n_eval, n_scored, coverage','counts, fraction','All admitted held-out rows then finite scores within the named scope. Coverage concerns model support, not raw telemetry.'),
        ('mae_W, rmse_W, bias_W','W','Weighted mean absolute error, square root of mean squared error and mean signed error.'),
        ('abs_p90_W, abs_p95_W, max_abs_W','W','Absolute errors. Weighted inverse empirical CDF, maximum.'),
        ('mape, mdape, delta_mean, delta_p95','fraction','Mean or weighted left quantile over records with valid denominators.'),
        ('paired_change_W, delta_mae_W','W','Same-run candidate absolute error minus control absolute error. Negative favors the candidate.'),
        ('support','code','full includes range exceptions, in_range excludes them. Paired comparisons require both ranges in common_in_range.'),
        ('weighting','category','run equals one vote per run. session gives each session unit mass and divides equally within session.'),
        ('scale, covered_s','name, s','window = window mean. Other scales require at least five eligible paired bins. Duration weights within run.'),
        ('threshold, n_valid, n_pass, run_fraction, session_fraction','W or fraction','Pass when error <= threshold. At time scales compare duration-weighted run MAE, mean APE and mean delta. No counting bins as separate experiments.'),
        ('mean_run_mae_W, mean_oracle_mae_W','W','Average within-run time-weighted MAE about held-out level or true mean on identical bin support.'),
        ('metric, reference_id, idle_reference_id','category','alpha_TDP, alpha_stress, beta_system and beta_loaded are separate from error metrics.'),
        ('numerator_W, denominator_W, ratio, reason','W, W, fraction, code','A missing reference or incompatible measurement yields NA, never zero or a fabricated engineering bound.'),
    ]
    publish(pd.DataFrame(definitions,columns=['field','units','definition']),E/'metric_dictionary.csv')


def fmt(v,n=2):
    return '—' if pd.isna(v) else f'{v:.{n}f}'


def pct(v,n=2):
    return '—' if pd.isna(v) else f'{100*v:.{n}f}%'


def tab(head,rows):
    return '\n'.join(['|'+'|'.join(str(t) for t in row)+'|' for row in [head,['---']*len(head),*rows]])


def report():
    dictionary()
    receipt=read(E/'scoring_receipt.json')
    for name,h in receipt['sha256'].items():
        require(sha(ROOT/name)==h,'Score changed: '+name)
    m=pd.read_csv(E/'evaluation_metrics.csv')
    p=pd.read_csv(E/'paired_contrasts.csv')
    lim=pd.read_csv(E/'support_and_thresholds.csv')
    cases=pd.read_csv(E/'failure_cases.csv')
    plans=pd.read_csv(SPL/'design_counts.csv')
    preds=pd.read_parquet(E/'predictions.parquet')
    counts=pd.read_csv(E/'normalization_summary.csv')
    names={'rate':'在线定时','finite':'在线有限请求','offline':'离线'}
    mode_order=['rate','finite','offline']
    methods=['M0','M3','B_group','M3_group','M2','M3_adjusted']
    main=m[(m.weighting=='run')&(m.evaluation=='condition')&(m.support=='full')]
    levels=main[main.candidate=='M0'].set_index('family')
    primary=plans[plans.evaluation=='condition'].pivot(index='family',columns='role',values='n_runs').fillna(0)
    planned=tab(['模式','开发','留出','主窗口缺失','M0 可评','留出坐标'],[
        [names[f],int(primary.loc[f,'development']),int(primary.loc[f,'holdout']),int(primary.loc[f,'missing_event_window']),
         int(levels.loc[f,'n_scored']),', '.join(f'{k:g}' for k in sorted(preds.loc[(preds.family==f)&(preds.evaluation=='condition'),'level'].unique()))]
        for f in mode_order])
    several=[]
    for f in mode_order:
        for cand in methods:
            d=main[(main.family==f)&(main.candidate==cand)]
            for r in d.itertuples():
                several.append([names[f],cand,f'{r.n_scored}/{r.n_eval}',r.n_extrapolated,fmt(r.mae_W),fmt(r.rmse_W),
                                fmt(r.bias_W),fmt(r.abs_p90_W),fmt(r.abs_p95_W),fmt(r.max_abs_W),pct(r.mape),
                                pct(r.mdape),pct(r.delta_mean),pct(r.delta_p95)])
    result=tab(['模式','估计','可评/留出','外推','MAE W','RMSE W','Bias W','P90 W','P95 W','最大 W','MAPE','MdAPE','平均 δ','P95 δ'],several)
    diffs=p[(p.weighting=='run')&(p.evaluation=='condition')&(p.support=='full')]
    changes=[]
    for r in diffs.itertuples():
        v=p[(p.weighting=='run')&(p.evaluation=='condition')&(p.family==r.family)&(p.candidate==r.candidate)&(p.support=='common_in_range')]
        strict=f'{fmt(v.iloc[0].delta_mae_W,3)} ({v.iloc[0].n_paired})' if len(v) else '—'
        changes.append([names[r.family],r.candidate,r.baseline,r.n_paired,fmt(r.delta_mae_W,3),strict,
                        f'{r.n_improved_scans}/{r.n_scans}',f'{fmt(r.min_scan_change_W)} 至 {fmt(r.max_scan_change_W)}'])
    comparisons=tab(['模式','候选','对照','配对数','ΔMAE W','共同量程内 ΔMAE W (n)','改善的组','各组 ΔMAE 范围 W'],changes)
    aux=[]
    for ev,title in [('forward','后段'),('scan','留组')]:
        r=m[(m.evaluation==ev)&(m.weighting=='run')&(m.support=='full')].set_index(['family','candidate'])
        for f in mode_order:
            rr=r.loc[(f,'M0')]
            n=preds[(preds.evaluation==ev)&(preds.family==f)&(preds.candidate=='M0')].repeated_condition_in_training.sum()
            line=[title,names[f],rr.n_eval,n]
            for c in methods:
                if (f,c) in r.index and r.loc[(f,c),'n_scored']:
                    value=r.loc[(f,c)]
                    line.append(f'{fmt(value.mae_W)} ({int(value.n_scored)})')
                else:
                    line.append('—')
            aux.append(line)
    secondary=tab(['范围','模式','留出数','训练已见配置']+methods,aux)
    summary=[]
    for f in mode_order:
        h=lim[(lim.evaluation=='condition')&(lim.scale=='window')&(lim.candidate=='M0')&(lim.family==f)]
        for what,scale in [('absolute_W','绝对误差 W'),('relative','相对偏差'),('delta','代理两项 δ')]:
            select=h[h.metric==what].sort_values('threshold')
            summary.append([names[f],scale,int(select.n_valid.max()),*[
                f'{fmt(v.threshold,0) if what=="absolute_W" else pct(v.threshold,0)} → {pct(v.run_fraction,1)}' for v in select.itertuples()]])
    threshold=tab(['模式','指标','有效运行','切点 1','切点 2','切点 3','切点 4'],summary)
    errors=[]
    for v in cases[(cases.evaluation=='condition')&(cases.criterion=='abs_error_W')&cases.candidate.isin(['M0','M2','M3'])].itertuples():
        errors.append([names[v.family],v.candidate,v.run_id,fmt(v.level,0),fmt(v.cpu_W),fmt(v.gpu_W),fmt(v.prediction_W),fmt(v.error_W),pct(v.delta),v.support_status])
    failures=tab(['模式','候选','运行','需求坐标','代理 W','GPU W','估计 W','有符号误差 W','δ','量程'],errors)
    scales='无具备至少五个合规配对区间的合法时序，未作分尺度估计。'
    if receipt['scale_status']=='evaluated':
        t=pd.read_csv(E/'scale_evaluation.csv')
        rows=[]
        for f in mode_order:
            q=t[(t.candidate=='M0')&(t.family==f)&(t.weighting=='run')].copy()
            q['order']=pd.to_numeric(q.scale.str.replace('s','',regex=False),errors='coerce').fillna(0)
            for v in q.sort_values('order').itertuples():
                rows.append([names[f],v.scale,v.n_runs,v.n_bins,fmt(v.mean_run_mae_W),fmt(v.mean_oracle_mae_W),fmt(v.p95_run_mae_W),pct(v.mean_run_mape),pct(v.mean_run_delta)])
        scales=tab(['模式','尺度','运行','合规区间','M0 MAE W','已知均值 MAE W','运行 MAE P95 W','平均相对偏差','平均 δ'],rows)
        scales+='\n\n[分尺度评价](../05_simplification/scale_evaluation.csv) · [各运行的偏差](../05_simplification/heldout_scale_errors.parquet)'
    legal=int(counts.n_computed.sum())
    put_report(planned,result,comparisons,secondary,threshold,failures,scales,legal,main,diffs)


def put_report(planned,result,comparisons,secondary,threshold,failures,scales,legal,main,diffs):
    require(legal==0,'Physical reference eligibility changed; revisit the physical audit')
    def sequence(candidate,col):
        a=main[main.candidate==candidate].set_index('family')
        return '、'.join(fmt(a.loc[f,col]) for f in MODES if f in a.index)
    def movement(c):
        a=diffs[diffs.candidate==c].set_index('family')
        return '、'.join(f'{a.loc[f,"delta_mae_W"]:+.3f}' for f in MODES if f in a.index)
    q=read(E/'prediction_receipt.json')
    anchors=read(PAR/'training_parameters.json')['models']
    base={r['family']:r['intercept_W'] for r in anchors if r['evaluation']=='condition' and r['candidate']=='M0'}
    constants='、'.join(fmt(base[f]) for f in MODES)
    usable=main[main.candidate=='M0'].n_scored.sum()
    doc=f"""# 任务 E　主窗口平均功率需要哪些输入

**当前只将每个会话的训练中位数保留为条件基线。** 按在线定时、在线有限请求、离线推理排序，开发样本拟合的常量分别为 **{constants} W**。在整水平留出的 {usable} 次运行中，三种基线各自的 MAE 为 **{sequence('M0','mae_W')} W**。加入同窗实测 GPU 功率后，MAE 的变化依次为 **{movement('M3')} W**，负号表示减小。没有第二个同模式的主机或会话可供验证。不同模式对应不同主机，绝不能把三个常量之间的差值解释为切换任务模式的独立作用。

估计对象是 NLR Kestrel 的 RAPL 顶层 0+1 代理均值（proxy_only），取自配对有效时间。没有确认完整 CPU package。每种模式只有一次会话，运行等权和会话等权结果相同。计划速率无法代表已证实的实际外部到达率，实测 GPU 功率仅用于事后条件诊断。

## 1　物理尺度的使用条件

[厂商证据及文献核对](external_evidence.md)给出单颗 EPYC 9554 默认 TDP 360 W、平台描述两颗。720 W 是名义参考，实际 cTDP、PPT 和上限均未确认。运行与完整封装域未建立一一对应。即使将来核实，这个单一 SKU 的 TDP 除法也只是换单位，无法验证跨型号规律。

- **α_TDP** 要求确认所有被测物理封装及对应 SKU，本次未达到此条件。
- **α_stress** 依赖同硬件、同域的独立压力实验。论文汇总没有可核实的逐次同域原始锚点。
- **β_system 与 β_loaded** 还分别要求系统空闲、模型加载后无请求的独立证据，并需压力与相应空闲参考差值可辨识。两种空闲均未确认，未使用任务极值替代。

[参考登记](../05_simplification/reference_power_registry.csv) · [逐次资格及公式](../05_simplification/normalized_power.parquet) · [各尺度可用性](../05_simplification/normalization_summary.csv) · [物理尺度图](../figures/simplification/E01_physical.png)。各项正式系数均为空值。两项合计误差 δ 可按已授权的同窗代理加 GPU 进行敏感性诊断，不代表节点总功率误差。

## 2　留出设计及其边界

主评价按每种模式独立的有限需求坐标升序，将第 3、8、13 等位置的全部运行留出。相同水平下的所有数据集、输出上限、种子和重复均随该水平一起留出。有限请求缺两条主窗口事件，不用其他时段补齐。下表中的速率单位为计划 req/s，离线为 batch 大小。

{planned}

在线定时取外层起始后第 60 至第 240 秒的协议候选区间。有限请求取客户端记录支持的执行区间，离线取执行日志区间。启动等待仅有会话级记录，没有同条件的多状态训练和验证支持。**M1 不适用**。没有将请求少的运行认定为空闲状态。

[身份划分](../05_simplification/splits/assignment.csv) · [训练成员](../05_simplification/splits/training_membership.csv) · [开发描述](../05_simplification/development_only.csv) · [特征合同](../00_protocol/feature_contract.json) · [模型协议](../00_protocol/model_protocol.json)

[候选锁](../05_simplification/candidate_lock.json)先于计算。主评价的 {q['primary_training_windows']} 个开发窗口同时构成次级敏感性分析的全集。预测前仅连接相应训练标签。先保存[不含 CPU 标签的预测](../05_simplification/holdout_predictions_frozen.parquet)和[参数及预测指纹](../05_simplification/prediction_receipt.json)，再按相同窗口关联[评分记录](../05_simplification/predictions.parquet)。这是单会话内条件留出，早期公开资料及全体描述已存在，不能视为独立盲测。

## 3　主评价

- **M0** 在当前硬件、模式和单一主窗口内使用训练样本的会话等权下中位数。每模式只有一次会话，偶数样本时选择两个中间值中的较小者。
- **M3** 在相同范围用实测 GPU W 拟合带截距直线。**B_group** 是每个匹配扫描组内的训练中位数。**M3_group** 在同组加入实测 GPU W。
- **M2** 按在线同组计划速率拟合带截距直线。**M3_adjusted** 在 M2 的完全相同训练运行上再加实测 GPU W。系数正负不限。单变量或双变量模型均最小化加权绝对误差。在线有限请求的运行时长和尾段可随配置改变，不与定时实验合并。
- **M4** 只讨论进一步研究条件，未拟合。所有公式均排除实际完成吞吐量、CPU 运行后特征及旧 GPU 预测值。

{result}

Bias 为估计减实测代理。P90、P95、最大值均为绝对误差。主表包含逐条标明的量程外值，联合模型按单个坐标判断范围，不能保证多维插值。MAPE、MdAPE 仅在代理值至少 1 W 时计算。δ 以代理和同窗 GPU 实测功率之和为分母。完整数据见[训练参数](../05_simplification/parameters/training_parameters.json)、[评价表](../05_simplification/evaluation_metrics.csv)、[逐扫描误差](../05_simplification/per_scan_metrics.csv)与[字段说明](../05_simplification/metric_dictionary.csv)。

[模型对照](../figures/simplification/E02_candidates.png) · [在线定时预测](../figures/simplification/E03_rate_prediction.png) · [在线有限请求预测](../figures/simplification/E04_finite_prediction.png) · [离线预测](../figures/simplification/E05_offline_prediction.png)

## 4　增加条件是否值得

ΔMAE 是候选绝对误差减对照绝对误差的逐运行均值。B_group 对 M0 反映分组校准范围的变化。每项斜率增量均以相同训练成员、相同测试记录的低阶对照为参照。

{comparisons}

从定时到有限请求，按组加入计划速率相对组常量的 MAE 变化为 {movement('M2')} W。再增加 GPU 观测相对 M2 的变化为 {movement('M3_adjusted')} W。即使某模式有改进，GPU 也可能仅仅追踪供给、执行阶段或共同调度。定时运行的速率顺序与时间相关，有限请求的工作量和排队占比也随配置变化。缺少足够独立会话，未给出按相邻运行或采样点假定独立的置信区间。

[逐行差值](../05_simplification/paired_run_errors.parquet) · [配对汇总](../05_simplification/paired_contrasts.csv)

## 5　后段运行和未见配置

以下各列为 MAE W，括号内为成功估计的运行数。后段检验按时间留出开发集末 20% 的完整运行，可以包含训练已见配置。留组检验按数据集和输出上限合并同一配置的种子、重复，留出首个时间点最晚的整个组合。任何新扫描组的专用分组系数均不回退。横线表示结构不适用、组别未见或训练支持不足。

{secondary}

不能用只覆盖部分运行的 MAE 直接与全域数值比较。应查阅同一范围的配对汇总，分别解释后续条件、整配置转移和连续坐标量程外的变化。单会话内的拟合降低误差不意味着跨主机可复用。

## 6　误差敏感性和失败工况

以下列出 M0 的假设切点和达标运行比例。每模式仅一次会话，按会话统计相同。MAE 是跨运行均值，这里的切点施加在逐次绝对误差、逐次相对误差及逐次 δ 上。

{threshold}

以 5 W 为例，三种模式的 M0 平均绝对误差都低于该切点。如果要求每次运行的绝对误差都不超过 5 W，离线推理有一次超限。这两种要求会得出不同的判断。

[偏差方向和极端点](../figures/simplification/E06_residuals.png) · [阈值覆盖图](../figures/simplification/E07_thresholds.png)

[全候选及各尺度覆盖](../05_simplification/support_and_thresholds.csv)列出分母、实际达标数和会话等权结果。标准仅用于研究敏感性。以下为各模式 M0、M2 和 M3 在主留出上的最大绝对误差。所有运行保留在统计中。

{failures}

[失效清单](../05_simplification/failure_cases.csv)还列出相对误差和 δ 较大的运行。应优先在相同物理主机复测这些工况，补充处理器资源配额、亲和性、实际请求事件、后台负载与调度信息。

## 7　将训练基载用于时间曲线

M0 只对每次留出运行给一个常量，不使用该次 CPU 真值。按已通过覆盖门的配对区间，以实际有效秒数求时序绝对误差均值。每个窗口至少五个合规区间，先求每次运行的指标，再对运行等权。已知均值列只用相同区间的真值均值居中，属于事后形态诊断，不能用作未来预测。未列尺度表示无足够留出运行，不能据此推断稳定。不同尺度的可用样本也可能变化。

{scales}

任务 D 单独考察相同时间支持上的平滑效应。留出平均值接近实测均值，仍可能在短时尺度产生偏差。只有明确应用时间分辨率和容差，才能判断是否值得增加动态形态模型。在多主机独立证据和物理域补齐前，不把任一方案定为工程模型。
"""
    REPORT.write_text(doc,encoding='utf-8')


def figures():
    import os
    os.environ['MPLCONFIGDIR']=str(E/'.mplcache')
    import matplotlib as mpl
    mpl.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.ticker import MaxNLocator
    from matplotlib.patches import Rectangle

    out=ROOT/'figures/simplification'
    out.mkdir(parents=True,exist_ok=True)
    font=next((f for f in ['Microsoft YaHei','Noto Sans CJK SC','SimHei'] if f in font_manager.get_font_names()),None)
    require(font is not None,'Need a CJK font')
    navy,blue,teal,red,light,slate='#123351','#245D9F','#00786F','#BD511D','#E6EDF2','#546779'
    names={'rate':'在线定时','finite':'在线有限请求','offline':'离线推理'}
    modes=list(names)
    method={'M0':'M0   常量','M3':'M3   GPU 条件','B_group':'组内常量','M3_group':'组内 GPU 条件',
            'M2':'M2   计划速率','M3_adjusted':'计划速率 + GPU'}
    colors={'M0':navy,'M3':blue,'B_group':teal,'M3_group':blue,'M2':teal,'M3_adjusted':blue}
    mpl.rcParams.update({'font.family':font,'font.size':10.2,'text.color':navy,'axes.labelcolor':slate,
      'axes.titlecolor':navy,'axes.titleweight':'bold','axes.titlesize':12,'axes.unicode_minus':False,
      'axes.edgecolor':'#C5D4E1','xtick.color':slate,'ytick.color':slate,'xtick.major.size':3,'ytick.major.size':0,
      'axes.spines.right':False,'axes.spines.top':False,'svg.hashsalt':'cpu-step2-e'})
    score=E/'predictions.parquet'
    metrics_file=E/'evaluation_metrics.csv'
    limit_file=E/'support_and_thresholds.csv'
    records=pd.read_parquet(score)
    z=records[records.evaluation.eq('condition')].copy()
    m=pd.read_csv(metrics_file)
    m=m[(m.support=='full')&(m.weighting=='run')]
    summary=m[m.evaluation.eq('condition')]
    cuts=pd.read_csv(limit_file)
    cuts=cuts[(cuts.evaluation=='condition')&(cuts.scale=='window')&(cuts.candidate=='M0')]
    anchor=E/'reference_power_registry.csv'
    obs=pd.read_parquet(E/'normalized_power.parquet')
    obs=obs[obs.metric=='alpha_TDP']
    reg=pd.read_csv(anchor)
    idx=[]
    script=Path(__file__).resolve()
    def rel(p):
        return p.relative_to(ROOT).as_posix()
    def plate(fig,key,title,subtitle,foot,g,sources,selection,axes,kind='condition',weight='运行等权，模式分列',n_bins=0):
        require(g.label_status.eq('proxy_only').all(),'Figure label scope changed')
        h=fig.get_figheight()
        fig.text(.052,1-.35/h,title,fontsize=17,weight='bold',ha='left',va='center')
        fig.text(.052,1-.77/h,subtitle,fontsize=10.3,ha='left',va='center',color=slate)
        n=g.run_id.nunique()
        nc=g.session_id.nunique()
        footer=f'NLR Kestrel   /   RAPL 0+1 代理   /   4×H100   /   {n:,} 次 · {nc} 会话    |    '+foot
        fig.text(.052,.24/h,footer,fontsize=9.5,ha='left',va='center',color=slate)
        png,svg=out/(key+'.png'),out/(key+'.svg')
        fig.savefig(png,dpi=210)
        fig.savefig(svg,metadata={'Date':None})
        plt.close(fig)
        idx.append(dict(figure_id=key,title=title,png=rel(png),svg=rel(svg),script=rel(script),
            script_sha256=sha(script),source=';'.join(map(rel,sources)),source_sha256=';'.join(sha(p) for p in sources),
            run_ids=';'.join(sorted(g.run_id.unique())) if n<=600 else 'all eligible primary IDs in normalized_power.parquet',
            selection=selection,axes=axes,weighting=weight,n_runs=n,n_sessions=nc,n_bins=n_bins,
            case_type=kind,label_status='proxy_only'))

    # Denominators are a measurement decision. No guessed alpha is drawn.
    fig,(ax,b)=plt.subplots(1,2,figsize=(13.1,5.8),gridspec_kw={'width_ratios':[1.2,1]})
    fig.subplots_adjust(left=.14,right=.974,bottom=.21,top=.73,wspace=.16)
    rng=np.random.default_rng(SEED)
    for i,f in enumerate(modes):
        r=obs[obs.family==f]
        ax.scatter(r.cpu_W,i+rng.uniform(-.17,.17,len(r)),s=8,alpha=.22,lw=0,color=[teal,blue,red][i])
        ax.scatter(r.cpu_W.median(),i,marker='D',s=72,color=navy,edgecolors='white',zorder=3)
        ax.text(r.cpu_W.median(),i-.24,f'{r.cpu_W.median():.2f} W',ha='center',weight='bold',fontsize=10)
    ax.set_yticks([0,1,2],[f'{names[f]}\nn = {(obs.family==f).sum()}' for f in modes])
    ax.set_ylim(2.55,-.6)
    ax.margins(x=.16)
    ax.grid(axis='x',color=light)
    ax.set_axisbelow(True)
    ax.set_xlabel('主窗口代理平均功率（W）')
    ax.set_title('各主窗口的实测分布',loc='left',pad=12)
    b.set_axis_off()
    b.text(0,1.05,'三种参考均缺少正式归一化条件',fontsize=12,weight='bold')
    tdp=reg.loc[reg.reference_id=='TDP','nominal_per_socket_W'].iloc[0]
    reasons=[('01   CPU 额定热设计功率',f'单颗默认 {tdp:g} W，平台文献描述双路。\n日志未证明实测覆盖完整物理封装。'),
             ('02   同域压力实验','没有可配对的原始压力窗口。\n论文汇总与实测标签的范围尚未统一。'),
             ('03   空闲至压力的动态范围','未确认独立的系统空闲和服务空闲状态。\n不以最低任务功率代替空闲。')]
    for j,(label,note) in enumerate(reasons):
        a=.91-j*.34
        b.text(0,a,label,color=teal,fontsize=11,weight='bold',va='top')
        b.text(0,a-.09,note,fontsize=10.3,color=slate,linespacing=1.6,va='top')
    plate(fig,'E01_physical','当前数据支持比较实测代理值，物理归一化仍待补证',
          '每点代表一个合规主窗口，菱形为组内中位数。纵向抖动仅用于显示重叠点。','按运行等权，每模式一会话，不作硬件间因果比较。',
          obs,[E/'normalized_power.parquet',anchor],'metric=alpha_TDP, all authorized primary windows',
          'x: CPU proxy W; y: workload family; nominal references not applied','reference_gate')

    fig,axs=plt.subplots(1,3,figsize=(13.8,5.65))
    fig.subplots_adjust(left=.152,right=.974,top=.724,bottom=.22,wspace=.22)
    xmax=summary.mae_W.max()*1.27
    for i,(f,ax) in enumerate(zip(modes,axs)):
        g=summary[summary.family==f].set_index('candidate')
        ax.set_title(f'{names[f]}   ·   n = {g.loc["M0","n_eval"]}',loc='left',pad=10)
        ax.grid(axis='x',color=light)
        ax.set_axisbelow(True)
        for j,c in enumerate(method):
            if c in g.index and pd.notna(g.loc[c,'mae_W']):
                v=g.loc[c,'mae_W']
                ax.barh(j,v,color=colors[c],height=.51)
                ax.text(v+.024*xmax,j,f'{v:.2f}',va='center',fontsize=10)
            else:
                ax.text(.04*xmax,j,'不适用',va='center',color=slate)
        ax.set_yticks(range(len(method)),list(method.values()) if not i else ['']*len(method))
        ax.set_ylim(5.62,-.64)
        ax.set_xlim(0,xmax)
        ax.xaxis.set_major_locator(MaxNLocator(5))
        ax.set_xlabel('平均绝对误差（W）')
    plate(fig,'E02_candidates','相同需求水平留出下的平均功率误差',
          '定时使用协议内段，有限请求与离线使用执行窗口。组内方案以已观测扫描组为条件，蓝色项使用同窗实测 GPU 功率。',
          '运行等权，保留标记量程外点。仅限会话内检验。',z,[metrics_file,score],
          'evaluation=condition, support=full, weighting=run','x: MAE W; y: candidate')

    for index,f in enumerate(modes,start=3):
        g=z[z.family.eq(f)]
        choices=[c for c in method if c in set(g.candidate)]
        cols=len(choices)//2
        fig,axs=plt.subplots(2,cols,figsize=(12.2 if cols==3 else 10.6,8.75))
        fig.subplots_adjust(left=.093,right=.952,top=.811,bottom=.124,wspace=.24,hspace=.40)
        low=np.nanmin(g[['prediction_W','cpu_W']].to_numpy())
        high=np.nanmax(g[['prediction_W','cpu_W']].to_numpy())
        extra=max((high-low)*.07,.1)
        for j,(ax,c) in enumerate(zip(axs.flat,choices)):
            ax.set_box_aspect(1)
            d=g[g.candidate.eq(c)]
            ax.plot([low-extra,high+extra],[low-extra,high+extra],ls='--',color=slate,lw=1)
            for st,clr,marker in [('in_range',colors[c],'o'),('extrapolation',red,'x')]:
                u=d[d.support_status.eq(st)]
                ax.scatter(u.cpu_W,u.prediction_W,c=clr,s=22,marker=marker,
                           alpha=.64 if st=='in_range' else .9,lw=.85 if st=='extrapolation' else 0,zorder=3)
            ax.grid(color=light)
            ax.set_axisbelow(True)
            ax.set_xlim(low-extra,high+extra)
            ax.set_ylim(low-extra,high+extra)
            ax.set_title(f'{method[c]}    {d.abs_error_W.mean():.2f} W',fontsize=10.5,pad=8)
            ax.xaxis.set_major_locator(MaxNLocator(4))
            ax.yaxis.set_major_locator(MaxNLocator(4))
            if j>=cols:
                ax.set_xlabel('观测代理功率（W）')
            if j%cols==0:
                ax.set_ylabel('估计代理功率（W）')
        heading='协议内段 180 s' if f=='rate' else '执行窗口'
        plate(fig,f'E0{index}_{f}_prediction',f'{names[f]}   ·   各候选的观测值与估计值',
          f'{heading}，按完整配置水平留出。子图标注 MAE，虚线为 y = x，橙色叉号表示量程外点。',
          '运行等权，单会话条件估计。',g,[score],f'evaluation=condition, family={f}',
          'x: observed proxy W; y: predicted proxy W; dashed line: identity')

    fig,axs=plt.subplots(2,3,figsize=(13.9,7.0),sharey=True)
    fig.subplots_adjust(left=.089,right=.976,bottom=.17,top=.777,wspace=.13,hspace=.29)
    for j,f in enumerate(modes):
        for i,c in enumerate(['M0','M3']):
            ax=axs[i,j]
            x=z[(z.family==f)&(z.candidate==c)]
            ax.axhline(0,color=slate,lw=1,ls='--')
            ax.grid(axis='y',color=light)
            ax.scatter(x.level,x.error_W,s=19,c=colors[c],alpha=.66,edgecolor='none')
            worst=x.loc[x.abs_error_W.idxmax()]
            ax.scatter(worst.level,worst.error_W,s=58,facecolors='none',edgecolors=red,lw=1.45)
            ax.text(.03,.96,f'{c}    {worst.run_id}  {worst.error_W:+.1f} W',fontsize=9.5,transform=ax.transAxes,
                    va='top',color=red,bbox={'boxstyle':'round,pad=.23','ec':'none','fc':'white','alpha':.85})
            if i==0:
                ax.set_title(f'{names[f]}    n = {len(x)}',loc='left',pad=9)
            if j==0:
                ax.set_ylabel('估计 − 观测（W）')
            if i==1:
                ax.set_xlabel('离线 batch 大小' if f=='offline' else '计划速率（req/s）')
            if f=='finite':
                ax.set_xscale('log')
                ax.set_xticks([10,30,100,300,1000],labels=['10','30','100','300','1000'])
    low,high=axs[0,0].get_ylim()
    axs[0,0].set_ylim(low,high+.23*(high-low))
    plate(fig,'E06_residuals','按需求坐标检查偏差方向与失效运行',
          '上排为 M0，下排为 M3。橙色圈标出各自最大绝对误差的运行。在线有限请求的速率横轴使用对数刻度。',
          '等权留出，负值表示低估。',z[z.candidate.isin(['M0','M3'])],[score,E/'failure_cases.csv'],
          'evaluation=condition, candidate=M0 or M3, all points; worst per mode marked',
          'x: rate req/s or offline batch; y: prediction minus proxy W','failure_diagnostic')

    fig,axs=plt.subplots(1,3,figsize=(14.6,5.25))
    fig.subplots_adjust(left=.114,right=.975,bottom=.24,top=.69,wspace=.14)
    for j,(ax,(col,title)) in enumerate(zip(axs,[('absolute_W','绝对误差（W）'),('relative','相对代理误差（%）'),('delta','两项误差贡献 δ（%）')])):
        for i,f in enumerate(modes):
            x=cuts[(cuts.metric==col)&(cuts.family==f)].sort_values('threshold')
            scale=1 if col=='absolute_W' else 100
            for k,v in enumerate(x.itertuples()):
                all_good=v.n_pass==v.n_valid
                ax.add_patch(Rectangle((k-.483,i-.465),.966,.93,facecolor=teal if all_good else '#FFE4C7'))
                ink='white' if all_good else navy
                ax.text(k,i-.13,f'{100*v.run_fraction:.2f}%',ha='center',va='center',color=ink,weight='bold')
                ax.text(k,i+.18,f'{v.n_pass}/{v.n_valid}',ha='center',va='center',color=ink,fontsize=9)
            ax.set_xticks(range(len(x)),[f'{v:g}' for v in x.threshold*scale])
        ax.set_xlim(-.5,3.5)
        ax.set_ylim(2.5,-.5)
        ax.set_yticks(range(3),[names[f] for f in modes] if j==0 else ['']*3)
        ax.set_xlabel('假设切点')
        ax.set_title(title,loc='left',pad=9)
        ax.spines[['left','bottom']].set_visible(False)
    plate(fig,'E07_thresholds','M0 基载在不同误差切点下的覆盖率',
          '整水平留出，每种模式仅一个会话。下行为达标数 / 有效运行数，深色表示全部达标，浅色表示有运行超限。',
          '代理值与实测 GPU 构成两项分母，无节点误差承诺。',z[z.candidate=='M0'],[limit_file,score],
          'evaluation=condition, scale=window, candidate=M0','x: W or percent threshold; y: mode; cell: observed pass fraction, percent')
    publish(pd.DataFrame(idx),out/'figure_index.csv')
    print('Exported',len(idx),'E plots')


if __name__=='__main__':
    actions={'register':register,'forecast':forecast,'score':score,'report':report,'figures':figures}
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=list(actions))
    actions[parser.parse_args().phase]()
