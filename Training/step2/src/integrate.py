from common import *
from itertools import chain
def frame(path,base):
 return pd.read_csv(base/(path+'.csv'),dtype=str,keep_default_na=False,low_memory=False)
def build(o):
 get=lambda p:frame(p,o)
 df=defaultdict(list)
 for branch in ['boards','node']:
  for k in ('runs','hardware','work','channels','windows','events'):
   a=get(branch+'/'+k);a['source_table']=branch+'/'+k+'.csv'
   df[k].extend(a.to_dict('records'))
 df['components']=get('node/components').to_dict('records')
 df['time_energy']=get('boards/time_energy').to_dict('records')
 df['time_energy'].extend(get('node/time_energy').to_dict('records'))
 protocols={'S05':'survey/mit_windows.csv','X04':'survey/x04_runs.csv','X06':'survey/x06_snapshots.csv','X09':'survey/x09_runs.csv','S01':'nlr/jobs.csv'}
 def append(k,**row):
  df[k].append({**base,**row})
 def setup(k,s):
  nonlocal base
  base=dict(run_id=k,source_version_id=s,evidence_path=protocols[s],source_table=protocols[s])
 base={}
 old=frame('nlr/runs',L).set_index('run_id')
 specs=frame('data/hardware',L).iloc[0]
 channels=get('nlr/channels');devices=get('nlr/nodes')
 for host in sorted(set(channels.node_id)):
  df['hardware'].append(dict(hardware_id=host,source_version_id='S01',physical_id_status='源主机别名',device_type='计算节点参考',model='Kestrel',sku='4 x H100 SXM',form_factor='SXM',memory_GB=80,memory_bandwidth_GB_s=3350,dense_compute_TFLOP_s=specs.dense_compute_TFLOP_s,precision=specs.precision,spec_power_kind='每卡参考TDP上限',spec_power_W=700,known_at='平台查表',evidence_path='sources/context.md',missing_reason='每卡平台规格，无逐次限值/域拓扑'))
 for k,z in old.iterrows():
  setup(k,'S01');n=int(z.num_nodes)
  append('runs',original_job_id=z.original_job_id,attempt_id=z.attempt_id,config_id=z.config_id,input_kind=z.dataset_id,objective='基准训练记录，终止条件未逐次确认',model=z.model_id,training_method=z.training_method,microbatch=z.microbatch,accumulation=z.grad_accum,data_parallel=z.dp,global_batch=z.global_batch,other_parallel='ZeRO3，TP1 PP1' if z.training_method=='LoRA' else '数据并行，细节不全',offload=z.offload,node_count=n,gpu_participating=n*4,gpu_measured=n*4,gpu_installed=n*4,gpu_count_basis='论文和平台条件推定，逐机四路NVML；未核调度或逐进程拓扑',clock_basis='local common start',observed_s=z.observed_s,gpu_sku='H100 SXM')
  append('work',work_id=k+'-work',window_id=k+'-full',work_unit='成功更新',count_basis='论文平均轮数与评估次数不可回填到单作业',missing_reason='原包训练日志为仪表流，未见掩码、更新或重做证据')
  append('channels',channel_id=k+'-G4',hardware_ids=z.host_group,port='NVML',scope='跨机按节点均摊',gpu_measured=n*4,gpu_installed=n*4,measure_type='4卡总和跨机除节点数',unit='W',time_reference='共同跨度',device_set_ref='nlr/channels.csv',synchronization_note='条件对时，主机偏移未知')
 for v in channels.itertuples():
  setup(v.run_id,'S01')
  append('channels',channel_id=v.channel_id,node_id=v.node_id,hardware_ids=v.node_id,port=v.channel,scope=v.scope,device_set_ref=v.raw_ref,measure_type='点读数' if v.channel=='nvml' else '累计能量',unit=v.raw_unit,resolution_s=v.interval_s,synchronization_note='本地时间，实际刷新与物理偏移未知',gpu_measured=4 if v.channel=='nvml' else '',time_reference='当地微秒',sharing='未知',topology_verified=0)
 for v in devices[devices.position=='full'].itertuples():
  setup(v.run_id,'S01')
  append('components',node_id=v.host_id,port='NVML+RAPL',mask_id=v.mask_id,common_set='4GPU+proxy',channel_refs='|'.join(channels[(channels.run_id==v.run_id)&(channels.node_id==v.host_id)].channel_id),valid_s=v.valid_s,G4_observed_W=v.G4_W,proxy_W=v.proxy_W,limitation='未独立核实全部封装，缺整机及独占',evidence_path='nlr/nodes.csv')
 for a in get('nlr/jobs').to_dict('records'):
  k=a['run_id'];setup(k,'S01')
  append('windows',**a,channel_id=k+'-G4',origin_s=0,gap_rule='3×及95%',integration_rule='各流求交，线性切边',valid_kWh=a['node_kWh'])
  append('time_energy',window_id=a['window_id'],objective='观测跨度',scope='节点均摊四卡',valid_s=a['valid_s'],observed_s=a['span_s'],mean_W=a['mean_W'],valid_kWh=a['node_kWh'],group_kWh=a['group_kWh'],boundary_note='仅有效段，未观测真实完成量')
 for s,p in [('S05','mit_windows'),('X04','x04_runs'),('X06','x06_snapshots'),('X09','x09_runs')]:
  for z in get('survey/'+p).to_dict('records'):
   if s=='S05' and float(z['gap_limit'])!=3:continue
   k=z.get('run_id',z.get('capture_id'));setup(k,s)
   model=z.get('model',z.get('model_variant',''));gpu=z.get('gpu_type',z.get('hardware',z.get('device','')))
   t=z.get('span_s',z.get('window_s',''));channels_n=z.get('num_gpus_observed',z.get('gpu_measured',''))
   method=z.get('method',z.get('training',z.get('task','编码器微调')))
   status=z.get('quality_status',z.get('status','snapshot' if s=='X06' else '调度偏移'))
   append('runs',attempt_id=k,config_id='|'.join((s,model,method,gpu)),model=model,training_method=method,precision=z.get('precision',''),sequence_length=z.get('sequence_length',z.get('cutoff','')),microbatch=z.get('microbatch_size',''),accumulation=z.get('grad_accum_steps',''),global_batch=z.get('global_batch_size',''),other_parallel=z.get('parallelism',z.get('zero_stage','')),checkpoint_rule=z.get('checkpoint_interval',''),gpu_allocated=z.get('gpu_allocated',''),gpu_measured=channels_n,gpu_count_basis='仅测量或目录，不推实装或独占',observed_s=t,clock_basis='相对观测时间',gpu_sku=gpu,objective='补充测量',run_status=status)
   h='source-'+k;ch=k+'-obs'
   append('hardware',hardware_id=h,physical_id_status='仅来源内键，不保证不同记录来自不同设备',device_type='GPU',model=gpu,missing_reason='无核准板型或逐次实装和拓扑')
   append('channels',channel_id=ch,hardware_ids=h,scope='单点' if s=='X06' else '来源内可见GPU合计',port='GPU',gpu_measured=channels_n,unit='W',time_reference='首个有效时刻归零',resolution_s=z.get('dt_s',''),synchronization_note='导出相对对齐或同一行，未证物理时钟')
   snapshot=s=='X06'
   if s=='X09' and z.get('cpu_common_s'):
    append('components',node_id=h,port='source package',common_set='observed GPU + package',mask_id=k+'_cpu',valid_s=z['cpu_common_s'],proxy_W=z['cpu_reported_package_W'],G_observed_W=z['gpu_on_CPU_common_W'],channel_refs=ch,limitation='单机，封装域与独占未核，无整机')
   append('work',work_id=k+'-work',window_id='' if snapshot or not z.get('valid_s') else k,work_unit='完整循环' if snapshot else '成功更新',completed=z.get('whole_cycles',''),count_basis='事件截取' if snapshot else '不可认定',missing_reason='无成功更新标志、样本掩码及恢复基数')
   if snapshot or not z.get('valid_s'):continue
   e=z.get('energy_kWh',z.get('observed_kWh',''));secs=z['valid_s']
   eligible=float(z['coverage'])>=.95 and z.get('status','ok')=='ok'
   append('windows',window_id=k,channel_id=ch,window_kind='观测段',origin_s=z.get('t0_s',0),start_s=0,end_s=t,span_s=t,valid_s=secs,missing_s=max(0,float(t)-float(secs)),coverage=z['coverage'],mask_id=k+'_dt3',gap_rule='3×及95%',integration_rule='同窗梯形',eligible=eligible,mean_W=z['mean_W'],valid_kWh=e,exclusion_reason='' if eligible else status)
   append('time_energy',window_id=k,scope='可见GPU合计',observed_s=t,valid_s=secs,mean_W=z['mean_W'],valid_kWh=e,boundary_note='不得推广到全任务，'+status)
 for j,row in enumerate(get('survey/x06_events').itertuples()):
  setup(row.capture_id,'X06')
  append('events',event_id=row.capture_id+'-'+str(j),channel_id=row.capture_id+'-obs',event_type=row.label,start_s=row.clipped_start_s,end_s=row.clipped_end_s,original_ref='survey/x06_events.csv#'+str(j+2),clock_basis='截取片段',evidence_level='应用侧，功率仅单点')
 for k,v in df.items():
  name=('results/' if k in ('components','time_energy') else 'data/')+k
  write(name,v,o,True)
 print('integrated', {k:len(v) for k,v in df.items()})
 r=get('data/runs');w=get('data/windows');a=get('data/hardware');ch=get('data/channels')
 for d,key in [(r,'run_id'),(w,'window_id'),(a,'hardware_id'),(ch,'channel_id'),(get('data/events'),'event_id'),(get('data/work'),'work_id')]:
  assert not d[key].duplicated().any(),(key,d[d[key].duplicated()][key].head())
 assert set(w.run_id)<=set(r.run_id) and set(w.channel_id)<=set(ch.channel_id)
 assert set('|'.join(ch.hardware_ids).split('|'))-set(a.hardware_id)<=set([''])
 assert set(get('data/work').window_id)-set(w.window_id)<=set([''])

def sources(o):
 get=lambda p:frame(p,o)
 reg=[get('survey/registry'),get('node/registry')];search=[get('survey/search'),get('node/search')]
 old=frame('sources/sources',L)
 ctx=[];more=[]
 for i,r in old.iterrows():
  if r.source_id not in ['S01','S15']:continue
  sid='S01' if r.source_id=='S01' else r.family_id
  proof='sources/context.md' if sid=='S01' else 'boards/report.md'
  ctx.append(dict(source_version_id=sid,seed_id=sid,original_source_id=r.source_id,family_id=r.family_id,name=r.source_name,origin_url=r.url,version=r.version,accessed_on='2026-12-24',artifact_ref=r.locator,sha256=r.sha256,license_ref=r.license,access_status='原始缓存重读',overlap_group=sid,disposition='计量段可核，非全程完成',reason=r.reason,evidence_path=proof))
 for i,(sid,query,act,result) in enumerate([
 ('S01','https://data.nlr.gov/submissions/312','目录、README 与归档训练目录','2026-04-10 v2，598 原始流，41 派生，未见训练事件文件'),
 ('S01','NLR Kestrel H100 Llama-2 LoRA Vercellino training NLR 312 job logs loss epochs offload training scripts raw profiles dataset 2604.07345','查原文 `2.2.1 和表1、2','论文层配置，公开再用 10742842 为同源'),
 ('S01','site:nlr.gov Kestrel H100 SXM 80GB 700W EPYC 9554','查平台表','平台口径，非逐机核实'),
 ('X04','LLM-PowerTrace training power dataset 251 GPU traces benchmark data downsample','论文和作者项目入口','实际访问与分片指纹另见 survey'),
 ('S15a','0e712768876ddcc2505d0690c537e0ed3628898b collection/harness','逐文件版本对照及厂商网页','详见 boards/sources.csv'),
 ('S15b','b50b788ba87a2174233c394bf052b8ff214a83cb measure_gpu_energy','脚本与原始计数器复核','五套方案，原件限本地')]):
  more.append(dict(search_id=f'local{i}',searched_at='2026-12-24',source_version_id=sid,target='训练功率、阶段及配置',query_or_url=query,attempt=act,outcome=result,alternative='原生观测边界',next_action='需要独立事件与物理计量',evidence_path='sources/context.md'))
 reg.append(pd.DataFrame(ctx));search.append(pd.DataFrame(more))
 write('sources/registry',pd.concat(reg,ignore_index=True),o,True)
 write('sources/search',pd.concat(search,ignore_index=True),o,True)
 write('sources/history',old,o)
 shutil.copyfile(L/'sources/NLR_NOTICE.md',o/'sources/NLR_NOTICE.md')
 oldbin=frame('nlr/temporal',L).query("channel_id=='GPU4' and phase=='observed'")
 h=pd.read_csv(o/'nlr/retention.csv').query('origin_s==0')
 a=pd.read_csv(o/'nlr/rhythm.csv')
 m=pd.read_csv(o/'nlr/audit.csv').set_index('run_id')
 ret=[]
 for r in oldbin.itertuples():
  s=int(r.scale[:-1]);q=m.loc[r.run_id]
  if s==1:
   l=a[a.run_id==r.run_id].iloc[0];nb=l.good_1s;kept=l.retained_s
  else:
   l=h[(h.run_id==r.run_id)&(h.scale_s==s)].iloc[0];nb=l.eligible_n;kept=l.kept_s
  assert nb==int(r.bin_n) and abs(kept-float(r.valid_s))<1e-6
  ret.append(dict(run_id=r.run_id,trace_id=r.trace_id,scale_s=s,old_count=r.bin_n,recount=nb,valid_s=kept,retained_span=kept/q.span_s,retained_valid=kept/q.valid_s,tail_s=q.span_s%s,peak_interpretable=nb>1,limitation='尾段另见 nlr/retention.csv，峰值仅限已保留箱'))
 write('prior/retention',ret,o)
 corrections=[get('node/corrections'),get('boards/corrections')]
 extra=[]
 for r in get('prior/relink').itertuples():
  extra.append(dict(check_id='R02',topic='来源回连',upstream_ref=r.table,original_key='source_row，含表头',corrected_key='来源集合与两侧引用',before=r.missing_before,after=r.missing_after,basis='run_id/支撑集合/两侧文献原键',affected_rows=r.missing_before,affected_findings='原行不扩增，配对数和会话数不作独立数',unresolved='独立性',correction_path='prior/map_'+Path(r.table).name,evidence_path='prior/relink.csv'))
 extra.append(dict(check_id='R05',topic='NLR 时间保留',upstream_ref='nlr/temporal.csv',original_key='trace_id',corrected_key='run_id × scale_s',before=138,after=len(ret),basis='共同掩码重算',affected_rows=138,affected_findings='单箱不作平稳判据，改用共同支持',unresolved='真实时区',correction_path='prior/retention.csv',evidence_path='nlr/retention.csv'))
 write('prior/corrections',pd.concat([*corrections,pd.DataFrame(extra)],ignore_index=True),o,True)
 prev=frame('data/runs',L);current=get('data/runs')
 eq=prev[['run_id','source_id']].merge(current[['run_id','source_version_id','source_table']],how='outer',on='run_id',validate='1:1',indicator=True)
 assert 'left_only' not in set(eq['_merge'])
 write('prior/run_bridge',eq,o)
 coverage=list(get('boards/coverage').to_dict('records'))+get('node/coverage').to_dict('records')
 win=get('data/windows')
 for sid,part in current.groupby('source_version_id'):
  x=win[win.run_id.isin(part.run_id)];ok=x[x.eligible.isin(['True','1','1.0'])]
  if sid=='S01':ok=ok[ok.window_kind=='full']
  if sid.startswith('S15'):ok=ok[~ok.window_kind.str.startswith('sample')]
  for q in ('Q1','Q2','Q3','Q4','Q5','Q6'):
   target={'Q1':'窗口水平','Q2':'负荷信息','Q3':'阶段或规模','Q4':'工作量证据','Q5':'计量范围','Q6':'输入支持'}[q]
   lim={'Q1':'仪表支持，不保证训练主体','Q2':'分箱二次筛选见各分支，短窗不扩展','Q3':'事件与功率状态分开，不等效单因素','Q4':'有功率不等于有成功更新记录','Q5':'无合格 NG 或 NGC','Q6':'同支持重复不足时不推精度'}[q]
   coverage.append(dict(question_id=q,source_version_id=sid,target=target,scope='进入该问题审查的可计量基础窗，非独立样本',eligible_jobs=46 if sid=='S01' else '',eligible_attempts=ok.run_id.nunique(),eligible_windows=len(ok),omitted_count=len(part)-ok.run_id.nunique(),limitation=lim+'，独立作业与物理身份未普遍确证',evidence_path=part.iloc[0].source_table,examined=len(part)))
 write('results/coverage',coverage,o,True)
if __name__=='__main__':
 o=outdir();build(o);sources(o)
