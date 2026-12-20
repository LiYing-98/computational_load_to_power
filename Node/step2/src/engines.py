"""Separate board-to-board and repeat variation on the recorded idle phases."""
from base import *
def run(put):
    out=[];report=[];uids={};manifestrows=[];byorigin=[]
    loaded={r['gpu_uuid']for r in read(RAW/'A4_serverless-gpu-energy_runs_manifest.csv') if r['used_in']=='idle'}
    for idx,study in enumerate(['gpu-energy','gpu-energy-boards','gpu-energy-workloads']):
        prefix='A4_'+study+'_';ref=prefix+'summary.csv'
        provenance=json.loads((RAW/(prefix+'summary.provenance.json')).read_bytes())
        check(provenance['summary_sha256']==sha(RAW/ref) and provenance['plan_sha256']==sha(RAW/(prefix+'plan.json')))
        summary0=read(RAW/ref)
        measured=[x for x in summary0 if x['phase'] in ['prefill','decode']]
        cfg=groups(measured,'config_id')
        for seq,r in enumerate(provenance['runs_used']):
            code=str(idx)+'_'+str(seq).zfill(2)
            source0='A4r'+code+'_manifest.json'
            source1=('A4arc' if idx else 'A4r')+code+'_trials.jsonl'
            check(sha(RAW/source0)==r['manifest_sha256'],source0)
            m=json.loads((RAW/source0).read_bytes())
            check(sha(RAW/source1)==m['trials_sha256'],source1)
            uid=m['device']['uuid'];check(uid==r['gpu_uuid'])
            check(m['plan_sha256']==provenance['plan_sha256'])
            uids.setdefault(uid,'offline%02d'%(len(uids)+1))
            hw=m['device']['name'];adapter=uids[uid]
            cap=m['device']['enforced_power_limit_mw']/1000
            check(near(cap,r['power_limit_w']))
            seen=0
            for line,b in enumerate((RAW/source1).read_bytes().splitlines(),1):
                q=json.loads(b);seen+=1
                check(q['device']['uuid']==uid and q['config_id']==m['trials'][line-1]['config_id'])
                if q['warmup'] or q['status']!='ok' or (q['config_id'],) not in cfg:continue
                idle=q['phases']['idle'];dt=idle['t1']-idle['t0']
                j=(idle['energy_mj_end']-idle['energy_mj_start'])/1000
                check(j>0 and dt>0 and q['workload']['engine']=='vllm')
                out.append(dict(study=study,device_id={'NVIDIA H100 80GB HBM3':'P01','NVIDIA A100-SXM4-80GB':'P08','NVIDIA H200':'P04'}[hw],board=adapter,gpu=hw,cap_W=cap,driver=m['device']['driver_version'],model=q['workload']['hf_model'],version=q['workload']['vllm_version'],precision=q['workload']['dtype'],config_id=q['config_id'],trial=q['trial'],source_id=source1,line=line,idle_s=dt,idle_J=j,idle_W=j/dt,sm_start=idle['state_start']['sm_clock_mhz'],sm_end=idle['state_end']['sm_clock_mhz'],temp_C=idle['state_end']['temperature_c']))
            check(seen==len(m['trials']))
            manifestrows.append(dict(study=study,board=adapter,device=hw,run=r['run'],overlap_loaded_set=uid in loaded,trial_lines=seen,manifest=source0,trials=source1,limit_W=cap,hashes_match=True))
        for (cid,),g in cfg.items():
            check(len(g)==2 and len(set(vec(g,'idle_power_w')))==1)
            vals=[x['idle_W'] for x in out if x['study']==study and x['config_id']==cid]
            delta=st.mean(vals)-float(g[0]['idle_power_w'])
            check(abs(delta)<0.00051,(cid,delta))
            report.append(dict(study=study,config_id=cid,n=len(vals),mean_W=st.mean(vals),source_W=g[0]['idle_power_w'],delta_W=delta,repeated_phases=len(g)))
    check(len(uids)==36)
    for cols,rows in groups(out,'study','board','device_id','cap_W','model').items():
        study,board,key,cap,model=cols
        v=[st.mean(vec(q,'idle_W'))for q in groups(rows,'config_id').values()]
        r=rows[0]
        byorigin.append(dict(study=study,board=board,device_id=key,cap_W=cap,model=model,configs=len(v),trials=len(rows),mean_W=st.mean(v),min_config_W=min(v),max_config_W=max(v),driver=r['driver'],version=r['version'],source_id=r['source_id']))
    dump('audit/engine_trials.csv',out);dump('audit/engine_boards.csv',byorigin)
    dump('audit/engine_recovery.csv',manifestrows);dump('audit/engine_vs_paper.csv',report)
    for i,((study,key,cap,model),v) in enumerate(groups(byorigin,'study','device_id','cap_W','model').items(),1):
        ys=vec(v,'mean_W')
        check(len(set(q['version'] for q in v))==1)
        name={'gpu-energy':'first','gpu-energy-boards':'boards','gpu-energy-workloads':'models'}[study]
        pid='OFF_'+name+'_'+key+'_'+str(int(cap))+'_'+model.split('/')[-1]
        desc='单卡离线引擎，5 s 目标，'+study
        put(pid,key,'M-engine','B',st.mean(ys),'MLSysim','A4_'+study+'_summary.provenance.json','audit/engine_boards.csv / '+' '.join(q['board'] for q in v),desc,'逐次计数器差分，再按配置、实体卡分层等权','仅限 FP16 同策略短静置，空闲段含降频过渡，可能高于长时待机。驱动见分卡表。不能与同批参数重复加权。',len(v),'归档计数器短窗',lo=min(ys) if len(v)>1 else None,hi=max(ys) if len(v)>1 else None,span='实体卡均值范围，非置信区间' if len(v)>1 else '',version='a2b3b6c / b50b788',model=model,software='vLLM offline '+v[0]['version'],policy='平台原设置，单卡',power_limit=cap,round=2,obs='%d 张不同卡，%d 个非预热窗口'%(len(v),sum(x['trials'] for x in v)),port='NVML 板卡能量',raw_unit='mJ,s',pref=0 if name=='boards' else 1 if len(v)>1 else 4,ownership='Modal 容器，独立设备编号',matched=','.join(r['board'] for r in v),date='2026-11')
    evidence=dict(ids=len(uids),overlap=len(loaded&set(uids)),configurations=len(report),windows=len(out),max_abs_difference_W=max(map(abs,vec(report,'delta_W'))),min_s=min(vec(out,'idle_s')),max_s=max(vec(out,'idle_s')),counter_issues=sum(x['idle_J']<0 for x in out))
    save('audit/offline_validation.json',evidence)
    return evidence
