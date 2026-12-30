"""Prepare the 1.3 history run in a separate process. Read only the requested source columns.
The model worker receives neither the external keys nor the original full feature vectors.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv
import json
import random

ROOT=Path(__file__).resolve().parents[4]
N=Path(__file__).resolve().parents[1]
D=ROOT/'step8/01_data'
SRC=D/'01_source_snapshot'
B=ROOT/'step8_exp_1_2/revision_2/evidence'

def load(p):
    return json.loads(p.read_bytes())

def save(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n',encoding='utf8')

def digest(obj):
    return sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False,
                             separators=(',',':')).encode('utf8')).hexdigest()

def main(out):
    import pandas as pd
    from step8.scripts.master import parse_deployment_dtype
    files={}
    def note(p):
        files[p.relative_to(ROOT).as_posix()]=sha256(p.read_bytes()).hexdigest()
        return p
    def rows(name,n):
        with note(N/'task13/inputs'/name).open(encoding='utf-8-sig',newline='') as f:
            data=list(csv.DictReader(f))
        result={d.pop('paper_row_id'):d for d in data}
        assert n==len(data)==len(result)
        return result

    profiles=rows('history_sources.csv',116)
    aux=rows('L4_auxiliary.csv',34)
    l_col=load(note(ROOT/'step8/02_feature_engineering/feature_contract.json'))['levels']
    b_col=load(note(ROOT/'step8_exp_1_2/00_protocol/model_protocol.json'))['levels']
    # Only ten deployment facts and eight workload facts are eligible. No X-derived columns.
    allowed={'x_hardware_gpu_model','diag_architecture_class','x_model_benchmark_weight_precision',
             'x_hardware_num_gpus','x_model_benchmark_total_params_billions',
             'x_model_benchmark_activated_params_billions','x_deployment_max_num_seqs',
             'x_deployment_tensor_parallel','x_deployment_data_parallel','x_deployment_expert_parallel',
             'x_workload_max_output_tokens'}
    allowed.update('x_workload_benchmark_input_tokens_'+k for k in ['mean','p50','p90','p95','min','max','std'])
    assert len(allowed)==18
    sources={}
    batches={}
    labels={}
    basis={}
    permissions={}
    rng=random.Random(167178)
    for level,spec in (l_col|b_col).items():
        is_b=level.startswith('B')
        kind='pair_id' if is_b else 'paper_row_id'
        ref='ref_paper_row_id' if is_b else 'paper_row_id'
        path=B/level/'history_inputs.parquet' if is_b else D/f'04_model_inputs/confirmatory/{level}/X_{level}.parquet'
        cols=[c for c in spec['columns'] if c!='rho_request']
        selected=[c for c in cols if c in allowed]
        if level in ('B0','B1','B2','B3'):
            assert not set(cols)-allowed
        permissions[level]=selected
        meta=[kind,ref,'rho_request'] if is_b else [kind,'diag_model_id']
        frame=pd.read_parquet(note(path),columns=meta+selected)
        assert frame[kind].is_unique and frame[kind].notna().all()
        if level=='L0':
            assert set(frame[kind])==set(profiles)
        if level=='L4':
            assert set(frame[kind])==set(aux)
        records=frame.to_dict('records')
        rng.shuffle(records)
        batches[level]=[]
        for row in records:
            key,rid=row[kind],row[ref]
            profile=profiles[rid]
            if not is_b:
                assert row['diag_model_id']==profile['model_id']
            ticket=f'{rng.getrandbits(128):032x}'
            assert ticket not in labels
            labels[ticket]=dict(level=level,key=key,reference=rid)
            facts={c:row[c] for c in selected}
            source={'features':facts}
            if level not in ('B0','B1','B2','B3'):
                source['gpu_profile_id']=profile['gpu_profile_id']
            if level in ('L2','L3','L4','B5'):
                assert profile['config_status']=='available'
                source['context']={'model_profile':{k:profile[k] for k in ('model_id','config_revision')}}
            if level=='L4':
                a=aux[rid]
                model=profile['model_id'].replace('/','--')
                assert a['config_path']==model+'/config.json'
                assert a['static_deployment'].endswith('--'+model+'--'+facts['x_hardware_gpu_model']+'.yaml')
                cfg=load(note(SRC/'step3/data/static_models'/a['config_path']))
                architecture=cfg.get('text_config',cfg)
                assert architecture['model_type']==a['x_model_model_type']
                if architecture['model_type']=='qwen3_moe':
                    assert architecture['moe_intermediate_size']==int(a['x_model_moe_intermediate_size'])
                    assert architecture['num_experts_per_tok']==int(a['x_model_active_expert_count'])
                    assert a['shared_absence_basis']=='transformers4571_modeling_qwen3_moe'
                else:
                    assert architecture['model_type']=='gemma3_text' and a['shared_absence_basis']=='not_required_dense'
                    assert a['x_model_moe_intermediate_size']==a['x_model_active_expert_count']==''
                deployment=note(SRC/'method_evidence'/a['static_deployment'])
                y=parse_deployment_dtype(deployment.read_text(encoding='utf8'))
                assert a['dtype']==y.get('dtype','auto') and a['kv_cache_dtype']==y.get('kv-cache-dtype','auto')
                source['context']['static_deployment']=a['static_deployment']
                source['context']['deployment_dtype']={'dtype':a['dtype'],'kv-cache-dtype':a['kv_cache_dtype']}
                basis[rid]=dict(**a,yaml_extracted=y,config_revision=profile['config_revision'])
            h=digest(source)
            assert sources.setdefault(h,source)==source
            item={'ticket':ticket,'source':h}
            if is_b:
                item['rho_request']=row['rho_request']
            batches[level].append(item)
    assert len(labels)==3050 and len(basis)==34 and len(batches)==12
    gap=D/'04_model_inputs/development/L1/X_L1.parquet'
    data=pd.read_parquet(note(gap),columns=['paper_row_id']+l_col['L1']['columns'])
    gap_row,=data.loc[data.paper_row_id=='P0037',l_col['L1']['columns']].to_dict('records')
    blind=dict(batches=batches,sources=sources,gap=gap_row)
    save(out/'history_blind.json',blind)
    save(out/'history_ids.json',labels)
    save(out/'preparation.json',dict(files=files,permissions=permissions,auxiliary=basis,
               aux_counts=Counter(d['x_model_model_type'] for d in basis.values()),
               records=len(labels),source_keys=len(sources),input_digest=digest(blind),labels_digest=digest(labels)))
    print('Selected input columns and checked L4 evidence for',len(labels),'rows,',len(sources),'unique source bundles',flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    opt=parser.parse_args()
    folder=opt.out.resolve()/'evidence/gpu'
    folder.mkdir(parents=True,exist_ok=True)
    main(folder)

