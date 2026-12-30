"""JointPower 1.3.2 GPU. Strict projection, explicit choices, no legacy predictor."""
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
POLICY='JP1.3.2/endpoint_exact_then_card_cap'


def signature(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':'),
                             allow_nan=False).encode('utf8')).hexdigest()


def binding(b):
    support='L3_reference' if b=='B5' else 'full'
    candidate=LOCK['level_winners'][support][b]
    name=support+'__'+candidate+'.joblib'
    return dict(support=support, candidate_id=candidate, sha256=LOCK['artifact_hashes'][name],
                path=(raw.ARTIFACTS / name).relative_to(ROOT).as_posix())


from copy import deepcopy
from .features import resolve_source

def enrich(deployment,config,schedule):
    """Reuse per-instance hardware only. Never derive a device limit from a proxy."""
    d=dict(deployment)
    rows=[r for key in d.get('instances',[]) for r in config.get('bindings',{}).get('instance/'+key,[])
          if r['end']>schedule.get('start','') and r['start']<schedule.get('end','~')]
    # A released instance may retain explicit hardware facts verified before this
    # reporting window. Check them against the fixed registration; never invent reuse.
    if not rows and isinstance(d.get('reuse'),dict) and d['reuse'] and schedule:
        return enrich(d,config,{})
    sizes={len(r['slots']) for r in rows if isinstance(r['slots'],list)}
    if len(sizes)>1: raise ValueError('instance cards conflict '+str(d.get('deployment_id')))
    cards=d.get('cards')
    if cards is None and len(sizes)==1:
        d['cards']=cards=next(iter(sizes))
    if cards is not None and (type(cards) is not int or cards<=0 or sizes and sizes!={cards}):
        raise ValueError('instance cards conflict '+str(d.get('deployment_id')))
    models=set()
    for key in d.get('instances',[]):
        for row in config.get('bindings',{}).get('instance/'+key,[]):
            if row['end']<=schedule.get('start','') or row['start']>=schedule.get('end','~'):continue
            slots=row['slots']
            if not isinstance(slots,list) or len(slots)!=cards: continue
            for slot in slots:
                if not isinstance(slot,(list,tuple)) or len(slot)!=2:continue
                host,i=slot
                if not isinstance(host,str) or host not in config['hosts'] or type(i) is not int:continue
                hw=config['hosts'][host]
                if 0<=i<hw['cards']:models.add(hw['gpu_model'])
    if len(models)>1: raise ValueError('GPU mismatch: mixed physical models '+str(d['deployment_id']))
    reuse={} if cards is None else {NG:cards}
    if models:
        physical=next(iter(models))
        if not isinstance(physical,str) or not physical.strip():raise ValueError('physical GPU model')
        reuse[GPU]=physical
    if 'reuse' in d and d['reuse']!=reuse:raise ValueError('reuse conflicts with physical deployment')
    d['reuse']=reuse
    return d

def _canonical(d):
    return json.dumps(d,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))

@lru_cache(maxsize=256)
def _static(serialized):
    data=json.loads(serialized)
    result=resolve_source(data)
    result['source_sha256']=signature(data)
    result['values_sha256']=signature(result['values'])
    return result

def _derive(deployment):
    q=_static(_canonical(deployment))
    return q['values'].copy(),{k:v.get('source') for k,v in q['ledger'].items()},{k:deepcopy(v.get('dependencies',[])) for k,v in q['ledger'].items()}

@lru_cache(maxsize=64)
def _checked(path,expected,stamp):
    ref.verified(path,expected)
    return True

def readiness(level):
    if level in LS:
        pin=ref.PINS[level]
        path=S8/pin['relative_dir']/'full_fit/model_pipeline.joblib'
    else:
        pin=binding(level)
        path=ROOT/pin['path']
    try:
        st=path.stat()
        _checked(path,pin['sha256'],(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns))
    except (OSError,ValueError,RuntimeError) as exc:
        return 'artifact '+level+' '+path.name+' '+type(exc).__name__
    return None

def resolve(deployment):
    from .schema import clean_deployment,migration
    warnings=migration(deployment)
    deployment=clean_deployment(deployment)
    data=deepcopy(_static(_canonical(deployment)))
    issues={}
    for level in COLS:
        issue=readiness(level)
        if issue:issues[level]=issue
        data['levels'][level].update(weight_ready=issue is None,weight_issue=issue,
            identity=deepcopy(ref.PINS[level]) if level in LS else binding(level))
    for rec in data['combinations']:
        rec['weights_ready']=all(rec[k] not in issues for k in ('L','B'))
    selected=(deployment.get('L'),deployment.get('B'))
    data.update(migration_warnings=warnings,weights_ready=all(k in COLS and k not in issues for k in selected),weight_issues=issues)
    return data

def _project(x,level):
    return {key:x[key] for key in COLS[level]}


def _validate(x, level):
    row=_project(x,level)
    if level in LS:
        validate_ref(pd.DataFrame([row]), L_SPEC[level])
    else:
        validate_ratio(row,B_SPEC[level])
    return row


@lru_cache(maxsize=6)
def reference(level):
    return ref.ReferencePower(level)


def _positive(v,key):
    if type(v) not in (int,float) or v<=0 or v>1.7976931348623157e308 or not math.isfinite(v):
        raise ValueError('invalid '+key+': '+repr(v))
    return v


def meter_cards(precap_W,limits_W):
    """Positional physical limits after local TDP fallback. No redistribution."""
    if type(limits_W) is not list or not limits_W:
        raise ValueError('limits_W must be a non-empty physical vector')
    avg=None if precap_W is None else _positive(precap_W,'precap_W')/len(limits_W)
    result=[]
    for i,x in enumerate(limits_W):
        if x is not None:_positive(x,f'limit_W[{i}]')
        result.append(None if avg is None or x is None else min(avg,x))
    return result

def _physical(row,slots,pairs):
    if len(slots)!=len(pairs) or len(set(map(tuple,slots)))!=len(slots):
        raise ValueError('duplicate slot or incomplete physical vector')
    vals=[v for v,_ in pairs]
    pre=row.get('precap_W')
    used=meter_cards(pre,vals)
    avg=None if pre is None else pre/len(slots)
    cards=[]
    for (h,i),(lim,src),w in zip(slots,pairs,used,strict=True):
        if (lim is None and src!='unresolved') or (lim is not None and src not in ('actual_limit','TDP')):
            raise ValueError(f'limit source conflict {h}/{i}')
        cards.append(dict(host_id=h,slot=i,limit_W=lim,limit_source=src,precap_W=avg,
                          used_W=w,capped=None if w is None else w<avg))
    known=math.fsum(w for w in used if w is not None)
    complete=None not in used
    hits=sum(x['capped'] is True for x in cards)
    reasons=([row['error']] if 'error' in row else []) + [
        'unknown limit '+c['host_id']+'/'+str(c['slot']) for c in cards if c['limit_W'] is None]
    # Compute reductions on individual cards, avoiding a negative roundoff at zero.
    loss=math.fsum(avg-w for w in used) if complete else None
    return dict(row,card_meter=cards,average_precap_W=avg,used_W=known if complete else None,
                capped=bool(hits) if complete else None,capped_cards=hits,reduction_W=loss,
                known_cards=sum(w is not None for w in used),known_W=known,
                limit_W=None if None in vals else math.fsum(vals),limit_verified=None not in vals,
                metering_policy=POLICY,unresolved_reasons=reasons)

def meter(ref_W, k_raw, rho, limit_W):
    """Scalar ceiling only for fixed professional test vectors. Physical path passes None."""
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


def predict(deployment,rho,limit_W=None,cache=None,*,physical=None):
    """One logical instance, W. Only this exact metered prediction may hit cache."""
    from .schema import clean_deployment
    deployment=clean_deployment(deployment)
    l,b=deployment.get('L'),deployment.get('B')
    if l not in LS or b not in BS:
        raise ValueError('select explicit L and B')
    resolution=_static(_canonical(deployment))
    x=resolution['values']
    rho=ratio_value(rho)
    if limit_W is not None:
        _positive(limit_W,'limit_W')
    missing=sorted((set(COLS[l])|set(COLS[b]))-x.keys())
    if missing:
        raise ValueError('missing features: '+repr(missing))
    if not resolution['available']:
        raise ValueError('unavailable selected '+l+'+'+b+': '+str(resolution['missing']))
    if physical is not None:
        slots,limits=physical
        if limit_W is not None or x.get(NG)!=len(slots):
            raise ValueError('physical card count conflicts with projected GPU count or scalar cap')
        _physical({},slots,limits)
    xl,xb=_project(x,l),_project(x,b)
    pin,win=ref.PINS[l],binding(b)
    from .schema import RULES
    key=signature([RULES,resolution["rule_version"],POLICY,resolution['source_sha256'],l,pin,b,win,raw.PROTOCOL,raw.LOCK,xl,xb,rho,limit_W,physical,
                   deployment.get('version'),deployment.get('deployment_id')])
    try:
        if cache is not None and key in cache:
            # Preserve upstream guarantees even after files are replaced in a warm process.
            ref.verified(reference(l).model_path,pin['sha256'])
            ref.verified(ROOT/win['path'],win['sha256'])
            return dict(deepcopy(cache[key]),cache_hit=True)
        lr=reference(l).predict(pd.DataFrame([xl])).to_dict('records')[0]
        br=raw.predict(b,rho,xb)
    except OSError as exc:
        raise ValueError('GPU artifact unavailable: '+Path(exc.filename or 'model').name) from exc
    if (lr['fit_id']!=pin['fit_id'] or lr['level']!=l or lr['target']!='G-perGPU' or
        br['level']!=b or br['candidate_id']!=win['candidate_id'] or br['sha256']!=win['sha256'] or
        br['policy_version']!='raw_ratio_v2' or not br['prediction_available'] or br['rho_request']!=rho):
        raise ValueError('inconsistent GPU model receipt')
    row=dict(L=l,B=b,source_sha256=resolution['source_sha256'],values_sha256=resolution['values_sha256'],fit_id=lr['fit_id'],target=lr['target'],native=lr['native'],
             reference_version=pin['version'],ref_sha256=pin['sha256'],cache_hit=False,
             cache_key=key,reference_input_sha256=signature(xl),ratio_input_sha256=signature([rho,xb]),
             **br,**meter(lr['total_w'],br['k'],rho,limit_W))
    if physical is not None:row=_physical(row,*physical)
    else:row['metering_policy']='fixed_professional_scalar_control'
    if cache is not None:
        cache[key]=deepcopy(row)
    return row

def metered(dep,rho,limits,effective,cache,slots):
    """Segment cache covers the physical inputs and both professional projections.
    Only verified successes are reusable. Check file identity even on a hot request.
    """
    from .schema import RULES
    from .schema import clean_deployment
    dep=clean_deployment(dep)
    l,b=dep.get('L'),dep.get('B')
    resolved=_static(_canonical(dep))
    values=resolved['values']
    projections=[{k:values[k] for k in COLS.get(j,[]) if k in values} for j in (l,b)]
    request=signature([resolved['source_sha256'],resolved['rule_version'],projections,
                       rho,slots,limits,RULES,POLICY,ref.PINS.get(l),binding(b) if b in BS else None,
                       raw.PROTOCOL,raw.LOCK])
    try:
        if cache is not None and request in cache:
            for level in (l,b):
                problem=readiness(level)
                if problem:
                    cache.pop(request,None)
                    raise ValueError(problem)
            return request,dict(deepcopy(cache[request]),cache_hit=True)
        z=predict(dep,rho,physical=(slots,limits))
        if cache is not None:
            cache[request]=deepcopy(z)
    except (ValueError,FileNotFoundError) as e:
        z=_physical(dict(used_W=None,L=l,B=b,rho=rho,error=str(e),cache_hit=False,precap_W=None,model_W=None),slots,limits)
    return request,z
