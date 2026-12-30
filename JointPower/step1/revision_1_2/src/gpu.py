"""JointPower 1.2 GPU. Strict projection, explicit choices, no legacy predictor."""
import csv
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path

import pandas as pd
from step8.revision_2 import predict as ref
from step8.revision_2.validation import validate as validate_ref
from step8_exp_1_2.revision_2 import raw_ratio_v2 as raw
from step8_exp_1_2.revision_2.standard import validate as validate_ratio, rho as ratio_value

N = Path(__file__).resolve().parents[1]
ROOT = N.parents[2]
S8 = ROOT / 'step8'
BROOT = ROOT / "step8_exp_1_2"
PROFILE = S8 / '01_data/01_source_snapshot/step5/config/gpu_hardware_specs.json'
HARDWARE = json.loads(PROFILE.read_bytes())['profiles']
L_SPEC = json.loads(ref.verified(S8 / '02_feature_engineering/feature_contract.json', ref.CONTRACT_SHA))['levels']
B_SPEC = json.loads(ref.verified(BROOT / '00_protocol/model_protocol.json', raw.PROTOCOL))['levels']
LOCK = json.loads(ref.verified(BROOT / '03_modeling/candidate_lock.json', raw.LOCK))
LS, BS = tuple(ref.LEVELS), raw.LEVELS
COLS = {l:L_SPEC[l]['columns'] for l in LS}
COLS.update({b:[x for x in B_SPEC[b]['columns'] if x != 'rho_request'] for b in BS})
with (S8 / 'revision_2/feature_index.csv').open(encoding='utf-8-sig') as _f:
    DICT = {d['feature_name']:d for d in csv.DictReader(_f)}
GPU='x_hardware_gpu_model'
NG='x_hardware_num_gpus'
TDP='x_hardware_rated_power_w'
HBM='x_hardware_hbm_capacity_gb'
PREC='x_model_benchmark_weight_precision'
T='x_model_benchmark_total_params_billions'
A='x_model_benchmark_activated_params_billions'
C='x_deployment_max_num_seqs'
DP='x_deployment_data_parallel'
TP='x_deployment_tensor_parallel'
EP='x_deployment_expert_parallel'
MP='x_p5_model_parallel_gpus_per_replica'
BITS='x_p5_precision_bits'
TOK='x_workload_benchmark_input_tokens_'
POLICY='JP1.2/endpoint_exact_then_instance_cap'


def signature(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':'),
                             allow_nan=False).encode('utf8')).hexdigest()


def binding(b):
    support='L3_reference' if b=='B5' else 'full'
    candidate=LOCK['level_winners'][support][b]
    name=support+'__'+candidate+'.joblib'
    return dict(support=support, candidate_id=candidate, sha256=LOCK['artifact_hashes'][name],
                path=(raw.ARTIFACTS / name).relative_to(ROOT).as_posix())


def _derive(deploy):
    x=dict(deploy.get('features',{}))
    src={k:('explicit_unknown' if v is None else 'supplied') for k,v in x.items()}
    deps={}
    profile_id=deploy.get('gpu_profile_id')
    profile=HARDWARE.get(x.get(GPU))
    if profile_id:
        if not profile or profile_id != profile['gpu_profile_id']:
            raise ValueError('gpu_profile_id mismatch: '+str(profile_id))
        for k in ['rated_power_w','hbm_capacity_gb','hbm_bandwidth_gbps','interconnect_bandwidth_gbps']:
            field='x_hardware_'+k
            if field in x and x[field] != profile[k]:
                raise ValueError('profile conflict: '+field)
            if field not in x:
                src[field]='Step8.reference_profile'
                x[field]=profile[k]
                deps[field]=[GPU,'gpu_profile_id']
    for k,v in x.items():
        if k not in DICT:
            raise ValueError('not a standard predictor: '+k)
        if v is not None:
            if DICT[k]['kind']=='categorical':
                if not isinstance(v,str) or not v.strip():
                    raise ValueError('invalid category '+k)
            elif type(v) not in (int,float) or not math.isfinite(v) or v<0:
                raise ValueError('invalid number '+k)
            elif k in (NG,DP,TP,EP,C) and (int(v)!=v or v<=0):
                raise ValueError('positive integer required: '+k)
            elif k in (A,T,BITS,TDP,HBM) and v<=0:
                raise ValueError('nonpositive '+k)
    def derive(key, args, fun):
        if not set(args)<=x.keys():
            return
        vals=[x[k] for k in args]
        if key in x:
            return  # The professional validators check supplied redundant values.
        try:
            x[key]=fun(*vals) if None not in vals else None
        except (ZeroDivisionError,ArithmeticError) as exc:
            raise ValueError('derivation failed: '+key) from exc
        deps[key]=args
        src[key]='derived' if x[key] is not None else 'derived_unknown'
    if x.get(PREC) in ('bfloat16','fp8','mxfp4'):
        derive(BITS,[PREC],lambda p:{'bfloat16':16,'fp8':8,'mxfp4':4}[p])
    if profile_id and x.get(BITS) in (4,8,16):
        key='x_hardware_precision_matched_peak_compute_tflops'
        value=profile['peak_compute_'+{16:'bf16',8:'fp8',4:'fp4'}[x[BITS]]+'_dense_tflops']
        if key in x and x[key] != value:
            raise ValueError('profile conflict: '+key)
        if key not in x:
            x[key]=value
            src[key]='Step8.reference_profile'
            deps[key]=[GPU,'gpu_profile_id',BITS]
    derive('x_hardware_aggregate_rated_power_w',[NG,TDP],lambda n,p:n*p)
    derive('x_p5_active_param_ratio',[A,T],lambda a,t:a/t)
    derive(MP,[NG,DP],lambda n,d:n/d)
    derive('x_p5_max_num_seqs_per_gpu',[C,NG],lambda c,n:c/n)
    for param,pfx in [(T,'x_p5_'),(A,'x_p5_active_')]:
        total=pfx+'weight_bytes_total'
        share=pfx+'weight_bytes_per_model_parallel_gpu'
        derive(total,[param,BITS],lambda p,b:p*1e9*b/8)
        derive(share,[total,MP],lambda w,m:w/m)
        derive(pfx+'weight_hbm_ratio',[share,HBM],lambda w,h:w/(h*1e9))
        derive(pfx+'params_per_layer',[param,'x_model_num_layers'],lambda t,d:t/d)
    derive(TOK+'second_moment',[TOK+'mean',TOK+'std'],lambda m,s:m*m+s*s)
    derive(TOK+'rms',[TOK+'second_moment'],math.sqrt)
    derive(TOK+'cv',[TOK+'std',TOK+'mean'],lambda s,m:s/m)
    # Check cross-field contradictions even for a deployment selecting a shallower tier.
    if x.get(A) and x.get(T) and x[A]>x[T]:
        raise ValueError('activated params exceed total')
    if x.get(NG):
        if x.get(DP) and x[NG]%x[DP]:
            raise ValueError('DP must divide GPU count')
        if (x.get(TP) or 0) > x[NG]/(x.get(DP) or 1) or (x.get(EP) or 0)>x[NG]:
            raise ValueError('TP or EP exceeds deployment')
        if x.get(HBM) and x.get('x_p5_weight_bytes_total') and x['x_p5_weight_bytes_total'] > x[HBM]*1e9*x[NG]/(x.get(DP) or 1):
            raise ValueError('weight bytes exceed available HBM')
    return x,src,deps


def _project(x,level):
    return {key:x[key] for key in COLS[level]}


def _validate(x, level):
    row=_project(x,level)
    if level in LS:
        validate_ref(pd.DataFrame([row]), L_SPEC[level])
    else:
        validate_ratio(row,B_SPEC[level])
    return row


def resolve(deployment):
    """Check each level independently. Unknown requires an explicit key set to None."""
    x,src,deps=_derive(deployment)
    l,b=deployment.get('L'),deployment.get('B')
    if l is not None and l not in LS or b is not None and b not in BS:
        raise ValueError('unknown L or B')
    levels={}
    for key,cols in COLS.items():
        missing=[c for c in cols if c not in x]
        issue=None
        if not missing:
            try:
                _validate(x,key)
            except (TypeError,ValueError,ArithmeticError) as ex:
                issue=str(ex)
        levels[key]=dict(available=not missing and issue is None,missing=missing,issue=issue,
                         identity=ref.PINS[key] if key in LS else binding(key))
    combinations=[dict(L=i,B=j,available=levels[i]['available'] and levels[j]['available'],
                       missing=sorted(set(levels[i]['missing']+levels[j]['missing'])),
                       issues=[levels[k]['issue'] for k in [i,j] if levels[k]['issue']])
                  for i in LS for j in BS]
    pair=next((r for r in combinations if (r['L'],r['B'])==(l,b)),None)
    required=sorted(set(COLS.get(l,[])+COLS.get(b,[])))
    ledger={k:dict(value=v,unit=DICT[k]['canonical_unit'],source=src[k],formula=DICT[k]['formula'],
                   dependencies=deps.get(k,[]),record_key=deployment.get('gpu_profile_id') if src[k].startswith('Step8') else k,
                   warning='reference proxy only' if src[k].startswith('Step8') else None)
            for k,v in x.items()}
    return dict(available=bool(pair and pair['available']),L=l,B=b,
                missing=(pair['missing']+pair['issues'] if pair else [k for k in ('L','B') if not deployment.get(k)]),
                levels=levels,combinations=combinations,required=required,features=x,ledger=ledger)


@lru_cache(maxsize=6)
def reference(level):
    return ref.ReferencePower(level)


def _positive(v,key):
    if type(v) not in (int,float) or not math.isfinite(v) or v<=0:
        raise ValueError('invalid '+key+': '+repr(v))
    return v


def meter(ref_W, k_raw, rho, limit_W):
    rho=ratio_value(rho)
    model=_positive(_positive(ref_W,'ref_W')*_positive(k_raw,'k_raw'),'model_W')
    endpoint=rho==1.
    used=1. if endpoint else k_raw
    pre=ref_W*used
    final=min(pre,_positive(limit_W,'limit_W')) if limit_W is not None else None
    return dict(rho=rho,ref_W=ref_W,k_raw=k_raw,k_used=used,model_W=model,precap_W=pre,
                endpoint_override=endpoint,endpoint_delta_W=pre-model,endpoint_delta_k=used-k_raw,
                limit_W=limit_W,used_W=final,capped=final<pre if final is not None else None,
                limit_verified=limit_W is not None,metering_policy=POLICY)


def predict(deployment,rho,limit_W,cache=None):
    """One logical instance, W. Only this exact metered prediction may hit cache."""
    l,b=deployment.get('L'),deployment.get('B')
    if l not in LS or b not in BS:
        raise ValueError('select explicit L and B')
    x,_,_=_derive(deployment)
    rho=ratio_value(rho)
    if limit_W is not None:
        _positive(limit_W,'limit_W')
    missing=sorted((set(COLS[l])|set(COLS[b]))-x.keys())
    if missing:
        raise ValueError('missing features: '+repr(missing))
    xl,xb=_project(x,l),_project(x,b)
    pin,win=ref.PINS[l],binding(b)
    key=signature([POLICY,l,pin,b,win,raw.PROTOCOL,raw.LOCK,xl,xb,rho,limit_W,
                   deployment.get('version'),deployment.get('deployment_id')])
    try:
        if cache is not None and key in cache:
            # Preserve upstream guarantees even after files are replaced in a warm process.
            ref.verified(reference(l).model_path,pin['sha256'])
            ref.verified(ROOT/win['path'],win['sha256'])
            return dict(cache[key],cache_hit=True)
        lr=reference(l).predict(pd.DataFrame([xl])).to_dict('records')[0]
        br=raw.predict(b,rho,xb)
    except OSError as exc:
        raise ValueError('GPU artifact unavailable: '+Path(exc.filename or 'model').name) from exc
    if (lr['fit_id']!=pin['fit_id'] or lr['level']!=l or lr['target']!='G-perGPU' or
        br['level']!=b or br['candidate_id']!=win['candidate_id'] or br['sha256']!=win['sha256'] or
        br['policy_version']!='raw_ratio_v2' or not br['prediction_available'] or br['rho_request']!=rho):
        raise ValueError('inconsistent GPU model receipt')
    row=dict(L=l,B=b,fit_id=lr['fit_id'],target=lr['target'],native=lr['native'],
             reference_version=pin['version'],ref_sha256=pin['sha256'],cache_hit=False,
             cache_key=key,reference_input_sha256=signature(xl),ratio_input_sha256=signature([rho,xb]),
             **br,**meter(lr['total_w'],br['k'],rho,limit_W))
    if cache is not None:
        cache[key]=row.copy()
    return row
