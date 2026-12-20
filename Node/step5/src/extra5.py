"""Supplement X only. No planning or calibration coefficients, no changes to historical layers.
J3 uses decoded frames, CPU readings, and GPU counter increments. S08 starts at checked 1 s bins.
"""
from common5 import R,read,out,save,header,sha,pct,groups
import numpy as np
import statistics as st
from datetime import datetime,timezone
from pathlib import Path
import json,sys,math

PRE='extra/'
JD='../step4/.runtime/newpairs/energytrackerlocal/'
MD='../step3/audit/mixed_'
UP='../step4/newpairs/desktop_windows.csv'
WIN='../step1/analysis_windows.csv'
JURL='https://github.com/la23156/energytrackerlocal/tree/a84cb2c433c5d6bb5a71e744f0a7ccd020413189'
SURL='https://github.com/hm-green-it-lab/hotc2026/tree/f3afadc52ab9b79a745bc17034f3f4393cc24176/EXPERIMENT_AUTOMATION/output'
JGAP='单台桌面短任务，插座 OCR 延迟经全程反算，CPU 为软件封装代理，队列和背景未知'
SGAP='HPC 混合采集，时钟未校准，卡可见性及供电边界未核，缺 CPU'
THRESH=(.90,.95,.99)
FIELDS=['N','G','B','C_proxy','R_proxy']
def emit(name,rows,tpl=False):out(PRE+name+'.csv',rows,header(name)if tpl else())
def stamp(t):return datetime.fromtimestamp(t,tz=timezone.utc).isoformat()
def datafile(v):return MD+v+'.csv'
def val(z,k):return z.get(k,'')!=''
def diff(z,u,k):return z[k]-u[k]if val(z,k)and val(u,k)else''
def ext(x):return max(x)-min(x)
def previous(t,v,query):return v[np.clip(np.searchsorted(t,query,side='right')-1,0,len(t)-1)]
def numeric(rows,k):return np.array([float(r[k])if r[k]else np.nan for r in rows])
def ok(c,t=.95):return c+1e-9>=t

def runs(t0,t1,flag):
    """Retain the actual intervals; do not join over any missing bin."""
    bounds=[]
    for a,b,v in zip(t0,t1,flag,strict=True):
        if not v:continue
        if bounds and a==bounds[-1][1]:bounds[-1][1]=b
        else:bounds.append([a,b])
    return bounds

def summarize(key,variant,t0,t1,n,g,c=None,segments=None,intervals=None):
    t0,t1,n,g=map(np.asarray,(t0,t1,n,g))
    vals=dict(N=n,G=g,B=n-g)
    if c is not None:vals.update(C_proxy=c,R_proxy=n-g-c)
    dt=t1-t0
    assert np.all(dt>0) and np.all(t0[1:]==t1[:-1])
    use=np.logical_and.reduce([np.isfinite(v)for v in vals.values()])
    nominal=float(sum(dt));valid=float(sum(dt[use]));cov=valid/nominal
    kept=runs(t0,t1,use)
    gap=runs(t0,t1,~use)
    assert abs(sum(b-a for a,b in kept)-valid)<1e-6
    row=dict(window_id=key,variant=variant,exposure_s=nominal,observed_s=valid,coverage=cov,
        segments=len(kept),max_contiguous_s=max([b-a for a,b in kept]or[0]),
        largest_gap_s=max([b-a for a,b in gap]or[0]),gap_count=len(gap),
        passed90=ok(cov,.90),passed95=ok(cov),passed99=ok(cov,.99))
    for field,v in vals.items():
        x=v[use]
        energy=float(np.dot(x,dt[use]))
        row[field+'_W']=energy/valid if valid else ''
        row[field+'_J']=energy if valid else ''
        if field in ('B','R_proxy'):
            row[field+'_negative_s']=float(np.sum(dt[use][x<0]))
            row[field+'_minimum_W']=min(x)if valid else''
    if valid:
        assert abs(row['N_J']-row['G_J']-row['B_J'])<1e-6
        if c is not None:assert abs(row['B_J']-row['C_proxy_J']-row['R_proxy_J'])<1e-6
    if segments is not None:
        for i,(lo,hi) in enumerate(kept):
            select=use&(t0>=lo)&(t1<=hi)
            assert abs(dt[select].sum()-(hi-lo))<1e-6
            seg=dict(window_id=key,mask_segment=i,offset_start_s=lo-t0[0],offset_stop_s=hi-t0[0],common_s=hi-lo)
            for field,v in vals.items():seg[field+'_J']=float(np.dot(dt[select],v[select]))
            segments.append(seg)
    if intervals is not None:
        for i in range(len(t0)):
            item=dict(window_id=key,offset_start_s=t0[i]-t0[0],offset_stop_s=t1[i]-t0[0],valid_joint=use[i])
            for field,v in vals.items():item[field+'_W']=v[i] if use[i]else''
            intervals.append(item)
    return row

def bundle(main,options):
    """Quantify truncation, first/last drift, unaligned wall and fixed-mask shifts."""
    by_variant={r['variant']:r for r in options}
    for x in options:
        for k in ('B','R_proxy'):x[k+'_diff_full_W']=diff(x,main,k+'_W')
    for k in ('B','R_proxy'):
        if not val(main,k+'_W'):continue
        main[k+'_trim_effect_W']=diff(by_variant['middle80'],main,k+'_W')
        main[k+'_second_minus_first_W']=diff(by_variant['second'],by_variant['first'],k+'_W')
        centers=[by_variant['fixed_'+str(i)]for i in (-1,0,1)]
        assert ext([r['observed_s']for r in centers])<1e-6
        if all(val(r,k+'_W')for r in centers):
            main[k+'_lag_span_W']=ext([r[k+'_W']for r in centers])

def mixed(segments,intervals,variants):
    current=read(datafile('seconds'))
    old={r['run_id']:r for r in read(datafile('summary'))}
    base={(r['run_id'],r['scenario']):r for r in read(datafile('sensitivity'))}
    src={r['run_id']:r for r in read(WIN)if r['source_id']=='S08'}
    rows=[]
    for (key,),data in groups(current,'run_id').items():
        hist=old[key]
        n,g=numeric(data,'AC_W'),numeric(data,'visible_GPU_W')
        t=numeric(data,'offset_s')
        assert np.array_equal(t,np.arange(len(data))) and np.all(np.isfinite(g))
        assert np.array_equal(np.isfinite(n),numeric(data,'valid').astype(bool))
        T=len(data)
        parts=[]
        for tag,a,b in [('full',0,T),('middle80',T*.1,T*.9),('first',0,T/2),('second',T/2,T)]:
            m=(t+1>a)&(t<b)
            parts.append(summarize(key,tag,np.maximum(a,t[m]),np.minimum(b,t[m]+1),n[m],g[m],
                 segments=segments if tag=='full'else None,intervals=intervals if tag=='full'else None))
        # Shift the GPU series only. Use the identical inner range in all three tests.
        for k in (-1,0,1):
            s=summarize(key,'fixed_'+str(k),t[1:-1],t[1:-1]+1,n[1:-1],g[1+k:T-1+k])
            p=base[key,f'compare_GPU_t{k:+d}s']
            assert abs(s['B_W']-float(p['diagnostic_only_W']))<1e-5
            parts.append(s)
        for item,variant in zip(parts[:2],['full','central80'],strict=True):
            ref=base[key,variant]
            for a,b in [('observed_s','valid_s'),('N_W','AC_W'),('G_W','visible_GPU_W'),('B_W','diagnostic_only_W')]:
                assert abs(item[a]-float(ref[b]))<1e-5
        w=parts[0];bundle(w,parts)
        assert w['max_contiguous_s']==float(hist['max_contiguous_s'])
        variants.extend(parts)
        row=dict(w,source_id='S08',family_id='S08',host_id='S08group',deployment_id='S08_'+hist['model'],
             session_id=key,run_id=key,block_id=key,state='mixed_HPC',duration_s=T,unit='W/台',
             start_utc=stamp(float(hist['clock_start_UTC_s'])),end_utc=stamp(float(hist['clock_end_UTC_s'])),
             evidence_grade='X_diagnostic',eligible_B=False,eligible_R=False,exclusion=SGAP,
             channel_ids='S08_N S08_G',C_W='',R_W='',C_proxy_W='',R_proxy_W='',boundary='Shelly_visible_GPU',
             raw_locator=src[key]['source_locator'],model=hist['model'],statistic='混合记录共同有效秒均值',
             installed_gpus=1,active_gpus='',level='',benchmark_runtime_s=hist['benchmark_runtime_s'],
             benchmark_fraction=float(hist['benchmark_runtime_s'])/T,mask_id=key,scope='X only',used=True)
        rows.append(row)
    assert len(rows)==9 and sum(r['observed_s']for r in rows)==1699
    return rows

def sensor_pack(folder,checks,lags):
    path=JD+'data/'+folder+'/'
    c=read(path+'cpu.csv');g=read(path+'gpu.csv');m=read(path+'meter_decoded.csv')
    meta=json.loads((R/(path+'run_meta.json')).read_bytes())['config']
    assert meta['lhm_cpu_sensor']=='/intelcpu/0/power/0' and meta['meter']['valid_range']==[30,800]
    ct,cp=numeric(c,'ts'),numeric(c,'cpu_pkg_w')
    gt,gj,gp=numeric(g,'ts'),numeric(g,'gpu_energy_mj')/1000,numeric(g,'gpu_w')
    mt,wall=numeric(m,'ts'),numeric(m,'wall_w')
    wall[(wall<30)|(wall>800)]=np.nan
    assert np.all(np.diff(gj)>=0) and min(cp)>0
    for k,t,x,bound in [('N',mt,wall,.8),('G',gt,gj,.15),('C_proxy',ct,cp,.8)]:
        times=np.diff(t)
        assert times.min()>0 and times.max()<=bound,(k,times.max())
        checks.append(dict(source_id='J3',run=folder,channel=k,n=len(t),bad=int(np.sum(~np.isfinite(x))),
            min_dt_s=times.min(),median_dt_s=np.median(times),max_dt_s=times.max(),
            adjacent_equal=int(np.sum(np.diff(x)==0)),counter_negative=int(np.sum(np.diff(x)<0))if k=='G'else'',
            check_bound_s=bound))
    # Replicate upstream lag search only. Subsequent analysis restores every missing OCR frame.
    known=np.isfinite(wall);w=wall[known];wt=mt[known]
    sm=np.array([st.median(w[max(i-1,0):i+2])for i in range(len(w))])
    grid=np.arange(max(wt.min(),gt.min()),min(wt.max(),gt.max()),.1)
    soft=np.interp(grid,gt,gp+np.interp(gt,ct,cp))
    scores=[]
    for j in range(81):
        lag=j/10
        corr=np.corrcoef(soft,previous(wt,sm,grid+lag))[0,1]
        lags.append(dict(run=folder,lag_s=lag,correlation=corr,diagnostic_only=True))
        scores.append((corr,lag))
    _,lag=max(scores)
    assert lag==(4.1 if folder=='full_run' else 2.9)
    # Median perturbation retains invalid positions and cannot bridge a hole.
    local=wall.copy()
    good=known[:-2]&known[1:-1]&known[2:]
    local[1:-1][good]=np.median([wall[:-2][good],wall[1:-1][good],wall[2:][good]],axis=0)
    area=np.r_[0,np.cumsum(.5*(cp[:-1]+cp[1:])*np.diff(ct))]
    def channel(a,b):
        assert max(ct[0],gt[0])<=a<b<=min(ct[-1],gt[-1])
        def cpu_j(times):
            i=np.clip(np.searchsorted(ct,times,side='right')-1,0,len(ct)-2)
            u=times-ct[i]
            return area[i]+u*(cp[i]+.5*u*(cp[i+1]-cp[i])/(ct[i+1]-ct[i]))
        def estimate(knots):
            dt=np.diff(knots)
            return np.diff(np.interp(knots,gt,gj))/dt,np.diff(cpu_j(knots))/dt
        return estimate
    return mt-lag,wall,local,channel,lag

def j3(segments,intervals,variants):
    prior={r['window_id']:r for r in read(UP)}
    old={r['window_id']:r for r in read('../step4/evidence/windows.csv')if r['source_id']=='J3'}
    rows=[];unused=[];checks=[];lags=[]
    for run,folder in enumerate(['full_run','rerun_7b']):
        mt,wall,local,channel,lag=sensor_pack(folder,checks,lags)
        path=JD+'data/'+folder+'/windows.csv'
        for i,((model,),data)in enumerate(groups(read(path),'model').items()):
            block=f'J3b{run}{i}'
            assert len(data)==31 and data[0]['kind']=='idle'
            for j,r in enumerate(data):
                key=f'{block}W{j:02}'
                p=prior[key]
                active=p['used']=='True'
                assert p['model']==r['model'] and p['run']==folder and float(p['meter_lag_s'])==lag
                assert not r['error'] and (active or (model=='qwen2.5:7b'and not run))
                lo=float(r['t_start']);hi=float(r['t_end']);dur=hi-lo
                assert abs(float(p['duration_s'])-dur)<1e-7
                if not j:idle_end=hi
                estimate=channel(lo,hi)
                gg,cc=estimate(np.array([lo,hi]))
                assert abs(float(gg[0])-float(p['gpu_W']))<1e-6
                assert abs(float(cc[0])-float(p['cpu_W']))<1e-6
                parts=[]
                def grid(a,b,shifts):
                    knots=[np.array([a,b])]
                    for k in shifts:
                        left=np.searchsorted(mt,a+k,side='right')
                        right=np.searchsorted(mt,b+k)
                        knots.append(mt[left:right]-k)
                    return np.unique(np.concatenate(knots))
                def sample(knots,k=0,series=wall):
                    tt=(knots[1:]+knots[:-1])/2+k
                    ix=np.searchsorted(mt,tt,side='right')-1
                    return np.where((ix>=0)&(ix<len(mt)-1),series[np.clip(ix,0,len(mt)-1)],np.nan)
                for tag,a,b,k in [
                    ('full',lo,hi,0),('median3',lo,hi,0),('middle80',lo+.1*dur,hi-.1*dur,0),
                    ('first',lo,lo+dur/2,0),('second',lo+dur/2,hi,0),('unaligned',lo,hi,-lag)]:
                    knots=grid(a,b,[k])
                    g,c=estimate(knots)
                    n=sample(knots,k,local if tag=='median3'else wall)
                    parts.append(summarize(key,tag,knots[:-1],knots[1:],n,g,c,
                        segments=segments if tag=='full'and active else None,
                        intervals=intervals if tag=='full'and active else None))
                # Compare the same eligible instants, even with missing frames.
                shifts=(-1,0,1)
                knots=grid(lo,hi,shifts)
                g,c=estimate(knots)
                walls=[sample(knots,k)for k in shifts]
                common=np.all(np.isfinite(walls),axis=0)
                for k,n in zip(shifts,walls,strict=True):
                    parts.append(summarize(key,'fixed_'+str(k),knots[:-1],knots[1:],np.where(common,n,np.nan),g,c))
                w=parts[0]
                bundle(w,parts)
                if active:variants.extend(parts)
                row=dict(w,source_id='J3',family_id='J3',host_id='J3H',deployment_id=block+'dep',
                    session_id=folder,run_id=key,block_id=block,state='finite_closed_loop'if j else'ready_candidate',
                    duration_s=dur,start_utc=stamp(lo),end_utc=stamp(hi),channel_ids='J3_N J3_G J3_C',
                    evidence_grade='X_diagnostic',eligible_B=False,eligible_R=False,exclusion=JGAP,
                    raw_locator=path+'#row='+str(i*31+j+2),model=model,unit='W/台',statistic='桌面短窗共同有效时间均值',
                    boundary='wall_OCR_NVML_LHM_proxy',installed_gpus=1,active_gpus=1 if j else'',
                    level='',C_W='',R_W='',observed_gap_after_idle_s=lo-idle_end if j else'',
                    prompt=r['prompt_id'],category=r['category'],rep=r['rep'],lag_s=lag,
                    historical_wall_W=p['wall_W'],historical_frame_ratio=p['valid_frames_fraction'],
                    cpu_whole_window_W=cc[0],gpu_whole_window_W=gg[0],mask_id=key if active else'',scope='X only',used=active)
                if active:
                    assert abs(cc[0]-float(old[key]['cpu_proxy_W']))<1e-6
                    rows.append(row)
                else:unused.append(row)
    assert len(rows)==186 and len(unused)==31
    emit('J3_first7b',unused)
    emit('J3_sensor_checks',checks)
    emit('J3_lag',lags)
    return rows

def comparisons(rows,variants):
    pairs=[];repeats=[];noise=[]
    vari={(r['window_id'],r['variant']):r for r in variants}
    for (block,),data in groups([r for r in rows if r['source_id']=='J3'],'block_id').items():
        base=data[0]
        assert len(data)==31 and base['state']=='ready_candidate'
        for y in data[1:]:
            aid=base['window_id'];bid=y['window_id']
            minimum=min(y['coverage'],base['coverage'])
            p=dict(source_id='J3',family_id='J3',pair_id=aid+'__'+bid,contrast='desktop_post_warmup_trial',
                host_id='J3H',deployment_id=block+'dep',from_window=aid,to_window=bid,
                from_state=base['state'],to_state=y['state'],event_direction='同模型预热静置与短任务均值对照',
                observed_event=False,shared_baseline_id=aid,validity_mask='各端独立采用墙表、GPU和封装代理共同覆盖',
                eligibility='X_diagnostic',reason=JGAP,model=y['model'],block_id=block,prompt=y['prompt'],rep=y['rep'],
                from_coverage=base['coverage'],to_coverage=y['coverage'],min_coverage=minimum,
                gap_s=y['observed_gap_after_idle_s'],within300=y['observed_gap_after_idle_s']<=300,
                passed90=ok(minimum,.90),passed95=ok(minimum),passed99=ok(minimum,.99),
                unit='W/台',statistic='短窗差',boundary=y['boundary'],installed_gpus=1,active_gpus=1,level='',
                C_W='',R_W='',direction='重复及对齐不足以校准真方向')
            for k in FIELDS:
                z=k+'_W'
                p[z]=y[z]
                p['delta'+z]=diff(y,base,z)
            if val(p,'deltaB_W'):
                assert abs(p['deltaN_W']-p['deltaG_W']-p['deltaB_W'])<1e-6
                assert abs(p['deltaB_W']-p['deltaC_proxy_W']-p['deltaR_proxy_W'])<1e-6
            for target in ('B','R_proxy'):
                z=target+'_W'
                shifted=[]
                for tag in ('fixed_-1','fixed_0','fixed_1','middle80','median3','unaligned'):
                    a,b=vari[aid,tag],vari[bid,tag]
                    p['d'+target+'_'+tag+'_W']=value=diff(b,a,z)
                    if tag.startswith('fixed')and value!='':shifted.append(value)
                p[target+'_sign_crosses_zero']=min(shifted)<=0<=max(shifted) if len(shifted)==3 else ''
                p[target+'_align_span_W']=ext(shifted)if len(shifted)==3 else''
            p['fixed_min_coverage']=min(vari[aid,'fixed_0']['coverage'],vari[bid,'fixed_0']['coverage'])
            pairs.append(p)
    for th in THRESH:
        for (src,model,prompt),data in groups([dict(r,prompt=r.get('prompt',''))for r in rows if r['state']!='ready_candidate'],
                                            'source_id','model','prompt').items():
            good=[r for r in data if ok(r['coverage'],th)]
            assert len(data)==3
            row=dict(source_id=src,model=model,prompt=prompt,threshold=th,repeat_n=len(data),covered=len(good),
                all_keys=' '.join(r['window_id']for r in data),eligible_keys=' '.join(r['window_id']for r in good),
                scope='任务内重复，混合运行或闭环长度可变，不能作为标定噪声')
            for k in FIELDS:
                x=[r[k+'_W']for r in good if val(r,k+'_W')]
                row[k+'_range_W']=ext(x)if len(x)>1 else''
                row[k+'_SD_W']=st.stdev(x)if len(x)>1 else''
                row[k+'_mean_W']=st.mean(x)if x else''
            repeats.append(row)
    proxy_range={(r['model'],r['prompt']):r for r in repeats if r['threshold']==.95 and r['source_id']=='J3'}
    for p in pairs:
        r=proxy_range[p['model'],p['prompt']]
        for k in ('B','R_proxy'):
            p[k+'_range95_W']=r[k+'_range_W']
            if p['passed95']and r['covered']==3 and p['fixed_min_coverage']>=.95:
                a=abs(p['delta'+k+'_W'])
                p[k+'_inside_observed_range_or_lag']=a<=max(p[k+'_range95_W'],p[k+'_align_span_W'])
    for (src,),data in groups(rows,'source_id').items():
        for th in THRESH:
            for role,subset in groups(data,'state').items():
                accepted=[r for r in subset if ok(r['coverage'],th)]
                x=dict(source_id=src,threshold=th,role=role[0],n=len(subset),pass_n=len(accepted),
                    nominal_s=sum(r['duration_s']for r in subset),valid_s=sum(r['observed_s']for r in subset),
                    kept_valid_s=sum(r['observed_s']for r in accepted),mask='X diagnostic only')
                for k in ('B','R_proxy'):
                    keep=[r for r in accepted if val(r,k+'_W')]
                    if not keep:continue
                    x[k+'_mean_W']=st.mean(r[k+'_W']for r in keep)
                    x[k+'_time_mean_W']=sum(r[k+'_J']for r in keep)/sum(r['observed_s']for r in keep)
                    x[k+'_abs_drift_med_W']=st.median(abs(r[k+'_second_minus_first_W'])for r in keep)
                    x[k+'_max_abs_trim_W']=max(abs(r[k+'_trim_effect_W'])for r in keep)
                    x[k+'_max_align_span_W']=max(r[k+'_lag_span_W']for r in keep)
                noise.append(x)
    paired=[]
    for th in THRESH:
        for cutoff in (False,True):
            subset=[p for p in pairs if p['within300'] or not cutoff]
            keep=[p for p in subset if ok(p['min_coverage'],th)]
            item=dict(threshold=th,restrict_gap_300s=cutoff,candidates=len(subset),passed=len(keep),
                 unique_baselines=len(set(r['from_window']for r in keep)),
                 fixed_coverage_passed=sum(ok(r['fixed_min_coverage'],th)for r in keep))
            for k in ('B','R_proxy'):
                v=[r['delta'+k+'_W']for r in keep]
                if not v:continue
                item[k+'_mean_W']=st.mean(v);item[k+'_median_W']=st.median(v)
                item[k+'_min_W']=min(v);item[k+'_max_W']=max(v)
                item[k+'_negative_n']=sum(x<0 for x in v)
                item[k+'_lag_sign_switch_n']=sum(r[k+'_sign_crosses_zero']for r in keep if ok(r['fixed_min_coverage'],th))
                item[k+'_block_equal_mean_W']=st.mean(st.mean(r['delta'+k+'_W']for r in block) for block in groups(keep,'block_id').values())
            paired.append(item)
    emit('pairs',pairs,True)
    emit('coverage',noise)
    emit('threshold_pairs',paired)
    emit('repeats',repeats)
    return pairs

def inventory(rows):
    paths=[UP,WIN,*[datafile(k)for k in ['seconds','sensitivity','summary','sources']],
           '../step4/evidence/windows.csv',JD+'README.md',JD+'analyze.py',JD+'sensors.py',JD+'run_bench.py']
    paths.extend(JD+'data/'+folder+'/'+fn for folder in ('full_run','rerun_7b')
                 for fn in ['gpu.csv','cpu.csv','meter_decoded.csv','windows.csv','run_meta.json'])
    emit('inputs',[dict(path=f,sha256=sha(f),bytes=(R/f).stat().st_size) for f in paths])
    sources=[];hosts=[];channels=[];dep=[]
    for src,h,url,title,file,loc,why in [
        ('J3','J3H',JURL,'energytrackerlocal',UP,'data/full_run + data/rerun_7b，原始传感器与步骤 4 窗表',JGAP),
        ('S08','S08group',SURL,'hotc2026',datafile('seconds'),'Node_step3 mixed_seconds.csv，原始轨迹见 mixed_sources.csv',SGAP)]:
        desk=src=='J3'
        sources.append(dict(source_id=src,study_id=src,family_id=src,title=title,
            version=url.split('/tree/')[1].split('/')[0],url=url,locator=loc,accessed='2026-12-20',
            license='保留本地派生核算，原件按来源许可',original_unit='W / mJ'if desk else'W / J',
            data_level='X_diagnostic',input_sha256=sha(file),parent_ids='Node4/J3'if desk else'Node3/S08',
            notes=why+'，输入列表见 extra/inputs.csv'))
        hosts.append(dict(host_id=h,source_id=src,family_id=src,host_proof='同机描述，序列未核'if desk else'硬件组，序列未核',
            platform='Windows 11 desktop'if desk else'Ubuntu HPC test',gpu_sku='RTX 5070 Ti 16GB'if desk else'RTX 4090',
            installed_gpus=1,cpu_sku='Core i7-14700F'if desk else'Ryzen 9 5950X',installed_sockets=1 if desk else'',
            memory_GB=48 if desk else'',count_unit='node',topology_source=loc))
        for k,name,period,unit in ([('N','OCR wall',500,'W'),('G','NVML energy',100,'mJ'),('C','LibreHardwareMonitor /intelcpu/0/power/0',500,'W')]
                if desk else[('N','Shelly',1000,'W'),('G','NVML visible card energy',100,'J')]):
            channels.append(dict(channel_id=src+'_'+k,source_id=src,host_id=h,quantity=k,meter_kind=name,
                native_unit=unit,sample_ms=period,verified=False,gap=why,meter_boundary='PC tower'if desk and k=='N'else name,
                lineage=loc,clock_source='PC epoch'if desk else'异源，柏林本地时转 UTC'))
    for (did,),z in groups(rows,'deployment_id').items():
        r=z[0]
        dep.append(dict(host_id=r['host_id'],deployment_id=did,source_id=r['source_id'],model=r['model'],
            service_mode='finite_closed_loop'if r['source_id']=='J3'else'mixed_HPC',
            engine_version='Ollama 0.40.13'if r['source_id']=='J3'else'',precision='Q4_K_M'if r['source_id']=='J3'else'',
            evidence=r['raw_locator']))
    emit('sources',sources,True);emit('hosts',hosts,True);emit('channels',channels,True);emit('deployments',dep,True)

def main():
    if not __debug__:raise RuntimeError('请勿禁用断言')
    lock=json.loads((R/'scope/lock.json').read_bytes())
    assert all(sha(k)==v for k,v in lock['sha256'].items())
    segments=[];intervals=[];variants=[]
    rows=mixed(segments,intervals,variants)+j3(segments,intervals,variants)
    pairs=comparisons(rows,variants)
    assert len(rows)==len(set(r['window_id']for r in rows))==195
    assert len(pairs)==180 and len({p['from_window']for p in pairs})==6
    assert all(not(r['eligible_B']or r['eligible_R'])for r in rows)
    assert all(0<=r['coverage']<=1 and r['exposure_s']>0 for r in rows)
    assert all(p['from_window']!=p['to_window']for p in pairs)
    inventory(rows)
    emit('windows',rows,True)
    emit('sensitivity',variants)
    emit('segments',segments)
    emit('intervals',intervals)
    receipt=dict(status='PASS',scope='X only',S08_captures=9,J3_trials=180,J3_warm_baselines=6,
        J3_superseded=31,main_windows=len(rows),contrasts=len(pairs),intervals=len(intervals),segments=len(segments),
        variants=len(variants),official_eligible=0,numpy=np.__version__)
    save(PRE+'check.json',receipt)
    print(receipt)
if __name__=='__main__':main()
