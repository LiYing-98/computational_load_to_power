"""Independent, no import of implementation. Only archive generation needs pandas."""
import csv
import json
import math
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

N=Path(__file__).absolute().parents[1]
LS=('L0','L0A','L1','L2','L3','L4')
BS=tuple('B'+str(i) for i in range(6))
REBUILT=LS+('B4','B5')

def read(path):
    def unique(pairs):
        d=dict(pairs)
        assert len(d)==len(pairs),'duplicate JSON keys'
        return d
    return json.loads(path.read_bytes(),object_pairs_hook=unique)

def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f)
        assert len(set(rd.fieldnames))==len(rd.fieldnames)
        rows=list(rd)
        assert rows and all(None not in r and None not in r.values() for r in rows)
        return rows

def index(rows,*keys):
    d={tuple(r[k] for k in keys):r for r in rows}
    assert len(rows)==len(d),'duplicate table key'
    return d

def digest(obj):
    return sha256(json.dumps(obj,ensure_ascii=False,allow_nan=False,sort_keys=True,
                             separators=(',',':')).encode()).hexdigest()

def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()

def export(out):
    import pandas as pd
    ROOT=N.parents[2]
    lp=ROOT/'step8'
    bp=ROOT/'step8_exp_1_2'
    spec=read(lp/'02_feature_engineering/feature_contract.json')['levels']
    spec.update(read(bp/'00_protocol/model_protocol.json')['levels'])
    original={}
    for level in LS+BS:
        path=lp/f'01_data/04_model_inputs/confirmatory/{level}/X_{level}.parquet' if level in LS else (
                bp/f'revision_2/evidence/{level}/history_inputs.parquet')
        key='paper_row_id' if level in LS else 'pair_id'
        metadata=[key] if level in LS else [key,'ref_paper_row_id','rho_request']
        cols=[k for k in spec[level]['columns'] if k!='rho_request']
        frame=pd.read_parquet(path,columns=metadata+cols)
        assert frame[key].is_unique
        original[level]={r[key]:dict(ref_id=r.get('ref_paper_row_id',r[key]),
            x={k:None if pd.isna(r[k]) else r[k] for k in (['rho_request'] if level in BS else [])+cols})
            for r in frame.to_dict('records')}
    old_scan=N.with_name('revision_1_2')/'evidence/gpu/scan.csv'
    original['scan']=table(old_scan)
    original['scan_sha256']=file_hash(old_scan)
    (out/'static_archive.json').write_text(json.dumps(original,ensure_ascii=False,
                                             allow_nan=False,separators=(',',':'))+'\n',encoding='utf8')

def delta(x,y,exact=False,relative=1e-10,absolute=1e-12):
    if x is None or y is None or type(x)==str or type(y)==str:
        assert type(x)==type(y) and x==y,(x,y)
        return 0.,0.
    assert type(x) in (float,int) and type(y) in (float,int)
    assert math.isfinite(x) and math.isfinite(y)
    d=abs(x-y)
    den=max(abs(x),abs(y),1e-12)
    assert (x==y if exact else d<=max(absolute,relative*max(abs(x),abs(y)))),(x,y,d)
    return d,d/den

def l4_manual(x,aux):
    # Use independent formulas with explicit GQA, deployment and MoE conditions.
    assert x['x_model_attention_variant']=='gqa' and x['x_model_mlp_structure']=='gated'
    n,h,a,k,d,w,dense,moe=[x['x_model_'+key] for key in
        ('num_layers','hidden_size','num_attention_heads','num_key_value_heads','head_dim',
         'intermediate_size','dense_layer_count','moe_layer_count')]
    mu,sd,p95,mx=[x['x_workload_benchmark_input_tokens_'+key] for key in ('mean','std','p95','max')]
    assert n==dense+moe and aux['dtype']=='bfloat16' and aux['kv_cache_dtype']=='auto'
    assert aux['yaml_extracted'].get('dtype')==aux['dtype']
    assert aux['yaml_extracted'].get('kv-cache-dtype','auto')==aux['kv_cache_dtype']
    if moe:
        assert aux['shared_absence_basis']=='transformers4571_modeling_qwen3_moe'
        assert aux['x_model_model_type']=='qwen3_moe'
        experts=int(aux['x_model_active_expert_count'])*int(aux['x_model_moe_intermediate_size'])
    else:
        assert dense==n and aux['shared_absence_basis']=='not_required_dense'
        experts=0
    p=4*d*n*h*(a+k)
    f=6*h*(w*dense+experts*moe)
    kv=4*d*n*k
    return [mu*p,4*n*a*d*(mu*mu+sd*sd),f*mu,kv*mu,kv*p95,kv*mx,p+f+4*d*a*n*(1+mu)]

def review(out,offline=False):
    sealed=read(out/'sealed.json')
    for k,v in sealed.items():
        assert file_hash(out/k)==v,k
    prep=read(out/'preparation.json')
    if not offline:
        for k,v in prep['files'].items():
            assert file_hash(N.parents[2]/k)==v,k
        export(out)
    source=read(out/'history_blind.json')
    ids=read(out/'history_ids.json')
    receipts=read(out/'history_receipts.json')
    lineage=read(out/'history_lineage.json')
    inputs=read(out/'inputs.json')
    actuals={kind:index(table(out/f'{kind}_actual.csv'),'level',key) for kind,key in
                       [('L','paper_row_id'),('B','pair_id')]}
    archive=read(out/'static_archive.json')
    assert len(ids)==len(receipts)==3050 and ids.keys()==receipts.keys()
    assert prep['input_digest']==digest(source) and prep['labels_digest']==digest(ids)
    assert set(source)=={'batches','sources','gap'}
    assert all(k==digest(v) for k,v in source['sources'].items())
    assert len(source['sources'])==prep['source_keys']
    assert set(source['batches'])==set(LS+BS)==set(prep['permissions'])
    plan=index(table(N/'task13/reference/history_plan.csv'),'level')
    fields={int(v['id']):v['feature_name'] for v in table(N/'task13/reference/fields64.csv')}
    is_int={fields[i] for i in (6,8,19,20,21,22,23,*range(29,38),40,41,46,51,52)}
    roots={fields[i] for i in (1,2,3,6,7,16,*range(19,23),*range(46,54))}
    profiles=index(table(N/'task13/inputs/history_sources.csv'),'paper_row_id')
    aux=index(table(N/'task13/inputs/L4_auxiliary.csv'),'paper_row_id')
    supplied=index(table(out.parents[1]/'L4_actual.csv'),'paper_row_id')
    assert set(aux)==set(supplied) and len(aux)==34
    assert prep['aux_counts']==dict(qwen3_moe=18,gemma3_text=16)
    record_seen=set()
    used_sources=set()
    rebuilt_sources=set()
    by_level={}
    by_field={}
    manual=[]
    for level in LS+BS:
        rebuilt=level in REBUILT
        keys=set()
        cells=nulls=0
        errors=[]
        fields_seen=None
        for item in source['batches'][level]:
            t=item['ticket']
            assert t not in record_seen
            record_seen.add(t)
            assert set(item)==({'ticket','source','rho_request'} if level in BS else {'ticket','source'})
            ident,r=ids[t],receipts[t]
            key,rid=ident['key'],ident['reference']
            assert level==ident['level']==r['level']
            assert key not in keys
            keys.add(key)
            original=archive[level][key]
            assert rid==original['ref_id']
            vector=inputs[r['input_hash']]
            assert vector['level']==level
            x,y=vector['x'],original['x']
            assert list(x)==list(y),(key,level,list(x),list(y))
            actual=actuals[level[0]][level,key]
            assert actual['source_hash']==item['source']==r['source_hash']
            assert actual['input_hash']==r['input_hash']
            assert float(actual['total_w' if level in LS else 'k'])==r['total_w' if level in LS else 'k']
            src=source['sources'][item['source']]
            used_sources.add(item['source'])
            required=set(x)&roots
            assert set(src['features'])==required==set(prep['permissions'][level])
            assert all(src['features'][k]==y[k] for k in required)
            if level in BS:
                assert item['rho_request']==x['rho_request']==y['rho_request']
            if rebuilt:
                rebuilt_sources.add(item['source'])
                base=profiles[rid,]
                assert src['gpu_profile_id']==base['gpu_profile_id']
                allowed={'features','gpu_profile_id'}
                if level in ('L2','L3','L4','B5'):
                    allowed.add('context')
                    ctx=src['context']
                    assert ctx['model_profile']=={k:base[k] for k in ('model_id','config_revision')}
                    assert set(ctx)==({'model_profile','deployment_dtype','static_deployment'} if level=='L4' else {'model_profile'})
                assert set(src)==allowed
                res=lineage[item['source']]
                assert level in res['available_levels']
                assert all(k=='rho_request' or x[k]==res['values'][k] for k in x)
            else:
                assert set(src)=={'features'} and required==set(x)-{'rho_request'}
            if level=='L4':
                auxiliary=prep['auxiliary'][rid]
                assert all(auxiliary[k]==v for k,v in aux[rid,].items() if k!='paper_row_id')
                assert auxiliary['static_deployment']==ctx['static_deployment']
                assert ctx['deployment_dtype']=={'dtype':auxiliary['dtype'],'kv-cache-dtype':auxiliary['kv_cache_dtype']}
                assert res['auxiliary']['kv_bytes']==2
                if x['x_model_moe_layer_count']:
                    assert res['auxiliary']['shared_absence_basis']==auxiliary['shared_absence_basis']
                    assert res['auxiliary']['active_expert_count']==int(auxiliary['x_model_active_expert_count'])
                    assert res['auxiliary']['moe_intermediate_size']==int(auxiliary['x_model_moe_intermediate_size'])
                for i,v in enumerate(l4_manual(x,auxiliary),57):
                    k=fields[i]
                    assert float(supplied[rid,][k])==x[k]
                    manual.append(delta(x[k],v))
            if fields_seen is None:
                fields_seen=[k for k in x if k!='rho_request']
            assert fields_seen==[k for k in x if k!='rho_request']
            for k in fields_seen:
                cells+=1
                try:
                    err=delta(x[k],y[k],k in is_int)
                except AssertionError as exc:
                    raise AssertionError((level,key,k,str(exc))) from exc
                if x[k] is None:
                    assert k==fields[14] and x[fields[1]]=='H100' and x[fields[3]]=='mxfp4'
                    nulls+=1
                errors.append(err)
                if rebuilt:
                    stat=by_field.setdefault(k,dict(compared=0,unknown=0,max_abs_diff=0.,max_rel_diff=0.))
                    stat['compared']+=1
                    stat['unknown']+=int(x[k] is None)
                    stat['max_abs_diff']=max(stat['max_abs_diff'],err[0])
                    stat['max_rel_diff']=max(stat['max_rel_diff'],err[1])
        assert keys==set(archive[level])
        if rebuilt:
            p=plan[level,]
            assert (len(keys),len(fields_seen),cells)==tuple(int(p[k]) for k in ('rows','static_columns','static_cells'))
        by_level[level]=dict(rows=len(keys),cells=cells,unknown=nulls,mode='rebuilt' if rebuilt else 'exact_input',
            max_abs_diff=max((d[0] for d in errors),default=0.),max_rel_diff=max((d[1] for d in errors),default=0.))
    assert record_seen==set(ids) and used_sources==set(source['sources']) and rebuilt_sources==set(lineage)
    assert sum(by_level[k]['cells'] for k in REBUILT)==51343
    assert sum(by_level[k]['unknown'] for k in REBUILT)==274
    assert len(manual)==238 and len(by_field)==63
    # Recheck all 4,680 fixed scan rows, including adjacent machine floats and branch flags.
    actual=index(table(out/'scan.csv'),'L','B','case')
    expected=index(archive['scan'],'L','B','case')
    assert set(actual)==set(expected) and len(actual)==4680
    scan_max=0.
    for key,row in actual.items():
        old=expected[key]
        assert set(row)==set(old)
        for k,val in row.items():
            if k=='metering_policy':
                assert val=='JP1.3.2/endpoint_exact_then_card_cap' and old[k]=='JP1.2/endpoint_exact_then_instance_cap'
            elif k.endswith('_W') or k in ('k_raw','k_used','endpoint_delta_k'):
                d=delta(float(val),float(old[k]),relative=1e-12,absolute=1e-10 if k.endswith('_W') else 1e-12)
                scan_max=max(scan_max,d[0])
            else:
                assert val==old[k],(key,k)
    changes=Counter()
    for l in LS:
        for b in BS:
            left=float(actual[l,b,'before_one']['used_W'])
            exact=float(actual[l,b,'grid_100']['used_W'])
            changes['decrease' if exact<left else 'equal' if exact==left else 'increase']+=1
    assert changes==Counter(decrease=30,equal=6)
    test=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(N/'task13/check/compare_L4_physics.py'),
                        str(out.parents[1]/'L4_actual.csv')],capture_output=True,encoding='utf8')
    result=json.loads(test.stdout)
    assert test.returncode==0 and result['pass'] and result['compared_cells']==238
    info=dict(status='PASS',rows=1390,rebuilt_cells=51343,unknown_cells=274,dynamic_cells=2454,
        exact_B0_B3_static=sum(by_level[k]['cells'] for k in BS[:4]),input_sources=len(used_sources),
        unique_rebuilt=len(lineage),reused=1390-len(lineage),max_abs_diff=max(d['max_abs_diff'] for d in by_field.values()),
        max_rel_diff=max(d['max_rel_diff'] for d in by_field.values()),by_level=by_level,
        l4_fixed=result,l4_manual_cells=len(manual),l4_manual_max_abs=max(v[0] for v in manual),
        l4_manual_max_rel=max(v[1] for v in manual),scan_rows=len(actual),scan_max_abs_diff=scan_max,
        endpoint=changes,by_field=by_field)
    if not offline:
        (out/'reconstruction_check.json').write_text(json.dumps(info,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
    else:
        assert read(out/'reconstruction_check.json')==info
    print('GPU reconstructed columns',info['rebuilt_cells'],'max abs',info['max_abs_diff'],
          'max relative',info['max_rel_diff'],'unknown',info['unknown_cells'],'fixed scan',scan_max,flush=True)
    return info

