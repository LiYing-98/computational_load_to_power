"""Independent inference from verified frozen artifacts; labels never passed to either predictor."""
from base6 import *
import anchor6 as A
import numpy as np
def build(out):
    contract=A.readjs(S/'02_feature_engineering/feature_contract.json')
    absrows=[];audit=[];feats=[];profiles=[]
    meaning=dict(L0='卡型、卡数、硬件目录代理、模型规模和权重精度；需明确板型，额定功率不是负荷',L0A='另需激活规模和稀疏结构，依赖公布模型口径，未披露时不能假定全激活',L1='另需并发上限及张量、数据、专家并行等部署决策。并发上限不等于实际到达率',L2='另需层、注意力、FFN、专家结构等模型配置，部分模型缺可验证元数据',L3='另需可事前复现的请求分布、分词、输入矩及输出上限，不能拿运行后实际输出代替',L4='另需结构与工作量共同完整，计算量和 KV 为代理，非实测性能计数器')
    for r in contract['features']:
        assert r['ex_ante_legal']
        k=r['feature_name'];first=r['level']
        feats.append(dict(feature=k,first_level=first,levels='|'.join(l for l in A.LEVELS if k in contract['levels'][l]['columns']),kind=r['kind'],unit=r['canonical_unit'],formula=r['formula'],origin=r['raw_source_file'],source_columns=r['raw_source_fields'],availability=meaning[first],B3_needed=k in A.FIELDS,unknown=r['unknown_rule'],na_rule=r['structural_na_rule']))
    for level in A.LEVELS:
        _,a=A.record(level);data,cols,f,h=A.design(level)
        # Predict on the contracted pre-run columns only, with run IDs removed.
        pred=A.infer(level,data[cols]);frozen=A.frozen(level)
        assert len(pred)==len(frozen) and set(data.index)==set(frozen.index)
        diff=[]
        for key,w in zip(data.index,pred):
            rec=frozen.loc[key];src=data.loc[key]
            assert src.run_key==rec.run_key and src.diag_model_id==rec.model_id
            delta=float(w)-rec.y_pred_total;diff.append(abs(delta))
            assert abs(delta)<=1e-6
            absrows.append(dict(level=level,paper_row_id=key,algorithm=a['algorithm'],fit_id=a['fit_id'],target_strategy=a['target_strategy'],gpu_count=rec.num_gpus,group_hat_W=w,frozen_W=rec.y_pred_total,diff_W=delta,labels_in_X=False))
        audit.append(dict(level=level,columns=len(cols),n=len(pred),models=frozen.model_id.nunique(),availability=meaning[level],artifact=rel(f),sha256=h,max_diff_W=max(diff),actual_label_input=False,formal=False))
    di,cols,_,_=A.design('L1')
    rr=A.ratios();api=[]
    for k,v in rr.sort_index().iterrows():
        attrs=A.spec(di.loc[v.ref_paper_row_id]);u=A.variable(float(v.rho_request),attrs)
        assert u['support_status']==v.api_support_status
        value=u['predicted_power_ratio'];supported=v.api_support_status=='observed_neighbourhood'
        assert supported==(value is not None)
        if supported:assert abs(value-v.k_hat)<1e-10
        api.append(dict(pair_id=k,ref_id=v.ref_paper_row_id,info_mode='X',rho=v.rho_request,status=v.api_support_status,api_k=value,offline_k=v.k_hat,diff=value-v.k_hat if supported else None,W_passed=False,warning='|'.join(u['warnings'])))
    assert len(absrows)==596 and len(api)==415 and sum(r['api_k'] is not None for r in api)==330
    for ref in ('P0010','P0123'):
        x=di.loc[ref,cols].to_dict()
        # No ref ID, filename or lookup supplied to this L1 profile call.
        for rho in [.1,.25,.5,.75,.9,1.]:
            d=A.predict(dict(method='artifact',level='L1',features=x,rho=rho))
            alternate=A.predict(dict(method='frozen',ref_id=ref,level='L1',rho=rho))
            assert abs(d['reference_W']-alternate['reference_W'])<1e-6 and d['k']==alternate['k']
            profiles.append(dict(ref_id=ref,model=di.loc[ref].diag_model_id,**{k:v for k,v in d.items() if k not in ['warnings','model_id']},warnings='|'.join(d['warnings']),measured_W_input=False,rho_origin='user_assumption',formal=False))
        save(out/'examples'/('profile_'+ref+'.json'),dict(op='node',state='S2',host_id='planned-01',deployment_id='layout-'+ref,scope='all',boundary='AC_input',installed_ids=[str(i) for i in range(int(x['x_hardware_num_gpus']))],active_gpu_ids=[str(i) for i in range(int(x['x_hardware_num_gpus']))],anchor=dict(method='artifact',features=x,level='L1',rho=.5),B_W=500,count=100,hours=8760))
    for name,rows0 in [('artifact_absolute',absrows),('artifact_ratio',api),('profile_grid',profiles),('feature_availability',feats),('artifact_summary',audit)]:
        write(out/'results'/(name+'.csv'),rows0)
    import catboost,xgboost
    save(out/'audit'/'backends.json',dict(catboost=catboost.__version__,xgboost=xgboost.__version__,preprocessing='Frozen pipeline.predict, Step8 restore_total, predict_power_ratio without watts',source='step5/.packages (read only)',retrained=False))
    write(out/'audit/anchor_sources.csv',list(A.inputs.values()))
    print('Absolute calls',len(absrows),'relative support checked',len(api),'profiles',len(profiles))
