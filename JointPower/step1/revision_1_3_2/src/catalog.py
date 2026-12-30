"""Read-only, hash-pinned lookups. Only ex-ante professional sources are allowed here."""
import csv
from copy import deepcopy
import io
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import pandas as pd
from step8.revision_2 import predict as ref
from step8.scripts.master import parse_deployment_dtype, resolve_kv_bytes
from step8_exp_1_2.revision_2 import raw_ratio_v2 as raw

ROOT = Path(__file__).resolve().parents[4]
S8, BROOT = ROOT/'step8', ROOT/'step8_exp_1_2'
L_SPEC = json.loads(ref.verified(S8/'02_feature_engineering/feature_contract.json', ref.CONTRACT_SHA))['levels']
B_SPEC = json.loads(ref.verified(BROOT/'00_protocol/model_protocol.json', raw.PROTOCOL))['levels']
LOCK = json.loads(ref.verified(BROOT/'03_modeling/candidate_lock.json', raw.LOCK))
LS, BS = tuple(ref.LEVELS), tuple(raw.LEVELS)
COLS = {l:L_SPEC[l]['columns'] for l in LS}
COLS.update({b:[x for x in B_SPEC[b]['columns'] if x != 'rho_request'] for b in BS})
INDEX_HASH = 'b1ed3fdea4ae7a9f0067f76de7fdbb9f393024b3df28310ccb95e923b655b558'
INDEX = list(csv.DictReader(io.StringIO(ref.verified(S8/'revision_2/feature_index.csv',
                                                     INDEX_HASH).decode('utf-8-sig'))))
DICT = {d['feature_name']:d for d in INDEX}
for level in LS:
    if [(int(r['position']),r['feature_name']) for r in INDEX if r['level']==level] != list(enumerate(COLS[level], 1)):
        raise ValueError('L contract/index mismatch '+level)
F = dict(enumerate(COLS['L4'],1))
I = {k:i for i,k in F.items()}
MANIFESTS = {'source_manifest':'6b758300b1c4e9353a7c4e1f44783b00522c3e6f4ace147088a7fa91a3e6733c',
             'method_evidence_manifest':'97ef260df190a107bc1e1a41e47e07030c199dc04f06279c7198ae88a5266cb7'}
SOURCES = {s['id']:s for name,h in MANIFESTS.items()
           for s in json.loads(ref.verified(S8/'01_data/06_manifests'/(name+'.json'),h))['sources']}
CONFIG = {(s['model_id'],s['revision']):s for s in SOURCES.values() if s['role']=='static_model_config'}
DEPLOYMENT = {Path(s['snapshot_path']).name:s for s in SOURCES.values() if s['role']=='static_deployment'}
EXPERT_BASIS = 'transformers4571_modeling_qwen3_moe'
AUX_KEYS = ('model_type','moe_intermediate_size','active_expert_count','shared_absence_basis')
STRUCT = (4,5,*range(29,38))
HW = (10,12,13,14,15)
BENCHMARK = {2:'architecture_family',3:'weight_precision',7:'total_params_billions',16:'activated_params_billions'}


def binding(b):
    support='L3_reference' if b=='B5' else 'full'
    candidate=LOCK['level_winners'][support][b]
    name=support+'__'+candidate+'.joblib'
    return dict(support=support, candidate_id=candidate, sha256=LOCK['artifact_hashes'][name],
                path=(raw.ARTIFACTS/name).relative_to(ROOT).as_posix())


def snapshot(s):
    """No user path is ever accepted. Always read using a pinned manifest entry."""
    return ref.verified(S8/s['snapshot_path'],s['sha256'])


def proof(s):
    return {k:s[k] for k in ('id','snapshot_path','sha256','revision') if k in s}


# Match only the formats authorised by the signed Step8 master table.
# A profile can explicitly have a missing peak (e.g. H100 with mxfp4).
PEAK_KEYS = {'bfloat16':'peak_compute_bf16_dense_tflops',
             'fp8':'peak_compute_fp8_dense_tflops',
             'mxfp4':'peak_compute_fp4_dense_tflops'}


def hardware(model,key):
    if not isinstance(key,str) or not key.strip():
        raise ValueError('invalid gpu_profile_id')
    source = SOURCES['gpu_specs']
    p = json.loads(snapshot(source))['profiles'].get(model)
    if not p or p['gpu_profile_id'] != key:
        raise ValueError('gpu_profile_id mismatch '+str(model)+' / '+key)
    if p['peak_compute_convention']!='dense_without_structured_sparsity':
        raise ValueError('F14 requires a dense peak without structured sparsity')
    return p, dict(proof(source), gpu_profile_id=key, sku=p['resolved_sku'], scope='reference_only',
                   peak_convention=p['peak_compute_convention'])


@lru_cache(maxsize=1)
def _registry_records(data,mapping):
    table = pd.read_parquet(io.BytesIO(data))
    if table.duplicated(['model_id','config_revision']).any():
        raise ValueError('ambiguous architecture profile')
    docs = {}
    for record in csv.DictReader(io.StringIO(mapping.decode('utf-8-sig'))):
        key = (record['model_id'],record['canonical_field'])
        if key in docs:
            raise ValueError('ambiguous architecture raw field '+repr(key))
        docs[key] = {k:v for k,v in record.items() if k not in ('model_id','canonical_field')}
    return {(r['model_id'],r['config_revision']):r for r in table.to_dict('records')}, docs


def _registry(data,mapping):
    # The raw-field maps below are nested in caller-visible profile provenance.
    return deepcopy(_registry_records(data,mapping))


def registry():
    return _registry(snapshot(SOURCES['architecture']),snapshot(SOURCES['model_field_mapping']))


def resolve_profile(ctx, put, evidence):
    """The architecture snapshot never silently supplies deployment benchmark summaries."""
    result, config = {}, {}
    if 'model_profile' not in ctx:
        evidence['model_profile']={'status':'not_selected'}
        return result,config
    profile = ctx['model_profile']
    if not isinstance(profile,dict) or set(profile)-{'model_id','config_revision','adopt_benchmark','basis'}:
        raise ValueError('invalid model_profile fields')
    model,rev = profile.get('model_id'),profile.get('config_revision')
    if any(k is not None and (not isinstance(k,str) or not k.strip()) for k in (model,rev)):
        raise ValueError('invalid model_id/config_revision')
    adopt = profile.get('adopt_benchmark',False)
    if type(adopt) is not bool or (adopt and not (isinstance(profile.get('basis'),str) and profile['basis'].strip())):
        raise ValueError('adopt_benchmark requires explicit basis')
    profiles, docs = registry()
    row = profiles.get((model,rev))
    status = ('version_required' if not rev else 'unknown') if row is None else row['config_status']
    p = dict(model_id=model,config_revision=rev,status=status,adopt_benchmark=adopt,
             architecture=proof(SOURCES['architecture']),field_mapping=proof(SOURCES['model_field_mapping']))
    evidence['model_profile']=p
    if status!='available':
        if row:
            p['reason']=row['restricted_feature_reason']
        return result,config
    c = CONFIG[(model,rev)]
    if c['sha256']!=row['config_sha256']:
        raise ValueError('architecture/config hash mismatch')
    config = json.loads(snapshot(c))
    p['config']=proof(c)
    fields=[F[i].removeprefix('x_model_') for i in STRUCT]+list(AUX_KEYS[:3])
    if adopt:
        fields += list(BENCHMARK.values())
        p['basis']=profile['basis']
    p['raw_fields']={k:docs[(model,k)] for k in fields}
    def get(k):
        return None if pd.isna(row[k]) else row[k]
    for k in AUX_KEYS[:3]:
        v=get(k)
        if v is not None:
            result[k]=v
    for i in STRUCT:
        name = F[i].removeprefix('x_model_')
        v = get(name)
        if i in (36,37) and result.get('model_type')=='nemotron_h' and get('attention_variant')=='hybrid':
            if v is not None:
                raise ValueError('unexpected raw hybrid layer counts')
            continue # Step8 derives applicability before structural encoding
        put(i,v,'Step8.architecture',['context.model_profile'],record_key=name)
    if adopt:
        for i,k in BENCHMARK.items():
            v=json.loads(docs[(model,k)]['raw_value']) if i==2 else get(k)
            put(i,v,'Step8.benchmark_opt_in',['context.model_profile'],record_key=k)
    if result.get('model_type')=='qwen3_moe':
        result['shared_absence_basis']=EXPERT_BASIS
    return result,config


def check_experts(aux):
    basis=aux.get('shared_absence_basis')
    if basis==EXPERT_BASIS:
        if aux.get('model_type') is None:
            # A reference to a proof is not a declaration of deployment type.
            aux['expert_basis_status']='pending_model_type'
            return False
        if aux['model_type']!='qwen3_moe':
            raise ValueError('shared_absence_basis incompatible with model_type '+repr(dict(
                shared_absence_basis=basis,model_type=aux['model_type'],
                sources={k:('context.'+k if k in aux.get('source_context',{}) else 'context.model_profile')
                         for k in ('model_type','shared_absence_basis')},
                required_model_type='qwen3_moe')))
        entry=SOURCES[EXPERT_BASIS]
        # Verified bytes only, never execute a downloaded architecture.
        snapshot(entry)
        aux['expert_proof']=proof(entry)
        aux['expert_basis_status']='verified'
        return True
    aux['expert_basis_status']='unrecognized' if basis else 'absent'
    return False


def resolve_dtype(ctx,config,values,aux):
    """The caller must supply a deployment record before any default can be applied."""
    declared = ctx.get('deployment_dtype')
    allowed = {'dtype','kv-cache-dtype'}
    if 'deployment_dtype' in ctx:
        if (not isinstance(declared,dict) or not declared or set(declared)-allowed or
            any(not isinstance(t,str) or not t.strip() for t in declared.values())):
            raise ValueError('deployment_dtype requires explicit dtype or kv-cache-dtype (auto if intended)')
    if 'static_deployment' in ctx:
        key=ctx['static_deployment']
        if not isinstance(key,str) or key not in DEPLOYMENT:
            raise ValueError('unknown static_deployment')
        rec=DEPLOYMENT[key]
        p=aux['model_profile']
        if p['status']!='available' or rec['model_id']!=p['model_id'] or rec['gpu_model']!=values.get(F[1]):
            raise ValueError('static_deployment does not match model/GPU')
        parsed=parse_deployment_dtype(snapshot(rec).decode('utf-8'))
        if declared and any(parsed.get(k,'auto')!=v for k,v in declared.items()):
            raise ValueError('deployment_dtype conflict with static_deployment')
        declared=parsed
        aux['static_deployment']=proof(rec)
    if declared is None:
        aux.update(kv_bytes=None,kv_source='missing_deployment')
        return
    d = {k:declared.get(k,'auto') for k in sorted(allowed)}
    origin = ('kv-cache-dtype' if d['kv-cache-dtype']!='auto' else 'dtype' if d['dtype']!='auto'
              else 'torch_dtype' if config.get('torch_dtype') else 'text_config.torch_dtype')
    val=resolve_kv_bytes(d,config)
    aux.update(kv_source=origin,kv_bytes=val,deployment_dtype=d,
               config_dtype=config.get('torch_dtype') or config.get('text_config',{}).get('torch_dtype'),
               kv_status='resolved' if val else 'unsupported_or_missing_dtype')

