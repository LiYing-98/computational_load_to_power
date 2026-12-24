"""Descriptive branch of Training/step1. Run offline with --out DIR."""
from pathlib import Path
import os,io,csv,json,hashlib,collections,math,re,sys,argparse,zipfile,struct,zlib,statistics,itertools
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.runtime/survey'
KIT=ROOT/'Training_step1_kit'
def read(k):return (CACHE/k).read_text(encoding='utf-8-sig')
def js(k):return json.loads(read(k))
def sha(b):return hashlib.sha256(b).hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(name,arr,template=None):
    if template:
        cols=(KIT/'templates'/template).read_text(encoding='utf-8-sig').splitlines()[0].split(',')
    else:cols=[]
    cols+=list(dict.fromkeys(k for r in arr for k in r if k not in cols))
    assert cols
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader(); w.writerows(arr)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipts():
    raw=[]; d={}
    for p in sorted(CACHE.glob('*_log.jsonl')):
        for line in p.read_text(encoding='utf8').splitlines():
            row=json.loads(line);k=row['key']
            if k=='S06_zip' and row.get('bytes',0)!=298424939 and row['status']==200:
                row['status']='TRUNCATED_NOT_USED'
            if re.fullmatch(r'S05_[bd]\d(cpu)?',k) or re.fullmatch(r'S05_p\d\d',k):
                row['url']='https://mit-supercloud-dataset.s3.amazonaws.com/datacenter-challenge/202201/'+('cpu/' if k.endswith('cpu') else 'gpu/')
            raw.append(row);d[k]=row
    for k,r in d.items():
        if r['status'] in (200,206):
            assert digest(CACHE/k)==r['sha256'] and (CACHE/k).stat().st_size==r['bytes'],k
    save('download_log.csv',raw)
    return d

def acme():
    result=[]
    for cluster in ['seren','kalos']:
        path=CACHE/('S07_trace_'+cluster)
        oid=next(x['sha'] for x in js('S07_tree')['tree'] if x['path'].endswith(path.name[4:]+'.csv'))
        assert hashlib.sha1(b'blob '+str(path.stat().st_size).encode()+b'\0'+path.read_bytes()).hexdigest()==oid
        f=pd.read_csv(path,low_memory=False)
        assert 'server_id' not in f and 'gpu_id' not in f and 'node_id' not in f
        for (typ,st),v in f.groupby(['type','state'],dropna=False):
            d=pd.to_numeric(v.duration,errors='coerce')
            t=pd.to_datetime(v.end_time,format='mixed',errors='coerce',utc=True)-pd.to_datetime(v.start_time,format='mixed',errors='coerce',utc=True)
            dif=(d-t.dt.total_seconds()).abs()
            result.append(dict(cluster=cluster,task=typ if pd.notna(typ) else 'unknown',state=st if pd.notna(st) else 'unknown',rows=len(v),unique_job_ids=v.job_id.nunique(),cluster_unique_job_ids=f.job_id.nunique(),cluster_rows=len(f),with_duration=int(d.notna().sum()),positive=int((d>0).sum()),nonpositive=int((d<=0).sum()),rechecked_timestamps=int(dif.notna().sum()),timestamp_diff_gt_1s=int((dif>1).sum()),median_positive_s=d[d>0].median() if (d>0).any() else '',median_gpu_request=v.gpu_num.median() if v.gpu_num.notna().any() else '',gpu_job_power_eligible=0))
        assert sum(x['rows'] for x in result if x['cluster']==cluster)==len(f)
    save('acme.csv',result)
    return result

class Span(io.RawIOBase):
    def __init__(self,start,b,end):self.x,self.b,self.end,self.pos=start,b,end,0
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.pos
    def seek(self,n,mode=0):
        self.pos=n+[0,self.pos,self.end][mode]
        return self.pos
    def read(self,n=-1):
        a=self.pos-self.x
        if a<0 or n<0 or a+n>len(self.b): raise IOError('Not in downloaded selection')
        self.pos+=n
        return self.b[a:a+n]

def ali():
    # The ZIP entry is uncompressed. Read only the selected Parquet column chunks.
    z=zipfile.ZipFile(CACHE/'S08_tail'); info,=z.infolist()
    h=(CACHE/'S08_head').read_bytes()
    st=30+sum(struct.unpack_from('<HH',h,26))
    assert h[st:st+4]==b'PAR1' and info.compress_type==0
    foot=(CACHE/'S08_footer').read_bytes()
    md=pq.read_metadata(io.BytesIO(foot[:st+info.file_size+len(foot)-1188295031]))
    groups=[]; data=[]
    for n in range(0,md.num_row_groups,20):
        rg=md.row_group(n);key=f'S08_rg{n:03d}'; chunk=(CACHE/key).read_bytes()
        first=rg.column(3).dictionary_page_offset
        assert int(LOG[key]['range'].split()[1].split('-')[0])==st+first
        p=pq.ParquetFile(Span(first,chunk,info.file_size),metadata=md,pre_buffer=False)
        df=p.read_row_group(n,columns=['gpu_spec_public','job_type_public','model_type_public','gpu_request','duration_hours'],use_threads=False).to_pandas()
        assert len(df)==rg.num_rows
        f=df[(df.job_type_public=='training')&(df.gpu_request>0)].copy()
        groups.append(dict(row_group=n,file_rows=md.num_rows,total_groups=md.num_row_groups,rows=len(df),train_all=int((df.job_type_public=='training').sum()),train_gpu_positive=len(f),train_positive_duration=int((f.duration_hours>0).sum())))
        data.append(f)
    g=pd.concat(data)
    summaries=[]
    for (model,gpu),v in g.groupby(['model_type_public','gpu_spec_public'],dropna=False):
        s=v.duration_hours[v.duration_hours>0]
        summaries.append(dict(model=model,gpu=gpu,training_positive_request=len(v),duration_positive=len(s),duration_median_h=s.median() if len(s) else '',request_median=v.gpu_request.median()))
    assert sum(x['training_positive_request'] for x in summaries)==len(g)
    save('alibaba_groups.csv',groups);save('alibaba_training.csv',summaries)
    return groups

def rrze():
    base=js('S06_zen')['files'][0]['size']
    z=zipfile.ZipFile(CACHE/'S06_tail');buf=(CACHE/'S06_cfg').read_bytes()
    rows=[]
    for x in z.infolist():
        if not x.filename.startswith('llm/training/') or x.is_dir():continue
        off=x.header_offset+base-(CACHE/'S06_tail').stat().st_size
        pos=off-1184470; hexd=''
        if 0<=pos<len(buf)-30:
            h=pos+30+sum(struct.unpack_from('<HH',buf,pos+26))
            if h+x.compress_size<=len(buf):
                data=zlib.decompress(buf[h:h+x.compress_size],-15)
                assert zlib.crc32(data)==x.CRC
                hexd=sha(data)
                if x.filename.endswith('llama3_8b_4gpu.yaml'):
                    assert b'TextFiles' in data and b'max_tokens: 30000000' in data
        rows.append(dict(member=x.filename,offset_bytes=off,bytes=x.file_size,crc32=f'{x.CRC:08x}',sha256=hexd,role='语料' if x.filename.endswith('.tar.gz') else '工具、文档或测试材料'))
    save('rrze_directory.csv',rows)
    table=re.search(r'<figure[^>]+id="S4.T4".*?</figure>',read('S06_paper'),re.S).group()
    seq=re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',table)).split('Pre- training ')[1].split('Inference')[0]
    vals=[]
    for hw,row in re.findall(r'(H100|H200|MI300X) (.*?)(?=H100|H200|MI300X|$)',seq):
        for cap,num in zip([200,300,400,500,600,700,750],row.strip().split(),strict=True):
            if num=='n/a':continue
            vals.append(dict(summary_id=f'S06_{hw}_{cap}',source_id='S06',family_id='RRZE_20083679',paper_version='arXiv:2603.16164v1',page_table_row='Table 4 Pre-training '+hw+' '+str(cap)+' W',original_run_key=hw+'_'+str(cap),model_id='LLaMA 3 8B',training_method='continued_pretraining',hardware=hw+' ×4',boundary='作者按卡折算',scope='排除热身步的基准',statistic='吞吐量',unit='token/s/GPU',value=float(num.strip('()')),provenance='S06_paper HTML T4',allowed_use='仅吞吐对照',overlap_key='RRZE_20083679',limitations='限功率执行不可靠，原表括号' if '(' in num else '限额为配置，非测量值',configured_cap_W=cap))
    assert len(vals)==19
    save('literature.csv',vals,'data/literature.csv')
    return rows

def mit():
    labels=rows(CACHE/'S05_d_labelled_jobids')
    lookup={r['id_job']:r['model'] for r in labels if 'bert' in r['model']}
    gpu=collections.defaultdict(list); first=collections.defaultdict(list)
    for i in range(100):
        for part in ['g','p']:
            xml=read(f'S05_{part}{i:02d}')
            keys=re.findall('<Key>([^<]+)</Key>',xml)
            if part=='p':assert '<IsTruncated>false' in xml
            for key in keys:
                job=key.split('/')[-1].split('-')[0]
                if job in lookup:
                    gpu[job].append(key)
                    if part=='g':first[job].append(key)
    with (CACHE/'S05_d_slurm-log').open() as f:
        sched={r['id_job']:r for r in csv.DictReader(f) if r['id_job'] in lookup}
    coverage=[];runs=[];windows=[];power=[];dates=[];bins=[];checks=[]
    for model in sorted(set(lookup.values())):
        jobs=[k for k,v in lookup.items() if v==model]
        pool=sorted([k for k in first if k in jobs and len(first[k])==1],key=lambda k:sha(k.encode()))
        coverage.append(dict(model=model,total_label_rows=len(labels),all_label_ids=len(set(x['id_job'] for x in labels)),job_labels=len(jobs),slurm=sum(k in sched for k in jobs),gpu_match=sum(bool(gpu[k]) for k in jobs),gpu_files=sum(len(gpu[k]) for k in jobs),one_gpu_file=sum(len(gpu[k])==1 for k in jobs),first_page_single_candidates=len(pool),read_jobs=len(pool[:4])))
        for i,key in enumerate(pool[:4]):
            run='S05_'+model[0]+str(i)
            assert len(gpu[key])==1 and key in sched
            s=sched[key]; offset=int(s['time_start']); wall=int(s['time_end'])-offset
            f=pd.read_csv(CACHE/run,usecols=['gpu_index','timestamp','power_draw_W'])
            assert set(f.gpu_index)=={0,1} and int(s['nodes_alloc'])==1 and '1002=2' in s['tres_alloc']
            tracks=[]
            for ix,v in f.groupby('gpu_index'):
                t=v.timestamp.to_numpy(); w=v.power_draw_W.to_numpy()
                assert (np.diff(t)>0).all() and np.isfinite(w).all() and (w>=0).all()
                tracks.append((t,w))
            a=max(t[0] for t,w in tracks); b=min(t[-1] for t,w in tracks)
            cpu=CACHE/(run+'cpu')
            cpuinfo={}
            if cpu.is_file():
                u=pd.read_csv(cpu)
                assert 'CPUUtilization' in u and not any('power' in x.lower() for x in u)
                cpuinfo=dict(cpu_rows=len(u),cpu_time_minus_start_s=u.EpochTime.min()-offset,cpu_span_s=u.EpochTime.max()-u.EpochTime.min(),cpu_interval_s=np.median(np.diff(np.unique(u.EpochTime))))
            dates.append(dict(run_id=run,slurm_s=wall,slurm_state=s['state'],exit_code=s['exit_code'],gpu_rows=len(f),gpu_start_minus_slurm_s=a-offset,gpu_end_minus_slurm_s=b-int(s['time_end']),cpu_check='utilization_only' if cpuinfo else 'not_found_in_matching_subfolder',**cpuinfo))
            runs.append(dict(run_id=run,source_id='S05',family_id='MIT_Supercloud',original_job_id='j'+sha(key.encode())[:16],attempt_id='1',config_id='MIT_'+model,host_group='MIT_unknown',run_state='exit_'+s['exit_code'],workload='encoder',training_method='fine_tuning_unspecified',model_id=model,num_nodes=1,gpu_sku='Slurm 1002 gpu:volta',wall_s=wall,cluster_id='MIT_Supercloud',origin_ref='survey/download_log.csv#'+run,notes='Samsi et al. DCC V1. 作业 ID 取原编号十进制文本 SHA256 前16位。分配 2 卡，物理独占与更新步不明。墙钟来自 Slurm。',gpus_allocated=2))
            # Integrate simultaneously valid segments only; preserve source-native timestamps.
            t=np.unique(np.concatenate([x[(x>=a)&(x<=b)] for x,_ in tracks]))
            d=np.diff(t); x=t[:-1];y=t[1:]; mid=x+d/2
            pieces=[];holds=[];gaps=[];dt=[]
            for stamps,watts in tracks:
                idx=np.searchsorted(stamps,x,side='right')-1
                span=np.diff(stamps)
                dt.append(float(np.median(span)))
                gaps.append(span[idx]/dt[-1])
                interp=np.interp(t,stamps,watts)
                pieces.append((interp[:-1]+interp[1:])/2)
                holds.append(watts[idx])
            good=np.maximum(*gaps)<=3;strict=np.maximum(*gaps)<=2
            valid=d[good].sum(); coverage_fraction=valid/(b-a)
            for g,(v,l) in enumerate(zip(pieces+[sum(pieces)],holds+[sum(holds)])):
                p=(v[good]*d[good]).sum()/valid
                ww=(v[strict]*d[strict]).sum()/d[strict].sum()
                left=(l[good]*d[good]).sum()/valid
                channel=['GPU0','GPU1','GPU01'][g]
                loc=run+'_'+channel
                order=np.argsort(v[good])
                weights=np.cumsum(d[good][order])
                q=v[good][order][np.searchsorted(weights,np.array([.25,.5,.75])*valid)]
                win=dict(window_id=loc,run_id=run,host_id=run+'_single',hardware_id='MIT_VOLTA',channel_id='power_draw_W',device_set=channel,scope='observed_two_GPU' if g==2 else 'single_GPU',phase='observation',phase_basis='同一日志两卡时间交集',timebase=run+'_gpu_relative',t0_s=0,t1_s=b-a,valid_s=valid,coverage=coverage_fraction,mask_id=run+'_both_dt3',sample_interval_s=dt[g] if g<2 else '',measure_kind='nvidia-smi W',evidence_type='observed_window_derived',mean_W=p,energy_kWh=p*valid/3600000,energy_basis='同窗梯形，仅有效区间',eligible_target='GPU_observation' if coverage_fraction>=.95 else 'diagnostic_only',reason='时钟偏差待核，无法证实活跃与独占，不估全程电量',raw_locator='MIT DCC V1 GPU '+run+' '+channel)
                windows.append(win)
                power.append(dict(window_id=loc,run_id=run,model=model,device=channel,mean_W=p,iqr25_W=q[0],median_W=q[1],iqr75_W=q[2],std_W=np.sqrt(((v[good]-p)**2*d[good]).sum()/valid),mean_hold_W=left,mean_dt2_W=ww,coverage_dt2=d[strict].sum()/(b-a),coverage=coverage_fraction,eligible95=coverage_fraction>=.95,eligible99=coverage_fraction>=.99))
                if g==2:
                    for interval in [1,60,900]:
                        n=int((b-a)//interval)
                        # Exact linear integral at bin edges using cumulative energy and masks.
                        tx=a+np.arange(n+1)*interval
                        j=np.searchsorted(t,tx,side='right')-1
                        j=np.minimum(j,len(d)-1)
                        rem=tx-t[j]
                        raw=sum(np.interp(t,stamps,watts) for stamps,watts in tracks)
                        ep=np.r_[0.,np.cumsum(v*d*good)][j]+good[j]*rem*(raw[j]+.5*(raw[j+1]-raw[j])*rem/d[j])
                        tm=np.r_[0.,np.cumsum(d*good)][j]+good[j]*rem
                        vd=np.diff(tm);ok=vd>=.95*interval
                        avg=np.diff(ep)[ok]/vd[ok]
                        bins.append(dict(run_id=run,window_id=loc,bin_s=interval,full=n,kept=len(avg),tail_s=(b-a)-n*interval,mean_W=np.average(avg,weights=vd[ok]),peak_W=max(avg),peak_ratio=max(avg)/np.average(avg,weights=vd[ok]),std_W=np.sqrt(np.average((avg-np.average(avg,weights=vd[ok]))**2,weights=vd[ok])),min_W=min(avg)))
    save('mit_clock.csv',dates);save('mit_coverage.csv',coverage);save('mit_power.csv',power);save('mit_bins.csv',bins)
    save('runs.csv',runs,'data/runs.csv');save('windows.csv',windows,'data/windows.csv')
    return coverage,runs,windows,power


def check_windows(windows):
    # Two pointers directly on native segments. Do not reuse the union grid.
    results=[]
    for row in windows:
        if row['scope']!='observed_two_GPU':continue
        k=row['run_id']
        series=[[],[]]
        with (CACHE/k).open() as f:
            for rec in csv.DictReader(f):
                series[int(rec['gpu_index'])].append((float(rec['timestamp']),float(rec['power_draw_W'])))
        thresholds=[statistics.median(t[0]-s[0] for s,t in itertools.pairwise(track))*3 for track in series]
        def evalw(x,y,t):return x[1]+(y[1]-x[1])*((t-x[0])/(y[0]-x[0]))
        i=j=0;ds=[];es=[]
        l,r=series
        while i+1<len(l) and j+1<len(r):
            x,y=l[i],l[i+1]; u,v=r[j],r[j+1]
            a,b=max(x[0],u[0]),min(y[0],v[0])
            if b>a and y[0]-x[0]<=thresholds[0] and v[0]-u[0]<=thresholds[1]:
                ds.append(b-a);es.append((b-a)*(evalw(x,y,a)+evalw(x,y,b)+evalw(u,v,a)+evalw(u,v,b))/2)
            if y[0]<=v[0]:i+=1
            if v[0]<=y[0]:j+=1
        dur=math.fsum(ds); joule=math.fsum(es)
        dw=abs(joule/dur-row['mean_W']);de=abs(joule/3600000-row['energy_kWh']);dt=abs(dur-row['valid_s'])
        assert dt<1e-6 and dw<1e-7 and de<1e-9
        results.append(dict(run_id=k,intervals=len(ds),time_delta_s=dt,power_delta_W=dw,energy_delta_kWh=de,status='PASS'))
    save('independent.csv',results)
    return results

def histories():
    his=[]
    for r in rows(ROOT/'audit/before_survey.csv'):
        path=ROOT.parents[1]/r['path']
        assert digest(path)==r['sha256']
        pat=r'train|训练|BERT|RRZE|Acme|Alibaba|EdgeBOL|HotC|TokenPower|ML.ENERGY|NLR|20083679'
        lines=path.read_text(encoding='utf-8-sig').splitlines()
        hits=[str(n) for n,x in enumerate(lines,1) if re.search(pat,x,re.I)]
        his.append(dict(path=r['path'],sha256=r['sha256'],lines=len(lines),matching_lines=len(hits),locations=' '.join(hits[:28])))
    save('historical.csv',his)
    inventory=[]
    for k in ['S05','S06','S07','S08','S10','S11','S12','S14','X01','X02','X04','S09_old','S09_meta']:
        if k.startswith('S09'):
            z=js(k)
            paths=[x['rfilename'] for x in z['siblings']]
        else:
            z=js(k+'_tree');assert not z['truncated']
            paths=[x['path'] for x in z['tree'] if x['type']=='blob']
        inventory.append(dict(key=k,revision=z['sha'],files=len(paths),train_keyword=sum('train' in x.lower() for x in paths),train_split=sum('dataset_split+train+' in x.lower() for x in paths),training_directory=sum(x.startswith('llm/training/') for x in paths),log_csv_training=sum(x.startswith('llm/training/') and x.endswith(('.log','.csv')) for x in paths)))
    save('trees.csv',inventory)

def sources():
    master={r['seed_id']:r for r in rows(KIT/'seed_sources.csv')}
    a=[]
    def register(s,k,v,lic,scope,ch,grade,use,answer,why,dup='',family='',name=''):
        ref=LOG[k]
        base=master.get(s[:3],{})
        a.append(dict(source_id=s,seed_id=base.get('seed_id',''),source_name=name or base.get('source_name',''),history_path=base.get('history_path',''),url=ref['url'],family_id=family or base.get('family_hint','').split('，')[0],version=v,accessed_at=ref['accessed_at'],license=lic,access_status=ref['status'],locator=k,sha256=ref.get('sha256',''),task_scope=scope,channels=ch,evidence_type=grade,allowed_use=use,duplicate_of=dup,outcome=answer,reason=why,evidence_path='survey/README.md'))
    version=lambda s:js(s+'_tree')['sha']
    register('S05','S05_d_labelled_jobids','DCC V1 202201','CC BY-NC-ND 4.0；仅本地非商用研究，勿再发原始或改编文件','BERT、DistilBERT 微调','逐卡 nvidia-smi W，Slurm，CPU 使用率','实测观测窗','编码器补充','双卡日志抽核 8 次','设备分配口径，时标偏差约 4 小时，未取任务事件')
    register('S05v2','S05_data','DCC V2','需签署数据使用协议及人工批准','版本复查','未取得','目录','级别待核','未申请','需机构许可，未提交表单')
    register('S06','S06_zen','20083679','CC BY 4.0','LLaMA 3 8B 继续预训练','配置、代码、语料','归档目录与配置','方法','无实测日志','训练文件清单及 YAML 已核对')
    register('S06g','S06_guide',version('S06'),'论文与代码分开，未再分发','新版本合成序列','配置','代码说明','方法','非实测','与 Zenodo 文本输入版本区分',dup='S06')
    register('S06p','S06_paper','2603.16164v1 Table 4','仅引事实','LLaMA 3 8B 继续预训练','token/s/GPU','论文汇总','吞吐','19 项','非实测功率，MI300X 两低档未可靠限功率',dup='S06')
    register('S07','S07_tree',version('S07'),'CC BY 4.0','Seren、Kalos','作业调度','原始业务表','训练构成','按状态分层','缺作业到卡与服务器映射')
    register('S07h','S07_hf',js('S07_hf')['sha'],'仅目录，GitHub CC BY 4.0','Seren IPMI 与 GPU','功率目录','史料与目录','时间支持','不拼接','历史节点审查核对过前缀。缺物理映射和时钟',dup='S07')
    register('S08','S08_schema',version('S08'),'v2026 未见独立授权声明，仅本地核查','执行跨度','GPU 请求、时长 h','原始调度表分块','构成','18 组抽核','Pod 不等于作业，未列功率')
    for sid,key in [('S09','S09_old'),('S09c','S09_meta')]:
        register(sid,key,js(key)['sha'],'Hub 元数据 Apache-2.0，需门控，不转发原件','推理','目录','完整版本目录','排除','不入训练','train 出现在评测分区，未见独立参数更新目录',dup='S09' if sid!='S09' else '')
    for s,lic,scope,why in [('S10','MIT 仓库','推理','评测包括微调后的模型，未测更新过程'),('S11','未见顶层许可，仅目录审查','NPB','仪表对照，非训练。采样频率及参考表计不同，未确认跨仪器同窗'),('S12','MIT 仓库','视觉识别服务','请求处理统计，非参数更新'),('S14','未见单独数据许可，保留本地','TokenPowerBench 推理','prefill/decode，无更新步。CPU 零值未作测量')]:
        register(s,s+'_tree',version(s),lic,scope,'目录、说明','任务界定','排除','不入训练',why)
    for s,k,name,lic,why,dup in [('X01','X01_benchmark-data','SLMTrainBench','CC BY 4.0','合成预训练吞吐与成本，无同步能源读数',''),('X02','X02_readme','Generative AI Workload Power Profiles','仅目录，原始政策见 S01','原仓库注明 NREL 同名来源，保守排重','S01'),('X03','X03_zen','mAIEnergy','CC BY 4.0','能源领域继续预训练语料，无训练功率',''),('X04','X04_readme','LLM-PowerTrace','CC BY 4.0 见 LICENSE-DATA','新版声明 251 条训练，外置 Drive，页面为动态入口，仓库无原始训练附件，未取得逐次内容',''),('X05','X05_zen','Sustainable Federated Fine-Tuning with LoRA','CC BY 4.0','仅 PDF 一件，无独立原始轨迹','')]:
        register(s,k,version(s) if s in ['X01','X02','X04'] else str(js(k)['id']),lic,name,'元数据','索引或汇总','线索','未计独立功率样本',why,dup=dup,family=s,name=name)
    save('sources.csv',a,'sources/sources.csv')
    return a

def search(info):
    terms=[
      ('S05','MIT Supercloud Dataset labelled_jobids.csv labelled data download zip MIT DCC data supercloud mit supercloud archive labelled dataset github release','S05_data'),
      ('X01','LLM pretraining GPU power measurement dataset released energy consumption training logs github GPU measurements Llama pretraining','X01_benchmark-data'),
      ('X02','LLM continued pretraining measured energy power telemetry logs offloading CPU power multiple GPU training dataset open-source','X02_readme'),
      ('X03','site:zenodo.org "power" training LLM GPU data full fine-tuning LoRA energy offload','X03_zen'),
      ('X04','"LLM-PowerTrace" dataset download training','X04_web'),
      ('X04','site:github.com "pretraining" "energy" GPU power traces offloading CPU benchmark training LLM power data telemetry','X04_home'),
      ('X05','"fine-tuning" "power" "LoRA" energy "full" GPU dataset zenodo "training" energy LLM HPC','X05_zen'),
      ('X05','LLM fine-tuning energy dataset GPU power raw logs full parameter LoRA QLoRA on Zenodo power measurement','X05_zen')]
    result=[]
    for s,q,k in terms:
        r=next(x for x in info if x['source_id']==s)
        result.append(dict(day='2026-12-24',query=q,kind='网络主题检索后核查候选',source_id=s,url=LOG[k]['url'],status=LOG[k]['status'],license=r['license'],result=r['reason']))
    for r in info:
        result.append(dict(day=r['accessed_at'][:10],query=r['source_name']+' / training, pretrain, finetune, LoRA, power, energy',kind='目录或原件定向审查',source_id=r['source_id'],url=r['url'],status=r['access_status'],license=r['license'],result=r['reason']))
    save('search.csv',result)

def report(cov,runs,windows,power,checks):
    group=[]
    for m in sorted(set(r['model'] for r in power)):
        w=[r for r in power if r['model']==m and r['device']=='GPU01']
        x=[r['mean_W'] for r in w]
        times=[next(y['valid_s'] for y in windows if y['window_id']==r['window_id']) for r in w]
        group.append(dict(model=m,jobs=len(x),job_average_W=np.mean(x),duration_average_W=np.average(x,weights=times),median_W=np.median(x),q25_W=np.percentile(x,25),q75_W=np.percentile(x,75),min_W=min(x),max_W=max(x)))
    save('mit_groups.csv',group)
    text=f"""# 其他训练来源核查

[版本与结论](sources.csv) · [逐次访问、下载校验与失败记录](download_log.csv) · [检索](search.csv) · [历史底稿](historical.csv) · [原库目录审查](trees.csv)

## MIT Supercloud 只能支持编码器的观测窗

按 Samsi 等 [DCC 原始公开版](https://dcc.mit.edu/data/)（202201，CC BY-NC-ND 4.0）开展本地非商用研究。只呈现统计结果，原件、标识和日志留在本地。[原文](https://doi.org/10.1109/HPEC49654.2021.9622850)及仓库说明提供训练标签。V2 须签约与审批，未申请。V1 README 报 3,425 个标签，实际文件 3,430 个唯一编号，未据文字删改。

[目录](mit_coverage.csv)逐个检查原始 GPU 的 100 个分区，含第二页，共匹配 BERT 189 个、DistilBERT 172 个调度作业。分别对应 2,647、172 份 GPU 日志。先按每个分区首页出现且只见一个文件的作业初选，分模型按原作业编号十进制文本的 SHA256 升序取前四，再核完整目录及 Slurm 确认各仅一份、单机分配两卡。抽查不代表全体，其余 353 个未逐次取数，不作为功率样本。CPU 在相同分区按作业尝试匹配，取得 b3 的 10 秒利用率，其他七项未通过该路径找到，不能据此判断不存在。它们均无已核实 CPU 功率。GPU 时戳相差约 4 小时，未私自平移。见[时基](mit_clock.csv)、[尝试](runs.csv)、[窗口](windows.csv)。未核实运行独占、精确板型、训练阶段或实际工作量。

双卡观测窗的作业中位功率分别为 **{group[0]['median_W']:.2f} 和 {group[1]['median_W']:.2f} W**。[分组统计](mit_groups.csv)保留时长加权结果。DistilBERT 的 d1 达 276.28 W，同名任务 d0 为 120.79 W，不能据模型名推断稳定功率。时间轴按双卡原始记录交集切段，相邻点梯形，间隙超过各卡中位间隔 3 倍即剔除。分位和波动按每段中点及秒数计。[两倍阈值和左持有](mit_power.csv)相对主结果双卡功率的最大绝差为 {max(abs(x['mean_W']-x['mean_dt2_W']) for x in power if x['device']=='GPU01'):.4f} 和 {max(abs(x['mean_W']-x['mean_hold_W']) for x in power if x['device']=='GPU01'):.4f} W。95% 和 99% 均保留 8 项。[分箱](mit_bins.csv)从双卡窗首起算，仅保留覆盖至少 95% 的完整箱，尾箱单列。d1 的 1、60、900 秒峰值为 362.21、286.91、280.45 W。无步事件。[独立复核](independent.csv)用双指针直接交原始线段，八组最大绝差 {max(x['power_delta_W'] for x in checks):.2g} W。允许 1e-7 W、1e-6 s、1e-9 kWh，容纳双精度累积舍入，非测量精度。

## 继续预训练与生产调度

- [RRZE 清单](rrze_directory.csv)从 Zenodo 20083679 ZIP 尾部完整目录读得训练分支 240 个文件，取配置、脚本和说明所在区间，按 CRC 复核。全包下载短读和本地临时文件冲突均保留失败记录，未采用不完整包。旧版用文本，BF16、全局批量 64、微批 4、最大长度 512、预算 3000 万 token。当前 GitHub 改为合成输入。[论文表 4](https://arxiv.org/html/2603.16164v1#S4.T4)预训练 19 格[逐项提取](literature.csv)，四卡吞吐折算到每卡，MI300X 低两档限额未可靠执行。配置 W 不能代替功率。
- [AcmeTrace](acme.csv)的 Seren 818,327 条调度记录含 Pretrain 4,026、SFT 66,971。Kalos 62,413 条含 641、8。保留失败、取消、非正时长，时间用原始时区转换 UTC 核查。Kalos 存在起止差与原 duration 不符，保留原值，不代作工作量。历史目录所列 HF 版本与本次一致。Seren 历史前缀 GPU 15 秒、IPMI 300 秒，未确认刷新时刻及作业到物理卡的映射，禁止拼接。
- [阿里 ASI](alibaba_groups.csv)未压缩 ZIP 成员按 Parquet 列块读取。346 个行组共 40,522,321 个 Pod 跨度。从 0 每隔 20 组抽取 18 组 2,113,475 行，训练且 GPU 请求大于 0 的有 157,350 行。[分组](alibaba_training.csv)按机型及模型类别描述，未用样本外推，不按 Pod 计独立训练。未列功率。
- ML.ENERGY 两个版本各 3,479 项，1,920 个 train 命名来自评测分区。HotCarbon 的 NPB、EdgeBOL 的识别请求及其余推理测量均不作训练监督。项目根的历史文件按编制基准远端补查，共五条入口。新线索 X04 的静态页面不含数据文件，外部审核库需另行取得逐次导出。未取得可核实的同步整机与卸载开关对照或同配置全参数微调配对。

## 复现

从阶段根目录用 Python 3.12 及项目 step4 环境离线执行 python -I -B -X utf8 src/survey.py --out DIR。仅写 DIR/survey。需要上游历史摘要列表和本地 .runtime/survey 缓存。外部对象按访问记录的 URL、Range 和摘要核验。MIT 文件由原始作业号在 S3 目录重新定位。独立工具 src/fetch_survey.py 只读已登记公开对象，不执行外部内容。先取默认目录，按模块补取 list2、mit 和 ali 的对象。保留下载条件及许可，历史页面更新时不可把新文件视作原件。
"""
    (OUT/'README.md').write_text(text,encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    OUT=Path(parser.parse_args().out)/'survey'
    OUT.mkdir(exist_ok=True,parents=True)
    LOG=receipts()
    histories();search(sources());rrze();ali()
    cov,runs,windows,power=mit()
    report(cov,runs,windows,power,check_windows(windows))
    acme()
    print('Survey complete. MIT jobs:',len(runs))
