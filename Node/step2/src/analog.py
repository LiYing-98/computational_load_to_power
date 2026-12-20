"""Deliberately small holdout comparisons. No fitted default across accelerator families."""
from base import *
from itertools import combinations
ARCH={'P01':'Hopper','P04':'Hopper','P06':'Blackwell','P08':'Ampere','P09':'Ampere','P10':'Ampere','P15':'Ada','P17':'Ada','P18':'Ampere','P22':'Turing'}
def holdouts(params):
    index=csvindex(params,'parameter_id')
    sets=[]
    def row(study,k,s,v,cap,keys,n):
        sets.append(dict(study=study,device_id=k,state=s,product_group='A100' if k in ('P08','P09','P10') else k,architecture=ARCH[k],actual_W=v,cap_W=float(cap),source_keys=keys,physical_cards=n))
    # For A1, repeated pre-load windows on the same device are averaged first.
    controls=[i for i in get('audit/control_windows.csv') if i['state']=='S0']
    for (k,),v in groups(controls,'device_id').items():
        sub=[st.mean(vec(t,'mean_W'))for t in groups(v,'device_key').values()]
        row('A1_bare',k,'S0',st.mean(sub),v[0]['power_limit_W'],' '.join(sorted(set(q['device_key']for q in v))),len(sub))
    for k in ['P01','P08']:
        a=index['A1_perf_boost_'+('h100_sxm' if k=='P01' else 'a100_sxm4')+'_vllm_baseline']
        row('A1_Qwen7_TP1',k,'S1',a['mid_W'],a['power_limit_W'],a['parameter_id'],1)
    for i in params:
        k=i['device_id'];pid=i['parameter_id']
        if pid.startswith('A4post_'):row('A4_post',k,'M-post',i['mid_W'],i['power_limit_W'],pid,1)
        if pid.startswith('OFF_boards_'):row('A4_offline',k,'M-engine',i['mid_W'],i['power_limit_W'],pid,i['n'])
    dump('audit/loo_inputs.csv',sets)
    errors=[]
    for (study,),items in groups(sets,'study').items():
        for rule in ['product_group','architecture']:
            for t in items:
                donors=[q for q in items if q[rule]!=t[rule]]
                check(all(x['state']==t['state'] and x['product_group']!=t['product_group'] for x in donors))
                # Same commercial model in two form factors never gets two votes.
                train=[]
                for (group,),v in groups(donors,'product_group').items():
                    train.append((group,st.mean(vec(v,'actual_W')),st.mean(vec(v,'cap_W'))))
                cap=t['cap_W']
                def predict():
                    if not train:return [None]*3
                    median=st.median(y for _,y,_ in train)
                    ratio=cap*st.median(y/c for _,y,c in train)
                    slopes=[(y1-y0)/(c1-c0) for (_,y0,c0),(_,y1,c1) in combinations(train,2) if c1!=c0]
                    difference=st.median(y+st.median(slopes)*(cap-c) for _,y,c in train) if slopes else None
                    return median,ratio,difference
                for method,y in zip(('median','cap_ratio','pair_slope'),predict()):
                    error=y-t['actual_W'] if y is not None else None
                    errors.append(dict(study=study,state=t['state'],holdout=rule,target=t['device_id'],held_group=t[rule],excluded=' '.join(r['device_id']for r in items if r[rule]==t[rule]),train_devices=' '.join(r['device_id']for r in donors),train_groups=len(train),method=method,actual_W=t['actual_W'],pred_W=y,bias_W=error,abs_error_W=abs(error) if y is not None else '',APE_pct=100*abs(error)/t['actual_W'] if y is not None else '',bias_kW_100=error/10 if y is not None else '',bias_kW_1000=error,negative_or_over_limit=y is not None and (y<0 or y>cap),status='无不同限额对或供体' if y is None else '未裁剪，仅反推诊断'))
    dump('analysis_holdouts.csv',errors)
    summary_rows=[]
    for (study,rule,method),v in groups(errors,'study','holdout','method').items():
        valid=[x for x in v if x['pred_W'] is not None]
        summary_rows.append(dict(study=study,holdout=rule,state=v[0]['state'],method=method,devices=len(v),evaluable=len(valid),groups=len(set(x['held_group'] for x in valid)),MAE_W=st.mean(vec(valid,'abs_error_W')) if valid else None,MAPE_pct=st.mean(vec(valid,'APE_pct')) if valid else None,max_abs_W=max(vec(valid,'abs_error_W'))if valid else None,mean_error_W=st.mean(vec(valid,'bias_W'))if valid else None,nonphysical=sum(x['negative_or_over_limit'] for x in valid),note='SKU等权，A100不同形态同折。仅本协议内，非外部盲测'))
    dump('analysis_holdout_summary.csv',summary_rows)
    return summary_rows
def estimate(params,put,pair):
    summary_rows=holdouts(params)
    p=csvindex(params,'parameter_id')
    estimates=[]
    def transfer(name,target,source,sku,limit,link,reason,lost,prefer=4):
        r=p[source];v=r['mid_W'];cap=float(r['power_limit_W'])
        check(r['device_id']!=target and r['grade'] in ['A','B'])
        n=r['equivalent_cards']
        check(r['low_W']!='' and r['high_W']!='')
        # Construct an observable envelope. This bounds donor variation ONLY.
        lo=min(r['low_W'],v*limit/cap);hi=max(r['high_W'],v*limit/cap)
        note=('供体原范围，仅情景回放' if limit==cap else '供体范围与限额比例备选的包络')+'，不含未知迁移偏差'
        condition='未验证类比。'+reason+'。只限'+sku+'、'+r['deployment']+'。'+lost
        ident='C_'+name
        put(ident,target,r['state'],'C',v,'类比自'+r['source_family'],'analog','audit/transfers.csv / '+ident,sku+'，'+r['deployment'],'同态近邻原值移用，中心不按额定比例调整',condition,r['n'],'未验证类比',cards=n,lo=lo,hi=hi,span=note,version='v1.1 / '+r['version'],model=r['model'],software=r['software'],policy=r['policy'],power_limit=limit,scope=r['scope'],round=2,obs='供体 '+r['sample_meaning']+'。目标实测数0',port=r['measurement'],assume='板级功耗策略和空闲时钟相近，实际限额与假设一致',ban='不作供电保证，不当目标实测，不外推其他板，'+lost,pref=prefer,donors=source,extra='误差压力另列，供体范围不能作为目标置信区间')
        estimates.append(dict(parameter_id=ident,device_id=target,sku=sku,state=r['state'],target_cap_assumption_W=limit,donor=source,donor_id=r['device_id'],source_family=r['source_family'],evidence=r['source_id'],shape_basis=link,donor_cap_W=cap,source_low_W=r['low_W'],source_high_W=r['high_W'],central_W=v,low_W=lo,high_W=hi,scenario=note,reason=reason,invalid_if=lost,alternative_by_cap_W=v*limit/cap,hypothetical_bias_W=20,minus_stress_W=max(0,v-20),plus_stress_W=v+20,protocol_validation='未验证类比，遮蔽检验不含目标',observations_on_target=0))
        return ident
    a='A1_perf_boost_a100_sxm4_';h='A1_perf_boost_h100_sxm_'
    hb='OFF_boards_P01_700_Meta-Llama-3.1-8B';ab='OFF_boards_P08_400_Meta-Llama-3.1-8B'
    sxm80=('A800 SXM4 80GB',400,'A800sxm.html / A100 80GB SXM4','同为 Ampere 80GB SXM4，按400W策略','互联时钟、后台负载、显存节能与供体不同时失效')
    hopper=('H800 SXM5 80GB',700,'H800sxm.html / H800log.pdf','同为 Hopper 80GB SXM，按700W策略','限额或互联功率策略改变时失效，不给 PCIe 或 NVL')
    ada=('L40 PCIe 48GB',300,'L40.html / ID_P15','同为 Ada 48GB PCIe，L40 限额较低','若静态时钟随限额不同，原值可能偏高。显示输出、vGPU和主动散热禁用')
    for k,before,after,off,basis in [('P12',a+'bare',a+'vllm_baseline',ab,sxm80),('P13',h+'bare',h+'vllm_baseline',hb,hopper)]:
        x=transfer(k+'_S0',k,before,*basis,prefer=1)
        y=transfer(k+'_S1',k,after,*basis,prefer=1)
        transfer(k+'_engine',k,off,*basis)
        pair('estimated_'+k,k,'analog',x,y,p[before]['mid_W'],p[after]['mid_W'],1,'同一供体单卡，目标假定同组','默认 TP1','同源反事实，仅比较假设情景，非实测配对',True,'C')
    transfer('P13_post','P13','A4post_P01',*hopper)
    transfer('P12_pcie','P12','A1_a100_dose_response_bare_idle','A800 PCIe 80GB',300,'A800log.html / J19:0','同为 Ampere PCIe 80GB，按300W限额','SXM 或40GB主动散热版禁用')
    transfer('P16_bare','P16','A1_l40s_dose_response_bare_idle',*ada)
    transfer('P16_model','P16','A1_l40s_model_validation_real_model_qwen-7b',*ada)
    transfer('P16_ctx','P16','A1_l40s_dose_response_phase1_0gb',*ada)
    transfer('P08_post','P08','A4post_P09','A100 SXM4 80GB',400,'NERSC.html / A4_gpu-energy_plan.json','同为 SXM4 400 W，低批量模型可容纳于两版','40到80 GB 显存差异可能低估，禁用于500W或PCIe')
    transfer('P09_engine','P09',ab,'A100 SXM4 40GB',400,'NERSC.html / NERSC-SXM.html','同为 SXM4 400 W，仅当 Llama3.1 8B 能全放入显存且引擎配置相同','显存减半可能高估或改变缓存行为。CPU卸载和容量不足时禁用')
    dump('audit/transfers.csv',estimates)
