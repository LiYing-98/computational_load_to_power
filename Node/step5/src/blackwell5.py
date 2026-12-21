"""Node step 5 — independent Blackwell v2 table experiment. No internet or GPU predictor.
Estimated constants and regressions are fitted on the designated training rows only.
All scores use already published means and are retrospective diagnostics (X).
"""
from collections import defaultdict
from pathlib import Path
from statistics import mean,median
import csv,hashlib,itertools,json,math,sys

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT.parent/'step4'/'audit'/'blackwell.csv'
PAPER='https://arxiv.org/pdf/2609.29707v2#page=5'
HOST='BW'
FAMILY='Blackwell'
MODELS={'BWQ':'Qwen3.8-27B','BWG':'gpt-oss-20b'}
SPECS={
    'B_mean':('mean',), 'CR_mean':('mean','mean'),
    'B_log':('log',), 'CR_log':('log','log'),
    'Clog_Rmean':('log','mean'), 'Cmean_Rlog':('mean','log'),
    'B_median':('median',), 'CR_median':('median','median'),
    'B_linear':('linear',), 'CR_linear':('linear','linear'),
}
CORE=tuple(SPECS)[:6]
NOMINAL=3*300
BASIS='Table III 原报均值，三段各300 s，时间掩码未公开'
GAP='缺单窗读数、校时掩码、独立误差和完整背景，IPMI 输入边界未证实为全路交流'
ROUND=dict(N=.5,G=.5,C=.5,B=1.,R=1.5,D=.5,net=2.,Other=.5,closure=2.5)
TOL=1e-8

def load(p):
    with (ROOT/p).open(encoding='utf-8-sig',newline='')as f:
        return list(csv.DictReader(f))

def digest(p):
    return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()

def export(name,rows,template=None):
    rows=list(rows)
    if not rows:raise ValueError(name)
    p=ROOT/(name+'.csv')
    hdr=[]
    if template:
        with (ROOT/'templates'/(template+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            hdr=next(csv.reader(f))
    keys=list(dict.fromkeys([*hdr,*(k for r in rows for k in r)]))
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys,lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def save(p,j):
    (ROOT/p).write_text(json.dumps(j,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')

def bykey(rows,*fields):
    result=defaultdict(list)
    for row in rows:result[tuple(row[k]for k in fields)].append(row)
    return result

def q90(errors):
    s=sorted(errors)
    lo,frac=divmod((len(s)-1)*9,10)
    return s[lo]+(s[min(lo+1,len(s)-1)]-s[lo])*frac/10

def sign(v,b):
    return '增加'if v>b else '减少'if v< -b else '舍入可含零'

def values(rows,field):
    return [r[field]for r in rows]

def weighted(y,w):
    return math.fsum(a*b for a,b in zip(y,w,strict=True))

def weights(xs,x,kind):
    """Get linear prediction weights via inverse normal equations for [1,f(rate)]."""
    if kind=='mean':return [1/len(xs)]*len(xs)
    if kind not in ('linear','log'):raise ValueError(kind)
    if min([x,*xs])<=0:raise ValueError('运行档必须为正，零负荷另作状态判断')
    if kind=='log':
        xs=[math.log2(z) for z in xs]
        x=math.log2(x)
    n=len(xs)
    sx=math.fsum(xs)
    sxx=math.fsum(a*a for a in xs)
    det=n*sxx-sx*sx
    if det<=0:raise ValueError('标定档无变化，斜率不可识别')
    w=[((sxx-x*sx)+(n*x-sx)*z)/det for z in xs]
    assert abs(sum(w)-1)<TOL and abs(weighted(xs,w)-x)<TOL
    return w

def forecast(train,levels,model):
    """Pass only positive planned test rates. Training columns are restricted explicitly."""
    xs=values(train,'level')
    spec=SPECS[model]
    parts=('B',)if len(spec)==1 else ('C','R')
    if len(levels) not in (1,2):raise ValueError(levels)
    signs=(-1,1)if len(levels)==2 else (1,)
    out={}
    coeff={}
    for col,method in zip(parts,spec):
        y=values(train,col)
        if method=='median':
            estimates=[median(y)]*len(levels)
        else:
            w=[weights(xs,x,method) for x in levels]
            coeff[col]=[weighted(j,signs)for j in zip(*w)]
            estimates=[weighted(y,j)for j in w]
        out[col]=weighted(estimates,signs)
        out[col+'_end']=estimates[-1]
        out[col+'_start']=estimates[0]if len(levels)==2 else ''
    if 'B' not in out:
        for suffix in ('','_end','_start'):
            if suffix=='_start'and len(levels)==1:out['B_start']=''
            else:out['B'+suffix]=out['C'+suffix]+out['R'+suffix]
    # Perturb raw N,G,C independently by at most half their last displayed unit.
    # C occurs with opposite signs in C and R. Combine these coefficients first.
    if not coeff:
        bound=(1 if parts==('B',)else 2) if len(levels)==1 else 0
    elif 'B' in coeff:
        bound=sum(map(abs,coeff['B']))
    else:
        bound=sum(abs(r)+.5*abs(c-r) for c,r in zip(coeff['C'],coeff['R']))
    out['fit_bound']=bound
    return out

def contrast(rows,k):
    return rows[-1][k] - (rows[0][k] if len(rows)==2 else 0)

def sid(rows):
    return '__'.join(values(rows,'id'))if len(rows)>1 else rows[0]['id']

def position(cal,test):
    lo=min(values(cal,'level'));hi=max(values(cal,'level'))
    return ' '.join('lower'if r['level']<lo else 'upper'if r['level']>hi else
                    'seen_rate'if r['level']in values(cal,'level')else'interior'for r in test)

def design(data):
    """Enumerate predeclared same-deployment folds, low-rate and stress tests.
    A shared-host constant consumes both deployments' low-rate means. In a
    matched-budget comparison, two deployment constants use the same two means.
    """
    for d,rows in data.items():
        donor=next(other for dep,other in data.items()if dep!=d)
        for n in (1,2):
            for start in range(len(rows)-n+1):
                test=rows[start:start+n]
                train=rows[:start]+rows[start+n:]
                yield ('level'if n==1 else'adjacent'),train,test,list(SPECS)
                yield 'cross',donor,test,['B_mean','CR_mean','B_median','CR_median','B_log','CR_log']
        for test in rows[1:]:
            yield 'low',rows[:1],[test],['B_mean','CR_mean']
            yield 'host_low',[rows[0],donor[0]],[test],['B_mean','CR_mean']

def predict(data):
    preds=[];dev=[];folds=[];ledger=[];refusals=[]
    for regime,train,test,methods in design(data):
        dep=test[0]['dep']
        target='B'if len(test)==1 else'dB'
        tid=sid(test)
        fold=f'BW_{regime}_{tid}'
        assert len(set(values(train+test,'id')))==len(train+test)
        assert not set(values(train,'parent'))&set(values(test,'parent'))
        base=train[0]['id']if regime=='low'else ''
        trainkeys=' '.join(values(train,'id'))
        common=dict(split_id=fold,experiment_id='BW5',use_mode='X',regime=regime,source_family=FAMILY,host_id=HOST,baseline_id=base)
        for r in train+test:
            folds.append(dict(common,deployment_id=r['dep'],parent_block_id=r['parent'],parent_ids=r['parent'],
                sample_id=r['id'],role='training'if r in train else'held_endpoint',weight=1,
                reference_available_at='原报档位未知先后，回顾性标定',nominal_row_s=NOMINAL,holdout_key=tid))
        for model in methods:
            spec=SPECS[model]
            split=len(spec)==2
            route='split'if split else'direct'
            features='deployment_id'if regime not in ('host_low','cross')else'host_id'
            if any(m in ('log','linear')for m in spec):features+=' plan_req_s'
            calibration=[dict(level=x['level'],**{k:x[k] for k in (('C','R') if split else ('B',))}) for x in train]
            record=dict(common,route=route,model_id=model,train_keys=trainkeys,calibration_keys=trainkeys,used_features=features,
                gpu_version='',required_meters='N G C'if split else'N G',nominal_calibration_s=len(train)*NOMINAL,
                fit_means=len(train),nominal_group_budget_s=2*NOMINAL if regime in ('low','host_low')else'',
                truth_grade='published_rounded_mean',available=True,refusal='',source_id='S02')
            if regime=='cross':
                refusals.append(dict(record,prediction_id=fold+'_'+model+'_deny',available=False,target=target,sample_id=tid,
                    deployment_id=dep,model=test[0]['model'],refusal='无同部署标定，不能直接移用；另列借用情景仅诊断',
                    train_keys='',calibration_keys='',fit_means=0,nominal_calibration_s=0))
            def run(t,role):
                levels=values(t,'level')
                est=forecast(calibration,levels,model)
                z={k:contrast(t,k)for k in ('N','G','C','B','R')}
                err=est['B']-z['B'];bound=est['fit_bound']+len(t)
                ident=fold+'_'+model+'_'+sid(t)
                o=dict(record,prediction_id=ident,target='B'if len(t)==1 else'dB',sample_id=sid(t),
                    planned_inputs=' '.join(map(str,levels)),observed_W=z['B'],predicted_W=est['B'],
                    error_W=err,abs_error_W=abs(err),model=t[0]['model'],deployment_id=t[0]['dep'],
                    from_rate=levels[0]if len(t)==2 else'',to_rate=levels[-1],role=role,position=position(train,t),
                    predicted_before_W=est['B_start'],predicted_after_W=est['B_end'],unit='W/台',scope='异部署借值压力情景' if regime=='cross' else'历史档位诊断',
                    pred_C_W=est.get('C',''),pred_R_W=est.get('R',''),obs_C_W=z['C'],obs_R_W=z['R'],
                    rounding_fit_bound_W=est['fit_bound'],rounding_error_bound_W=bound,
                    rounding_abs_lo_W=max(0,abs(err)-bound),rounding_abs_hi_W=abs(err)+bound)
                if split:
                    ec=est['C']-z['C'];er=est['R']-z['R']
                    assert abs(err-ec-er)<TOL
                    o.update(error_C_W=ec,error_R_W=er,cross_W2=2*ec*er,
                        cancellation_W=abs(ec)+abs(er)-abs(err),opposite_sign=ec*er< -TOL)
                if role=='holdout':
                    # G participates only after estimation as a diagnostic identity.
                    n=est['B']+z['G']
                    assert abs(n-z['N']-err)<TOL
                    ledger.append(dict(prediction_id=ident,sample_id=sid(t),target=target,
                        N_reported_W=z['N'],G_reported_W=z['G'],B_pred_W=est['B'],conditional_N_W=n,error_N_W=n-z['N'],
                        error_B_W=err,measured_G_applied_after_fit=True,can_validate_node=False,can_connect_gpu=False,
                        error_abs_pct_of_N=abs(err)/abs(z['N'])*100 if len(t)==1 or abs(z['N'])>=20 else '',
                        small_dN_omission='调档幅度小于20 W，按瓦数报告' if len(t)==2 and abs(z['N'])<20 else'',
                        reason='加回同表 G 的条件误差恒等，不代表端到端预测'))
                return o
            preds.append(run(test,'holdout'))
            dev.extend(run([r],'development') for r in train)
        if regime in ('level','adjacent'):
            for route in ('direct','split'):
                for state in ('S0','S1'):
                    refusals.append(dict(common,prediction_id=fold+'_'+route+'_'+state,
                        route=route,model_id='base_plus_change_'+state,available=False,target=target,sample_id=tid,
                        deployment_id=dep,model=test[0]['model'],refusal='同机同口径基准和状态增量均未取得，最低运行档不能替代'+state))
    assert len(set(values(preds+dev+refusals,'prediction_id')))==len(preds+dev+refusals)
    export('validation/bw_splits',folds,'splits_v1')
    export('validation/bw_predictions',preds,'predictions')
    export('validation/bw_development',dev,'predictions')
    export('validation/bw_refusals',refusals,'predictions')
    export('validation/bw_conditional_node',ledger)
    return preds,dev

def primary(rows):
    """Read original Table III columns directly from PDF and compare across all ten rows."""
    sys.path.append(str(ROOT.parents[2]/'.deps'))
    import fitz
    original=ROOT.parent/'step3'/'evidence'/'raw'/'N09'
    assert all(digest(original)==r['source_sha256']for r in rows)
    with fitz.open(stream=original.read_bytes(),filetype='pdf')as doc:
        pages=[' '.join(p.get_text().split())for p in doc]
    tokens=pages[4].split('TABLE III')[-1].split('Qwen3.8-27B',1)[1].split('Per output token',1)[0].split('gpt-oss-20b')
    assert len(tokens)==2
    audits=[]
    for model,t in zip(MODELS.values(),tokens):
        nums=[int(x.replace(',',''))for x in t.split()]
        assert len(nums)==40
        for j in range(0,len(nums),8):
            rate=nums[j]
            r,=[v for v in rows if v['model']==model and int(v['req_s'])==rate]
            fields=['req_s','G_reported_W','C_reported_W','dram_reported_W','other_reported_W','system_reported_W','output_tokens_per_s','mJ_tok']
            for k,n in zip(fields,nums[j:j+8]):
                x=dict(summary_id=r['summary_id'],field=k,page=5,table='III',pdf=n,transcript=r[k],passed=n==int(r[k]))
                assert x['passed'],x
                audits.append(x)
    export('audit/bw_pdf_fields',audits)
    terms={2:['cumulative per-GPU','CPU package and DRAM','10 Hz','1.5 s','the residual','four 80 PLUS Platinum',
              '3.3 s','two NVIDIA RTX PRO 6000','two Intel Xeon Platinum 8558','512 GB','vLLM 0.30.0','second GPU idles'],
           3:['Poisson','two CPU sockets','300 s','61%','76 W','estimated 87 W'],
           4:['saturates at about 8','does not saturate'],5:['THREE 300 S WINDOWS'],
           6:['no external power meter','other users','tens of watts']}
    checks=[dict(page=p,locator=s,present=s in pages[p-1])for p,words in terms.items()for s in words]
    assert all(x['present']for x in checks),[x for x in checks if not x['present']]
    save('audit/bw_pdf.json',dict(path='Node/step3/evidence/raw/N09',sha256=digest(original),
        input_rows=digest(SRC),url=PAPER,fitz_version=fitz.__version__,page_checks=checks,
        numerical_fields=len(audits),result='PASS',scope='表 III 数字、设备及局限段，未取得逐窗日志'))

def records(rows):
    data={}
    for dep,name in MODELS.items():
        records=[]
        for r in sorted([x for x in rows if x['model']==name],key=lambda x:int(x['req_s'])):
            assert float(r['reported_windows'])==3 and float(r['window_s'])==300
            n,g,c,d,o=(int(r[x+'_reported_W'])for x in ('system','G','C','dram','other'))
            rate=int(r['req_s']);value=dict(id=r['summary_id'],parent='BW5_'+r['summary_id'],dep=dep,model=name,
                level=rate,active=int(r['model_gpu_count']),output=int(r['output_tokens_per_s']),
                N=n,G=g,C=c,D=d,Other=o,B=n-g,R=n-g-c,net=n-g-c-d,closure=n-g-c-d-o)
            assert abs(value['closure'])<=ROUND['closure']
            records.append(value)
        assert values(records,'level')==[1,2,4,8,16]
        data[dep]=records
    assert len(set(r['id']for g in data.values()for r in g))==10
    return data

def inventory(data,sha):
    refs=dict(source_id='S02',host_id=HOST)
    export('evidence/bw_sources',[dict(source_id='S02',study_id='2609.29707',family_id=FAMILY,
        title='Where Does the Energy Go? Profiling LLM Agent Inference on Blackwell GPUs',version='v2',url=PAPER,
        doi='10.48550/arXiv.2609.29707',locator='§II pp2–3，§III-C 表 III pp4–5，§III-E p6',
        accessed='2026-12-20',license='以 arXiv 原件声明为准，保留来源及研究复算',original_unit='W',
        data_level='published_rounded_mean',input_sha256=sha,parent_ids='Node3/N09 Node4/S02',
        notes='同一实验族同一服务器。N09 持模整机估算不与表 III 配对，任务分相拟合不作为独立仪表')],'sources')
    export('evidence/bw_hosts',[dict(**refs,host_proof='§II-D 及 §III-E 原文同一台双卡服务器，非设备序列号',
        family_id=FAMILY,platform='RTX PRO 6000 Blackwell',count_unit='node',gpu_sku='RTX PRO 6000 Blackwell',
        gpu_form='Server Edition 96 GB GDDR7',installed_gpus=2,cpu_sku='Intel Xeon Platinum 8558',
        installed_sockets=2,cpu_policy='深度空闲关闭',memory_GB=512,psu='4 × 80 PLUS Platinum，供电范围未核',
        topology_source='论文 §II-A,D，§III-A，整机无外部电表复核',dram_type='DDR5',cpu_cores_per_socket=48,
        step4_host_id='BW',scope_id='BW2')],'hosts')
    export('evidence/bw_deployments',[dict(deployment_id=dep,host_id=HOST,engine_version='vLLM 0.30.0',
        model=model,precision='BF16'if dep=='BWQ'else'MXFP4',TP=2 if dep=='BWQ'else 1,
        inactive_gpu_states='无'if dep=='BWQ'else'第 2 张在机空闲，未拆出单独瓦数',
        background='分档未披露，论文指出其他用户偶有负荷',service_mode='online',length_policy='ShareGPT 连续批处理，Poisson 计划到达',
        power_cap_W=600,power_cap_scope='每卡上限',active_gpus=data[dep][0]['active'],installed_gpus=2,
        evidence='§II-D,E 和表 III，Qwen 关闭思考模式，独立单卡编号未披露')
        for dep,model in MODELS.items()],'deployments')
    channels=[]
    for k,domain,tech,boundary,unit,ms,response,parents,gap in [
        ('N','system','IPMI/BMC','整机传感器，非已核全路 AC','W',1500,2000,'','无外置电表，IPMI 响应时延约 2.3 s，无逐点记录'),
        ('G','board','NVML','两张实装卡，含未参与卡','J',100,'','','未披露逐卡 ID 与单窗增量'),
        ('C','package','RAPL','双路 CPU package','J',100,'','','无物理插槽编号与独立明细'),
        ('D','DRAM','RAPL','独立 DRAM，归入 R','J',100,'','','作者分域，未取得原始域映射'),
        ('Other','arithmetic','difference','N−G−C−D','W','','','BW_N BW_G BW_C BW_D','倒算分项，非独立实测')]:
        channels.append(dict(**refs,channel_id='BW_'+k,parent_domain=domain,quantity=k,meter_kind=tech,meter_boundary=boundary,
            native_unit=unit,supports_all_devices='author_reported'if k in ('C','G')else'unknown',sample_ms=ms,
            response_ms=response,resolution='表 III 显示 1 W，设备分辨率未披露',
            clock_source='§II 共同采集循环，时间戳和实际刷新率未公开',derived_from=parents,lineage='S02 v2 §II-A/B，表 III，原报功率 W',verified=False,gap=gap))
    export('evidence/bw_channels',channels,'channels')

def analysis_rows(data):
    windows=[];pairs=[];nonadjacent=[];cross=[];summary=[];coupling=[]
    for dep,rows in data.items():
        common=dict(host_id=HOST,deployment_id=dep,model=MODELS[dep],unit='W/台',statistic=BASIS,
            boundary='BMC_IPMI',source_id='S02',family_id=FAMILY,installed_gpus=2,active_gpus=rows[0]['active'])
        for x in rows:
            r=dict(common,window_id=x['id'],block_id=x['parent'],state='S2',plan_req_s=x['level'],level=x['level'],
                completed_tok_s=x['output'],DRAM_W=x['D'],closure_W=x['closure'],channel_ids='BW_N BW_G BW_C BW_D BW_Other',
                evidence_grade='published_rounded_mean',eligible_B=False,eligible_R=False,exclusion=GAP,raw_locator=PAPER,
                reported_windows=3,individual_window_s=300,nominal_total_s=NOMINAL,step4_window_id='B'+x['id'],
                C_scope='双路封装原报',G_scope='实装双卡原报，含闲卡',dram_scope='独立列，已在R内',
                R_minus_D_W=x['net'],other_reported_W=x['Other'],rounding_closure_bound_W=2.5,
                N_wh_nominal=x['N']*NOMINAL/3600,
                B_wh_nominal=x['B']*NOMINAL/3600,R_wh_nominal=x['R']*NOMINAL/3600,
                saturation_note='论文称约8请求/秒达到吞吐平台'if dep=='BWQ'else'原文在此范围未饱和')
            for k in ('N','G','B','C','R'):
                r[k+'_W']=x[k];r[k+'_lo_W']=x[k]-ROUND[k];r[k+'_hi_W']=x[k]+ROUND[k]
            windows.append(r)
        for k in ROUND:
            v=values(rows,k)
            summary.append(dict(common,quantity=k,means=len(v),nominal_s=len(v)*NOMINAL,mean_W=mean(v),median_W=median(v),
                minimum_W=min(v),maximum_W=max(v),range_W=max(v)-min(v),low_to_high_W=v[-1]-v[0],
                rounding_level_W=ROUND[k],rounding_delta_W=2*ROUND[k],repeatability='三次原始值未公布，不能估计重复噪声'))
        for a,b in itertools.combinations(rows,2):
            d={k:b[k]-a[k] for k in ROUND}
            assert d['B']==d['N']-d['G'] and d['R']==d['N']-d['G']-d['C'] and d['B']==d['C']+d['R']
            p=dict(common,pair_id=sid([a,b]),contrast='22',from_window=a['id'],to_window=b['id'],
                from_state='S2',to_state='S2',from_rate=a['level'],to_rate=b['level'],level=b['level'],
                event_direction='低至高端点对照，原向削减等于负差，反向削减等于原差',observed_event=False,shared_baseline_id=a['id'],
                validity_mask='仅均值，无共同时窗',cutB_W=-d['B'],cutR_W=-d['R'],reverse_cutB_W=d['B'],reverse_cutR_W=d['R'],direction=sign(d['B'],2),
                eligibility='literature_summary',reason=GAP,direction_R=sign(d['R'],3),direction_scope='仅考虑整数舍入',
                R_minus_D_delta_W=d['net'],closure_delta_W=d['closure'],rounding_B_W=2,rounding_R_W=3,
                observed_direction='未证实，背景和重复分布未知',delta_tok_s=b['output']-a['output'],
                fixed_B_leak_W=d['B'],fixed_R_leak_W=d['R'],B_leak_pct_base_N=100*abs(d['B'])/a['N'],
                R_leak_pct_base_N=100*abs(d['R'])/a['N'],
                B_leak_pct_delta_N=100*abs(d['B']/d['N'])if abs(d['N'])>=20 else'',
                R_leak_pct_delta_N=100*abs(d['R']/d['N'])if abs(d['N'])>=20 else'')
            for k in ('N','G','C','B','R','D','Other'):
                p['delta'+k+'_W']=d[k]
                p[k+'_W']=b[k]
            (pairs if b['level']==2*a['level']else nonadjacent).append(p)
        for k in ('G','C','level'):
            x=[math.log2(t)for t in values(rows,k)]if k=='level'else values(rows,k)
            y=values(rows,'R')
            dx=[v-mean(x)for v in x];dy=[v-mean(y)for v in y]
            cov=weighted(dx,dy)/len(x)
            # |cov(x+u,y+v)-cov(x,y)| <= Y*mad(x)+X*mad(y)+X*Y.
            # The final term follows from Cauchy-Schwarz and bounded sensor errors.
            e=0 if k=='level'else ROUND[k];f=ROUND['R']
            radius=f*mean(map(abs,dx))+e*mean(map(abs,dy))+e*f
            coupling.append(dict(deployment_id=dep,predictor='log2_plan_req_s'if k=='level'else k,response='R',
                n=len(x),covariance=cov,rounding_cov_lo=cov-radius,rounding_cov_hi=cov+radius,
                covariance_unit='W'if k=='level'else'W²',pearson=weighted(dx,dy)/math.sqrt(weighted(dx,dx)*weighted(dy,dy)),
                direction_rounding_only=sign(cov,radius),coupled=k!='level',role='X 同部署均值描述，不作模型输入'))
    for a,b in zip(data['BWQ'],data['BWG']):
        cross.append(dict(rate=a['level'],positive=a['id'],negative=b['id'],comparison='Qwen 减 gpt，模型/精度/用卡/并行共同变化',
            **{'gap_'+k+'_W':a[k]-b[k]for k in ROUND}))
    export('evidence/bw_windows',windows,'windows')
    export('evidence/bw_pairs',pairs,'pairs')
    export('parameters/bw_nonadjacent',nonadjacent,'pairs')
    export('parameters/bw_summary',summary)
    export('parameters/bw_joint_deployment',cross)
    export('validation/bw_coupling',coupling)
    return windows,pairs

def statistics(rows,keys):
    if len(set(values(rows,'sample_id')))!=len(rows):raise ValueError('评分单位出现重复')
    e=values(rows,'error_W');a=list(map(abs,e))
    worst=max(rows,key=lambda x:x['abs_error_W'])
    z=dict(keys,n=len(rows),hosts=1,families=1,MAE_W=mean(a),bias_W=mean(e),P90_W=q90(a),max_W=max(a),
        worst_id=worst['sample_id'],worst_signed_W=worst['error_W'],MSE_W2=mean(t*t for t in e),
        weighting='每个档均值/唯一端点对等权',host_equal_MAE_W=mean(a),point_equal_MAE_W=mean(a),
        effective_time_MAE_W='',time_weight_note='无逐窗有效秒数，三次各300 s名义时长下等权')
    for cut in (5,10,20,50):
        count=sum(v>cut+1e-10 for v in a)
        z['over_'+str(cut)+'W']=count
        z['rate_over_'+str(cut)+'W']=count/len(a)
    return z

def compare(preds,dev):
    scores=[];other=[];loss=[];delta=[];cancel=[];component=[];same=[];baseline=[]
    for (regime,target,sample),group in bykey(preds,'regime','target','sample_id').items():
        by={r['model_id']:r for r in group}
        assert len(group)==len(by)
        assert len(set(values(group,'train_keys')))==1
        for a,b in [('B_mean','CR_mean'),('B_log','CR_log'),('B_linear','CR_linear'),('B_median','CR_median')]:
            if a not in by:continue
            gap=by[a]['predicted_W']-by[b]['predicted_W']
            should=a!='B_median'
            if should:assert abs(gap)<TOL
            same.append(dict(regime=regime,target=target,sample_id=sample,direct=a,split=b,
                predicted_gap_W=gap,identity_required=should,within_tolerance=abs(gap)<TOL))
        for x in [r for r in group if r['route']=='direct']:
            for y in [r for r in group if r['route']=='split']:
                d=x['abs_error_W']-y['abs_error_W']
                loss.append(dict(regime=regime,target=target,sample_id=sample,deployment_id=x['deployment_id'],
                    direct=x['model_id'],split=y['model_id'],direct_id=x['prediction_id'],split_id=y['prediction_id'],
                    direct_abs_W=x['abs_error_W'],split_abs_W=y['abs_error_W'],signed_gain_W=d,
                    gain_lo_W=x['rounding_abs_lo_W']-y['rounding_abs_hi_W'],gain_hi_W=x['rounding_abs_hi_W']-y['rounding_abs_lo_W'],
                    direct_meter='N G',split_meter='N G C',calibration_means=x['fit_means'],
                    sample_or_weight_change=False))
    for (r,t,d,a,b),rows in bykey(loss,'regime','target','deployment_id','direct','split').items():
        v=values(rows,'signed_gain_W')
        delta.append(dict(regime=r,target=t,deployment_id=d,direct=a,split=b,n=len(rows),gain_MAE_W=mean(v),
            wins=sum(e>TOL for e in v),ties=sum(abs(e)<=TOL for e in v),losses=sum(e< -TOL for e in v),
            mean_gain_lo_W=mean(values(rows,'gain_lo_W')),mean_gain_hi_W=mean(values(rows,'gain_hi_W')),
            identity=(a,b)in [('B_mean','CR_mean'),('B_log','CR_log'),('B_linear','CR_linear')],
            scope='正值为分项误差较小。舍入界逐项保守求和，共用量未抵消，恒等时真实差为0'))
    # Same ten complete means on both routes. No added partial N,G-only rows in this experiment.
    for agg in (False,True):
        for (r,t,m),g in bykey(preds,'regime','target','model_id').items():
            sets={('ALL',):g}if agg else bykey(g,'deployment_id')
            for (dep,),rows in sets.items():
                tags=dict(regime=r,target=t,deployment_id=dep,model_id=m,route=rows[0]['route'])
                z=statistics(rows,tags)
                z.update(mean_abs_lo_W=mean(values(rows,'rounding_abs_lo_W')),mean_abs_hi_W=mean(values(rows,'rounding_abs_hi_W')),
                    calibration_means_per_fold=rows[0]['fit_means'],meters=rows[0]['required_meters'],
                    population='1台两部署各自等档汇总'if agg else'1台1部署，按档或档对')
                if t=='B':
                    z.update(abs_error_pct_N_mean=mean(100*x['abs_error_W']/x['obs_N_W']for x in rows))
                if r in ('level','adjacent'):
                    scores.append(z)
                else:other.append(z)
                if rows[0]['route']=='split':
                    ec=values(rows,'error_C_W');er=values(rows,'error_R_W')
                    cc=mean(e*e for e in ec);rr=mean(e*e for e in er);cr=mean(values(rows,'cross_W2'))
                    assert abs(cc+rr+cr-z['MSE_W2'])<TOL
                    cancel.append(dict(tags,n=len(rows),MSE_B_W2=z['MSE_W2'],MSE_C_W2=cc,MSE_R_W2=rr,cross_W2=cr,
                        identity_gap_W2=cc+rr+cr-z['MSE_W2'],opposite_sign=sum(values(rows,'opposite_sign')),
                        mean_abs_cancelled_W=mean(values(rows,'cancellation_W')),expected_delta='eB=eC+eR，交叉项为2倍平均乘积'))
    for (r,t,s),g in bykey(preds,'regime','target','sample_id').items():
        if r!='low':continue
        y=[v for v in preds if v['regime']=='host_low' and v['sample_id']==s]
        for a in g:
            b,=[v for v in y if v['model_id']==a['model_id']]
            baseline.append(dict(sample_id=s,deployment_id=a['deployment_id'],model_id=a['model_id'],
                deployment_cal=a['calibration_keys'],shared_cal=b['calibration_keys'],same_joint_cost_s=2*NOMINAL,
                shared_err_W=b['error_W'],deployment_err_W=a['error_W'],gain_W=b['abs_error_W']-a['abs_error_W']))
    for (r,t,d),g in bykey(baseline,'model_id','same_joint_cost_s','deployment_id').items():
        assert len(g)==4
    export('validation/bw_identity',same)
    export('validation/bw_common_errors',loss)
    export('validation/bw_paired_gains',delta)
    export('validation/bw_metrics',scores)
    export('validation/bw_calibration_transfer',other)
    export('validation/bw_cancellation',cancel)
    export('validation/bw_low_cost',baseline)
    # Every split model's component errors are retained in bw_predictions.
    # Also evaluate R−D errors with the same folds and the same estimator family.
    return scores,other,cancel

def auxiliary(data):
    component=[];indices=[];paired=[]
    for regime,train,test,methods in design(data):
        dep=test[0]['dep'];target='B'if len(test)==1 else'dB'
        tid=sid(test)
        if regime not in ('level','adjacent','low','host_low','cross'):continue
        for k in ('C','R','net','D','Other'):
            for m in ('mean','median','log','linear'):
                if regime in ('low','host_low')and m!='mean':continue
                if regime=='cross'and m=='linear':continue
                y=values(train,k);xs=values(train,'level')
                z=[median(y) if m=='median'else weighted(y,weights(xs,x,m))for x in values(test,'level')]
                p=z[-1]-(z[0]if len(test)==2 else 0)
                truth=contrast(test,k)
                component.append(dict(deployment_id=dep,regime=regime,kind=target,quantity=k,
                    target=('d'if len(test)==2 else'')+k,model_id=m,sample_id=tid,train_keys=' '.join(values(train,'id')),
                    observed_W=truth,predicted_W=p,error_W=p-truth,abs_error_W=abs(p-truth),
                    obs_N_W=contrast(test,'N'),N_base_W=test[0]['N'],abs_pct_base_N=100*abs(p-truth)/test[0]['N'],
                    abs_pct_delta_N=100*abs((p-truth)/contrast(test,'N'))if len(test)==2 and abs(contrast(test,'N'))>=20 else''))
    for (r,t,m,d),g in bykey(component,'regime','target','model_id','deployment_id').items():
        tags=dict(regime=r,target=t,deployment_id=d,model_id=m)
        indices.append(statistics(g,tags))
    export('validation/bw_component_predictions',component)
    export('validation/bw_component_metrics',indices)

def verify_benchmark(data,pairs,preds,scores):
    # Load the independent benchmark only after every estimate has been made.
    supplied=json.loads((ROOT/'audit/benchmark.json').read_bytes())
    rows=[]
    def test(key,value,expect):
        if type(value)in (float,int) and type(expect) in (float,int):
            gap=abs(value-expect);ok=gap<TOL
        else:
            gap='';ok=value==expect
        rows.append(dict(field=key,ours=value,benchmark=expect,gap=gap,passed=ok))
        assert ok,rows[-1]
    for d,g in data.items():
        ref=supplied['models'][MODELS[d]]
        test(d+'/rates',values(g,'level'),ref['rates'])
        for x,tr in zip(g,ref['windows_W'],strict=True):
            for k,v in tr.items():
                test(x['id']+'/'+k,x['Other'if k=='other'else k],v)
        for p,tr in zip([x for x in pairs if x['deployment_id']==d],ref['changes_W'],strict=True):
            for k,v in tr.items():
                test(p['pair_id']+'/'+k,[p['from_rate'],p['to_rate']]if k=='rate_pair'else p['delta'+k+'_W'],v)
        for target,models in ref['MAE_W'].items():
            for k,v in models.items():
                s,=[x for x in scores if x['deployment_id']==d and x['target']==target and x['model_id']==k]
                test(d+'/'+target+'/'+k+'/MAE',s['MAE_W'],v)
        for fold in ref['folds']:
            sample='__'.join(fold['test'])
            selected=[x for x in preds if x['sample_id']==sample and x['regime']in ('level','adjacent')]
            test(sample+'/test',selected[0]['sample_id'].split('__'),fold['test'])
            test(sample+'/target',selected[0]['target'],fold['kind'])
            test(sample+'/train',selected[0]['train_keys'].split(),fold['train'])
            test(sample+'/observed',selected[0]['observed_W'],fold['observed_W'])
            for k,v in fold['predictions_W'].items():
                x,=[z for z in selected if z['model_id']==k]
                test(sample+'/'+k,x['predicted_W'],v)
    for k in ('B','R'):
        test(k+'/abs',mean(abs(x['delta'+k+'_W'])for x in pairs),supplied['mean_abs_d'+k+'_W'])
    export('audit/bw_benchmark',rows)
    other=load(ROOT.parent/'step4'/'validation'/'blackwell_adjacent.csv')
    assert len(other)==len(pairs)==8
    compare=[]
    for q in other:
        z,=[x for x in pairs if (x['deployment_id'],x['from_rate'],x['to_rate'])==(q['deployment_id'],int(q['from_rate']),int(q['to_rate']))]
        for k,key in [('C','dCPU_W'),('N','dNode_W'),('G','dGPU_W'),('R','dR_calc_W')]:
            value=z['delta'+k+'_W']
            match=value==float(q[key]);assert match
            compare.append(dict(pair_id=z['pair_id'],quantity=k,derived_W=value,prior_W=q[key],passed=match))
    export('audit/bw_step4',compare)
    return len(rows),max(x['gap']for x in rows if x['gap']!='')

def main():
    if not __debug__:raise RuntimeError('请勿禁用断言')
    lock=json.loads((ROOT/'scope/lock.json').read_bytes())
    assert all(digest(k)==v for k,v in lock['sha256'].items())
    rows=[r for r in load(SRC)if r['version']=='v2'and r['table_id']=='III']
    assert len(rows)==10 and {r['model']for r in rows}==set(MODELS.values())
    if '--tables'not in sys.argv:primary(rows)
    data=records(rows)
    inventory(data,rows[0]['source_sha256'])
    windows,pairs=analysis_rows(data)
    preds,dev=predict(data)
    for p in preds:
        p['obs_N_W']=contrast([r for r in data[p['deployment_id']] if r['id']in p['sample_id'].split('__')],'N')
    scores,other,cancel=compare(preds,dev)
    auxiliary(data)
    n,gap=verify_benchmark(data,pairs,preds,scores)
    info=dict(status='PASS',use='X published aggregate only',reference_checks=n,max_numerical_gap=gap,
        raw_means=len(windows),unique_adjacent_pairs=len(pairs),test_rows=len(preds),fit_checks=len(dev),primary_models=list(CORE),
        primary_test_rows=sum(x['regime']in ('level','adjacent')and x['model_id']in CORE for x in preds),
        primary_folds=len(set(x['split_id']for x in preds if x['regime']in ('level','adjacent'))),
        maximum_MSE_identity_gap=max(abs(x['identity_gap_W2'])for x in cancel),host_count=1,
        raw_timing_available=False,independent_node_validation=False,official_estimates=False)
    save('audit/bw_check.json',info)
    print(info)
if __name__=='__main__':main()
