"""State separation and within-source aggregation. Energy in J, seconds and W."""
from base import *
from datetime import datetime
import itertools
def control_id(gpu):
    return {'NVIDIA H100 80GB HBM3':'P01','NVIDIA A100-SXM4-80GB':'P08','NVIDIA A100 80GB PCIe':'P10','NVIDIA B200':'P06','NVIDIA L40S':'P15','NVIDIA A100-SXM4-40GB':'P09','NVIDIA A10':'P18','Tesla T4':'P22','NVIDIA L4':'P17','NVIDIA H200':'P04'}[gpu]
def build_params(lookups):
    params=[]; pairs=[];detail=[];allcards=[]; stories=[]
    def put(pid,k,state,grade,val,family,src,where,deploy,method,reason,n,kind,*,lo=None,hi=None,span='',cards=1,version='',model='',software='',policy='未披露',power_limit='',scope='单卡/整模块',round=0,device='',obs='',port='GPU 板卡',assume='',ban='',pref=5,date='',extra='',raw_unit='W',chill='未披露',ownership='未披露',donors='',matched=''):
        check(grade in ('A','B','C') and val>0 and state in CORE+AUX,(pid,k))
        check((lo is None)==(hi is None),pid)
        if lo is not None:check(lo<=val<=hi,(pid,lo,val,hi))
        check(family and src and where and deploy and reason, pid)
        if not ban:ban='不跨状态、板型、限额或端口，不用于整机直接加总'
        params.append(dict(parameter_id=pid,device_id=k,normalized=lookups[k]['normalized'] if k in lookups else device,board=lookups[k]['board'] if k in lookups else device,state=state,state_cn=STATES[state],grade=grade,priority_within_grade=pref,evidence_type=kind,round=round,source_family=family,source_id=src,locator=where,recorded=date or '未披露，见源版本',access_date=DAY,version=version or '见来源文件哈希或检索日期',deployment=deploy,model=model or '未说明/不适用',software=software or '未说明/不适用',policy=policy,power_limit_W=power_limit,cooling=chill,ownership=ownership,measurement=port,raw_unit=raw_unit,unit='W/卡或完整模块',equivalent_cards=cards,scope=scope,n=n,sample_meaning=obs or '来源给出的汇总项',statistic=method,low_W=published(lo),mid_W=val,high_W=published(hi),range_definition=span or '无可据区间',group_W=val*cards if isinstance(cards,(int,float)) else '',applicability=reason,hypothesis=assume,prohibited=ban,extra=extra,donors=donors,paired_set=matched))
    def pair(pid,k,src,state0,state1,g0,g1,n,sub,mode,method,eligibility,grade):
        pairs.append(dict(pair_id=pid,device_id=k,source_id=src,s0_id=state0,s1_id=state1,cards=n,devices=sub,policy=mode,S0_W=g0,S1_W=g1,delta_W=g1-g0,delta_per_card_W=(g1-g0)/n,method=method,comparable=eligibility,grade=grade))
    ctrl=source('control')
    # The order of file names and CSV rows is stable. Treat separated runs as different windows.
    for (filename,),records in groups(ctrl,'file').items():
        key=control_id(records[0]['gpu_name'])
        by={}
        for row in records:
            phase=row['phase'];condition=row['condition'] or phase
            state='S0' if phase=='bare_idle' else ('S1' if phase in ('idle_power','vllm_idle') else ('M-load' if phase.startswith('real_model') else 'C-ctx'))
            if state=='S0' and filename=='l40s_model_validation.jsonl':
                condition+='_block'+('1' if int(row['line'])<=20 else '2' if int(row['line'])<=42 else '3')
            by.setdefault((condition,state),[]).append(row)
        s0={}
        for (cond,s),rows in by.items():
            cardgroups=groups(rows,'device_key')
            for (tok,),records_card in cardgroups.items():
                first=records_card[0];last=records_card[-1]
                t0=datetime.fromisoformat(first['timestamp']);t1=datetime.fromisoformat(last['timestamp'])
                vals=vec(records_card,'power_w')
                allcards.append(dict(file=filename,condition=cond,state=s,device_id=key,device_key=tok,gpu_id=first['gpu_id'],first_line=first['line'],last_line=last['line'],first_time=first['timestamp'],last_time=last['timestamp'],span_s=(t1-t0).total_seconds(),**summary(vals),nonzero_util=sum(float(x['gpu_util_pct'])!=0 for x in records_card),median_memory_mb=st.median(vec(records_card,'mem_used_mb')),median_clock_MHz=st.median(vec(records_card,'sm_clock_mhz')),power_limit_W=first['power_limit_w']))
            vals=[st.mean(vec(v,'power_w')) for v in cardgroups.values()]
            peak=vec(rows,'power_w');nc=len(vals);v=st.mean(vals)
            meta=rows[0]
            ids=','.join(k[0] for k in cardgroups)
            flag='flag_on' in cond or '_flag.' in filename
            strategy='禁用提升' if flag else '默认/未置禁用标志'
            if s=='S0': strategy='进程启动前基准'
            elif flag:strategy='禁用提升 CUDA_DISABLE_PERF_BOOST=1'
            unit=filename.split('.')[0];pid='A1_'+unit+'_'+cond
            ismulti=unit=='multi_gpu';isboost='perf_boost' in unit
            deploy='单卡观测，' + ('受控驻留' if s=='M-load' else '合成分配' if s=='C-ctx' else '无模型' if s=='S0' else 'TP1')
            if ismulti:deploy='4卡节点，'+('全部未加载' if s=='S0' else 'TP'+meta['tp_size']+' × DP'+meta['dp_size'])
            if s=='C-ctx':deploy+='，'+(str(meta['target_vram_gb'])+' GB 目标' if meta['target_vram_gb']!='' else meta['phase'])
            if s=='M-load':deploy+='，FP16'
            cited='A1_'+filename
            binding='同源 '+unit+' '+ids+'。原采样点有时间相关，不能当作独立设备。'
            if s=='C-ctx':binding+='仅合成分配/上下文，0 GB 仍可有 CUDA 上下文。'
            if s=='M-load':binding+='只有真实权重加载，未核准服务就绪。'
            if s=='S1':binding+='已启动、预热和等待，适用该服务与驱动。'
            if flag and s!='S0':binding+='CUDA_DISABLE_PERF_BOOST=1，可能增加唤醒时延。'
            if (max(peak)-min(peak))>20:binding+='含高读数，均值保留，并列中位数。'
            status='B' if (len(rows)<10 or ('l40s_model_validation' in unit and s=='S0' and max(peak)>80)) else 'A'
            priority=(0 if (isboost and not flag or ismulti and cond in ('bare_idle','tp4_baseline') or filename=='l40s_dose_response.jsonl') else 4 if not flag else 7)
            if key=='P01' and isboost:priority+=2
            put(pid,key,s,status,v,'Vadari',cited,f"{filename} L{meta['line']}–{rows[-1]['line']}，{cond}",deploy,'逐卡算术均值后等卡权',binding,len(rows),'受控遥测',lo=min(peak),hi=max(peak),span='同一条件下原始卡读数极值，非置信区间',cards=nc,version='d807bee / '+(meta['driver_version'] or '驱动未披露'),model=meta['model'],software={'S0':'无模型','C-ctx':'CUDA/PyTorch','M-load':'权重驻留','S1':'vLLM'}[s],policy=strategy,power_limit=meta['power_limit_w'],scope='实际组均折算' if nc>1 else '单卡',device=meta['gpu_name'],obs=f'{nc} 卡，合计读数，逐卡点数与跨度见 control_windows',port='nvidia-smi 卡侧',date=meta['timestamp'][:10],extra='原点中位数 %.5f W，非零利用率 %d 点'%(st.median(peak),sum(float(x['gpu_util_pct'])!=0 for x in rows)),pref=priority,ownership='受控卡组，宿主隔离未完全披露',matched=ids)
            if s=='S0':
                s0={k:(pid,st.mean(vec(vv,'power_w'))) for k,vv in cardgroups.items()}
            if s=='S1':
                check(set(cardgroups)<=set(s0),pid)
                g0=sum(s0[k][1] for k in cardgroups)
                pair(pid,key,cited,next(iter(s0.values()))[0],pid,g0,sum(vals),nc,ids,strategy,'同文件同物理卡逐卡均值配对，S0 仅取参与子集',True,'A')
    dump('audit/control_windows.csv',allcards)
    for i,x in enumerate(source('ready_meta'),1):
        pp=[float(x['gpu0_W']),float(x['gpu1_W'])]
        put('A2_'+str(i),'P01','S1','B',st.mean(pp),'Sreenivasa','A2_'+Path(x['path']).name,x['path'],'TP2 / '+x['host_token']+' / '+('KV FP8' if i==2 else '常规 KV 口径，见源文件'),'两卡 30s 窗口均值等权','就绪且预热后无请求。短窗、不同宿主或 KV 设置，实际能量端点未留。不可借 A1 计算实测差。',1,'元数据',cards=2,version='0aa02ca',model=x['model'],software='vLLM',power_limit=x['power_limit_W'],scope='两卡组均折算',obs='1 个双卡窗口，非 30 个点',port='NVML 板卡',date=x['started_local'][:10],extra='gpu0 %.8f，gpu1 %.8f W'%tuple(pp))
    # A3 uses one baseline for batches. Frequencies describe reuse, never a measurement weight.
    freq=source('reused_idle_frequency')
    dump('audit/reused.csv',[dict(**x,meaning='基线复用次数，独立会话数未知',source_id='A3_h100_qwen2.5-7b.jsonl') for x in freq])
    for i,x in enumerate(freq,1):
        put('A3_'+str(i),'P01','M-engine','B',float(x['idle_w']),'StepSplit','A3_h100_qwen2.5-7b.jsonl','idle_w distinct '+str(i),'H100 Qwen2.5-7B，预热后校准','原基线值，不按出现频次加权','分卡、板型及计量时长需二次确认。仅作 H100 单卡离线配置对照。',1,'校准量',version='70cf904',model='Qwen2.5-7B',software='vLLM 0.30.0（试验说明）',pref=9,obs=x['occurrences']+' 行复用，非独立试验',port='GPU 能量计',assume='按该单卡示例，不推定实际使用默认 20s')
    long=source('loaded_intervals')
    for (gpu,),items in groups(long,'gpu_name').items():
        k=control_id(gpu);t=items[0]
        ws=[]
        for row in items:
            v=float(row['idle_energy_j'])/float(row['idle_s']);ws.append(v)
            detail.append(dict(**row,device_id=k,full_W=v,first_minus_tail_W=float(row['first60_mean_w'])-float(row['idle_steady_power_w']),full_kWh=float(row['idle_energy_j'])/3.6e6))
        put('A4post_'+k,k,'M-post','A' if k!='P04' else 'B',st.mean(ws),'MLSysim','A4_serverless-gpu-energy_idle_runs.csv',gpu+' W1 / '+t['unit_token']+' / repeats 0,1,2','单卡 B1，120 s 预热，约 180 s 任务后持模约 600 s','各窗 J/s 后三窗等权','同一实体卡 3 次，不代表在线就绪。'+('仅 H200 700 W，按 SXM 型近似，不转 NVL。' if k=='P04' else '云端环境。'),len(ws),'计数器窗口',lo=min(ws),hi=max(ws),span='三次全窗均值极值，非独立硬件区间',version='a2b3b6c / '+t['driver_version'],model='Qwen2.5-1.5B-Instruct',software='Transformers '+('4.55.2' if k=='P06' else '4.46.3')+' FP16',ownership='Modal 单卡实例，宿主隔离未完全披露',matched=t['unit_token'],power_limit=t['enforced_power_limit_w'],obs='同一卡的三次完整窗口',raw_unit='J,s',port='NVML 板卡',date=datetime.strptime(t['run_id'].split('__')[1][:8],'%Y%m%d').date().isoformat(),extra='首60与末300秒子窗均见 audit/post_windows.csv，禁止相加')
    dump('audit/post_windows.csv',detail)
    short=[]
    for mode in ('gpu-energy','gpu-energy-boards','gpu-energy-workloads'):
        sid4='A4_'+mode+'_summary.csv'
        ss=read(RAW/sid4)
        cfg=[r for r in ss if r['phase'] in ('prefill','decode')]
        for (gpu,model),vv in groups(cfg,'device','workload').items():
            k={'A100':'P08','H100':'P01','H200':'P04'}[gpu]
            vs=[]
            for (cid,),items in groups(vv,'config_id').items():
                unique=set(vec(items,'idle_power_w'));check(len(unique)==1,(cid,unique))
                v=unique.pop();vs.append(v)
                short.append(dict(source_id=sid4,config_id=cid,device_id=k,model=model,short_idle_W=v,source_rows=len(items),source_devices=items[0]['gpus'],source_runs=items[0]['runs'],limits=items[0]['power_limits_w'],interpretation='单卡引擎，设备列为复用汇总的覆盖，不是 TP 数'))
            post=mode!='gpu-energy'
            put('A4engine_'+mode+'_'+model.split('.')[-1]+'_'+k,k,'M-engine','B',st.mean(vs),'MLSysim',sid4,mode+' / '+gpu+' / '+model,'单卡，配置均值，'+mode,'按 config_id 合并两阶段后配置等权','短静置，按试验批次分开。'+('扩展汇总，具体板型、实际时长与原批次等价性未完全核准。' if post else '5 s，A100 汇总存在 400/500 W 限额差异。'),len(vs),'离线引擎汇总',lo=min(vs),hi=max(vs),span='同批配置均值范围，非重复置信区间',version='a2b3b6c',model=model.split('.')[-1],software='vLLM offline',power_limit=','.join(sorted(set(q['power_limits_w'] for q in vv))),obs='不同配置数，prefill/decode 共享静置',round=int(post),port='NVML 板卡',pref=6 if post else 2)
    dump('audit/engine_configurations.csv',short)
    return params,pairs,put,pair
