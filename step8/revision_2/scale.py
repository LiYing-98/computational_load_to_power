"""Metering identities on explicitly synthetic inputs. No outcomes are scored here."""
import json
import pandas as pd
import numpy as np
from .core import HERE,ROOT,LEVELS,E,read,save,sha,check,N
from . import predict as new
from step8.revision import predict as old


def expand(row,n):
    r=dict(row)
    r[N]=n
    r['x_hardware_aggregate_rated_power_w']=n*r['x_hardware_rated_power_w']
    if 'x_deployment_data_parallel' in r:
        tp=min(2,n)
        r.update(x_deployment_tensor_parallel=tp,x_deployment_data_parallel=n//tp,
                 x_deployment_expert_parallel=1,x_deployment_max_num_seqs=48*n,
                 x_p5_model_parallel_gpus_per_replica=tp,x_p5_max_num_seqs_per_gpu=48.)
        for p in ('x_p5_','x_p5_active_'):
            share=r[p+'weight_bytes_total']/tp
            r[p+'weight_bytes_per_model_parallel_gpu']=share
            r[p+'weight_hbm_ratio']=share/(r['x_hardware_hbm_capacity_gb']*1e9)
    return r


def run():
    details=[];inputs={};examples={}
    for level in LEVELS:
        p=ROOT/'revision/examples'/(level+'.json')
        src=read(p)
        check(src[N]==2,'source must be the standard 2-GPU example')
        model=new.ReferencePower(level)
        prev=old.ReferencePower(level)
        examples[level]=model.predict(new.load_input(p)).iloc[0].to_dict()
        values=([1,2,4,8] if level=='L3' else [])+[16,32,64]
        rows=[expand(src,n) for n in values]
        inputs[level]=rows
        batch=pd.DataFrame(rows)
        latest=model.predict(batch)
        earlier=prev.predict(batch)
        if level!='L3':
            np.testing.assert_allclose(earlier.total_w,latest.total_w,rtol=1e-12,atol=1e-10)
        for i,(n,x) in enumerate(zip(values,rows,strict=True)):
            y=latest.iloc[i]
            single=model.predict(pd.DataFrame([x])[list(x)[::-1]]).iloc[0]
            np.testing.assert_allclose([single.native,single.total_w],[y.native,y.total_w],rtol=1e-12,atol=1e-10)
            check(y.total_w==y.native*n and np.isfinite(y.total_w),'scale multiplier')
            rated=x['x_hardware_aggregate_rated_power_w']
            changes={k:[src[k],v] for k,v in x.items() if src[k]!=v}
            details.append(dict(level=level,n_gpus=n,source='synthetic_no_labels',native=y.native,total_w=y.total_w,
                total_div_n=y.total_w/n,old_total_w=earlier.iloc[i].total_w,rated_w=rated,
                above_rated=y.total_w>rated,positive=y.physically_positive,fit_id=model.fit_id,sha256=model.sha256,
                changed_fields=json.dumps(changes,ensure_ascii=False)))
    check(len(details)==22 and sum(d['n_gpus']>=16 for d in details)==18,'synthetic coverage')
    pd.DataFrame(details).to_csv(E/'scale.csv',float_format='%.17g',index=False)
    save(E/'scale_inputs.json',inputs)
    save(E/'examples.json',examples)
    order=[]
    for api,level in [(old,'L3'),(new,'L3'),(new,'L2'),(old,'L2'),(new,'L3'),(old,'L3')]:
        row=api.load_input(ROOT/'revision/examples'/(level+'.json'))
        result=api.ReferencePower(level).predict(row).iloc[0].to_dict()
        check((result['target']=='T-total')==(api is old and level=='L3'),'target collision')
        order.append(result)
    check(order[0]==order[-1] and order[1]==order[-2] and order[2]==order[3]
          and order[0]['fit_id']!=order[1]['fit_id'],'version or level alias')
    save(E/'alternating.json',order)
    print('PASS 18 large deployments, 4 within observed card counts, 6 alternating calls')


if __name__=='__main__':
    run()
