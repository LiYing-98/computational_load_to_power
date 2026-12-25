"""P01 and P05. Descriptive audit, no training or extrapolation."""
from pathlib import Path
import argparse, csv, hashlib, itertools, statistics as st
from collections import defaultdict, Counter

def write(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def split_rows(header,s):
    return [dict(zip(header.split(),row.split('|'),strict=True)) for row in s.strip().splitlines()]

def hypotheses(out):
    rows=split_rows('hypothesis event level trigger unit timing_rule response_expectation timing_observable alternative falsifier prerequisite evidence',"""
H01|前向与反向|微批|取到下一微批|ms至s|前向后反向，重算延长反向|矩阵密集段可升，访存段可降|算子与微批起止|内核切换或采集节律|谷无固定相位且与采集锁相|同卡细粒度功率及算子轨迹|Training/step1/reports/mechanism.md
H02|梯度累积与更新调用|调用|累计G次反向|s|按完成G个微批而非每个微批触发，尾批例外|更新可受带宽限制，非必降|清零、微批、step、溢出位|分片规约或尾批|更新相位不随G变化|独立调用及成功更新标志|Training/step2/survey/x06_events.csv
H03|梯度规约与参数收集|层和并行组|梯度桶可用或下层需分片|ms至s|梯度就绪后发起，参数就绪后计算，取关键路径|有重叠可无谷，裸露等待可能降|各秩collective及计算流|数据慢卡或CPU卸载|谷时通信已结束且无阻塞|分组、时钟、链路和流|Training/step1/reports/mechanism.md
H04|流水空隙与慢卡|卡组|预填、排空或屏障|微批至更新|不同秩的空隙有序错开，等齐时慢卡最后到|单卡深跌可能被组和抵消|逐秩批号、空闲和屏障|全局阻塞存盘|无流水组且无屏障等待|同步卡级轨迹及调度|Training/step1/reports/mechanism.md
H05|数据等待|批间|队列耗尽后等待下一批|ms至s或更长|队列空先于算子断流，成功预取遮蔽|GPU可降，CPU不一定降|预取队列、存储读、H2D|卸载回迁|谷中队列充足且算子持续|存储与主机传输同钟|Training/step1/reports/mechanism.md
H06|CPU卸载|层至更新|参数迁入、回传或主机优化|ms至s|迁移或主机更新完成后才能继续依赖计算|GPU可能降，主机活跃可持续|PCIe、CPU核、优化器轨迹|规约慢卡|关闭卸载仍相同且无等待|配置和分项同机计量|Vercellino `2.2
H07|训练与评估交替|外层|日志步、样本、轮次或墙钟到阈值|min至h|按K步触发则相邻起点跨前评估与K步训练，按样本触发另计|评估可高也可低，收尾单列|原生计数、切换时戳|保存或周期性数据等待|逐次边界不匹配或对照同样命中|同版本触发器和执行日志|Vercellino 表1至2及Training/step2/revision/results/z04/pairs.csv
H08|扩散评估内图像生成|内层|评估批开始后反复去噪、解码、汇聚|s至min|若评估内重复，阶段开始重置相位，工作量跟生成批数|生成可高，切批及等齐可低|批号、采样步、FID与CLIP时标|训练微批或同步写盘|同样节律出现在评估外且生成边界不符|评估与去噪时标及逐卡对时|Vercellino `3.3
H09|保存及恢复|外层|按步、样本、轮或墙钟发起|min级或一次性|写入前先快照，异步只计暴露等待|同步停算可能降，异步可无响应|触发、快照、落盘和下步开始|评估或通信暂停|禁保存仍有同节律或谷中无阻塞|实际配置和I/O提交完成日志|Training/step2/revision/results/z35/settings.csv
H10|阶段渐变|作业内|预热、学习率调度与缓存状态变化|min至h|独立调度边界应先于统计特征变化|早期深跌密，随后可能趋稳|调度日志、评估频率、掉频|评估、动态形状或数据切换|改调度后边界不随动|匹配训练对照及阶段时标|Li 图13及附录A
H11|采样混叠|观测|刷新间隔和导出压缩|仪表至导出周期|伪峰随采集间隔而非活动变|压缩削峰，刷新重复可生假平台|原始时戳、读数、降采样版本|真实工作节律|独立异步仪表也与活动同相|刷新窗口及原始序列|Training/step2/survey/x09_channels.csv
""")
    write(out/'results/hypotheses.csv',rows)

def records(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def groups(data,keys):
    grouped=defaultdict(list)
    for r in data:grouped[tuple(r[k] for k in keys.split())].append(r)
    return grouped

def vals(group,k):
    return [float(r[k]) for r in group]

def declared(repo,out):
    import json
    ar=read('CPU/step2/01_data/archive_inventory.csv')
    members=[r['member'] for r in ar if r['directory']=='0' and not r['member'].startswith('.git/') and '/.git/' not in r['member']]
    tm=[m for m in members if 'train' in m.lower()]
    logs=[m for m in tm if m.endswith('.log')]
    assert len(logs)==598
    finding=[dict(source='S01',coverage='NLR312 非.git文件',n=len(members),note='按归档清单核目录，未提取私人标识')]
    for ext,n in sorted(Counter(Path(k).suffix for k in tm).items()):
        finding.append(dict(source='S01',coverage='路径含train '+ext,n=n,note='清单分层，训练应用与调度日志未辨认，后处理脚本不是训练入口'))
    cfg=read('Training/step1/nlr/paper_check.csv')
    full=[r for r in s2('nlr/jobs.csv') if r['window_kind']=='full']
    by_cfg=groups(full,'config_id')
    # Re-transcription from paper T1 and T2. Do not infer step timing from aggregate counts.
    target={'LoRA-02':(5152,7.20),'LoRA-04':(3171,4),'LoRA-08':(2090,6.17),'LoRA-16':(1798,5),
            'SD-01':(24632,5),'SD-02':(12480,5),'SD-04':(5784,3),'SD-08':(3202,2),'SD-16':(1432,1)}
    summary=[]
    for c in cfg:
        name=c['config_id']
        q=by_cfg[name,]
        nodes=int(q[0]['n'])
        dur,evals=target[name]
        assert evals==float(c['evaluations']) and dur==int(c['duration_s']) and len(q)==int(c['raw_n'])
        val=vals(q,'mean_W')
        summary.append(dict(config_id=name,task=q[0]['task'],nodes=nodes,gpu_count=4*nodes,release_runs=len(q),paper_caption=6,
          paper_eval_mean=evals,paper_runtime_s=dur,mean_span_s=st.mean(vals(q,'span_s')),mean_valid_s=st.mean(vals(q,'valid_s')),
          span_minus_paper_s=st.mean(vals(q,'span_s'))-dur,nominal_global_batch=4*nodes if name.startswith('LoRA') else '',
          Step1_GPU4_W=c['G4_W'],Step2_minus_Step1_W=st.mean(val)-float(c['G4_W']),GPU4_job_mean_W=st.mean(val),GPU4_job_sd_W=st.stdev(val),GPU4_job_min_W=min(val),GPU4_job_max_W=max(val),
          GPUall_job_mean_W=st.mean(vals(q,'group_W')),basis='弱扩展，按作业等权；全观察窗含首尾；非固定工作量'))
    write(out/'results/mech/s01_scale.csv',summary)
    settings={x['run_id']:x for x in s2('revision/results/z35/settings.csv')}
    xr=s2('survey/x04_runs.csv')
    matched=[]
    for (bundle,),g in groups(xr,'local_bundle').items():
        path='Training/step2/.runtime/survey/'+bundle
        record=register(path)
        payload=json.loads(record.read_text(encoding='utf-8-sig'))
        idx={hashlib.sha256(k.encode()).hexdigest():v for k,v in payload.items()}
        for r in g:
            key=r['run_id'];item=idx[r['source_run_sha256']]
            setting=settings[key]
            samples=item['samples']
            count=Counter(str(s['gpu_id']) for s in samples)
            tids={str(s['time_relative_s']) for s in samples}
            clk=sorted(float(k) for k in tids)
            ck=str(item['run']['checkpoint_interval'])
            stages=sum(s.get('stage') not in (None,'','None','null') for s in samples)
            assert ck==str(r['checkpoint_interval']) and int(r['stage_points'])==stages
            matched.append(dict(run_id=key,quality=setting['quality_status'],model=setting['model'],method=setting['method'],gpu=setting['gpu_type'],save=setting['save'],bundle_ckpt=ck,stages=stages,
                batch=setting['microbatch_size'],accum=setting['grad_accum_steps'],dp_tp_pp=setting['parallelism'],
                cards=len(count),min_points=min(count.values()),max_points=max(count.values()),clocks=len(clk),median_clock_s=st.median(b-a for a,b in zip(clk,clk[1:])),
                compact_compatible=bool(len(count)==4 and max(count.values())<=600 and 'Total' not in count),
                meaning='主配置按4优化器步；无逐次保存凭据' if setting['save']=='4' else '主扫描无20；单位与执行待核' if setting['save']=='20' else '无足够执行证据；不能视为关保存'))
    matched.sort(key=lambda r:r['run_id'])
    write(out/'results/mech/x04_semantics.csv',matched)
    for (status,save),g in sorted(groups(matched,'quality save').items()):
        finding.append(dict(source='X04',coverage=status+' save='+(save or '空'),n=len(g),note='原包与上游元数据逐行核对，含阶段标签点合计'+str(sum(r['stages'] for r in g))))
    write(out/'results/mech/search.csv',finding)

def board(out):
    import numpy as np
    runs=[r for r in s2('boards/runs.csv') if r['source_version_id']=='S15a']
    win={r['run_id']:r for r in s2('boards/windows.csv') if r['source_version_id']=='S15a' and r['primary']=='True'}
    w={r['window_id']:r for r in s2('boards/work.csv')}
    events={r['window_id']:r for r in s2('boards/events.csv')}
    sec=groups([r for r in s2('boards/seconds.csv') if r['kept']=='True'],'window_id')
    hw={r['hardware_id']:r for r in s2('boards/hardware.csv')}
    raw=[]
    for r in runs:
        key=r['run_id']
        a=win[key]
        wid=a['window_id']
        b=w[wid]
        d=hw[r['hardware_id']]
        span=float(a['valid_s'])
        J=float(a['valid_kWh'])*3600000
        p=J/span
        ev=events[wid]
        n=int(b['log_iterations'])
        assert n>0 and abs(float(ev['end_s'])-float(ev['start_s'])-span)<1e-7
        ss=sec[wid,]
        pv=vals(ss,'W')
        assert pv and not b['confirmed_updates']
        q05,q95=np.quantile(pv,[.05,.95])
        order=np.argsort(pv)
        cum=np.cumsum(np.array(vals(ss,'valid_s'))[order])
        lo,hi=np.array(pv)[order[np.searchsorted(cum,np.array([.05,.95])*cum[-1])]]
        raw.append({**{k:r[k] for k in ('run_id','config_id','session_id','hardware_id','gpu_sku','workload','phase','model','training_method','precision','sequence_length','microbatch','accumulation','data_parallel','global_batch','seed','driver','torch','transformers','optimizer','offload','other_parallel')},
            'window_id':wid,'valid_s':span,'logged_loops':n,'native_units':b['completed'],'native_unit':b['work_unit'],'success_updates':'',
            'wall_s_per_loop':span/n,'mean_W':p,'energy_kWh':float(a['valid_kWh']),'J_per_loop':J/n,
            'counter_endpoint_uncertainty_s':ev['uncertainty_s'],'kept_seconds':len(pv),'p05_W':lo,'p95_W':hi,'spread_W':hi-lo,
            'moments':'1s bins; valid time empirical CDF','linear_unweighted_spread_W':q95-q05,'linear_minus_empirical_W':(q95-q05)-(hi-lo),'spec_W':d['spec_power_W'],'observed_cap_W':d['observed_cap_W'],
            'theoretical_TFLOP_s':d['dense_compute_TFLOP_s'],'bandwidth_GB_s':d['memory_bandwidth_GB_s'],
            'status':'同板同任务重复' if r['phase']=='core' else '换板链；仅分阶段，不当配置重复'})
    group_keys='hardware_id config_id workload session_id seed precision driver torch transformers microbatch accumulation sequence_length model training_method optimizer data_parallel other_parallel offload'
    core=[r for r in raw if r['phase']=='core']
    gby=groups(core,group_keys)
    means=[];loo=[]
    for g in gby.values():
        v=g[0];assert len(g)==3
        pp=vals(g,'mean_W')
        loops=vals(g,'wall_s_per_loop')
        means.append({**{k:v[k] for k in ('hardware_id','gpu_sku','workload','session_id','config_id','driver','torch','transformers')},
          'n':len(g),'mean_W':st.mean(pp),'sd_W':st.stdev(pp),'range_W':max(pp)-min(pp),'cv':st.stdev(pp)/st.mean(pp),
          'mean_loop_s':st.mean(loops),'sd_loop_s':st.stdev(loops),'mean_loop_J':st.mean(vals(g,'J_per_loop')),
          'median_bin_spread_W':st.median(vals(g,'spread_W')),'mean_over_cap':st.mean(pp)/float(v['observed_cap_W'])})
        for r in g:
            other=[s for s in g if s['run_id']!=r['run_id']]
            ref=st.mean(vals(other,'mean_W'))
            ref_loop=st.mean(vals(other,'wall_s_per_loop'))
            loo.append(dict(run_id=r['run_id'],config_id=v['config_id'],hardware_id=v['hardware_id'],workload=v['workload'],
                     other_runs='|'.join(t['run_id'] for t in other),other_mean_W=ref,observed_W=r['mean_W'],abs_W=abs(ref-r['mean_W']),abs_fraction=abs(ref-r['mean_W'])/r['mean_W'],
                     others_loop_s=ref_loop,observed_loop_s=r['wall_s_per_loop'],abs_loop_s=abs(ref_loop-r['wall_s_per_loop'])))
    contrasts=[]
    for (bid,),g in groups(means,'hardware_id').items():
        by={x['workload']:x for x in g}
        for a,b in itertools.combinations(sorted(by),2):
            l,r=by[a],by[b]
            contrasts.append(dict(hardware_id=bid,gpu_sku=l['gpu_sku'],first=a,second=b,first_W=l['mean_W'],second_W=r['mean_W'],
                                  delta_W=r['mean_W']-l['mean_W'],first_repeat_range_W=l['range_W'],second_repeat_range_W=r['range_W'],
                                  same_stack=all(l[k]==r[k] for k in ('driver','torch','transformers','session_id')),
                                  scope='同板同会话，任务组合同时变，循环单位不等'))
    for name,tab in [('s15a',raw),('s15a_groups',means),('s15a_loo',loo),('s15a_contrasts',contrasts)]:write(out/f'results/mech/{name}.csv',tab)

def x09(out):
    # Local only. Summaries, no high frequency traces or raw identifiers are exported.
    import io, zipfile, numpy as np, pandas as pd
    runs=s2('survey/x09_runs.csv')
    idx={r['member_id']:r for r in s2('survey/x09_inventory.csv')}
    channels=groups(s2('survey/x09_channels.csv'),'run_id')
    src=register('Training/step2/.runtime/survey/X09_zip')
    data=[]
    with zipfile.ZipFile(src) as z:
        assert any('Attribution-NonCommercial-NoDerivatives' in z.read(k).decode('utf-8-sig') for k in z.namelist() if k.endswith('/LICENSE'))
        for r in runs:
            rid=r['run_id'];i=idx[rid]
            assert i['reference']==rid
            b=z.read(i['member'])
            assert hashlib.sha256(b).hexdigest()==i['sha256']
            k=int(r['gpu_measured'])
            cols=['GPU Power [W]'] if k==1 else [f'gpu{x}_power_W' for x in range(k)]
            clocks=['Date','Time'] if k==1 else ['timestamp']
            q=pd.read_csv(io.BytesIO(b),encoding='latin1',low_memory=False,usecols=clocks+cols)
            ts=(pd.to_datetime(q.Date.astype(str)+' '+q.Time.astype(str),format='%d.%m.%Y %H:%M:%S.%f',errors='coerce')
                if k==1 else pd.to_datetime(q.timestamp,format='ISO8601',errors='coerce'))
            s=ts.dropna()
            rec={x:r[x] for x in ('run_id','task','gpu_type','gpu_measured','model_variant','status')}
            rec.update(bad_clock_rows=int(ts.isna().sum()),nonpositive_dt='',span_s='',valid_s='',coverage='',dt_s='',dt_max_s='',mean_card_unchanged='',
                       total_GPU_W='',observed_kWh='',hold_minus_linear_W='',full_60s='',full_900s='',kept_60s='',kept_900s='',M0_60_MAE_W='',M0_900_MAE_W='',reason='')
            data.append(rec)
            if len(s)<2:
                rec['reason']='缺小时，无法核定时序'
                assert r['status']=='unresolved_clock';continue
            t=(s-s.iloc[0]).dt.total_seconds().to_numpy(dtype=float)
            dt=np.diff(t)
            rec.update(nonpositive_dt=int(np.count_nonzero(dt<=0)),span_s=t[-1],dt_s=np.median(dt[dt>0]),dt_max_s=max(dt))
            if rec['nonpositive_dt']:
                rec['reason']='时标非增，禁止重排或补秒'
                assert r['status']=='clock_or_coverage_excluded';continue
            gpu=q.loc[ts.notna(),cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
            alive=np.isfinite(gpu).all(axis=1)&(gpu>=0).all(axis=1)
            m=(dt<=3*rec['dt_s'])&alive[:-1]&alive[1:]
            y=np.where(alive,gpu.sum(axis=1),0)
            t0,t1=t[:-1][m],t[1:][m]
            y0,y1=y[:-1][m],y[1:][m]
            ds=t1-t0
            valid=sum(map(float,ds))
            total=((y0+y1)*.5*ds).sum()
            p=total/valid
            assert abs(p-float(r['mean_W']))<1e-6 and abs(valid-float(r['valid_s']))<1e-6
            assert abs((np.diff(gpu,axis=0)==0).mean()-st.mean(vals(channels[rid,],'unchanged_fraction')))<1e-7
            rec.update(mean_card_unchanged=(np.diff(gpu,axis=0)==0).mean(),valid_s=valid,coverage=valid/t[-1],total_GPU_W=p,
                       observed_kWh=total/3600000,hold_minus_linear_W=(y0*ds).sum()/valid-p)
            for scale in (60,900):
                n=int(t[-1]//scale)
                edges=np.arange(n+1,dtype=float)*scale
                # Integrate all completed segments and at most one clipped linear segment.
                i=np.searchsorted(t1,edges,side='right')
                v0=np.r_[0.,np.cumsum(ds)][i]
                j0=np.r_[0.,np.cumsum(ds*(y0+y1)*.5)][i]
                j=np.minimum(i,len(t0)-1)
                tail=np.where(i==len(t1),0.,np.clip(edges-t0[j],0,ds[j]))
                v=np.diff(v0+tail)
                e=np.diff(j0+tail*(y0[j]+.5*(y1[j]-y0[j])*tail/ds[j]))
                mask=v>=scale*.95-1e-8
                rec[f'full_{scale}s']=n
                rec[f'kept_{scale}s']=int(mask.sum())
                if mask.any():rec[f'M0_{scale}_MAE_W']=np.abs(e[mask]-p*v[mask]).sum()/v[mask].sum()
            rec['reason']='至多一刻钟，不能验证跨刻钟变化' if rec['kept_900s'] else '不足完整刻钟'
    write(out/'results/mech/x09.csv',data)
    pairs=[]
    for (model,),q in groups([dict(r,model=r['model_variant'].replace(r['gpu_type'],'GPU')) for r in data if r['gpu_measured']=='8' and r['status']=='ok'],'model').items():
        dd={r['gpu_type']:r for r in q}
        a=dd.get('H100',{});b=dd.get('B200',{})
        pairs.append(dict(label=model,H100=a.get('run_id',''),B200=b.get('run_id',''),H100_W=a.get('total_GPU_W',''),B200_W=b.get('total_GPU_W',''),
            B200_minus_H100_W=b['total_GPU_W']-a['total_GPU_W'] if a and b else '',
            status='仅标称相同，逐条，实绩和起止未知' if a and b else '无同名配置，不配对'))
    write(out/'results/mech/x09_pairs.csv',pairs)

def evidence(repo,out):
    import zipfile,json
    p=Path(__file__).resolve().parents[1]/'.runtime/mech'
    stamp='2026-12-25'
    for name,loc,url in [('choukse','01_原始PDF/*Choukse*','2508.14318v2'),('vercellino','01_原始PDF/*Vercellino*','2604.07345v1'),('li','','2409.11416v1')]:
        f=next((repo.parent/'detail_re').glob(loc)) if loc else p/'li.pdf'
        up.append(dict(path='https://arxiv.org/pdf/'+url,sha256=digest(f),bytes=f.stat().st_size,kind='原文核读 '+stamp,
                       locator='W/'+f.relative_to(repo.parent).as_posix() if loc else 'Training/step3/.runtime/mech/li.pdf'))
    base='https://github.com/mlcommons/training/blob/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/'
    with zipfile.ZipFile(p/'v40.zip') as z:
        for k in sorted(z.namelist()):
            if k.endswith('/'):continue
            b=z.read(k)
            up.append(dict(path=base+k,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),kind='官方v4.0参考，仅文本 '+stamp,locator='Training/step3/.runtime/mech/v40.zip#'+k))
    tree=json.loads(register('Training/step1/.runtime/survey/X04_tree').read_text(encoding='utf-8'))
    entries={Path(r['path']).name:r for r in tree['tree'] if r['type']=='blob'}
    assert tree['sha']=='e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5'
    for f in sorted(p.iterdir()):
        if f.suffix not in ('.py','.mjs') and f.name!='LICENSE':continue
        e=entries[f.name];b=f.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==e['sha']
        up.append(dict(path='https://github.com/systems-power-review/AI-power-trace-explorer/blob/'+tree['sha']+'/'+e['path'],sha256=digest(f),
                       bytes=len(b),kind='作者导出项目，Git对象核对 '+stamp,locator='Training/step3/.runtime/mech/'+f.name))
    for f in ['Training/step1/reports/mechanism.md','Training/step2/nlr/audit.csv','Training/step1/src/nlr.py','Training/step2/src/nlr.py','Training/step2/src/boards.py','Training/step1/sources/nlr_artifacts.csv','Training/step2/.runtime/survey/X04_paper',
              'Training/step2/.runtime/survey/X04_catalog','Training/step2/.runtime/survey/X09_meta','Training/step2/.runtime/boards/a_runner.py',
              'Training/step2/.runtime/boards/a_training.py','Training/step2/boards/protocol_check.csv','Training/step2/boards/points.csv',
              'Training/step2/survey/x09_bins.csv','Training/step2/boards/report.md','Training/step2/survey/report.md']:
        register(f)

def main():
    global register,read,s2,up
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../..'))
    p.add_argument('--out',type=Path,default=Path('.'))
    a=p.parse_args()
    repo=a.repo.resolve();out=a.out.resolve()
    up=[]
    def register(f):
        x=repo/f
        up.append(dict(path=f,sha256=digest(x),bytes=x.stat().st_size,kind='本地只读',locator=f))
        return x
    def read(f):return records(register(f))
    def s2(f):return read('Training/step2/'+f)
    hypotheses(out)
    declared(repo,out)
    board(out)
    evidence(repo,out)
    x09(out)
    relations(out)
    unique={r["path"]:r for r in up}
    write(out/"audit/up_mech.csv",[unique[k] for k in sorted(unique)])
    print('P01-P05 mechanism evidence complete')

def relations(out):
    import re
    s=out/'results/mech'
    config=register('Training/step2/.runtime/boards/a_weights.yaml').read_text(encoding='utf-8-sig').split('  W5:',1)[1].split('  W6:',1)[0]
    shape={k:int(v) for k,v in re.findall(r'(?m)^\s+(\w+): +(\d+)\b',config)}
    B,L,N,H,V=[shape[k] for k in ('batch_size','seq_len','n_layer','n_embd','vocab_size')]
    records5={r['run_id']:r for r in s2('boards/runs.csv') if r['phase']=='core' and r['source_version_id']=='S15a' and r['workload']=='W5'}
    projection=2*B*L*(12*N*H*H+V*H)
    att=4*N*B*L*L*H
    flo=3*(projection+att*(L+1)/(2*L))
    fhi=3*(projection+att)
    detail=[]
    for row in records(s/'s15a.csv'):
        if row['run_id'] not in records5:continue
        src=records5[row['run_id']]
        assert int(src['microbatch'])==B and int(src['sequence_length'])==L
        bytes_=28*int(src['trainable_or_model_params'])
        peak=float(row['theoretical_TFLOP_s'])*1e12;bw=float(row['bandwidth_GB_s'])*1e9
        wall=float(row['wall_s_per_loop'])
        detail.append(dict(run_id=row['run_id'],gpu=row['gpu_sku'],B=B,L=L,N=N,H=H,V=V,heads=shape['n_head'],
            causal_FLOP=flo,full_FLOP=fhi,optimizer_bytes=bytes_,FP16_peak_TFLOP_s=peak/1e12,nominal_GB_s=bw/1e9,
            projection_and_causal_peak_s=flo/peak,projection_and_full_peak_s=fhi/peak,AdamW_stream_peak_s=bytes_/bw,
            serial_ideal_s=fhi/peak+bytes_/bw,observed_s=wall,observed_over_serial=wall/(fhi/peak+bytes_/bw),
            equivalent_TFLOP_s=fhi/1e12/wall,effective_status='配置量级对照，不校准；忽略非矩阵算子及其他访存；T4带宽取规格下限'))
    write(s/'w5_scale.csv',detail)
    x9=records(s/'x09.csv')
    pairs=[]
    for gpu in ['B200','H100']:
        rows=[r for r in x9 if r['gpu_type']==gpu and r['status']=='ok' and r['model_variant'].startswith('LLM_')]
        def labels(r):
            m=re.search(r'Lamma(\d+)B_SeqLength(\d+)_Deepspeedds_z(\d+)_BatchSize(\d+)',r['model_variant'])
            return list(map(int,m.groups()))
        for a,b in itertools.combinations(rows,2):
            u,v=labels(a),labels(b)
            change=[j for j in range(4) if u[j]!=v[j]]
            if len(change)!=1:continue
            i=change[0]
            if u[i]>v[i]:a,b,u,v=b,a,v,u
            pairs.append(dict(gpu=gpu,axis=['model_B','seq_label','zero_stage','batch_label'][i],small=u[i],large=v[i],
                              a=a['run_id'],b=b['run_id'],a_W=a['total_GPU_W'],b_W=b['total_GPU_W'],
                              delta_W=float(b['total_GPU_W'])-float(a['total_GPU_W']),scope='8卡同名其余标签，非受控干预'))
    write(s/'x09_axis.csv',pairs)
    rel=split_rows('relation_id target domain scope rule units required_fields assumed_coefficients overlap basis independent_check residual support counterevidence evidence',"""
M01|微批工作量|S01 LoRA|DP=4n，等批，无跳步|B=b·G·DP|样本/名义更新|b,G,DP|无|TP/PP不重复|结构|论文配置与每节点卡数|实际吞吐和成功更新数未知|计划8/16/32/64|尾批、溢出或重放破坏等量|results/mech/s01_scale.csv
M02|微批墙钟|活动|串行更新|T=Σ微批时间+净更新开销+未分类|s|逐微批、更新调用|固定G时平均步时需标定|反向内通信不重加|identity|X06事件并集|跨卡等待、溢出未知|只支持已记时段|重入及异步不可用串行和|results/events.csv
M03|计算与访存|同一核|完全重叠、单精度域|t≈max(F/Ceff,Q/Beff)|s|形状、精度、重算、缓存复用、有效算力带宽|两个有效效率未知|部分重叠另扣交集|必要条件|W5算量与窗口量级对照|非矩阵、真实访存、执行效率未识别|不能计算新任务功率|峰值算力不能提供净步时|results/mech/w5_scale.csv
M04|通信|分组|分块链路无竞争|t_net≈轮数·α+字节/B_eff|s|DP/TP/PP、算法、桶、分片、拓扑|启动时延和有效带宽未知|t_裸露=通信并集减计算交集|候选|S01弱扩展，不同规模对照|缺集体通信和逐秩同步|不能分配瓦数贡献|额外通信可完全隐藏|results/mech/s01_scale.csv
M05|低态等待|互斥二态|t_c>0，同钟，低态只等候|T=t_c+t_w,D=t_c/T=1/(1+t_w/t_c)|s及比例|独立计算与等待轨迹|两态映射待检|须互斥且完整|identity|应用和电表事件分别核|区间阈值反算不证明机制|只作代数约束|评估、卸载仍可计算|results/events.csv
M06|外层评估|S01|顺序阻塞，每K步|相邻起点≈前评估时长+K·步时+裸露等待|s|触发单位、K、有效全局批量和各耗时|时长需来源外标定|并发另算关键路径|候选|MLPerf v4.0与论文|缺实际启动参数和时戳|可列次数，不能指定谷|按样本、轮次或时钟触发需换规则|reports/mechanism.md
M07|保存|X04|仅同步阻塞|新增时长=关键路径上独占保存时长|s|周期单位、异步队列、写量及带宽|阻塞比例未知|后台重叠不另算|候选|四卡导出包逐条复核|无执行日志|保留计划，不反算步时|导出无阶段标签|results/mech/x04_semantics.csv
M08|平台功率|S15a|同板同任务同栈|其余两次均值描述目标调用|W|板号、会话、版本、工作负载及两次实绩|须同板标定|计量仅到板|重复互查|按目标调用排除自身|同会话相关，跨平台未知|63次，21组|跨任务或换板不成立|results/mech/s15a_loo.csv
M09|高低代表值|S15a|同板合成工作量|保留主体分位差，不指定高低|W|硬件、算子强度、活跃状态、测量分辨率|需独立功率计量|功率域含板上多单元|描述性|比较三个任务的秒均分位差|无状态对齐|只适用实测窗口|板上限非高态，等待非裸空闲|results/mech/s15a_groups.csv
M10|同标签跨平台|X09|8卡同名窗口|差=B200组均值−H100组均值|W|名义负载、设备、时钟|无配对软件和实绩|不拼接CPU|描述性|按归档重积分并去重|无相同训练进度保证|只作片段差|RTX3060异域，短于完整刻钟|results/mech/x09_pairs.csv
M11|配置对照|X09|8卡同平台同名其余标签|差=标签较大组−标签较小组|W|模型、序长、ZeRO阶段、批量|精度和实际处理量未齐|变化可经并行效率传导|描述性|单个名义标签变动|隐藏设置未知|无独立配置重复|小样本不识别因果|results/mech/x09_axis.csv
M12|W5计算量级|S15a|完整GPT2形状及两种注意力遍历|3倍前向矩阵FLOP/FP16峰值+28字节·参数数/规格带宽|s|B,L,N,H,V,参数数、设备规格|理想串行、FP32 AdamW一读一写|更新在反向后，不跨阶段取max|量级诊断|实测循环时长逐调用比对|未建模内核、带宽损耗、部署实现|不能当上下界或拟合系数|SDPA路径和跳步未观测|results/mech/w5_scale.csv
""")
    write(out/'results/relations_mech.csv',rel)

if __name__=='__main__':
    main()
