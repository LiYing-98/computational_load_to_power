"""Pure supplementary-only ex-ante transformations; no source/result I/O."""
import math
import numpy as np
from .features import mechanism_state


def length_statistics(lengths,prefix):
    values=np.asarray(lengths,dtype=float)
    if values.ndim!=1 or not len(values) or not np.isfinite(values).all() or (values<0).any():
        raise ValueError('invalid per-request length vector')
    mean=float(values.mean());second=float(np.mean(values**2));std=float(values.std())
    return {prefix+key:value for key,value in dict(mean=mean,p50=float(np.quantile(values,.5)),
        p90=float(np.quantile(values,.9)),p95=float(np.quantile(values,.95)),min=float(values.min()),
        max=float(values.max()),std=std,second_moment=second,rms=math.sqrt(second),cv=std/mean if mean>0 else float('nan')).items()}


def gpqa_prompt(question,choices):
    if not isinstance(question,str) or len(choices)!=4 or not all(isinstance(x,str) for x in choices):
        raise ValueError('GPQA request fields missing')
    return 'What is the correct answer to the following question: '+question+'\n\nChoices:'+''.join(
        '\n('+letter+') '+choice.strip() for letter,choice in zip('ABCD',choices))


def text_statistics(task,requests):
    chars=[];bytes_=[]
    for request in requests:
        if task=='sourcegraph-fim':parts=[request['prefix'],request['suffix']]
        elif task in ('gpqa','lm-arena-chat'):
            value=request['prompt'];parts=value if isinstance(value,list) else [value]
        else:raise ValueError('unknown raw request task')
        if not parts or not all(isinstance(x,str) for x in parts):raise ValueError('raw inputs must be strings')
        chars.append(sum(map(len,parts)));bytes_.append(sum(len(x.encode('utf-8')) for x in parts))
    selected={'mean','p50','p90','p95','max','std','second_moment'}
    return {k:v for kind,values in (('characters',chars),('utf8_bytes',bytes_))
            for k,v in length_statistics(values,'x_supp_'+kind+'_').items() if k.removeprefix('x_supp_'+kind+'_') in selected}


EXTENDED_RAW=('x_model_sliding_window','x_model_shared_expert_count','x_model_shared_expert_intermediate_size',
              'x_model_hybrid_pattern','x_model_hybrid_mamba_layer_count','x_model_hybrid_attention_layer_count','x_model_hybrid_mlp_layer_count')


def extended_static(config,row):
    result={name:row.get(name,float('nan')) for name in EXTENDED_RAW}
    for mechanism,short in (('sliding_window','window'),('shared_expert','shared')):
        state=mechanism_state(config,mechanism)
        result['x_supp_'+short+'_state']=state['state']
        result['x_supp_'+short+'_value']=float(state['value']) if state['value'] is not None else float('nan')
    return result


def old_physics(row):
    def div(a,b):return a/b if math.isfinite(a) and math.isfinite(b) and b>0 else float('nan')
    mp=float(row['x_p5_model_parallel_gpus_per_replica']);capacity=float(row['x_hardware_hbm_capacity_gb'])*1e9
    flops=sum(float(row['x_p5_'+name+'_flop_per_request']) for name in ('prefill_projection','prefill_attention','prefill_mlp'))
    compute=div(flops,float(row['x_hardware_precision_matched_peak_compute_tflops'])*1e12*mp)
    weight=float(row['x_p5_weight_bytes_per_model_parallel_gpu']);kv=div(float(row['x_p5_kv_mean_request_bytes']),mp)
    memory=div(weight+kv,float(row['x_hardware_hbm_bandwidth_gbps'])*1e9)
    return dict(x_supp_old_compute_time_proxy_s=compute,x_supp_old_memory_time_proxy_s=memory,
                x_supp_old_weight_capacity_ratio=div(weight,capacity),x_supp_old_kv_capacity_ratio_mean=div(kv,capacity),
                x_supp_old_compute_to_memory_pressure_ratio=div(compute,memory))


def stress_splits(frame):
    if set(frame.split)!={'development'}:raise ValueError('post-hoc stress only Development')
    cases=[]
    for field,kind in (('diag_parent_lineage','leave_parent_lineage_out'),('diag_architecture_class','architecture_holdout')):
        for value in sorted(frame[field].dropna().unique()):
            test=frame.loc[frame[field].eq(value)];train=frame.loc[~frame[field].eq(value)]
            cases.append(dict(kind=kind,value=str(value),train_keys=sorted(train.run_key),test_keys=sorted(test.run_key),
                              fixed_full_development_hyperparameters=True))
    for task,part in frame.groupby('x_protocol_task',sort=True):
        for lineage in sorted(part.diag_parent_lineage.dropna().unique()):
            cases.append(dict(kind='within_task_lineage',value=str(task)+'/'+str(lineage),
                train_keys=sorted(part.loc[~part.diag_parent_lineage.eq(lineage),'run_key']),
                test_keys=sorted(part.loc[part.diag_parent_lineage.eq(lineage),'run_key']),
                fixed_full_development_hyperparameters=True))
    for case in cases:
        train=frame.loc[frame.run_key.isin(case['train_keys'])];test=frame.loc[frame.run_key.isin(case['test_keys'])]
        if set(train.diag_model_id)&set(test.diag_model_id):raise ValueError('stress model overlap')
        case['train_models']=int(train.diag_model_id.nunique());case['test_models']=int(test.diag_model_id.nunique())
        case['status']='READY' if case['train_models']>=2 and case['test_models']>=1 else 'NOT_APPLICABLE'
        case['reason']=None if case['status']=='READY' else 'fewer than2training models or zero heldout models'
    return cases
