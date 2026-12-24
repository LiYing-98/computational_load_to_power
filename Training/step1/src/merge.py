"""Union by column name. Do not pool different scopes or count windows as trials."""
import csv,sys,hashlib,json
from pathlib import Path
def read(p):
 p=Path(p)
 if not p.is_file():return []
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,header=None):
 p.parent.mkdir(parents=True,exist_ok=True)
 cols=list(dict.fromkeys(list(header or [])+[k for a in rows for k in a]))
 with p.open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rows)
def dictionary():
 r=[]
 def add(status,cat,src,fields):
  for line in fields.split(';'):
   name,label,unit,*extra=line.split('|')
   r.append(dict(table_name='runs / prospective manifest',field_name=name,definition=label,unit=unit,data_type='string' if unit in ['类别','标记','版本','键','策略'] else 'numeric',level=cat,pre_task_status=status,origin=src,source_field=name,transform='；'.join(extra) if extra else '原字段或配置元数据',scope='按来源保留，known 表示部署时原则可知，不保证历史表已填',missing_rule='留空，缺配置或事件不反推；不适用单列'))
 add('known','任务','任务计划、数据清单','workload|负载类别|类别;training_method|预训练、继续、全参、LoRA、QLoRA 等|类别;model_id|架构和检查点标识|键;dataset_id|数据版本及划分|键;planned_steps|计划成功更新次数|步;planned_tokens|独立给定的计划有效词元|token;num_epochs|计划轮次|轮;dataset_size|样本量|样本;tail_rule|尾批丢弃、补齐或保留|策略;resume|恢复位置及采样策略|策略;quality_target|质量目标与指标|类别;eval_every|评估间距及计数单位|策略;save_every|保存与恢复策略|策略')
 add('known','模型','模型规格与训练配置','params|参数总量|个;trainable_params|可更新参数量|个;layers|层数|层;hidden_size|隐藏维数|维;attention|注意力结构及头数|类别;experts|专家及每词元选取策略|策略;rank|LoRA 秩|维;targets|注入层|类别;alpha|适配器缩放参数|系数;quantization|基座量化和计算精度|策略;precision|训练精度及混合规则|类别;optimizer|优化器与状态精度|类别;seq_len|计划长度上限|位置;recompute|重算范围|策略;pack|拼接、截断及掩码|策略')
 add('known','执行','并行和调度配置','microbatch|每副本微批样本数|样本;grad_accum|梯度累积次数|次;dp|数据并行度|路;tp|张量并行度|路;pp|流水并行度|路;cp|上下文并行度|路;ep|专家并行度|路;shard|参数和优化器分片|策略;overlap|通信重叠配置|策略;offload|参数与优化器卸载开关及去向|策略;data_pipeline|线程、预取及存储路径类型|策略;num_nodes|计划节点数|台;gpu_sku|计划卡型|类别;gpus_installed|实装卡数|张;cpu_sku|处理器型号|类别;cpu_packages|物理封装数|颗;gpu_memory|卡容量与类型|GB;bandwidth|规格带宽|GB/s;compute|对应精度稠密峰值|TFLOP/s;interconnect|节点内外互连|类别;tdp|标称板卡功率|W;configured_cap_W|计划限功率|W;software|驱动、框架与算子库|版本')
 add('derivable','条件推导','计划清单、架构与拓扑','global_batch|计划每步全局样本数|样本|等量微批×累积×DP；TP、PP 不再乘;positions_plan|每步张量位置|位置|定长时全局批量×序长;active_params|每词元激活参数|个|稠密可由图计数，动态路由只给计划范围;compute_plan|计划计算量|FLOP|需算子形状、重算与更新规则;bytes_plan|计划访存量|byte|需精度、缓存、融合及激活策略;comm_plan|通信字节数|byte|需梯度字节、分片组及集合通信算法')
 add('post_only','实绩','执行事件、传感器及同窗派生','run_id|运行定位|键;completed_steps|真实成功更新|步;effective_tokens|按目标掩码的有效词元|token;processed_positions|实际计算位置|位置;runtime_epoch|实际轮次含尾轮|轮;iterations|原生记录迭代|次;gpus_active|核实执行卡数|张;wall_s|作业墙钟跨度|s;valid_s|有效区间长度|s;utilization|实测利用率|%;throughput|实测吞吐|样本/s;frequency|实测频率|MHz;observed_cap_W|读取的功率限制|W;mean_W|同窗有效均功率|W;energy_kWh|有效段电量|kWh;coverage|有效秒数占跨度比例|比例;mask_id|重建掩码键|键;temperature|监测温度|摄氏度;phases|真实事件标记|标记')
 add('unknown','历史缺件','S01 未提供','S01_update|逐次成功和跳过更新|步;S01_sync|跨机时钟偏差上界|s;S01_exclusive|独占物理主机|标记;S01_sensor_domain|RAPL拓扑及包络|标记;S01_refresh|真实传感器刷新周期|s')
 return r
def merge(out):
 out=Path(out);K=Path('Training_step1_kit')
 seeds=read(K/'seed_sources.csv')
 initial={
 'sources':[dict(source_id='S01',seed_id='S01',source_name='NLR Kestrel',history_path=seeds[0]['history_path'],url=seeds[0]['url'],family_id='NLR312',version='312 v2, DOI 10.7799/3025227',accessed_at='2026-12-24',license='DOE/NLR/ALLIANCE 完整声明 sources/NLR_NOTICE.md',access_status='本地原包及论文，公开目录复查',locator='CPU/step2/01_data/raw/dataset.zip',sha256=json.loads(Path('../../CPU/step2/01_data/archive_receipt.json').read_text())['sha256'],task_scope='LoRA + SD',channels='4 NVML + RAPL',evidence_type='原始日志',allowed_use='分项与轨迹',outcome='46个作业，598份日志，41个派生曲线不重复统计',reason='无整机',evidence_path='sources/nlr_map.csv')],
 'dictionary':dictionary(),
 'hardware':[dict(hardware_id='Kestrel',source_id='S01',device_role='每台4卡；节点标识见 nlr_map',sku='NVIDIA H100 SXM',form_factor='SXM',memory_GB=80,memory_bandwidth_GB_s=3350,dense_compute_TFLOP_s=989.5,precision='BF16 稠密参考',interconnect='节点内NVLink参考，逐作业拓扑未见',cpu_sockets=2,spec_power_W=700,spec_power_kind='H100参考规格，非实测限值',source_ref='step5/config/gpu_hardware_specs.json + CPU/step2/reports/measurement_audit.md',evidence_type='平台规格代理',notes='EPYC 9554 ×2 平台，逐机身份与 TDP 未核实；实测通道仅作代理')]}
 from collections import Counter
 mit=read(out/'survey/runs.csv');mw=read(out/'survey/windows.csv')
 assert len(mit)==8
 initial['hardware']=[*initial['hardware'],dict(hardware_id='MIT_VOLTA',source_id='S05',device_role='调度两卡',sku='Volta 系列',notes='型号、独占、主机未证',source_ref='survey/runs.csv',evidence_type='调度字段')]
 initial['temporal']=[dict(source_id='S05',trace_id=m['window_id']+'-'+m['bin_s'],scope='GPU01',channel_id='GPU01',phase='observation',scale=m['bin_s']+'s',bin_origin=0,peak_resolution_s=m['bin_s'],window_ref=m['window_id'],status='见 survey/mit_bins.csv',peak_bin_W=m['peak_W'],**m) for m in read(out/'survey/mit_bins.csv')]
 initial['coverage']=[];initial['exclusions']=[]
 for task,num in Counter(x['model_id'] for x in mit).items():
  for target,reason in [('GPU01',''),('R','缺全封装及整机'),('B','无节点输入'),('step','缺更新事件')]:
   initial['coverage'].append(dict(source_id='S05',target=target,evidence_type=task,unit_of_count='已读取作业',candidates_n=num,included_n=0 if reason else num,excluded_n=num if reason else 0,pending_n=0,jobs_n=num,unknowns='与调度时钟未对齐',reason=reason or 'GPU自身时间轴',origin_ref='survey/mit_power.csv'))
   if reason:initial['exclusions'].extend(dict(record_id=m['run_id'],record_level='job',source_id='S05',target=target,decision='excluded',primary_reason=reason,evidence_path='survey/mit_clock.csv') for m in mit if m['model_id']==task)
 for f in ('sources/sources','data/runs','data/windows','data/hardware','data/literature','data/exclusions','data/dictionary','results/coverage','results/power_stats','results/contrasts','results/temporal','results/components'):
  stem=f.split('/')[-1];rows=initial.get(stem,[])
  headers=next(csv.reader(open(K/('templates/'+f+'.csv'),encoding='utf-8-sig')))
  for branch in ('nlr','node','boards','survey'):
   rel=branch+'/'+stem+'.csv'
   for a in read(out/rel):
    a['source_table']=rel
    if branch=='nlr':a.setdefault('source_id','S01')
    rows.append(a)
  write(out/(f+'.csv'),rows,headers)
 refs=[]
 for d in ('sources','data','results'):
  for f in sorted((out/d).glob('*.csv')):
   if f.stem=='verdicts':continue
   t=read(f);refs.append(dict(table=d+'/'+f.name,rows=len(t),source_tables=' | '.join(sorted({a.get('source_table','') or 'direct' for a in t}))))
 write(out/'audit/table_counts.csv',refs)
if __name__=='__main__':merge(sys.argv[1])
