"""Read-only binding to the six Step8 pipelines and the locked ratio API. No training code."""
from base6 import *
from functools import lru_cache
sys.dont_write_bytecode=True
os.environ['MPLCONFIGDIR']=str(R/'.runtime/mpl')
for path in (ROOT,E/'scripts',ROOT/'step5/.packages'):
    if str(path) not in sys.path:sys.path.append(str(path))
PINS=js(R/'src/artifact_pins.json')
FIELDS='x_deployment_max_num_seqs x_hardware_gpu_model x_hardware_num_gpus x_model_benchmark_total_params_billions x_model_benchmark_activated_params_billions x_model_benchmark_weight_precision diag_architecture_class'.split()
LEVELS='L0 L0A L1 L2 L3 L4'.split()
IDS=['paper_row_id','run_key','diag_model_id']
inputs={}
def require(v,msg):
    if not v:raise ValueError(msg)
def verified(p,h=None,usage='冻结模型的输入与版本',predict=True):
    key=rel(p);want=h or PINS.get(key)
    if not p.is_file():raise FileNotFoundError('缺冻结文件 '+key)
    if not want or digest(p)!=want:raise ValueError('冻结摘要不符 '+key)
    inputs[key]=source(p,'文件摘要或模型键',usage,predict)
    return p
def readjs(p,h=None):return js(verified(p,h))
@lru_cache(None)
def record(level):
    require(level in LEVELS,'无此信息层')
    rec=readjs(S/'08_confirmatory/predictions_frozen_receipt.json')
    a,=[x for x in rec['records']if x['role']=='Candidate_'+level]
    require(not rec['actual_y_read'] and rec['status']=='PASS','预测回执')
    return rec,a
@lru_cache(None)
def frozen(level):
    import pandas as pd
    _,a=record(level)
    data=pd.read_parquet(verified(S/a['relative_path'],a['prediction_sha256'],'逐键预测与工件输出对照'))
    require(data.paper_row_id.is_unique and len(data)==a['n_rows'],'重复或缺失的绝对预测')
    return data.set_index('paper_row_id',drop=False)
@lru_cache(None)
def design(level):
    import pandas as pd
    rec,a=record(level)
    ck=readjs((S/a['relative_path']).with_suffix('.receipt.json'),a['checkpoint_sha256'])
    require(ck['prediction_sha256']==a['prediction_sha256'] and not ck['actual_y_read'],'历史确认标签')
    ff=readjs(S/'07_final_fit/all_final_fits_receipt.json',rec['all_final_fits_receipt_sha256'])
    registry=S/'07_final_fit/final_fit_registry.json'
    if not registry.is_file():raise FileNotFoundError('缺冻结文件 '+rel(registry))
    fits=js(registry)
    h=fits.pop('content_sha256')
    canon=hashlib.sha256(json.dumps(fits,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    require(canon==h==ff['final_registry_sha256'],'训练登记规范化内容摘要')
    inputs[rel(registry)]=source(registry,'fit_id','冻结登记，去自指字段的规范化内容摘要',True)
    use,=[f for f in fits['fits'] if f['fit_id']==a['fit_id']]
    stamp,=[t['audit']for t in ff['results'] if t['fit_id']==a['fit_id']]
    home=S/use['relative_dir']
    entry=readjs(home/'completion_receipt.json',stamp['completion_sha256'])
    mh=entry['files']['full_fit/model_pipeline.joblib']
    d=S/'01_data/04_model_inputs/confirmatory'/level
    mf=d/'data_manifest.json'
    if not mf.is_file():raise FileNotFoundError('缺冻结文件 '+rel(mf))
    m=js(mf)
    inputs[rel(mf)]=source(mf,level,'特征文件摘要经冻结确认指纹复核',True)
    req={k:v for k,v in a.items()if k not in ('prediction_sha256','checkpoint_sha256','n_rows','n_models')}
    token=dict(authority=rec['confirmatory_stage_sha256'],request=req,x_sha256=m['x_sha256'],model_sha256=mh)
    sign=hashlib.sha256(json.dumps(token,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    require(sign==ck['fingerprint'],'工件与输入未匹配历史检查点')
    # The checkpoint binds the expected model digest, not a requirement to have the binary for E2.
    fp=home/'full_fit/model_pipeline.joblib'
    inputs.setdefault(rel(fp),source(fp,'fit_id','仅登记期望工件，尚未调用',False))
    xp=verified(d/('X_'+level+'.parquet'),m['x_sha256'],'历史事前特征，无标签')
    data=pd.read_parquet(xp)
    cols=readjs(S/'02_feature_engineering/feature_contract.json')['levels'][level]['columns']
    require(list(data.columns)==IDS+cols and data.paper_row_id.is_unique,'特征契约')
    require(len(data)==a['n_rows'],'特征数量不符')
    return data.set_index('paper_row_id',drop=False),cols,fp,mh
@lru_cache(None)
def pipeline(level):
    import joblib
    for k,v in PINS.items():
        if k.startswith('step8/') and k.endswith('.py'):verified(ROOT/k,v,'冻结预处理和目标还原')
    _,_,f,h=design(level)
    return joblib.load(verified(f,h,'仅推理，历史模型'))
def infer(level,X):
    import numpy as np
    from threadpoolctl import threadpool_limits
    pipe=pipeline(level)
    from step8.scripts.metrics import restore_total
    _,a=record(level)
    cols=design(level)[1]
    require(list(X.columns)==cols,'只允许契约中列名和顺序')
    with threadpool_limits(limits=1):
        raw=pipe.predict(X)
    w=restore_total(raw,X['x_hardware_num_gpus'].to_numpy(),a['target_strategy'])
    require(np.isfinite(w).all() and (w>0).all(),'非正功率')
    return w
@lru_cache(None)
def ratio_api():
    for name in ('ratio_methods.py','predict_power_ratio.py'):
        verified(E/'scripts'/name,usage='原相对功率推理与邻域判定')
    lock=readjs(E/'03_modeling/candidate_lock.json')
    require(lock['primary']=='B3_extra_trees','相对候选变更')
    fn='full__'+lock['primary']+'.joblib'
    verified(E/'03_modeling/artifacts'/fn,lock['artifact_hashes'][fn],'原相对模型与支持域')
    import predict_power_ratio as api
    require(Path(api.__file__).resolve()==E/'scripts/predict_power_ratio.py','相对API来源不符')
    return api.predict_power_ratio
def spec(row):
    return {k:clean(row[k]) for k in FIELDS}
def variable(rho,attrs):
    api=ratio_api()
    ans=api(relative_request_load=rho,reference_pre_features=attrs,regime='backlogged_reference' if rho==1 else 'variable_load')
    require(ans['predicted_power_W'] is None and ans['transfer_validation_status']=='not_yet_validated','实测锚点不得进入')
    return ans
@lru_cache(None)
def ratios():
    import pandas as pd
    data=pd.read_parquet(verified(E/'04_evaluation/predictions.parquet',usage='仅历史 X 负荷及预测比，不读功率标签'),columns=['split','support','candidate_id','pair_id','ref_paper_row_id','model_id','gpu_model','gpu_count','rho_request','k_hat','api_support_status'])
    data=data[(data.split=='confirmatory')&(data.support=='full')&(data.candidate_id=='B3_extra_trees')]
    require(data.pair_id.is_unique and len(data)==415,'相对键错误')
    return data.set_index('pair_id',drop=False)
def numeric(v):return type(v) in (float,int) and math.isfinite(v)
def predict(q):
    """P requires rho or explicit supply. replay is X. No measured W argument is accepted."""
    import pandas as pd
    require(type(q) is dict and not set(q)-{'ref_id','level','method','rho','pair_id','regime','features','plan_req_s','capacity_req_s','capacity_source'},'锚点未知字段，禁止混入实测标签')
    method=q.get('method','artifact');level=q.get('level','L1')
    require(method in ('artifact','frozen','replay') and level in LEVELS,'锚点来源或层级')
    pair=q.get('pair_id');ref=q.get('ref_id');rho=q.get('rho')
    raw=q.get('features');info='P';support=None;ratio=None;warnings=['固定部署真实到达率迁移未经验证']
    if 'features' in q and 'ref_id' in q:raise ValueError('不可同时给出部署键和新工作负载')
    if method=='replay':
        require(isinstance(pair,str) and pair in ratios().index and not set(q)-{'pair_id','level','method'},'历史键或额外输入冲突')
        hit=ratios().loc[pair];ref=hit.ref_paper_row_id;rho=float(hit.rho_request);info='X'
        support=hit.api_support_status
        if support=='observed_neighbourhood':ratio=float(hit.k_hat)
    else:
        require('pair_id' not in q,'历史配对仅用于 X')
    for k in ('rho','plan_req_s','capacity_req_s'):
        if k in q and q[k] is not None:require(numeric(q[k]) and q[k]>=0,'需求取值 '+k)
    if 'capacity_req_s' in q or 'capacity_source' in q:
        require(q.get('capacity_req_s',0)>0 and isinstance(q.get('capacity_source'),str) and q['capacity_source'].strip() and numeric(q.get('plan_req_s')),'参考容量缺独立来源、计划率或正数')
        v=q['plan_req_s']/q['capacity_req_s']
        require(rho is None or math.isclose(rho,v,abs_tol=1e-12,rel_tol=1e-12),'相对负荷与容量矛盾')
        rho=v
    if q.get('regime')=='backlogged_reference':
        require(rho in (1,None) and 'plan_req_s' not in q,'充分供应点定义矛盾')
        rho=1.
    elif 'regime' in q:require(q['regime']=='variable_load' and rho!=1,'变需求定义冲突')
    if raw is not None:
        require(method=='artifact' and not ref and level=='L1' and type(raw) is dict,'新部署使用完整 L1 事前契约')
        cols=design(level)[1]
        require(set(raw)==set(cols),'新部署 L1 必须给足契约字段，不得混入身份和标签')
        header=readjs(S/'02_feature_engineering/feature_contract.json')
        for f in header['features']:
            k=f['feature_name']
            if k in raw:
                if k=='x_hardware_precision_matched_peak_compute_tflops' and raw[k] is None:continue
                require((isinstance(raw[k],str) and bool(raw[k].strip())) if f['kind']=='categorical' else numeric(raw[k]) and raw[k]>0,'新部署特征 '+k)
        base=pd.Series(raw);model='user_profile'
        for k in ('x_hardware_num_gpus','x_deployment_max_num_seqs','x_deployment_tensor_parallel','x_deployment_data_parallel','x_deployment_expert_parallel'):
            require(int(raw[k])==raw[k],'应为整数 '+k)
        raw=raw.copy()
        check_features(raw)
        peak='x_hardware_precision_matched_peak_compute_tflops'
        if raw[peak] is None:raw[peak]=float('nan')
        profile='profile_'+hashlib.sha256(json.dumps(q['features'],sort_keys=True).encode()).hexdigest()[:16]
        w=float(infer(level,pd.DataFrame([raw],columns=cols))[0])
        warnings.append('用户特征推理，绝对模型对该新部署无独立验证')
    else:
        require(isinstance(ref,str) and ref in frozen('L1').index,'不认识的部署键')
        profile=ref
        row=frozen('L1').loc[ref]
        model=row.diag_model_id
        if method=='replay':
            require(row.num_gpus==hit.gpu_count and row.diag_model_id==hit.model_id,'冻结部署不一致')
            base={'x_hardware_num_gpus':int(hit.gpu_count),'x_hardware_gpu_model':hit.gpu_model}
        else:
            base=design('L1')[0].loc[ref]
            require(base.run_key==row.run_key and base.diag_model_id==row.diag_model_id,'特征与冻结记录身份不符')
        w=None
        if ref in frozen(level).index:
            chosen=frozen(level).loc[ref]
            require(chosen.run_key==row.run_key and chosen.diag_model_id==model,'冻结层间身份冲突')
            if method=='artifact':
                data,cols,_,_=design(level)
                require(data.loc[ref].run_key==chosen.run_key and data.loc[ref].diag_model_id==model,'工件与部署键冲突')
                w=float(infer(level,data.loc[[ref],cols])[0])
            else:w=float(frozen(level).loc[ref,'y_pred_total'])
    regime='backlogged_reference' if rho==1 else 'variable_load'
    why=[]
    if w is None:why.append('该层无参考部署绝对输出')
    if rho is None:support='need_relative_load';why.append('缺相对需求或有依据的参考容量，可给相对情景')
    elif rho==0:support='idle_separate';why.append('零需求需另核待机或空闲功率')
    elif rho>1:support='overload';why.append('超出容量研究域')
    elif method!='replay':
        ans=variable(rho,spec(base))
        ratio=ans['predicted_power_ratio'];support=ans['support_status'];warnings+=ans['warnings']
    if ratio is None:why.append(support)
    return dict(source='predicted',method=method,info_mode=info,model_id=model,level=level,
        prediction_key=(pair or profile)+'/'+level+'/'+str(rho),gpu_count=int(base['x_hardware_num_gpus']),
        gpu_model=base['x_hardware_gpu_model'],regime=regime,rho=rho,reference_W=w,k=ratio,
        G_group_W=w*ratio if w is not None and ratio is not None else None,
        support_status=support,warnings=list(dict.fromkeys(warnings)),reason='；'.join(why),
        overload_ratio=rho-1 if rho and rho>1 else None,transfer_validation_status='not_yet_validated')
def check_features(x):
    # Validate the hardware catalog against the pinned pre-run matrix. A missing H100/4-bit peak stays unknown.
    catalog=design('L1')[0]
    group=catalog[(catalog.x_hardware_gpu_model==x['x_hardware_gpu_model']) & (catalog.x_model_benchmark_weight_precision==x['x_model_benchmark_weight_precision'])]
    require(len(group)>0,'卡型或精度无冻结规格依据')
    require(x['diag_architecture_class'] in set(catalog.diag_architecture_class),'未知模型架构口径')
    for suffix in ('rated_power_w','hbm_capacity_gb','hbm_bandwidth_gbps','precision_matched_peak_compute_tflops','interconnect_bandwidth_gbps'):
        name='x_hardware_'+suffix
        v,=group[name].unique()
        require((math.isnan(v) and x[name] is None) or x[name]==v,'硬件代理与冻结口径冲突 '+name)
    g=x['x_hardware_num_gpus'];a=x['x_model_benchmark_activated_params_billions'];p=x['x_model_benchmark_total_params_billions']
    require(a<=p,'激活参数多于总参数')
    r=x['x_p5_model_parallel_gpus_per_replica']
    require(r*x['x_deployment_data_parallel']==g and x['x_deployment_tensor_parallel']<=r and x['x_deployment_expert_parallel']<=g,'并行与物理卡映射冲突')
    require(x['x_p5_precision_bits']=={'bfloat16':16,'fp8':8,'mxfp4':4}.get(x['x_model_benchmark_weight_precision']),'精度位宽不一致')
    require(r<=g and int(r)==r,'模型并行卡数')
    def close(k,v):require(math.isclose(x[k],v,rel_tol=1e-8,abs_tol=1e-9),'派生量冲突 '+k)
    close('x_hardware_aggregate_rated_power_w',g*x['x_hardware_rated_power_w'])
    close('x_p5_max_num_seqs_per_gpu',x['x_deployment_max_num_seqs']/g)
    close('x_p5_active_param_ratio',a/p)
    for s,count in [('',p),('active_',a)]:
        n=count*1e9*x['x_p5_precision_bits']/8
        close('x_p5_'+s+'weight_bytes_total',n)
        close('x_p5_'+s+'weight_bytes_per_model_parallel_gpu',n/r)
        close('x_p5_'+s+'weight_hbm_ratio',n/r/(x['x_hardware_hbm_capacity_gb']*1e9))
