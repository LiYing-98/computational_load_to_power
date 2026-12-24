"""Training_step1: offline reported-node audit. No inference or fitting.
Default inputs: sealed historical files + .runtime/node GitHub blobs by git id.
"""
from pathlib import Path
import csv, json, re, math, hashlib, argparse
from collections import defaultdict, Counter
from datetime import datetime, timezone
import numpy as np
import pypdfium2 as pdf

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[1]
CACHE=BASE/'.runtime/node'
RAW=ROOT/'Node/step3/evidence/field/raw'
HIST=ROOT/'Node/step5/cooling'
REV='6fe954378efe4a1a1bd665550b18ff8f26018def'
URL='https://github.com/mlcommons/training_results_v4.0/tree/'+REV
DATE='2026-12-24'
out=defaultdict(list)
def add(tab,**kwargs):
    out[tab].append(kwargs)
    return kwargs
def records(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def readjson(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def clean(x):
    if x is None or (isinstance(x,float) and not math.isfinite(x)): return ''
    return f'{x:.12g}' if isinstance(x,float) else x
def save(dest):
    dest.mkdir(exist_ok=True,parents=True)
    templates={z.stem:z for z in (BASE/'Training_step1_kit/templates').rglob('*.csv')}
    for tab,rows in out.items():
        header=templates[tab].read_text(encoding='utf-8-sig').splitlines()[0].split(',') if tab in templates else []
        fields=list(dict.fromkeys(header+[k for r in rows for k in r]))
        with (dest/(tab+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
            w.writeheader()
            for line in rows: w.writerow({k:clean(v) for k,v in line.items()})
    (dest/'report.md').write_text(report(),encoding='utf8')
def check(test,items,max_error=0,tol=0,note=''):
    add('review',check=test,items=items,max_abs=max_error,tolerance=tol,status='PASS' if max_error<=tol else 'FAIL',scope=note)
    assert max_error<=tol,(test,max_error,tol)
def reject(key,src,target,reason,ref='node/report.md',level='run',decision='excluded'):
    add('exclusions',record_id=key,record_level=level,source_id=src,target=target,decision=decision,primary_reason=reason,evidence_path=ref)
def coverage(sid,target,n,k,reason,ref,unit='作业候选',evidence='日志',pending=0,jobs=None):
    add('coverage',source_id=sid,target=target,evidence_type=evidence,unit_of_count=unit,candidates_n=n,included_n=k,excluded_n=n-k-pending,pending_n=pending,jobs_n=jobs,gpu_skus_n=1,reason=reason,origin_ref='node/'+ref,unknowns='主机跨作业复用及计量独立性未证')
def reference(sid,name,url,path,family,version,lic,kind,scope,reason,duplicate=''):
    loc=path.relative_to(ROOT).as_posix()
    add('sources',source_id=sid,seed_id=sid[:3],source_name=name,history_path=loc,url=url,family_id=family,version=version,accessed_at=DATE,license=lic,access_status='OK',locator=loc,sha256=sha(path),task_scope=scope,channels='节点及原报分项',evidence_type=kind,allowed_use='研究复核，不再分发原件',duplicate_of=duplicate,outcome='完成核对',reason=reason,evidence_path='node/report.md')
def pdftext(path):
    with pdf.PdfDocument(str(path)) as d:
        return [p.get_textpage().get_text_bounded().replace('\r','') for p in d]
def norm(s):return ' '.join(s.split())
def regs():
    upstream=records(BASE/'audit/before_node.csv')
    check('上游 SHA256',len(upstream),sum(sha(ROOT/r['path'])!=r['sha256'] for r in upstream))
    for f in sorted(CACHE.iterdir()):
        if f.suffix in ('.md','.json','.csv','.adoc') or f.name in ('name_rules.txt','log_rules.txt'):
            add('index',path=f.name,sha256=sha(f),bytes=f.stat().st_size)
    for query,result,why in [
        ('site:github.com mlcommons training_results_v4.0 smc power gpt3 llama2 70b lora','v4tree.json 首次请求超时，重试总树被截断；v4root.json 分支再取完整树','smc/results 本身缺功率，另有 smc-ac-power 与 smc-dc-power'),
        ('site:github.com/mlcommons training v4.0 power_reading interconnect_power_est node AC DC SMC power rules','policy_commit.json 截至 2024-07-01 的 power_measurement.adoc','校核电源端、网络估算与右端积分口径'),
        ('Newkirk H100 node power dataset workload 5 min BNL SMC training Dell','IOP 正文、Figshare v1。本地原件核对，网页入口未由检索工具载入','保留 BNL 采样声明冲突与逐作业差异'),
        ('site:github.com Latif Llama2 ResNet BNL power logs QLoRA H100 training measurements','未找到新增逐卡同步日志，读论文原件及作者录用稿','均值、PDU 中位数与段电量分开'),
        ('S04 源按路径及对象核验','smc-ac-power 和 smc-dc-power 仅取结果 TXT、系统和缩放 JSON，排除绘图 PNG 与程序','按内容去重后逐个核验 Git blob，未在系统中执行外部脚本')]:
        add('search',date=DATE,query=query,outcome=result,decision=why)
    a=list(records(HIST/'artifacts.csv'))
    for i,(r,f) in enumerate(zip(a,[HIST.parent/'.runtime/raw/cooling',HIST.parent/'.runtime/raw/cooling_ieee',RAW/'SMwhite_nvidia.pdf'])):
        assert sha(f)==r['sha256']
        reference(['S02','S02a','S02b'][i],'Latif HGX',r['url'],f,'Latif_HGX',r['version'],'原出版许可，限本地复核','文献汇总','QLoRA/VLM','同两台，差额仅为表值诊断','S02' if i else '')
    reference('S13','Latif BNL','https://arxiv.org/pdf/2412.08602',RAW/'BNL.pdf','BNL_Latif','arXiv 2412.08602','原出版许可，限本地复核','文献汇总','VQA 与 ResNet','与 S03 BNL 同源','S03-BNL')
    reference('S03p','Newkirk et al.','https://doi.org/10.1088/2753-3751/ae2486',RAW/'L22b.pdf','KiltHub','2025 045016','按原文许可，仅复核','文献汇总','表2、附录 D','与 S03 同源','S03')
    meta=readjson(RAW/'L22figshare.json')
    for i,(fi,fn) in enumerate(zip(meta['files'],['L22train.csv','L22test.csv','L22metadata.txt'])):
        fp=RAW/fn
        assert hashlib.md5(fp.read_bytes()).hexdigest()==fi['computed_md5']
        reference(['S03','S03t','S03m'][i],fi['name'],fi['download_url'],fp,'KiltHub',meta['doi'],meta['license']['name'],'处理后时序' if i!=2 else '元数据','BNL/SMC/Dell','SMC 与 S04 逐流回连，BNL 与 S13 归一；Newkirk 等 2025')
    for q in ('ac','dc'):
        reference('S04' if q=='ac' else 'S04d','SMC '+q.upper(),URL+'/smc-'+q+'-power',CACHE/(q+'.json'),'SMC',REV,'Apache-2.0，另遵 MLPerf 使用规则','提交日志','训练及网络估计','两种通道共用作业，不合并','S04' if q=='dc' else '')
    reference('S04p','MLCommons power policy','https://github.com/mlcommons/training_policies/blob/d7620c05037236eeec23d02c685100f7358f6026/power_measurement.adoc',CACHE/'policy.adoc','SMC','d7620c0','按原始许可，仅作方法参照','规则','PSU 与交换机','不能据规范确认各设备校验合规')
def contrast(key,target,refs,p,t,e,changed,controlled,unknown,work,scope,lim,evidence):
    x=add('contrasts',contrast_id=key,target=target,left_ref=refs[0],right_ref=refs[1],direction='right-left',changed=changed,controls=controlled,unknowns=unknown,work_definition=work,comparability='配置共同变化' if 'S02' in key else '计划工作量相同，实绩未证',scope=scope,counts='1|1 原报条件',evidence_path='node/'+evidence,limitation=lim)
    for name,nunit,u,z in [('p','W','P',p),('t','s','T',t),('e','kWh','E',e)]:
        x[name+'0_'+nunit],x[name+'1_'+nunit]=z
        if None not in z:
            x['delta_'+nunit]=z[1]-z[0]
            if z[0]>0:x['rel_'+u+'_pct']=100*(z[1]-z[0])/z[0]
def literature():
    pre,acc,wp=[pdftext(x) for x in [HIST.parent/'.runtime/raw/cooling',HIST.parent/'.runtime/raw/cooling_ieee',RAW/'SMwhite_nvidia.pdf']]
    facts=records(HIST/'facts.csv')
    pat=r'(Liquid|Air)-Cooled\s+([\d.]+)%\s*/\s*(\S+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+([\d.]+)'
    for i,f in enumerate(facts):
        fields=['duration_s','utilization_pct','G_W','N_W','flops_gpu']
        for doc,pg in [(pre,int(f['arxiv_page'])),(acc,int(f['accepted_page']))]:
            row=re.findall(pat,doc[pg-1])[int(f['ordinal'])-1]
            assert row[0]==f['side'] and float(row[1])==float(f['trainable_pct']) and row[2]==f['params']
            assert list(map(float,row[3:]))==[float(f[k]) for k in fields]
        key='S02-%02d'%(i+1); n,g,t=map(float,[f['N_W'],f['G_W'],f['duration_s']])
        b=n-g
        cond='QLoRA r128 Alpaca 1 epoch' if i<10 else 'VLM UCF101 50 epochs'
        add('cooling',key=key,**f,training=cond,B_reported_W=b,B_share_pct=100*b/n,N_conditional_kWh=n*t/36e5,G_conditional_kWh=g*t/36e5,verified='预印、录用稿与底表一致')
        for metric,value,unit,formula in [('N',n,'W','表值'),('G8',g,'W','表值，禁止再乘八'),('B_reported',b,'W','均值之差 N−G8'),('duration',t,'s','表值')]:
            add('literature',summary_id=key+'-'+metric,source_id='S02',family_id='Latif_HGX',paper_version='arXiv 2507.16781v1 + 录用稿',page_table_row=f"p{f['arxiv_page']} / p{f['accepted_page']} 表{f['table']} #{f['ordinal']}",original_run_key=key,model_id=f['model'],training_method=cond,hardware=f['side']+' 8×H100',boundary='IPMI节点，GPU 原报合计',scope=metric,statistic='报告均值' if unit=='W' else '报告时长',unit=unit,value=value,duration_s=t,provenance=formula,allowed_use='汇总对照',overlap_key=key,limitations='缺共同掩码和 CPU，散热与 CPU 同变')
        for goal in ('B_NG','R_NGC'): reject(key,'S02',goal,'仅报告均值，缺共同掩码与全封装','node/cooling.csv','summary')
    for j,f in enumerate(records(HIST/'table_iii.csv')):
        l,r=out['cooling'][2*j:2*j+2]
        vals=[float(f[k]) for k in ['time_reduction_pct','gpu_reduction_W','node_reduction_W','throughput_gain_pct']]
        for doc in [pre,acc,[wp[5]]]:
            assert any([float(v) for v in z]==vals for z in re.findall(r'(\d+\.\d+)%?\s+(\d+)\s+(\d+)\s+(\d+\.\d+)%?',norm(' '.join(doc))))
        diff=lambda k:float(r[k])-float(l[k])
        assert diff('G_W')==vals[1] and diff('N_W')==vals[2]
        add('cooling_pairs',model=f['model'],left=l['key'],right=r['key'],delta_N_W=vals[2],delta_G_W=vals[1],delta_B_W=diff('B_reported_W'),table_III='双版表III和白皮书p6四值核对',time_reduction_pct=vals[0],throughput_gain_pct=vals[3])
        for target in ('N','G'):
            contrast('S02-%s-%02d'%(target,j+1),target,(l['key'],r['key']),[float(x[target+'_W']) for x in (l,r)],[float(x['duration_s']) for x in (l,r)],[x[target+'_conditional_kWh'] for x in (l,r)],'液冷→风冷、双路 EPYC 9474F→9534，风扇4→8','同模型、8卡 H100、DDP，全局32','有效样本、同步和重复',l['training'],'文献汇总','均值乘时长为同窗假定的算术量，无独立电表，不归因散热','cooling.csv')
    check('S02 两版表I/II行、表III及白皮书差值',40,note='均值及时间与原印刷精度一致，表III另核白皮书')
    bn=pdftext(RAW/'BNL.pdf')
    for j,(name,batch,median,tm,en,util) in enumerate([('Resnet-512',512,4.68,1605,123,36),('Resnet-4096',4096,6.26,315,30,77),('Llama2-13b',128,7.92,480,62,93)]):
        line=next(x for x in bn[9].splitlines() if x.startswith(name))
        assert [float(z.replace(',','')) for z in line.split()[-5:]]==[median,batch,tm,en,util]
        src=['BNL_resnet1','BNL_resnet2','BNL_Llama'][j]
        for goal,value,unit,stat in [('N',1000*median,'W','中位数'),('duration',tm*60,'s','原报时长'),('energy',en,'kWh','原报总电量'),('GPUload',util,'%','原报利用率')]:
            add('literature',summary_id='S13-'+src+'-'+goal,source_id='S13',family_id='BNL_Latif',paper_version='arXiv 2412.08602',page_table_row='p10 表1 #'+str(j+1),original_run_key=src,model_id=name,training_method='ResNet152 从头训练' if j<2 else 'LLaVA仅微调语言部分',hardware='8×H100 EPYC9354',boundary='PDU/DCIM，RDHx另路',scope=goal,statistic=stat,unit=unit,value=value,duration_s=tm*60,provenance='批量 '+str(batch)+'，kW 转 W，分钟转秒',allowed_use='文献对照',overlap_key='S03-'+src,limitations='1分钟标注，逐口覆盖未复核，禁止中位数乘总时长')
    contrast('S13-resnet','节点中位数',('BNL_resnet1','BNL_resnet2'),(4680,6260),(96300,18900),(123,30),'全局批量512→4096','单机八卡、ResNet152、CIFAR10、200轮、SGD','末批、跨次重复和逐点测量','名义样本5万×200','文献汇总','中位数与总电量分别取自表1，不可用于均值闭合','literature.csv')
    check('S13 表1',15,note='三行各五个数字逐项复核')
    coverage('S02','报告均值',16,16,'同源论文只计一版','cooling.csv','工况','汇总')
    coverage('S13','PDU中位数',3,3,'与 S03 不叠加','literature.csv','工况','汇总')
    for z in ('B_NG','R_NGC'): coverage('S02',z,16,0,'均值无共同时间支持','cooling.csv','工况','汇总')

def fingerprint(t,p):
    return hashlib.sha256(np.stack((np.rint(t-t[0]),p),axis=1).astype('<f8').tobytes()).hexdigest()
def metrics(t,p,start,end):
    """Half-open support, reject adjacent ambiguous samples and never extend edges."""
    span=end-start
    assert span>0 and len(t)==len(p)
    d=np.diff(t)
    step=float(np.median(d[d>0]))
    bad=(d<=0)
    mask=np.isfinite(p)&(p>0)
    if bad.any():
        # Retain only uncontested samples outside the full reversed or tied interval.
        for i in np.flatnonzero(bad): mask[(t>=t[i+1])&(t<=t[i])]=False
    ok=mask[1:]&mask[:-1]&(d>0)&(t[1:]>start)&(t[:-1]<end)
    idx=np.flatnonzero(ok&(d<=3*step+1e-8))
    a=np.maximum(t[idx],start)
    b=np.minimum(t[idx+1],end)
    dt=b-a
    v=p[idx]; w=p[idx+1]
    slope=(w-v)/d[idx]
    avg=v+((a-t[idx])+(b-t[idx]))*slope/2
    sec=dt.sum(); energy=dt@avg
    alt=d[idx]<=2*step+1e-8
    alt_sec=dt[alt].sum()
    if len(a)>1: assert np.all(a[1:]>=b[:-1]-1e-8)
    cov=min(1.,float(sec/span))
    ans=dict(rows=len(t),step_s=step,nonpositive_dt=int(sum(bad)),invalid_W=int(sum(~np.isfinite(p)|(p<=0))),long_dt=int(sum(d>3*step+1e-8)),max_dt_s=d.max(),span_s=span,valid_s=sec,coverage=cov,pass95=int(cov>=.95),pass99=int(cov>=.99),alt_cov2=min(1.,alt_sec/span),alt_W=(dt[alt]@avg[alt]/alt_sec if alt_sec else None),mean_W=energy/sec if sec else None,left_W=dt@v/sec if sec else None,right_W=dt@w/sec if sec else None,kWh=energy/36e5 if sec else None)
    if sec:
        seq=np.argsort(avg); cs=np.cumsum(dt[seq])
        q=avg[seq[np.searchsorted(cs,sec*np.array([.25,.5,.75]))]]
        ans.update(p25_W=q[0],p50_W=q[1],p75_W=q[2],sd_W=np.sqrt(dt@((avg-energy/sec)**2)/sec))
    return ans,(a,b,avg,slope)
def bins(parts,start,end,width):
    a,b,p,k=parts
    count=int((end-start+1e-7)//width)
    if not count or not len(a):return np.array([]),np.array([]),np.array([])
    edges=start+np.arange(count+1)*width
    ii=np.searchsorted(b,edges,side='right')
    j=np.minimum(ii,len(a)-1)
    dt=b-a; rem=np.clip(edges-a[j],0,dt[j]); rem[ii==len(a)]=0
    et=np.r_[0,np.cumsum(dt*p)][ii]+rem*(p[j]+(rem-dt[j])*k[j]/2)
    tt=np.r_[0,np.cumsum(dt)][ii]+rem
    valid=np.diff(tt)
    sel=valid+1e-7>=.95*width
    return np.flatnonzero(sel),valid[sel],np.diff(et)[sel]/valid[sel]
def temporal(id,host,chan,wid,m,parts,start,end):
    for sec in (1,60,900):
        ok=sec>=m['step_s']-1e-7 and end-start>=sec
        ids,dt,ps=bins(parts,start,end,sec) if ok else ([],[],[])
        n=len(ids)
        if n:
            mu=ps@dt/dt.sum(); i=np.argmax(ps)
            extra=dict(peak_bin_W=ps[i],peak_resolution_s=sec,peak_start_s=start+ids[i]*sec,peak_mean_ratio=ps[i]/mu,mean_W=mu,energy_kWh=(ps@dt)/36e5,valid_s=sum(dt),coverage=min(1.,sum(dt)/(end-start)),sd_W=np.sqrt(dt@((ps-mu)**2)/dt.sum()),first_to_last_W=ps[-1]-ps[0],lower_bin_W=min(ps))
        else:extra={}
        add('temporal',trace_id=wid+'-'+str(sec),run_id=id,scope='node',channel_id=chan,phase='观察窗',scale=str(sec)+'s',bin_origin='窗首',start_s=start,end_s=end,window_ref=wid,status='computed' if n else 'unavailable',reason='完整箱覆盖≥95%，不计尾箱' if n else '采样过疏、时长或覆盖不足',host_id=host,bins_n=n,possible_n=int((end-start)//sec),**extra)
def phase_intervals(ev,origin,stop,rid):
    result=[]
    for name in ('block','eval'):
        starts=ev[name+'_start']; ends=ev[name+'_stop']
        assert len(starts)==len(ends)
        for j,(x,y) in enumerate(zip(starts,ends)):
            a=(x['time_ms']-origin)/1000; b=(y['time_ms']-origin)/1000
            assert 0<=a<b<=(stop-origin)/1000
            add('events',run_id=rid,phase=name,idx=j+1,start_s=a,end_s=b,wall_s=b-a,samples_at_end=y['metadata'].get('samples_count'),basis='MLLOG 相对 run_start，block 不等于更新步')
            result.append((a,b,name))
    result.sort()
    assert all(x[1]<=y[0] for x,y in zip(result,result[1:]))
    return result
def phase_diagnostics(rid,hid,q,parts,m,events):
    if not events: return
    a,b,p,k=parts
    def by_range(l,h):
        left=np.maximum(l,a); right=np.minimum(h,b)
        dt=np.maximum(0.,right-left)
        avg=p+(left+right-a-b)*k/2
        return dt.sum(),dt@avg
    totals=np.zeros(2)
    for name in ('block','eval'):
        ranges=[(l,h) for l,h,n in events if n==name]
        wall=sum(h-l for l,h in ranges)
        seconds,joules=np.sum([by_range(l,h) for l,h in ranges],axis=0)
        totals+=np.array([seconds,joules])
        resolvable=all(h-l>=2*m['step_s'] for l,h in ranges)
        add('phase_nodes',run_id=rid,host_id=hid,channel=q,phase=name,intervals=len(ranges),wall_s=wall,valid_s=seconds,coverage=min(1.,seconds/wall),resolved=int(resolvable),accepted=int(seconds>=.95*wall and m['pass95'] and resolvable),mean_W=joules/seconds if seconds>0 else None,partial_kWh=joules/36e5,energy_share_pct=100*joules/36e5/m['kWh'] if m['kWh'] else None,reason='仅作聚合诊断；任一段短于两个采样间隔时不解释该阶段')
    assert totals[0]<=m['valid_s']+1e-5 and totals[1]/36e5<=(m['kWh'] or 0)+1e-5
def event_log(blob):
    ev=defaultdict(list)
    text=blob.decode(errors='replace')
    dec=json.JSONDecoder()
    for line in text.splitlines():
        if ':::MLLOG {' not in line:continue
        try:j=dec.raw_decode(line.split(':::MLLOG ')[-1])[0]
        except ValueError:continue
        ev[j['key']].append(j)
    assert len(ev['run_start'])==len(ev['run_stop'])==1
    a,b=ev['run_start'][0],ev['run_stop'][0]
    val=lambda k:ev[k][0]['value'] if ev[k] else None
    def setting(k):
        pat=r'(?m)^\s*(?:\d+:)?\s*'+k+r':\s*([^\s]+)'
        z=re.search(pat,text)
        return z[1] if z else None
    config=dict(precision=setting('precision'),microbatch=setting('micro_batch_size'),seq_len=setting('encoder_seq_length'),tp=setting('tensor_model_parallel_size'),pp=setting('pipeline_model_parallel_size'),cp=setting('context_parallel_size'),optimizer=val('opt_name'),global_batch=val('global_batch_size'),train_samples_logged=val('train_samples'),eval_samples_logged=val('eval_samples'),eval_events=len(ev['eval_start']),seed=val('seed'),resume_flag=bool(re.search(r'resume_from_checkpoint: /',text)))
    return (a['time_ms'],b['time_ms'],b['metadata'].get('status','unknown'),config,ev)
def values(data):
    lines=[json.loads(line.split(':::MLLOG ')[-1]) for line in data.decode().splitlines() if ':::MLLOG {' in line]
    pts=[(x['time_ms'],x['value']) for x in lines if x['key']=='power_reading']
    t,p=np.asarray(pts,dtype=float).T
    return t,p,lines[0]['time_ms'],lines[-1]['time_ms']
def utc(ms): return datetime.fromtimestamp(ms/1000,tz=timezone.utc).isoformat(timespec='milliseconds')
def addwin(wid,rid,hid,hardware,q,m,lo,hi,clock,why,loc,chan='节点',source='S04',ok=True):
    add('windows',window_id=wid,run_id=rid,host_id=hid,hardware_id=hardware,channel_id=q,device_set='单节点原报',scope=chan,phase='计时交集' if source=='S04' else '观测窗',phase_basis='run_start/stop，与功率时间戳交集' if source=='S04' else '首末经过时间',timebase=clock,t0_s=lo,t1_s=hi,valid_s=m['valid_s'],coverage=m['coverage'],mask_id=wid+'-M3',sample_interval_s=m['step_s'],measure_kind='功率读数，滑动平均未知',evidence_type='条件代理' if not ok else '逐次实测（发布口径）',mean_W=m['mean_W'],energy_kWh=m['kWh'],energy_basis='有效段梯形 J/3600000',eligible_target='N观察窗' if ok and m['pass95'] else '仅诊断',reason=why,raw_locator=loc,source_id=source,alt_cov2=m['alt_cov2'],alt_W=m['alt_W'],left_W=m['left_W'],right_W=m['right_W'],pass99=m['pass99'])
def smc():
    objects={}; trees={}
    for q in ('ac','dc'):
        tree=readjson(CACHE/(q+'.json'))
        assert not tree['truncated']
        trees[q]={}
        for f in tree['tree']:
            path=f['path']
            if not (f['type']=='blob' and path.startswith(('systems/','results/')) and path.endswith(('.txt','.json'))): continue
            key=f['sha']
            if key not in objects:
                buf=(CACHE/'blobs'/key).read_bytes()
                assert hashlib.sha1(f'blob {len(buf)}\0'.encode()+buf).hexdigest()==key
                objects[key]=hashlib.sha256(buf).hexdigest()
            add('objects',branch=q,path=path,git_blob=key,sha256=objects[key],bytes=f['size'])
            trees[q][path]=key
    check('S04 Git blob 验证',len(objects))
    def read(q,key): return (CACHE/'blobs'/trees[q][key]).read_bytes()
    grouped=defaultdict(list)
    for path in trees['ac']:
        if '/power/' in path:
            base,fn=path.rsplit('/',1)
            if fn.startswith('node_'): grouped[base.replace('/power/','/')+'.txt'].append(path)
    def model(k):
        return {'gpt3':('GPT3-175B','预训练基准片段，检查点恢复','C4/基准，实际Token未复核'),'llama2_70b_lora':('Llama2-70B','LoRA','SCROLLS GovReport'),'resnet':('ResNet50','视觉训练','ImageNet')}.get(k,(k,'补充训练',''))
    match=defaultdict(list)
    errors=[]
    jobs=list(sorted(grouped))
    for no,key in enumerate(jobs,1):
        _,system,wk,file=key.split('/'); orig=file[:-4]
        assert trees['ac'][key]==trees['dc'][key]
        n=int(system.split('x')[0])
        meta=json.loads(read('ac','systems/'+system+'.json'))
        assert int(meta['number_of_nodes'])==n and int(meta['accelerators_per_node'])==8
        alias=key.replace('_raw_','_')
        if alias!=key:
            assert {trees['ac'][f] for f in grouped[key]}=={trees['ac'][f] for f in grouped[alias]}
            x=event_log(read('ac',key)); y=event_log(read('ac',alias))
            add('aliases',duplicate=orig,canonical=Path(alias).stem,same_start_stop=x[:2]==y[:2],same_power=True)
            reject(orig,'S04','attempt','同一 DLRM 日志的 raw 版本','node/aliases.csv','file')
            continue
        rid='S04-%03d'%no
        t0,t1,state,cfg,ev=event_log(read('ac',key)); duration=(t1-t0)/1000
        events=phase_intervals(ev,t0,t1,rid) if wk in ('gpt3','llama2_70b_lora') else []
        label,method,dataset=model(wk)
        if wk=='gpt3':dataset=''
        if wk not in ('gpt3','llama2_70b_lora'):
            for c in ('tp','pp','cp','microbatch','seq_len','precision'):cfg[c]=None
        if cfg['tp'] and cfg['pp'] and cfg['cp']:
            denom=int(cfg['tp'])*int(cfg['pp'])*int(cfg['cp'])
            if n*8%denom==0: cfg['dp']=n*8//denom
        tag=f"S04-{wk}-{n}-GB{cfg['global_batch']}"
        branch_dir=key[:-4].replace('/'+orig,'/power/'+orig)
        switch=branch_dir+'/sw_0.txt'
        sw=None
        if switch in trees['ac']:
            z=json.loads(read('ac',switch).decode().strip().split(':::MLLOG ')[-1])
            assert z['key']=='interconnect_power_est' and trees['ac'][switch]==trees['dc'][switch]
            sw=z['value']
        base=dict(run_id=rid,original_job_id=orig,config_id=tag)
        add('runs',**base,source_id='S04',family_id='SMC',attempt_id=orig,host_group='SMC-'+str(n),session_id=orig.split('-')[0],run_state=state,workload=wk,training_method=method,model_id=label,dataset_id=dataset,num_nodes=n,gpus_installed=8*n,gpu_sku=meta['accelerator_model_name'],cpu_sku=meta['host_processor_model_name'],cpu_packages=2*n,start_utc=utc(t0),end_utc=utc(t1),wall_s=duration,finish_reason='run_stop '+state,cluster_id='SMC/'+orig.split('-')[0],origin_ref=key,notes='仅基准计时段，非资源占用全程。日志样本字段不代替完成量。序列长度为配置上限。',**cfg)
        per_channel={}
        for q in ('ac','dc'):
            files=sorted(grouped[key])
            seen={}; candidate=[]
            for j,f in enumerate(files):
                obj=trees[q][f]
                hid=rid+'-H%02d'%(j+1);wid=hid+'-'+q
                if obj in seen:
                    add('smc_nodes',**base,branch=q,host_id=hid,path=f,blob=obj,same_as=seen[obj],decision='同一轨迹，排除重复')
                    continue
                seen[obj]=hid
                r=read(q,f)
                tt,pp,first,last=values(r)
                fp=fingerprint(tt,pp)
                if q=='dc':match[fp].append((rid,orig,hid,f,sw,n))
                t=(tt-t0)/1000.
                m,parts=metrics(t,pp,0,duration)
                phase_diagnostics(rid,hid,q,parts,m,events)
                add('smc_nodes',**base,branch=q,host_id=hid,path=f,blob=obj,curve_key=fp,first_s=t[0],last_s=t[-1],marker_s=(last-first)/1000,marker_bad=int(last<=first),decision='有效区间' if m['pass95'] else '低覆盖，仅诊断',**m)
                hardware=hid
                if q=='ac':
                    add('hardware',hardware_id=hid,source_id='S04',host_id=hid,device_role='节点标签，非物理主机证明',sku=meta['accelerator_model_name'],form_factor='SXM5',memory_GB=80,interconnect=meta['accelerator_host_interconnect'],cpu_sockets=meta['host_processors_per_node'],source_ref='smc-ac-power/systems/'+system+'.json',evidence_type='提交配置',notes='每节点8张，跨次复用未知')
                if m['valid_s']>0:
                    addwin(wid,rid,hid,hardware,q,m,0,duration,'MLLOG 相对 run_start 秒','仅分支口径，校时、校准与具体物理身份未证',q+'/'+f)
                    temporal(rid,hid,q,wid,m,parts,0,duration)
                if m['pass95']:candidate.append(m)
                if j==0 or m['nonpositive_dt'] or m['long_dt']:
                    # Independent interval loop from source JSON, with integer ms.
                    points=[(x['time_ms'],x['value']) for z in r.splitlines() if b'power_reading' in z for x in [json.loads(z.partition(b':::MLLOG ')[2])]]
                    errors.append(loopcheck(points,t0,t1,m))
            common=per_channel[q]=dict(branch=q,files_n=len(files),unique_n=len(seen),valid_nodes_n=len(candidate),node_mean_W=np.mean([x['mean_W'] for x in candidate]) if candidate else None,pooled_W=sum(x['kWh'] for x in candidate)*36e5/sum(x['valid_s'] for x in candidate) if candidate else None,mean_valid_s=np.mean([x['valid_s'] for x in candidate]) if candidate else None,mean_observed_kWh=np.mean([x['kWh'] for x in candidate]) if candidate else None,qualifies=int(state=='success' and bool(candidate)))
            total=branch_dir+'/total_power.txt'
            add('smc',**base,num_nodes=n,benchmark_s=duration,reported_group_kWh=re.findall(r'([\d.]+) kWh',read(q,total).decode())[0] if total in trees[q] else None,interconnect_est_W=sw,**common)
            if not common['qualifies']:
                reject(rid,'S04',q,'无满足95%覆盖的有效节点或非成功','node/smc.csv')
        ac,dc=per_channel['ac'],per_channel['dc']
        add('ports',**base,ac_W=ac['node_mean_W'],dc_W=dc['node_mean_W'],dc_minus_ac_W=dc['node_mean_W']-ac['node_mean_W'] if ac['node_mean_W'] and dc['node_mean_W'] else None,note='仅分支方向检查，非共同掩码；不推算转换效率')
        for z in ('B_NG','R_NGC'):reject(rid,'S04',z,'无同窗全卡及全部封装计量','node/smc.csv')
    check('S04 独立裁边并按区间复算 W、秒、kWh',len(errors),max(errors),1e-6,'所有首序列及有长缺口、非正间隔的独特序列，双精度')
    coverage('S04','attempt',len(jobs),len(jobs)-len(out['aliases']),'排除相同功率 raw 副本','aliases.csv',unit='结果文件')
    for q in ('ac','dc'):
        rows=[x for x in out['smc'] if x['branch']==q]
        coverage('S04',q,len(rows),sum(x['qualifies'] for x in rows),'≥1条不同序列覆盖≥95%，只估记录节点均值','smc.csv')
    for z in ('B_NG','R_NGC'):coverage('S04',z,len(rows),0,'缺全卡和封装','smc.csv')
    return match
def loopcheck(pts,lo,hi,m):
    import statistics
    limit=3*statistics.median([b[0]-a[0] for a,b in zip(pts,pts[1:]) if b[0]>a[0]])
    bounds=[(b[0],a[0]) for a,b in zip(pts,pts[1:]) if b[0]<=a[0]]
    valid=joules=0
    for (a,p),(b,r) in zip(pts,pts[1:]):
        l=max(lo,a); h=min(hi,b)
        if h<=l or b-a>limit or min(p,r)<=0 or any(x<=a<=y or x<=b<=y for x,y in bounds): continue
        valid+=h-l; joules+=(h-l)*(p+(r-p)*((l+h)/2-a)/(b-a))/1000
    return max(abs(m['valid_s']-valid/1000),abs((m['kWh'] or 0)-joules/36e5),abs((m['mean_W'] or 0)-(joules*1000/valid if valid else 0)))

def kilt(matches):
    paper=pdftext(RAW/'L22b.pdf')
    book={
        'GPT3_175b_64node':(7.67,464.94,.95),'LLama_70b_64node':(5.91,12.10,.03),
        'Llama_70b_8node':(7.73,5.43,.09),'Llama_70b_1node':(6.78,3.39,.5),
        'BNL_Llama':(7.79,62.36,8),'resnet_8node':(6.36,3.75,.07),
        'resnet_1node':(6.76,1.51,.22),'BNL_resnet1':(4.6,123.41,26.8),
        'BNL_resnet2':(5.76,30.15,5.25),'Dell_Llama_8':(7.29,5.54,.10),
        'SMC_unet_1node':(6.41,1.43,.22),'SMC_unet_9node':(5.90,3.06,.06)}
    equiv={r['runtype']:int(r['rows']) for r in records(RAW.parent/'L22_runs.csv')}
    allruns={x['run_id']:x for x in out['runs']}
    errors=[]; matched=0
    for fn in ['L22train.csv','L22test.csv']:
        data=defaultdict(lambda:defaultdict(list))
        for j,x in enumerate(records(RAW/fn),2):
            x['line']=j
            data[x['runtype']][x['identifier']].append(x)
        for rt,groups in data.items():
            one=next(iter(groups.values()))[0]
            family=one.get('source',one.get('data_source'))
            n=int(one['nodes'])
            size=sum(map(len,groups.values()))
            assert size==equiv[rt]
            rows=[]; unique=set(); keys=set()
            pvalues=[]; totals=[]; es=[]; ers=[]
            kw,kwh,hours=book[rt]
            istrain=fn=='L22train.csv'
            page=12 if istrain else 27
            ln=norm(paper[page-1]).replace(chr(96),'')
            if istrain:
                pat=rf'(?<!\d){kw:g}0?\s+[\d.]+\s+[\d.]+\s+{hours:g}0?\s+{kwh:g}0?(?!\d)'
            else:pat=rf'(?<!\d){kw:g}0?\s+{kwh:g}0?\s+{hours:g}0?(?!\d)'
            assert re.search(pat,ln),(rt,pat)
            for j,grp in enumerate(groups.values()):
                alias='L%02d'%(j+1)
                tt=np.array([round(float(z['elapsed_time_min'])*60000) for z in grp],dtype=float)
                p=np.array([float(z['power']) for z in grp])
                st=tt/1000.
                loc=f'{fn} {rt} source-order node {j+1} first_line={grp[0]["line"]}'
                if all(z['tot_power']=='NA' for z in grp):
                    add('auxiliary',runtype=rt,node=alias,rows=len(grp),min_W=p.min(),max_W=p.max(),mean_W=p.mean(),decision='tot_power/Source/网络分摊均空，疑似交换机或辅助通道，剔出节点均值',locator=loc)
                    reject(rt+'-'+alias,'S03','N','身份未知，不能认作第九节点','node/auxiliary.csv','stream')
                    continue
                fp=fingerprint(tt,p)
                m,parts=metrics(st,p,st[0],st[-1])
                errors.append(loopcheck(list(zip(tt.astype(int),p.tolist())),tt[0],tt[-1],m))
                pvalues.extend(p)
                tot=np.array([float(x['tot_power']) for x in grp])
                totals.extend(tot)
                e=np.array([float(x['estimated_power_consumption']) if x['estimated_power_consumption']!='NA' else 0. for x in grp])
                es.extend(e);dt=np.diff(tt)/1000
                er=tot[1:]*dt/3600
                ers.extend(er)
                ids=matches.get(fp,[]) if family=='SMC' else []
                if family=='SMC':
                    assert len(ids)==1,(rt,j,len(ids))
                    rid,orig,hid,f,sw,bn=ids[0]
                    assert n==bn and np.allclose(tot-p,(sw or 0)/n,rtol=0,atol=.00001)
                    keys.add(rid)
                    matched+=1
                    add('links',runtype=rt,alias=alias,run_id=rid,original_job_id=orig,host_id=hid,dc_path=f,rows=len(grp),curve_key=fp,full_elapsed_and_power_match=True,network_share_W=(sw or 0)/n,rule='相对首读毫秒、节点功率逐行一致；互连估计仅在tot_power')
                else:
                    rid='S03-'+rt
                    hid=rid+'-'+alias
                    add('hardware',hardware_id=hid,host_id=hid,source_id='S03',device_role='发布节点编号',sku='H100',memory_GB=80,source_ref='Newkirk Table 2 / D3 与 Latif §4',evidence_type='论文配置',notes='BNL 单机，跨作业不新增主机；Dell 为编号')
                    wid=hid+'-N'
                    addwin(wid,rid,hid,hid,'power',m,st[0],st[-1],'公布经过秒','BNL 粒度与原报不一致，Dell 时标冲突，处理层描述',loc,source='S03',ok=False)
                    temporal(rid,hid,'power',wid,m,parts,st[0],st[-1])
                rows.append(add('kilt_nodes',runtype=rt,source=family,alias=alias,run_id=rid,curve_key=fp,locator=loc,duplicate_curve=int(fp in unique),reported_segment_sum=e.sum(),right_tot_Wh=er.sum(),right_N_Wh=(p[1:]@dt)/3600,first_s=st[0],last_s=st[-1],network_min_W=min(tot-p),network_max_W=max(tot-p),**m))
                unique.add(fp)
            assert len(rows)==n
            if family=='SMC':
                assert len(keys)==1
                rid=next(iter(keys))
                reject(rt,'S03','new_run','来自 S04 DC，不重复计入','node/links.csv','runtype')
            else:
                is_vqa=rt=='BNL_Llama'
                add('runs',run_id=rid,source_id='S03',family_id='BNL_Latif' if family=='BNL' else 'Dell',original_job_id=rt,attempt_id=rt,config_id=rt,host_group=family,run_state='处理后观测，完成边界未证',workload='VQA' if is_vqa else 'ResNet' if family=='BNL' else 'LLM',training_method='仅语言部分微调' if is_vqa else '从头训练' if family=='BNL' else '未核实',model_id='LLaVA-Llama2-13B' if is_vqa else 'ResNet152' if family=='BNL' else 'Llama70B',dataset_id='混合多模态' if is_vqa else 'CIFAR10' if family=='BNL' else None,num_nodes=n,gpu_sku='H100',cpu_sku='EPYC 9354' if family=='BNL' else None,num_epochs=200 if 'resnet' in rt else None,global_batch=one['global_batch_size'] if 'resnet' in rt else None,cluster_id=family,origin_ref=fn+'/'+rt,notes='仅为工作负荷编号，独立作业边界未证。冲突参数见 kilt.csv，与 S13 不重复')
                for z in ('B_NG','R_NGC'):reject(rid,'S03',z,'节点读数无同窗 G 和 C','node/kilt.csv')
            reported=float(sum(es));calced=float(sum(ers))
            for metric,val,unit in [('均功率',kw,'kW/节点'),('含互连原报电量',kwh,'kWh'),('时长',hours,'h')]:
                add('literature',summary_id='S03-'+rt+'-'+metric,source_id='S03',family_id=family if family!='BNL' else 'BNL_Latif',paper_version='Newkirk 2025',page_table_row='p12 表2' if istrain else 'p27 表D3',original_run_key=rt,model_id=rt,hardware='H100',boundary='论文原口径，含网络分摊需与处理表对账',scope=metric,statistic=metric,unit=unit,value=val,provenance='表内原值',allowed_use='同源对账',overlap_key=rid,limitations='不与逐次样本相加')
            wt=sum(float(x['weight']) for v in groups.values() for x in v) if istrain else None
            add('kilt',runtype=rt,source=family,file=fn,run_id=rid,rows=size,nodes=n,identifiers_n=len(groups),node_curves_n=len(unique),interval_s=np.median([x['step_s'] for x in rows]),power_row_W=np.mean(pvalues),tot_row_W=np.mean(totals),unique_curve_W=np.mean([x['mean_W'] for x in rows if not x['duplicate_curve']]),span_min_s=min(x['last_s']-x['first_s'] for x in rows),span_max_s=max(x['last_s']-x['first_s'] for x in rows),nonpositive_dt=sum(x['nonpositive_dt'] for x in rows),network_min_W=min(x['network_min_W'] for x in rows),network_max_W=max(x['network_max_W'] for x in rows),raw_estimated_sum=reported,diagnostic_tot_right_kWh=calced/1000,ratio_raw_to_right_Wh=reported/calced,paper_kW=kw,paper_kWh=kwh,paper_h=hours,delta_kWh=calced/1000-kwh,weights_sum=wt,global_batch=one.get('global_batch_size'),seq=one.get('sequence_length'),tp=one.get('tp'),pp=one.get('pp'),cp=one.get('cp'),raw_batch=allruns[rid].get('global_batch') if family=='SMC' else None,raw_seq_limit=allruns[rid].get('seq_len') if family=='SMC' else None,lr=one.get('learning_rate'),notes='原表记录求和，仅核发布公式，包含重复曲线及异常时标，不作实际全程电量')
    check('S03 独立时间能量复算',len(errors),max(errors),1e-5,'整数毫秒回读，以秒、W、kWh 三者绝对偏差最大值计')
    check('S03 论文表2/D3',len(book)*3,note='逐个核对平均功率、时长、电量。仅核发布数值，差异保留在 kilt')
    check('S03 → S04 样本回连',matched,note='SMC 所有节点的相对毫秒和功率序列，逐项核网络分摊')
    coverage('S03','new_run',len(book),len(book)-len({x['runtype'] for x in out['links']}),'SMC 复用 S04，BNL 三个、Dell 一个处理后工作负荷单列','kilt.csv','工况','处理表')
    for z in ('B_NG','R_NGC'): coverage('S03',z,4,0,'非重复工况，无同窗 GPU 分项','kilt.csv','工况','处理表')


def stats():
    by=defaultdict(list)
    for x in out['smc']:
        if x['qualifies']:by[x['config_id'],x['branch']].append(x)
    for (key,q),xs in sorted(by.items()):
        power=np.array([x['node_mean_W'] for x in xs])
        times=np.array([x['benchmark_s'] for x in xs])
        energy=np.array([x['mean_observed_kWh'] for x in xs])
        valid=np.array([x['mean_valid_s'] for x in xs])
        n=len(xs)
        for mode,avg in [('每次提交等权，先对不同轨迹等权',np.mean(power)),('作业内与作业间按有效秒数，先除有效节点数',sum(energy)*36e5/sum(valid))]:
            main=mode.startswith('每次')
            extra={}
            if main:
                extra=dict(sd_W=power.std(ddof=1) if n>1 else None,cv_pct=power.std(ddof=1)/avg*100 if n>=3 else None,min_W=power.min(),max_W=power.max(),p25_W=np.percentile(power,25),p50_W=np.median(power),p75_W=np.percentile(power,75))
            add('power_stats',stat_id=key+'-'+q+('-job' if main else '-time'),target=q,group_key=key,scope='计时交集，记录节点均值',evidence_type='基准运行',weighting=mode,runs_n=n,jobs_n=n,configs_n=1,valid_s=sum(valid),mean_W=avg,mean_timed_s=np.mean(times),mean_partial_kWh=np.mean(energy),support_ref='|'.join(x['run_id'] for x in xs),uncertainty='描述性，物理主机跨次关系未知',limitation='不同实际完成量；有效秒为每次节点均值之和，非作业墙钟',**extra)
        if n>=2:
            l=min(xs,key=lambda x:x['benchmark_s']);r=max(xs,key=lambda x:x['benchmark_s'])
            add('contrasts',contrast_id=key+'-'+q,target=q,left_ref=l['run_id'],right_ref=r['run_id'],direction='right-left',changed='同配置最短→最长计时，事后极值',controls=key,unknowns='实际样本数和时钟校准',work_definition='基准终止目标，非固定工作量',comparability='关键条件未知',scope='已观测不同节点均值',p0_W=l['node_mean_W'],p1_W=r['node_mean_W'],t0_s=l['benchmark_s'],t1_s=r['benchmark_s'],e0_kWh=l['mean_observed_kWh'],e1_kWh=r['mean_observed_kWh'],delta_W=r['node_mean_W']-l['node_mean_W'],delta_s=r['benchmark_s']-l['benchmark_s'],delta_kWh=r['mean_observed_kWh']-l['mean_observed_kWh'],counts='1|1',evidence_path='node/smc.csv',limitation='只看有效段电量；计时跨度不可用于闭合或计算加速比')
    for q in ('ac','dc'):
        logs=[z for z in out['smc_nodes'] if z['branch']==q and 'pass95' in z]
        for flag in ('pass95','pass99','alt_cov2'):
            ok=[z for z in logs if z[flag]>=.95]
            col='alt_W' if flag=='alt_cov2' else 'mean_W'
            jobs=defaultdict(list)
            for z in ok:jobs[z['run_id']].append(z[col])
            add('sensitivity',channel=q,rule=flag,streams=len(logs),selected=len(ok),attempts=len(jobs),job_equal_W=np.mean([np.mean(x) for x in jobs.values()]),left_delta_max_W=max(abs(z['left_W']-z['mean_W']) for z in ok),right_delta_max_W=max(abs(z['right_W']-z['mean_W']) for z in ok),note='主积分法与左右持有比较均用三倍中位间隔，计时段内，未合计不同节点电量')
def report():
    return "# 训练节点的测点、重复与可比性\n\n**可用于研究的是指定端口、已观察时段内的节点功率。** 同一名义条件下，SMC 单次运行平均值的范围较小，改变规模及批量后差距很大。分项依然缺少全卡及全部 CPU 封装的共同时段。只有完整计量和机号对应关系补齐后，才能检验节点以外的增量。\n\n## S04　回到未汇编的提交\n\n[固定提交](https://github.com/mlcommons/training_results_v4.0/tree/6fe954378efe4a1a1bd665550b18ff8f26018def) 的 smc/results 主要是性能记录。转入 [AC](https://github.com/mlcommons/training_results_v4.0/tree/6fe954378efe4a1a1bd665550b18ff8f26018def/smc-ac-power/results) 及 [DC](https://github.com/mlcommons/training_results_v4.0/tree/6fe954378efe4a1a1bd665550b18ff8f26018def/smc-dc-power/results) 两个功率目录，读取 3,366 个系统、缩放、计时、功率和总表路径，按 Git 文件对象去重后核对 1,973 个。两个分支的 153 个性能结果逐字节一致。5 个 DLRM raw 版本与另一文件起止相同且功率相同，[只保留一次](aliases.csv)。148 个保留的计时尝试均有成功结束事件。多次运行可共享同一提交作业编号前缀与底层机器，不能推断有 148 台独立机器。以下是原始读数的研究性重算，不作为官方榜单成绩。\n\n[逐节点清单](smc_nodes.csv)保留文件定位。每个分支排除上述副本后有 1,427 个节点文件，在同次尝试内有 536 个文件与其他编号完全相同。每个分支仅保留 891 条不同曲线。发布文件缺少跨次物理主机证明，重复原因未知。任一个多节点作业都不能仅按标称台数证明全机群覆盖。不能把每机均值再乘台数声称是实测总功率，不能把两路端口相加。另列的 sw_0 是 interconnect_power_est，即整组互连估值，时间戳也不属于当前实测区间。一节点无相应文件时保留空值。total_power.txt 的汇总值只作回溯，不替代同步积分。\n\n计时起止用事件日志的 run_start 与 run_stop，毫秒按 Unix 时刻转换，功率按同名尝试相对起点对齐。没有外部时钟比对，仅作条件交集。部分功率文件的计量起止标记相同，每个分支在去重后有 335 个非正标记跨度。使用真实采样行，保留裁边损失。去除非正读数、时标逆序或相同时受影响的两个端点和折返范围，保留相邻有效间隔，阈值为正间隔中位数三倍。滑动平均与仪表刷新未证。主积分取线性梯形，左持有及[当期规则](https://github.com/mlcommons/training_policies/blob/d7620c05037236eeec23d02c685100f7358f6026/power_measurement.adoc)的右端持有作对照。mask 由文件、计时边界和上述规则重建。逐段分位以区间平均值按有效秒加权，积分和均值只描述交集。交流和直流均沿用目录标签，未核实电源端转换、每台物理表计与校准。[两个端口的均值](ports.csv)中，6 次 9 节点 UNet 记录 DC 高于 AC，支持节点和时间可能不一致，不据此推断效率。\n\n按计时段覆盖率至少 95%，AC 与 DC 分别保留 768、764 条不同序列，两端各有 121 次尝试至少一条可用。[改为 99%](sensitivity.csv)后分别剩 456、455 条，各 112 次。跨距由三倍降至两倍，95% 结果不变。左持有相对梯形，入选曲线的最大绝对变化约 57 W。资格筛选可能改变任务混合，整体平均并非机型常数。\n\n### 同一类任务的对照\n\n[按作业等权](power_stats.csv)。每次先等权平均合格且不重复的节点序列，再对尝试等权。按时长的另一结果先在作业内分别平均观测秒数和电量，再将各次平均电量之和除以各次平均有效时长之和并换为 W，避免大作业按节点数额外加权。表中均为 AC 标注值。有效段电量是每个入选节点观测片段的平均，不表示整次电量。每个节点按系统表有 8 张 H100 SXM5 80GB 和两颗 Xeon Platinum 8462Y+。\n\n|任务及节点数|尝试入选/计时|均值 W/节点|各次范围 W|计时段均长 s|有效段均值 kWh/节点|\n|---|---:|---:|---:|---:|---:|\n|Llama2-70B LoRA，1|7/10|7,161.65|7,152–7,175|1,686.45|3.319|\n|Llama2-70B LoRA，8|10/10|5,826.32|5,810–5,851|318.25|0.512|\n|Llama2-70B LoRA，64|10/10|5,085.84|5,057–5,118|117.25|0.163|\n|GPT3-175B，64|3/3|6,849.23|6,847–6,851|3,411.91|6.487|\n\n同一 LoRA 组内极差不超过 62 W，跨组最大均值差约 2,076 W。三组全局批量为 8、8、64，张量并行为 4、流水并行为 1，上下文并行为 1、2、2。日志 samples_count 终值为 3,072、3,072、6,912，评估次数 5、5、8。第一、二组计数相同仍不能证明有效 token 或样本内容相同。GPT3 的 3 次尝试均从检查点恢复，不能代表从头到结束。升降功率、快慢与节点规模、并行、评估共同变化，不单独归因。\n\n[事件表](events.csv)和[逐阶段复算](phase_nodes.csv)按公开 block、eval 边界分段，保留块内等待等开销，块不换算成优化器更新。阶段选用原窗、该阶段累计有效覆盖均至少 95%，另要求同类每段不少于两次名义间隔，作为低频裁边诊断。64 节点 LoRA 的评估片段过短，无法给可靠评估功率。GPT3 的 3 次尝试在 AC 路径有同组 102 条不同曲线通过两段判据，各次先平均节点，再按尝试平均，块内为 6,902.05 W，评估为 6,322.10 W。这是事件关联，尚无逐卡同步证据。[分箱表](temporal.csv)从原窗首开始，以有效秒加权，剔除尾箱及不足 95% 的箱。约 2 秒的节点读数无法给出 1 秒峰值，观察到重复评估也不直接推断功率周期来自某个算子。\n\n## S03　汇编数据不能增加相同作业的权重\n\n[Newkirk 等论文](https://doi.org/10.1088/2753-3751/ae2486)与[公开数据 v1](https://doi.org/10.1184/R1/29067572.v1)对应。文件按发布 MD5 及本地 SHA256 核验。两份表实际 116,644 与 4,218 行、9 与 3 个任务，第一份比正文 116,646 少两行。按原文件保留，不套用论文后续删组。训练表逐任务权重之和接近 1。elapsed_time_min 换毫秒取整，避免测试表科学计数时间列精度损失。逐节点按原始顺序处理，不排序修复。\n\n- [8 个 SMC 任务全部回连 DC](links.csv)。逐条核对从首读起的毫秒及原 power，156 个节点标识只对应 99 条不同序列。64 节点 GPT3 的 108,916 行复用其中 34 条，8 节点 LoRA 仅 4 条。论文原表保留在 [kilt.csv](kilt.csv)，计时交集统计采用 S04。论文注 10 给出提交范围 4.0–0090 至 0096，排除 0093，未据此猜测每个目录的提交序号。逐次身份以结果键及全时序回连为依据。\n- [逐任务逐节点](kilt_nodes.csv)的 power 不含分摊互连，tot_power 在多机 SMC 上增加整组互连估值除以标称台数。GPT3 为 59,570 / 64，即 930.78125 W/节点。原表逐行平均分别为 6,735.86 与 7,666.64 W/节点。按原记录次序、原标称节点和右端积分复算 464.942 kWh，包含重复序列及网络估算，仅对账原论文，不作独立实测总电量。两项 UNet 的 estimated_power_consumption 原列求和是对应 Wh 的 60 倍。以 tot_power 乘间隔秒再除 3,600,000 取得 1.426 与 3.062 kWh，对应表 D3。可定位的 12 组右端核算均与原文差小于 0.005 kWh，此项只查算术，保留原表非正步长，主观测窗按前述规则排除。\n- 原汇编 LoRA 的序列长度 4,096，日志 encoder_seq_length 为 8,192。UNet 全局批量在汇编为 168，原结果为 56，168 也出现在 train_samples。汇编字段不能直接替代原配置，更不能当有效 token 数。Dell 测试表 9 个编号中，[一组 343 条](auxiliary.csv)缺 tot_power 和分摊，疑似辅助通道，不算作第九台。余 8 组共 483 个非正时间差，严格覆盖均不足 55%，不产生合格整机标签。\n- BNL 的 VQA 481 点为 60 秒，ResNet 108、22 点均为 900 秒。原论文表 1 标 1 分钟，汇编论文方法写 5 分钟。是否聚合、如何取整与时钟变换未解，不能回填到秒级。VQA 批量在原论文为 128，汇编 CSV 为 64，表 2 为 8。ResNet 初始学习率原报 0.1、汇编 0.05。冲突字段不能用作已核实特征。\n\n## S13 和 S02　保留原统计量\n\n[Latif 等 BNL 表 1](https://arxiv.org/pdf/2412.08602#page=10)的 PDU/DCIM 记录对应一台八卡 H100 服务器，EPYC 9354，后门换热器由另一路供电，六个供电出口的同步合计未独立复核。ResNet-152 在 CIFAR-10 上各训练 200 轮。批量 512→4,096 时，节点中位功率 4.68→6.26 kW，时间 1,605→315 分钟，原报电量 123→30 kWh。由此可见功率较高也可能伴随较少用电。LLaVA 视觉问答只微调语言部分，维持视觉编码器与投影器，原报 7.92 kW 中位数、480 分钟、62 kWh。三项与 S03 BNL 同源。中位功率不可用于乘时长复算电量。上述电量在[对照表](contrasts.csv)沿用原报，时间处理版单列。\n\n[另一项研究](https://arxiv.org/pdf/2507.16781v1)使用液冷 EPYC 9474F 与风冷 EPYC 9534 两台八卡 H100，配置不同于 S13，不将同一作者视为硬件一致的依据，亦未依据序列号证实跨研究独立性。论文预印本和录用稿表 I、II 的 16 行数值按印刷精度与历史底表逐项核对，表 III 的 8 行再核白皮书。[对应工况](cooling.csv)含 5 项 QLoRA 及 3 项 VLM，IPMI 每 20 秒取节点读数，交流全路未证，GPU 为原报组总。全卡总量不再乘 8。均值乘文献时长的结果只供同窗假设下作条件比较。\n\n[风冷减液冷的 8 对差](cooling_pairs.csv)平均节点 +980.375 W，全卡 +148.375 W，报告均值差额 +832 W。X-CLIP 的对应三项为 +85、+115、−30 W。CPU 与风扇数量、散热路径同时变化，不能把 +832 W 解释为单独散热节能。没有同机共同时间掩码，NG、NGC 皆无合格样本。[文献汇总](literature.csv)保留单位、出处与重叠键。\n\n## 审查入口\n\n[检索记录](search.csv) · [来源](sources.csv) · [Git 文件及指纹](objects.csv) · [索引文件哈希](index.csv) · [独立复算](review.csv)。按 objects 中 branch 与 path 从固定版本的 smc-{branch}-power 取得内容，核验后以 git_blob 为文件名置于本阶段 .runtime/node/blobs。原始资料仅本地复核，不复制主机标识。主表中 H、L 编号只在运行内部有效。按表间键检查可用 tests/node_checks.py，含原件检查及再积分用 src/node_branch.py，均从本阶段根目录执行。独立循环从毫秒与功率读数直接计算交集，与向量路径比较时允许浮点误差，1e-6 或 1e-5 绝对容差远低于测量分辨率，不代表仪表精度。\n"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=BASE)
    args=parser.parse_args()
    if not __debug__: raise RuntimeError('validation requires asserts')
    regs()
    literature()
    links=smc()
    kilt(links)
    stats()
    save(args.out/'node')
    print({tab:len(rows) for tab,rows in out.items()})
if __name__=='__main__':main()
