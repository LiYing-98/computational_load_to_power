"""Cooling Matters. Offline cross-check of same-family publications and training diagnostics.
Default: check original PDF tables with PyMuPDF and recompute. --tables: frozen facts only.
"""
import zipfile
from common5 import R, out, save, read, header, sha, groups, pct
import re, sys, statistics as st, json

PREFIX='cooling/'
FAM='Latif_HGX'
TITLE='Cooling Matters: Benchmarking Large Language Models and Vision-Language Models on Liquid-Cooled Versus Air-Cooled H100 GPU Systems'
DOI='10.1109/TCC.2026.3700971'
REPO='https://github.com/iscaas/HPC-Performance-Benchmarking'
TREE=REPO+'/tree/main/Liquid_vs_Air-cooled_H100_Benchmarking'
ARX='https://arxiv.org/pdf/2507.16781v1'
FILES={
    'arxiv':('.runtime/raw/cooling',ARX,'f6f8be0bb695dab9224ac7bc50ecf64c361bd1d858c0572dd3062fe6b3cfffa6'),
    'accepted':('.runtime/raw/cooling_ieee','https://eta-publications.lbl.gov/sites/default/files/2026-08/cooling_matters_benchmarking_large_language_models_and_vision-language_models_on_liquid-cooled_versus_air-cooled_h100_gpu_systems.pdf','a0eaf408fa6560bfe4f8ec3fbe1d7595785feb01671a7cc4c6994763523bee55'),
    'whitepaper':('../step3/evidence/field/raw/SMwhite_nvidia.pdf','https://dam-cdn.nvd.orangelogic.com/AssetLink/0212tck62726v73mqtf358x58j34h1ye.pdf','3378e3fa3110770fc8146737e890bbd2b7e50d6934b0366b1fcec06178197d18'),
    'code':('../step3/evidence/field/raw/L21repo.zip','https://codeload.github.com/iscaas/HPC-Performance-Benchmarking/zip/refs/heads/main','48d41ffadf544687886b226693e963f403c27a475170129e91a846fffdba7866'),
}
HOSTS={'Liquid':('CML','F01','AMD EPYC 9474F',48,192,'液冷，CPU/GPU 冷板 D2C，4 风扇'),
       'Air':('CMA','F02','AMD EPYC 9534',64,256,'风冷，后门换热器，8 风扇')}
MODELS=['Mistral-7B-v0.3','Llama-3.1-8B','Mistral-Nemo-Base-2407','Gemma-2-27B','Qwen2.5-32B','X-CLIP','EVL','Vita-CLIP']
GAP='单机八卡训练，原报均值缺校时和原始掩码，IPMI 路径未知，缺封装与 DRAM 实测值'
GITHUB=PREFIX+'github_snapshot.csv'

def emit(name,rows,tpl=False):
    out(PREFIX+name+'.csv',rows,header(name)if tpl else ())

def extract():
    import fitz
    for p,u,digest in FILES.values():
        assert sha(p)==digest,p

    def read_pdf(k):
        with fitz.open(stream=(R/FILES[k][0]).read_bytes(),filetype='pdf')as pdf:
            if k!='whitepaper':
                assert TREE in [a.get('uri')for a in pdf[0].get_links()]
            return [' '.join(page.get_text().split())for page in pdf]
    ary=read_pdf('arxiv')
    acc=read_pdf('accepted')
    white=read_pdf('whitepaper')
    assert [len(d)for d in (ary,acc,white)]==[11,12,9]
    assert '2507.16781v1' in ary[0] and DOI in acc[0]
    assert 'repeated end-to-end runs were not performed' in acc[9]
    assert 'Dual AMD EPYC 9474F' in white[2] and 'Dual AMD EPYC 9534' in white[2]
    for txt in [ary,acc]:
        t=' '.join(txt[3:6])
        for term in ('9474F','9534','1.5 TB RAM','8 fans','4 fans','20 seconds','IPMI','CodeCarbon','GPU Burn','7200','1.78 kW','2.17 kW','6.99 kW','8.16 kW'):
            assert term in t,term
    # Preserve table precision. Reference numbers differ between the two PDF versions.
    pat=r'(Liquid|Air)-Cooled\s+([0-9.]+)%\s+/\s+([0-9.]+[MB])\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+([\d.]+)'
    facts=[]
    for page,n,offset in ((6,5,0),(7,3,5)):
        a=re.findall(pat,ary[page-1])
        b=re.findall(pat,acc[page])
        assert a==b and len(a)==2*n
        for i,record in enumerate(a):
            name=MODELS[i//2+offset]
            side,share,params,sec,util,g,node,flops=record
            assert side==['Liquid','Air'][i%2]
            facts.append(dict(model=name,side=side,trainable_pct=share,params=params,duration_s=sec,
                utilization_pct=util,G_W=g,N_W=node,flops_gpu=flops,flops_unit='TFLOPS'if offset==0 else 'GFLOPS',
                arxiv_page=page,accepted_page=page+1,table='I'if offset==0 else 'II',ordinal=i+1))
    emit('facts',facts)
    comparison=[]
    pat3=r'\[(\d+)\] (\d+\.\d+) (\d+) (\d+) (\d+\.\d+)'
    a=re.findall(pat3,ary[7])
    b=re.findall(pat3,acc[8])
    assert len(a)==len(b)==8
    for idx,(ref,rec)in enumerate(zip(a,b,strict=True)):
        assert ref[1:]==rec[1:] and int(ref[0])==idx+12 and int(rec[0])==idx+17
        model=MODELS[idx]
        t,g,n,f=rec[1:]
        assert f'{t}% {g} {n} {f}%' in white[5]
        # Confirm matching model order even where the model name straddles rows.
        for page in (ary[7],acc[8],white[5]):
            assert model.lower()in page.lower()
        comparison.append(dict(model=model,arxiv_ref=ref[0],accepted_ref=rec[0],time_reduction_pct=t,
            gpu_reduction_W=g,node_reduction_W=n,throughput_gain_pct=f,whitepaper_page=6,versions_match=True))
    emit('table_iii',comparison)
    with zipfile.ZipFile(R/FILES['code'][0])as z:
        files=[fn for fn in z.namelist()if not fn.endswith('/')]
        assert len(files)==2 and all(fn.endswith('/README.md') for fn in files)
    gh=read(GITHUB)
    assert len({r['sha']for r in gh})==12 and all(r['file_path'].endswith('README.md')for r in gh)
    emit('artifacts',[dict(source_id='CM',family_id=FAM,version=k,path=p,url=u,sha256=d,checked='2026-12-20')
                      for k,(p,u,d) in FILES.items()])
    save(PREFIX+'pdf_check.json',dict(arxiv_pages=len(ary),accepted_pages=len(acc),whitepaper_pages=len(white),
        source_id='CM',fitz_version=fitz.VersionBind,original_headers='Tables I, II, III',
        matching_training_rows=len(facts),matching_contrasts=len(comparison),idle_burn_means_verified=4,
        two_sockets_supported_by='White paper p.3, tied to Table III reductions by 8 matching rows on p.6',
        github_url=TREE,github_commits_checked=len(gh),upstream_repo_files=files,upstream_repo_commit=z.comment.decode(),
        github_snapshot_sha256=sha(GITHUB),status='PASS'))

def inventory():
    src=dict(source_id='CM',study_id='2507.16781',family_id=FAM,title=TITLE,
        version='arXiv v1 与 IEEE 录用作者稿核对',url=ARX,doi=DOI,
        locator='arXiv p4–5, pp6–8 Tables I–III，IEEE 作者稿 pp4–10，白皮书 pp3,6',
        accessed='2026-12-20',license='各版本按原文许可，数值取自公开预印本，无原文再分发',
        original_unit='W, kW',data_level='published_rounded_training_mean',input_sha256=FILES['arxiv'][2],
        parent_ids='Node3/L21 Node3/F01 Node3/F02',notes='同两节点，训练扩展，不新增独立硬件。逐项对照见 cooling/artifacts.csv')
    emit('sources',[src],True)
    upstream={r['reference_id']:r for r in read('../step3/evidence/observations.csv') if r['family']==FAM}
    assert set(upstream)=={'F01','F02'}
    hosts,channels,burn=[],[],[]
    for side,(h,prev,cpu,cores,threads,cooling)in HOSTS.items():
        u=upstream[prev]
        assert u['cpu']==cpu and u['cpu_count']=='2' and u['cards']=='8' and u['source_id']=='L21'
        hosts.append(dict(host_id=h,source_id='CM',host_proof='论文列明两试验节点，未公开序列号',family_id=FAM,
            platform='HGX H100',count_unit='node',gpu_sku='NVIDIA H100',gpu_form='80 GB HBM3',
            installed_gpus=8,cpu_sku=cpu,installed_sockets=2,cores_per_cpu=cores,reported_threads=threads,
            ram_reported='1.5 TB RAM，论文。白皮书标 HBM，冲突待核',cooling=cooling,
            shared_devices='站级 20°C 供水，两机内存存储风冷，环境 21–22°C',
            topology_source='arXiv p4，双路由同源白皮书 p3 佐证',step3_reference=prev))
        for k,kind,boundary,period,all_devices,note in [
            ('N','ipmitool','BMC_IPMI',20000,'','训练与 GPU Burn 轮询，输入端、更新时间及空闲间隔未核'),
            ('G','CodeCarbon, W&B','8 GPU aggregate reported','','reported','原文列两工具，逐卡身份、能量算法及表值分工未核'),
            ('C','not_reported','unknown','','','工具能力不构成 CPU 读数'),
            ('D','not_reported','unknown','','','未披露 DRAM 独立读数')]:
            channels.append(dict(host_id=h,source_id='CM',channel_id=h+'_'+k,quantity=k,meter_kind=kind,
                    meter_boundary=boundary,native_unit='W'if k in 'NG'else'',supports_all_devices=all_devices,
                    sample_ms=period,lineage='arXiv §IV, IEEE §§IV–V',verified=False,gap=note))
        for state,mean in zip(('reported_idle','gpu_burn'),([1.78,6.99]if side=='Liquid'else [2.17,8.16])):
            idle=state=='reported_idle'
            node=round(mean*1000)
            if idle:assert float(u['N_b_W'])==node
            burn.append(dict(source_id='CM',host_id=h,family_id=FAM,state=state,step3_reference=prev if idle else'',
                    original_kW=mean,N_W=node,N_lo_W=node-5,N_hi_W=node+5,nominal_s=''if idle else 7200,
                    boundary='BMC_IPMI',statistic='原文均值',G_W='',C_W='',B_W='',R_W='',
                    reason='缺独立配套全卡与封装，idle 不升级 S0，压测不作正常推理',
                    raw_locator='arXiv p5 §V-A, IEEE p6'))
    emit('hosts',hosts,True)
    emit('channels',channels,True)
    emit('burn',burn)

def analyze():
    facts=read(PREFIX+'facts.csv')
    table=read(PREFIX+'table_iii.csv')
    assert len(facts)==16 and len(table)==8
    ws,ds,ps=[],[],[]
    for i,r in enumerate(facts):
        j=i//2
        model=MODELS[j]
        assert r['model']==model
        side=r['side']
        h=HOSTS[side][0]
        llm=r['table']=='I'
        task='LLM_QLoRA'if llm else 'VLM_DDP'
        dep=f'{h}{j+1:02}'
        n,g,t=int(r['N_W']),int(r['G_W']),float(r['duration_s'])
        assert n>g>0 and t>0
        b=n-g
        ds.append(dict(deployment_id=dep,host_id=h,model=model,placement='DDP, 8 GPUs',weights=r['params'],
            service_mode=task,length_policy='UCF101, 16 frames'if not llm else 'Alpaca',
            training='1 epoch, QLoRA r=128' if llm else '50 epochs',global_batch=32,micro_batch=4,
            evidence='arXiv §IV-C, Tables I–II',source_id='CM'))
        row=dict(window_id=dep+'_mean',source_id='CM',family_id=FAM,host_id=h,deployment_id=dep,
            block_id=dep+'_train',state='training',batch=32,duration_s=t,channel_ids=h+'_N '+h+'_G',
            evidence_grade='published_rounded_training_mean',eligible_B=False,eligible_R=False,exclusion=GAP,
            raw_locator=ARX+'#page='+r['arxiv_page'],model=model,unit='W/台',statistic='全训练原报均值',
            boundary='BMC_IPMI',installed_gpus=8,active_gpus=8,level='',task=task,table=r['table'],ordinal=r['ordinal'],
            N_W=n,G_W=g,C_W='',B_W=b,R_W='',N_lo_W=n-.5,N_hi_W=n+.5,G_lo_W=g-.5,G_hi_W=g+.5,B_lo_W=b-1,B_hi_W=b+1,
            N_wh_nominal=n*t/3600,G_wh_nominal=g*t/3600,B_wh_nominal=b*t/3600,utilization_pct=float(r['utilization_pct']),
            raw_flops_per_gpu=float(r['flops_gpu']),flops_unit=r['flops_unit'],side=side)
        ws.append(row)
        if side!='Air':continue
        ref=table[j]
        x,y=ws[-2:]
        assert ref['model']==x['model']==y['model'] and x['side']=='Liquid' and x['task']==y['task']
        dn=y['N_W']-x['N_W'];dg=y['G_W']-x['G_W'];db=y['B_W']-x['B_W']
        assert dn==int(ref['node_reduction_W'])and dg==int(ref['gpu_reduction_W'])and db==dn-dg
        dt=t-x['duration_s']
        tmean=t-.5*dt
        pair=dict(pair_id='CM_cross_'+str(j+1),source_id='CM',family_id=FAM,contrast='cross_host_training',
            from_window=x['window_id'],to_window=y['window_id'],from_state='training',to_state='training',
            event_direction='跨机，风冷减液冷',observed_event=False,validity_mask='同训练任务原报，无同步掩码',
            deltaN_W=dn,deltaG_W=dg,deltaB_W=db,direction='正'if db>2 else'负'if db< -2 else'舍入含零',
            eligibility='X_cross_host_training',reason=GAP+'，处理器、风扇和节点均异',
            model=model,task=task,from_host_id=x['host_id'],to_host_id=y['host_id'],
            from_deployment=x['deployment_id'],to_deployment=y['deployment_id'],
            unit='W/台',statistic='训练均值跨机差',boundary='BMC_IPMI',installed_gpus=8,active_gpus=8,level='',
            N_W=n,G_W=g,C_W='',B_W=b,R_W='',from_B_W=x['B_W'],deltaB_lo_W=db-2,deltaB_hi_W=db+2,
            rounding_NG_each_W=1,duration_delta_s=dt,duration_reduction_pct=100*dt/t,
            gain_flops_pct=100*(x['raw_flops_per_gpu']/y['raw_flops_per_gpu']-1),
            table3_time_pct=float(ref['time_reduction_pct']),table3_flops_pct=float(ref['throughput_gain_pct']),
            table3_checked='N G exact',comparison='仅同任务跨机描述，计量和运行政策混杂')
        pair['time_gap_pp']=pair['duration_reduction_pct']-pair['table3_time_pct']
        pair['throughput_gap_pp']=pair['gain_flops_pct']-pair['table3_flops_pct']
        for k in 'NGB':
            empirical=y[k+'_wh_nominal']-x[k+'_wh_nominal']
            via_p=(y[k+'_W']-x[k+'_W'])*tmean/3600
            via_t=dt*(x[k+'_W']+y[k+'_W'])/7200
            assert abs(empirical-via_p-via_t)<1e-7
            pair.update({k+'_delta_Wh_proxy':empirical,k+'_power_effect_Wh':via_p,k+'_duration_effect_Wh':via_t})
        ps.append(pair)
    emit('windows',ws,True)
    emit('deployments',ds,True)
    emit('pairs',ps,True)
    return ws,ps

def diagnostic(ws,ps):
    forecasts=[]
    for y in ws:
        others=[r for r in ws if r['model']!=y['model'] and r['task']==y['task']]
        for kind in ('same_host','other_host'):
            train=[r for r in others if (r['host_id']==y['host_id'])==(kind=='same_host')]
            assert len(train)==(4 if y['task']=='LLM_QLoRA'else 2) and all(r['model']!=y['model']for r in train)
            for fn in (st.mean,st.median):
                estimate=fn([r['B_W']for r in train])
                err=estimate-y['B_W']
                split='CM_omit_'+str(MODELS.index(y['model'])+1)
                forecasts.append(dict(prediction_id=y['window_id']+'_'+kind+'_'+fn.__name__,split_id=split,
                    experiment_id='CM_training_LOMO',use_mode='X',regime=kind,route='direct',
                    model_id=fn.__name__,target='B',sample_id=y['window_id'],host_id=y['host_id'],
                    truth_grade='published_rounded_training_mean',observed_W=y['B_W'],predicted_W=estimate,
                    error_W=err,abs_error_W=abs(err),train_keys=' '.join(r['window_id']for r in train),
                    planned_inputs='host, task',used_features='host, task; training B labels only',
                    available=True,task=y['task'],model=y['model'],source_id='CM',family_id=FAM,
                    development_n=len(train),test_duration_s=y['duration_s'],rounding_error_bound_W=2))
    assert len(forecasts)==64
    emit('predictions',forecasts,True)
    metrics=[]
    for keys in [('regime','model_id','task','host_id'),('regime','model_id','task'),('regime','model_id')]:
        for vals,rows in groups(forecasts,*keys).items():
            e=[r['abs_error_W']for r in rows]
            host_to_mae=[st.mean(r['abs_error_W']for r in group)for group in groups(rows,'host_id').values()]
            item=dict(zip(keys,vals))
            item.update(n=len(rows),host_n=len(host_to_mae),independent_families=1,
                MAE_W=st.mean(e),host_equal_MAE_W=st.mean(host_to_mae),
                nominal_time_MAE_W=sum(r['test_duration_s']*r['abs_error_W']for r in rows)/sum(r['test_duration_s']for r in rows),
                bias_W=st.mean(r['error_W']for r in rows),P90_W=pct(e),max_W=max(e),
                worst=max(rows,key=lambda r:r['abs_error_W'])['sample_id'])
            for cut in [5,10,20,50]:
                count=sum(v>cut+1e-10 for v in e)
                item['over_'+str(cut)+'W']=count;item['rate_over_'+str(cut)+'W']=count/len(e)
            metrics.append(item)
    emit('metrics',metrics)
    summary=[]
    for task,rows in [*[(k[0],r) for k,r in groups(ps,'task').items()],('all',ps)]:
        stats=dict(task=task,pairs=len(rows),distinct_hosts=2,families=1)
        for key in ('deltaN_W','deltaG_W','deltaB_W','duration_reduction_pct','gain_flops_pct'):
            for f in (min,max,st.mean,st.median):
                stats[key+'_'+f.__name__]=f(r[key]for r in rows)
        for side,field in [('Liquid','from_B_W'),('Air','B_W')]:
            stats[side+'_B_mean_W']=st.mean(r[field]for r in rows)
            stats[side+'_B_range_W']=max(r[field]for r in rows)-min(r[field]for r in rows)
        summary.append(stats)
    emit('summary',summary)
    emit('refusals',[dict(window_id=r['window_id'],host_id=r['host_id'],model=r['model'],use_mode='X',
        can_compare_published_B=True,can_fit_R=False,can_pair_direct_split=False,can_use_as_inference=False,
        can_prove_cooling_effect=False,reason=GAP)for r in ws])

def main():
    if not __debug__:raise RuntimeError('请勿禁用断言')
    lock=json.loads((R/'scope/lock.json').read_bytes())
    assert all(sha(k)==v for k,v in lock['sha256'].items())
    if '--tables'not in sys.argv:extract()
    inventory()
    ws,ps=analyze()
    diagnostic(ws,ps)
    checks=dict(status='PASS',training_windows=len(ws),cross_host_pairs=len(ps),hosts=2,families=1,
        training_only_predictions=64,contrast_B_negative=sum(p['deltaB_W']<0 for p in ps),
        new_host_vs_step3=0,eligible_inference_windows=0,eligible_C_R=0,
        facts_sha256=sha(PREFIX+'facts.csv'),source_contrasts_sha256=sha(PREFIX+'table_iii.csv'))
    save(PREFIX+'check.json',checks)
    print(checks)

if __name__=='__main__':main()
