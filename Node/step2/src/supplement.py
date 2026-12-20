"""Second sweep. Add only matching conditions. The device × state is counted elsewhere."""
from base import *
def lean(put):
    src='lean.csv'
    a=read(RAW/src);check(len(a)==18)
    results=[]
    for line,x in enumerate(a,2):
        w=float(x['idle_power_w'])
        check('Blackwell Server Edition' in x['hardware'])
        skip=x['engine']=='Ollama'
        results.append(dict(**x,source_id=src,line=line,decision='异质基线，观察' if skip else 'S1，vLLM，单次前窗'))
        if skip:continue
        label='单卡 RunPod，后续试验前缀%s，并发%s，缓存%s'%(x['shared_prefix_tokens'],x['concurrency'],x['cache'])
        put('Lean_%02d'%line,'P24','S1','A',w,'LeanLM',src,f'lean.csv L{line}，lean.html 能量方法',label,'原报 60 s 持模静置功率，5 Hz','仅适用于该 vLLM 实例。缓存/并发为后续请求条件，不能视为空载变化的原因。没有每臂原始时间序列。',1,'实测报告窗口',version=x['engine'],model=x['model'],software=x['engine'],policy='原机策略未披露',power_limit='',round=2,date=x['date'],obs='一臂的报告项，非100个窗口，独立卡数未知',port='nvidia-smi power.draw 板卡',ownership='单卡托管，宿主背景待核',pref=1 if line==16 else 4)
    dump('audit/lean_arms.csv',results)
def falcon(put):
    records=[];idx={};short=[]
    traces=json.loads((RAW/'Falcon-raw_50hz_vllm_traces.json').read_bytes())
    for mode,engine,method in [('benchmark_crossover','HF','HF 启动'),('benchmark_quant-ablation','HF','HF 启动'),('benchmark_vllm_mfu','vLLM','第一批 vLLM'),('e2_batching','vLLM','第二批 vLLM'),('e2b_decode_diff','vLLM','E2b'),('e2b_followup','vLLM','E2b 复做')]:
        src='Falcon-'+mode+'.json'
        data=json.loads((RAW/src).read_bytes())
        if type(data)==dict:data=data['vllm_cudagraph'] if 'vllm_cudagraph' in data else data['records']
        for j,q in enumerate(data,1):
            env=q['environment']
            check((q.get('gpu_name') or env.get('gpu_name'))=='NVIDIA L4',src)
            model=q['model_id'];pre=q['idle_watts'];post=q.get('post_load_idle_watts')
            if mode=='benchmark_vllm_mfu':
                match=[t for t in traces if t['model_id']==model and t['context_length']==q['context_length']]
                check(len(match)==1 and near(pre,match[0]['pre_load_idle_watts']) and near(post,match[0]['post_load_idle_watts']))
            bits=q.get('precision') or '按原配置'
            k=(method,model,bits,pre,post,env.get('nvidia_driver_version',''))
            if k not in idx:idx[k]='L4_%02d'%(1+len(idx))
            records.append(dict(window_key=idx[k],source_id=src,ordinal=j,stage=method,model=model,precision=bits,driver=env.get('nvidia_driver_version') or '未披露',program=engine,version=env.get('vllm_version' if engine=='vLLM' else 'transformers_version','未披露'),pre_W=pre,post_W=post,context_length=q.get('context_length'),next_trials=q.get('num_trials'),timestamp=q.get('timestamp') or '',note='上下文和试验次数为后续负载条件。相同校准对在同批同模型内只用一次。'))
    dump('audit/falcon_rows.csv',records)
    baseline=[]
    for (pid,),q in groups(records,'window_key').items():
        x=q[0];where=x['source_id']+' #'+str(x['ordinal'])+' / '+pid
        ver=x['program']+' '+x['version']+' / '+x['driver']
        info='Modal 独立容器单卡，'+x['stage']
        refs=' '.join(sorted(set(i['source_id'] for i in q)))
        extra='所在行 %s，见 audit/falcon_rows.csv。'%refs
        baseline.append(dict(**x,rows_linked=len(q),sources=refs,delta_W=x['post_W']-x['pre_W'] if x['post_W'] is not None else '',count_as_S1=False))
        if x['post_W'] is None:continue
        # A deduplicated cluster of author records is not an independent physical device.
        s='M-post' if x['program']=='HF' else 'M-engine'
        put(pid+'_after','P17',s,'B',x['post_W'],'Falcon',x['source_id'],where,info+'，'+x['precision'],'预热生成后立即静置 1.5 s，NVML 约50 Hz 均值','短窗可能含降频过渡，常会高于长稳态。'+('HF 仅预热8 token 后保留，非180s任务。' if s=='M-post' else 'offline LLM.generate，与在线服务不配对。'),1,'短窗校准',version=ver,model=x['model'],software=x['program']+' '+x['version'],power_limit='',assume='L4标称72 W，执行限额未逐次证实',policy='容器原策略',round=2,obs=f"1 个静置报告项，{len(q)} 行关联，卡身份未知",port='NVML 板卡',ownership='独立容器，卡是否复用未知',date=x['timestamp'][:10],extra=extra,pref=3 if pid=='L4_09' else 5)
    dump('audit/falcon_windows.csv',baseline)
    # Pre-load has no installed model. Keep software batches separated.
    for j,((mode,),q) in enumerate(groups(baseline,'stage').items(),1):
        x=q[0];ws=vec(q,'pre_W')
        put('L4_pre_'+str(j),'P17','S0','B',st.median(ws),'Falcon',x['source_id'],'audit/falcon_windows.csv / '+mode,'Modal，'+mode+'，加载前 2.5 s','同批去重校准项中位数','报告称上下文或权重创建前。库已导入，容器初始化、时钟和前序环境可能抬高；无独立硬件标识。仅适合该短窗。',len(q),'短窗校准',lo=min(ws),hi=max(ws),span='同批不同预加载校准值范围，非抽样区间',version=x['version']+' / '+x['driver'],model='未加载',software=x['program']+' '+x['version'],power_limit='',assume='L4标称72 W，执行限额未逐次证实',round=2,obs='按软件批次、模型与基线去重的报告项数，独立卡数未知',port='NVML 板卡',ownership='独立容器，卡是否复用未知',pref=1 if mode=='第二批 vLLM' else 5,extra=' '.join(r['window_key'] for r in q))
def nonboard():
    signals=[]
    v=[89.7,88.6,91.8,87.2,88.8,95.7,93.5,89.2]
    signals.append(dict(device_id='P33',device='昇腾 910B3',source_id='910bare.html',port='npu-smi 24.1.rc1 Power(W)，板域未证，相关命令文档为芯片',deployment='无AI模型，8个NPU号，各3159 MiB HBM占用',state='未部署',n=8,mean_reading_W=st.mean(v),low_W=min(v),high_W=max(v),sum_of_displays_W=round(sum(v),1),unit='W/NPU 显示项',board_eligible=False,ban='不得当作整板或输入功率。NPUMeter.pdf p18为其他Atlas文档，不能直接等同910B3。补采同一时刻设备号与芯片号映射、板级与芯片级读数。'))
    for i,(label,w,ms) in enumerate([('Active idle',184,0),('Stage 1 / 5s',98,0),('Stage 1b / 30s',56,230),('Stage 3 / 新固件',54,237)]):
        signals.append(dict(device_id='X09',device='Tenstorrent QB2 两板四 ASIC',source_id='Qb2.md',port='hwmon 芯片域',deployment='2×p300c，'+('固件19.15.0.0' if i<3 else '另要求≥19.17.10，条件未对齐'),state=label,n=1,mean_reading_W=w,unit='W/4 ASIC 合计',reported_wake_ms=ms,board_eligible=False,ban='不拆单板，非墙侧。新固件点不与旧固件作同条件差值。'))
    dump('audit/nonboard_references.csv',signals)
def run(put):
    lean(put);falcon(put);nonboard()
