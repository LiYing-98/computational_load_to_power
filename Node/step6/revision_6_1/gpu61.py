"""GPU 6.1. Reconstruct supported pairs and all scoring routes without fitting or deployment lookup."""
from pathlib import Path
import csv
import math
import hashlib
from fractions import Fraction
from collections import Counter, defaultdict

V = Path(__file__).resolve().parent
R = V.parent
LEVELS = ('L0','L0A','L1','L2','L3','L4')
ROUTES = ('A0','A1','A2','A3','A4','B1')
MAVERICK = 'meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8'
PIN = '97f513e05b0a472b990560408894d6b2159ef4fcfa2fa51fe47c006b1d2f8088'
FLAGS = dict(info_mode='X',formal=False,observed_event=False,independently_validated=False)


def verify(ok,key):
    if not ok:
        raise ValueError('GPU 复算差异 '+str(key))


def near(a,b,key):
    verify(math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-6),(key,a,b))


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as file:
        return list(csv.DictReader(file))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs(rel):
    mf=V/'manifest60.csv'
    verify(digest(mf)==PIN,'manifest60.csv')
    meta,=[r for r in read(mf) if r['path']==rel]
    path=R/rel
    verify(digest(path)==meta['sha256'],rel)
    return read(path)


def write(path, data):
    path.parent.mkdir(exist_ok=True,parents=True)
    header=list(data[0])
    with path.open('w',encoding='utf-8-sig',newline='')as file:
        output=csv.DictWriter(file,fieldnames=header,lineterminator='\n')
        output.writeheader()
        for d in data:
            verify(set(d)==set(header)and all(math.isfinite(v) if isinstance(v,float) else v not in ('NaN','nan','None','inf','-inf') for v in d.values()),(path,d))
            output.writerow(d)


def index(rows,keys):
    d={tuple(row[k] for k in keys):row for row in rows}
    verify(len(d)==len(rows),keys)
    return d


def split(rows,col):
    sets=defaultdict(list)
    for row in rows:
        sets[row[col]].append(row)
    return dict(sorted(sets.items()))


def assemble():
    # Derive average W and estimated request throughput from source components, then
    # match each ref and point separately to the absolute output for the given level.
    runs=inputs('results/gpu_runs.csv')
    run={v['paper_row_id']:v for v in runs}
    verify(len(run)==len(runs)==116,'distinct runs')
    for k,r in run.items():
        w=float(r['steady_state_energy_joules'])/float(r['steady_state_duration_seconds'])
        tok=w/float(r['energy_per_token_joules'])
        length=float(r['total_output_tokens'])/float(r['completed_requests'])
        near(w,r['P_total_W'],k)
        near(tok,r['Q_tok_s'],k)
        near(length,r['avg_output_len'],k)
        near(tok/length,r['Q_est_req_s'],k)
    absolute=index(inputs('results/absolute_runs.csv'),['level','paper_row_id'])
    parents=index(inputs('results/gpu_parents.csv'),['level','paper_row_id'])
    verify(len(absolute)==596 and len(parents)==696,'absolute lineage')
    for k,r in parents.items():
        verify((r['eligible']=='True')==(k in absolute),k)
        if k in absolute:
            a=absolute[k]
            verify(a['model_id']==r['model_id']==run[k[1]]['model_id'],k)
            near(a['pred_W'],r['y_pred_total'],k)
            near(a['actual_W'],run[k[1]]['P_total_W'],k)
    raw=index(inputs('results/gpu_pairs.csv'),['level','pair_id'])
    verify(len(raw)==2490,'grid')
    returned={lev:{}for lev in LEVELS}
    directions=[]
    for (lev,pid),r in sorted(raw.items()):
        ir,it=r['ref_paper_row_id'],r['point_paper_row_id']
        a,t=run[ir],run[it]
        verify(pid==ir+'_'+it and r['reference_curve_id']=='R_'+ir and ir!=it,pid)
        verify(a['run_key']==r['ref_run_key'] and t['run_key']==r['point_run_key'],pid)
        for field in ['scan_group_id','model_id','gpu_model','task']:
            verify(a[field]==r[field]==t[field]==raw['L1',pid][field],(pid,field))
        verify(a['num_gpus']==t['num_gpus']==r['gpu_count'],pid)
        verify(int(t['C'])<int(a['C']) and float(t['Q_est_req_s'])<float(a['Q_est_req_s']),pid)
        repeat=a['num_request_repeats']!=t['num_request_repeats']
        verify(str(repeat)==r['repeat_count_changed'],pid)
        for parent,role in [(a,'ref'),(t,'point')]:
            verify(parent['C']==r['C_'+role]and parent['num_request_repeats']==r[role+'_repeats'],pid)
            near(parent['Q_est_req_s'],r['Q_'+role],pid)
            near(parent['P_total_W'],r['P_'+role+'_total_W'],pid)
        ref,y=float(a['P_total_W']),float(t['P_total_W'])
        rho=float(t['Q_est_req_s'])/float(a['Q_est_req_s'])
        k=y/ref
        near(k,r['k_power'],pid)
        near(rho,r['rho_request'],pid)
        for col in ('k_hat','k_B1','api_support_status'):
            verify(r[col]==raw['L1',pid][col],(pid,col))
        b3,b1=float(r['k_hat']),float(r['k_B1'])
        available=all((lev,i)in absolute for i in [ir,it])
        supported=available and r['api_support_status']=='observed_neighbourhood'
        verify(str(available)==r['matched_both']and str(supported)==r['api_returnable']==str(bool(r['g_comb_supported_W'])),(lev,pid))
        near(ref*b3,r['g_cond_W'],pid)
        if not available:
            verify(not any(r[k]for k in ['g_comb_offline_W','e_ref_W','e_ratio_W','e_comb_W']),(lev,pid))
            continue
        x=float(absolute[lev,ir]['pred_W'])
        direct=float(absolute[lev,it]['pred_W'])
        # Equivalent product form, with no wattage passed to k.
        pred=dict(A0=x,A1=x*rho,A2=x*b3,A3=ref*b3,A4=direct,B1=x*b1)
        er=b3*(x-ref)
        ek=ref*(b3-k)
        e=pred['A2']-y
        s=ref-y
        cut=x-pred['A2']
        near(er+ek,e,pid)
        near(er**2+ek**2+2*er*ek,e**2,pid)
        near((x-ref)-e,cut-s,pid)
        recomputed=dict(g_ref_hat_W=x,g_point_hat_W=direct,g_const_W=x,g_linear_W=pred['A1'],g_comb_offline_W=pred['A2'],
                        g_B1_W=pred['B1'],e_ref_W=er,e_ratio_W=ek,e_comb_W=e,sq_ref_W2=er**2,sq_ratio_W2=ek**2,
                        cross_W2=2*er*ek,cut_measured_W=s,cut_A2_W=cut,cut_error_W=cut-s)
        for key,v in recomputed.items():
            near(v,r[key],(lev,pid,key))
        if supported:
            near(pred['A2'],r['g_comb_supported_W'],pid)
            d=dict(level=lev,pair_id=pid,ref_paper_row_id=ir,point_paper_row_id=it,model_id=r['model_id'],
                   scan_group_id=r['scan_group_id'],repeat_changed=repeat,rho=rho,actual_k=k,B3_k=b3,B1_k=b1,
                   actual_ref_W=ref,pred_ref_W=x,actual_W=y,cut_actual_W=s,anchor_error_W=x-ref,
                   e_ref_W=er,e_ratio_W=ek,e_comb_W=e,sq_ref_W2=er**2,sq_ratio_W2=ek**2,cross_W2=2*er*ek,
                   comb_sq_W2=e**2,interaction='reinforce' if er*ek>0 else 'cancel' if er*ek<0 else 'zero')
            for route,val in pred.items():
                start=ref if route=='A3'else x
                d.update({route+'_W':val,'err_'+route+'_W':val-y,'cut_'+route+'_W':start-val,
                          'cut_error_'+route+'_W':start-val-s})
            returned[lev][pid]=d
        if lev=='L1':
            directions.append(dict(pair_id=pid,point_paper_row_id=it,model_id=r['model_id'],api_support_status=r['api_support_status'],
                actual_rise=y>ref,supported=supported,predicted_rise=(b3>1) if supported else None,
                b1_rise=(b1>1) if supported else None,cut_actual_W=s,cut_A2_W=cut if supported else None,
                ref_paper_row_id=ir,scan_group_id=r['scan_group_id'],repeat_changed=repeat,
                gpu_model=r['gpu_model'],gpu_count=r['gpu_count'],C_ref=a['C'],C_point=t['C'],ref_repeats=a['num_request_repeats'],
                point_repeats=t['num_request_repeats'],rho=rho,actual_k=k,actual_ref_W=ref,actual_W=y,pred_ref_W=x,
                B3_k=b3 if supported else None,B1_k=b1 if supported else None,A2_W=pred['A2'] if supported else None,
                A3_W=pred['A3'] if supported else None,cut_B1_W=x-pred['B1'] if supported else None,
                anchor_error_W=x-ref,e_ref_W=er if supported else None,e_ratio_W=ek if supported else None,
                e_comb_W=e if supported else None,cut_error_A2_W=cut-s if supported else None))
    verify(len(directions)==415 and [len(returned[j]) for j in LEVELS]==[330,330,330,296,296,78],'supported')
    return run,parents,returned,directions


def weights(z,kind):
    paths={'hierarchy':['model_id','scan_group_id','ref_paper_row_id'],
           'target':['point_paper_row_id'],'pair':[]}[kind]
    def distribute(group,keys,portion):
        if keys:
            children=split(group,keys[0])
            for part in children.values():
                yield from distribute(part,keys[1:],portion/len(children))
        else:
            for row in group:
                yield row['pair_id'],portion/len(group)
    w=dict(distribute(z,paths,Fraction(1)))
    verify(len(w)==len(z)and sum(w.values())==1,kind)
    return [w[r['pair_id']]for r in z]


def mean(w,v):
    return math.fsum(float(q)*x for q,x in zip(w,v,strict=True))


def pct90(w,delta):
    c=Fraction(0)
    for x,wi in sorted(zip(map(abs,delta),w,strict=True)):
        c+=wi
        if c>=Fraction(9,10):
            return x
    raise ValueError('empty distribution')


def size(z):
    return dict(pairs=len(z),models=len(split(z,'model_id')),groups=len(split(z,'scan_group_id')),
                references=len(split(z,'ref_paper_row_id')),targets=len(split(z,'point_paper_row_id')))


def score(z,w,route):
    e=[d['err_'+route+'_W'] for d in z]
    cut=[d['cut_error_'+route+'_W'] for d in z]
    truth=[d['cut_actual_W']for d in z]
    pred=[d['cut_'+route+'_W']for d in z]
    tp=mean(w,(a<0 and b<0 for a,b in zip(truth,pred)))
    actual=mean(w,(p<0 for p in truth))
    called=mean(w,(p<0 for p in pred))
    return dict(MAE_W=mean(w,map(abs,e)),MAPE_pct=100*mean(w,(abs(x)/d['actual_W'] for d,x in zip(z,e))),
        bias_W=mean(w,e),RMSE_W=math.sqrt(mean(w,(x*x for x in e))),P90_abs_W=pct90(w,e),
        cut_MAE_W=mean(w,map(abs,cut)),cut_bias_W=mean(w,cut),
        binary_accuracy=mean(w,((a<0)==(b<0)for a,b in zip(truth,pred))),
        rise_precision=(tp/called if called else None),rise_recall=(tp/actual if actual else None),
        strict_direction=mean(w,(a*b>0 for a,b in zip(truth,pred))),uncertain_share=mean(w,(p==0 for p in pred)))


def decomposition(z,w):
    avg=lambda col:mean(w,(r[col] for r in z))
    mag=lambda col:mean(w,(abs(r[col])for r in z))
    verify(all(r['level']==z[0]['level']for r in z),'levels')
    near(avg('sq_ref_W2')+avg('sq_ratio_W2')+avg('cross_W2'),avg('comb_sq_W2'),z[0]['pair_id'])
    return dict(ref_term_bias_W=avg('e_ref_W'),ratio_term_bias_W=avg('e_ratio_W'),comb_bias_W=avg('e_comb_W'),
           ref_term_MAE_W=mag('e_ref_W'),ratio_term_MAE_W=mag('e_ratio_W'),comb_MAE_W=mag('e_comb_W'),
           ref_term_MSE_W2=avg('sq_ref_W2'),ratio_term_MSE_W2=avg('sq_ratio_W2'),mean_cross_W2=avg('cross_W2'),
           comb_MSE_W2=avg('comb_sq_W2'),cancel_pairs=sum(r['interaction']=='cancel'for r in z),
           positive_error_pairs=sum(r['e_comb_W']>0 for r in z))


def confusion(label,z):
    """Counts use one vote per pair. Constant A0 never declares a rise, but ties in the sign test."""
    def sign(cut):
        return 'rise' if cut<0 else 'drop' if cut>0 else 'zero'
    truth=[sign(d['cut_actual_W'])for d in z]
    for route in ROUTES:
        pred=[sign(d['cut_'+route+'_W'])for d in z]
        tally=Counter(zip(truth,pred))
        tp=tally['rise','rise'];ap=truth.count('rise');pp=pred.count('rise')
        fp,fn=pp-tp,ap-tp
        tn=len(z)-tp-fp-fn
        verify(tp+fp+fn+tn==len(z),label)
        perf=score(z,weights(z,'pair'),route)
        for name,value in [('binary_accuracy',(tp+tn)/len(z)),('rise_precision',tp/pp if pp else None),
                           ('rise_recall',tp/ap if ap else None)]:
            if value is None:
                verify(perf[name]is None,(route,name))
            else:
                near(perf[name],value,(route,name))
        yield dict(slice=label,route=route,**size(z),actual_positive=ap,reported_positive=pp,TP=tp,FN=fn,FP=fp,TN=tn,
                   binary_accuracy=(tp+tn)/len(z),rise_precision=tp/pp if pp else None,rise_recall=tp/ap if ap else None,
                   strict_direction=(tp+tally['drop','drop'])/len(z),uncertain_n=pred.count('zero'),
                   **{x+'_as_'+y:tally[x,y]for x in ('rise','drop','zero')for y in ('rise','drop','zero')})


def maverick_inputs(z,run,parents):
    byref=Counter(r['ref_paper_row_id'] for r in z)
    bytarget=Counter(r['point_paper_row_id'] for r in z)
    for pid in sorted(byref.keys()|bytarget.keys()):
        r=run[pid]
        actual=float(r['P_total_W'])
        predicted=float(parents['L1',pid]['y_pred_total'])
        n=int(r['num_gpus'])
        yield dict(paper_row_id=pid,as_ref=byref[pid],as_target=bytarget[pid],
              **{k:r[k]for k in ('model_id','scan_group_id','gpu_model','num_gpus','weight_precision',
                  'task','tensor_parallel','data_parallel','expert_parallel','seed','C','num_request_repeats',
                  'meta_num_prompts','completed_requests','meta_max_output_tokens','avg_batch_size','fill_ratio',
                  'total_output_tokens','avg_output_len','steady_state_duration_seconds','steady_state_energy_joules',
                  'Q_tok_s','Q_est_req_s','prov_config_status','prov_tokenization_status','prov_effective_status',
                  'prov_planned_request_list_sha256','deployment_recipe_sha256')},
              actual_W=actual,L1_direct_W=predicted,actual_W_per_gpu=actual/n,L1_direct_W_per_gpu=predicted/n,
              eligible_levels=' '.join(l for l in LEVELS if parents[l,pid]['eligible']=='True'),
              **{l+'_empty_columns':len(list(filter(None,parents[l,pid]['empty_features'].split('|'))))for l in LEVELS})


def optional_workload(out):
    """An optional pyarrow audit reads a post-run diagnostic, never an inference input."""
    rel='step8_exp_1/01_data/stable_run_master.parquet'
    rec,=[r for r in inputs('audit/sources.csv') if r['path']==rel]
    p=R.parents[1]/rel
    if not p.is_file():
        return dict(status='LIMITED',path=rel,reason='missing stable run master')
    verify(digest(p)==rec['sha256'],rel)
    try:
        import pyarrow.parquet as pq
    except ImportError as e:
        return dict(status='LIMITED',path=rel,reason='pyarrow unavailable: '+str(e.name))
    cols=['paper_row_id','diag_result_total_input_tokens','x_workload_benchmark_input_tokens_mean',
          'x_workload_effective_input_tokens_mean','prov_tokenization_status','diag_quality_input_reconciliation_status',
          'total_output_tokens','avg_output_len']
    m=[r for r in inputs('results/gpu_runs.csv')if r['model_id']==MAVERICK]
    ids=sorted(r['paper_row_id']for r in m)
    original=pq.read_table(p,columns=cols,filters=[('paper_row_id','in',ids)]).to_pylist()
    records={r['paper_row_id']:r for r in original}
    verify(sorted(records)==ids and len(original)==len(m),rel)
    result=[]
    for r in sorted(m,key=lambda x:x['paper_row_id']):
        pid=r['paper_row_id']
        d=records[pid].copy()
        for col in ('total_output_tokens','avg_output_len'):
            near(r[col],d[col],pid)
        n=int(float(r['completed_requests']))
        verify(n>0 and r['prov_tokenization_status']==d['prov_tokenization_status'],pid)
        tokens=d['diag_result_total_input_tokens']
        d.update(completed_requests=n,reported_input_per_completion=(tokens/n if tokens is not None else None),
                 enters_prediction=False,**FLAGS)
        result.append(d)
    write(Path(out)/'gpu_input_lengths.csv',result)
    return dict(status='PASS',rows=len(result),path=rel,sha256=rec['sha256'])


def build(out):
    """Write named CSVs into the caller's staging area. Do not inspect expected values."""
    run,parents,ret,directions=assemble()
    core=list(ret['L1'].values())
    mav=[d for d in core if d['model_id']==MAVERICK]
    paired=set(ret['L1'])&set(ret['L3'])
    common=set.intersection(*(set(d)for d in ret.values()))
    specs=[('L1','L1',core),('L1_common','L1',[ret['L1'][p]for p in sorted(paired)]),
           ('L3_common','L3',[ret['L3'][p]for p in sorted(paired)]),('Maverick','L1',mav)]
    verify(all([len(mav)==34,len(paired)==296,len(common)==78]),'support intersections')
    same=[]
    for key,lev,z in specs:
        a=score(z,weights(z,'hierarchy'),'A2')
        same.append(dict(slice=key,**size(z),hier_MAE_W=a['MAE_W'],hier_MAPE_pct=a['MAPE_pct'],
             pair_MAE_W=score(z,weights(z,'pair'),'A2')['MAE_W'],positive_error_pairs=sum(x['e_comb_W']>0 for x in z)))
    specs+=[('all_six',lev,[ret[lev][p]for p in sorted(common)]) for lev in LEVELS]
    specs+=[(key,'L1',[r for r in core if r['repeat_changed']==changed])for changed,key
                in [(True,'repeat_changed'),(False,'repeat_same')]]
    scores=[];terms=[];decisions=[]
    for key,lev,z in specs:
        for kind in ['hierarchy','pair','target']:
            w=weights(z,kind)
            meta=dict(slice=key,level=lev,weighting=kind,**size(z))
            terms.append(dict(**meta,**decomposition(z,w)))
            for route in ROUTES:
                scores.append(dict(**meta,route=route,**score(z,w,route)))
        if lev=='L1':
            decisions.extend(confusion(key,z))

    parts=split(core,'model_id')
    models=[]
    mae=score(core,weights(core,'hierarchy'),'A2')['MAE_W']
    for model,z in parts.items():
        w=weights(z,'hierarchy')
        model_mae=score(z,w,'A2')['MAE_W']
        others=[r for r in core if r['model_id']!=model]
        all_model=[r for r in directions if r['model_id']==model]
        total_rises=sum(r['actual_rise']for r in all_model)
        out_rises=sum(r['actual_rise']and not r['supported'] for r in all_model)
        models.append(dict(model_id=model,**size(z),all_pairs=len(all_model),all_rises=total_rises,
                    unsupported_rises=out_rises,supported_rises=total_rises-out_rises,
                    **decomposition(z,w),MAPE_pct=score(z,w,'A2')['MAPE_pct'],
                    contribution_W=model_mae/len(parts),contribution_pct=100*model_mae/len(parts)/mae,
                    leave_model_out_MAE_W=score(others,weights(others,'hierarchy'),'A2')['MAE_W']))
    near(sum(r['contribution_W']for r in models),mae,'model weights')
    targets=[]
    for pid,z in split(core,'point_paper_row_id').items():
        w=weights(z,'pair')
        pred=[r['A2_W']for r in z]
        verify(len({r['actual_W']for r in z})==1,pid)
        targets.append(dict(point_paper_row_id=pid,model_id=z[0]['model_id'],pairs=len(z),actual_W=z[0]['actual_W'],
              avg_A2_W=mean(w,pred),min_A2_W=min(pred),max_A2_W=max(pred),**score(z,w,'A2')))
    near(math.fsum(r['MAE_W'] for r in targets)/len(targets),score(core,weights(core,'target'),'A2')['MAE_W'],'target equal')
    direction=[]
    for truth,name in [(True,'rise'),(False,'no_rise')]:
        z=[r for r in directions if r['actual_rise']==truth]
        supported=[r for r in z if r['supported']]
        verify(all(r['predicted_rise']is None and r['b1_rise']is None and r['cut_A2_W']is None for r in z if not r['supported']),name)
        direction.append(dict(truth=name,all=len(z),supported=len(supported),pred_rise_on_support=sum(r['predicted_rise']for r in supported),
                              supported_share=len(supported)/len(z)))
    thresholds=[]
    for route in ROUTES:
        for pct in (3,5,10):
            v=[int(100*abs(r['err_'+route+'_W'])<=pct*r['actual_W'])for r in core]
            thresholds.append(dict(route=route,limit_pct=pct,pairs=len(v),pass_pairs=sum(v),pair_share=sum(v)/len(v),
                    target_share=mean(weights(core,'target'),v),hier_share=mean(weights(core,'hierarchy'),v)))
    mkeys=['pair_id','ref_paper_row_id','point_paper_row_id','e_ref_W','e_ratio_W','e_comb_W',
           'actual_ref_W','pred_ref_W','actual_W','A2_W','A3_W','sq_ref_W2','sq_ratio_W2','cross_W2','comb_sq_W2',
           'anchor_error_W','cut_actual_W','cut_A2_W','cut_error_A2_W','rho','actual_k','B3_k']
    tables=dict(same_set=same,direction=direction,direction_detail=directions,
             maverick=[{key:r[key]for key in mkeys} for r in mav],gpu_same_metrics=scores,
             gpu_error_detail=[r for lev in LEVELS for r in ret[lev].values()],gpu_terms=terms,
             gpu_directions=decisions,gpu_models=models,gpu_target=targets,gpu_thresholds=thresholds,
             gpu_maverick_runs=list(maverick_inputs(mav,run,parents)))
    for name,records in tables.items():
        write(Path(out)/(name+'.csv'),[dict(**r,**FLAGS)for r in records])
    return {k:len(d)for k,d in tables.items()}
