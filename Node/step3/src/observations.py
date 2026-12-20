from common3 import *
from b_evidence import admission,B_FIELDS,yes
from hardware_revision import apply_updates
from accounting import strict,strict_gaps,STRICT_FACTS
def norm(s):
 return re.sub('[^a-z0-9一-龥]','',s.casefold())
def manual():
 idx={x['key']:x for x in read('evidence/sources.csv')}
 with (R/'evidence/extract3.psv').open(encoding='utf8')as h:rows=list(csv.DictReader(h,delimiter='|'))
 sockets=[]
 for x in rows:
  val=x['N'];n=float(re.sub('[^0-9.]','',val))*(1000 if 'kW'in val else 1) if val else ''
  lim=val.startswith('>');soft='+'in val
  k=x['id'];m=idx[x['source']]
  if k in ('S07','S08'):
   a=[118,134,136,130,130,134,135,142]if k=='S07'else [135,132,135,128,128,132,128,131]
   sockets.append(dict(reference_id=k,source_id=x['source'],individual_W=' '.join(map(str,a)),sum_W=sum(a),extraction='ROCm截图数字直读，显示到1W，未证同态窗口及整机',url=m['url']))
  yield dict(reference_id=k,seed_id=x['seed'],source_id=x['source'],family=x['family'],model=x['model'],accelerator=x['gpu'],board=x['board'],cards=x['n'],cpu=x['cpu'],cpu_count=x['sockets'],dram_GB=x['ram'],cooling=x['cooling'],port=x['port'],N_b_W=n if not lim and not soft else '',lower_exclusive_W=n if lim else '',G_b_W=x['G'],C_b_W=x['C'],grade=x['grade'],B_method=x['bm'],statistic=x['stat'],locator=x['where'],details=x['configuration'],limitations=x['risk'],raw_observation=val,source_state='idle' if val else '卡侧瞬时',url=m['url'],evidence_type='仅边界'if lim else '弱量级'if soft else '约数'if '~'in val else '图表数字'if k in ('S05g','Z03')else '原文汇总'if n else '仅卡侧',round=1 if k.startswith('S')and k!='S11' else 2)
 out('evidence/socket_only.csv',sockets)
def apu():
 for x in read('parameters/host_integrated.csv'):
  yield dict(reference_id=x['reference_id'],seed_id='GL27'if x['pd_id']=='3999325'else 'GL28',source_id=x['source_id'],family='EPA_MI300A',model=x['model_number'].replace('AS -','AS-'),accelerator='MI300A',board='APU',cards=x['n_cpu'],cpu='MI300A',cpu_count=x['n_cpu'],dram_GB=x['memory_GB'],cooling='液冷' if x['liquid_delivery']=='Yes'else '未确认',port='AC_input',N_b_W=x['sert_idle_W'],grade='B',B_method='T5',statistic='SERT '+x['sert_version']+' '+x['configuration'],locator=x['locator'],details='HBM共享，'+x['n_ssd']+' SSD，'+x['n_psu']+'电源',limitations='证书声明档位，实物与全路未复查，封装共域。三档不作上下界',raw_observation=x['sert_idle_W']+' W',source_state='SERT idle',url=x['source_url'],evidence_type='认证汇总',round=1,scope='integrated',ssd=x['n_ssd'],hdd=x['n_hdd'],psu=x['n_psu'],psu_W=x['psu_rating_W'],memory_type=x['memory_model'])
def vendor():
 for x in read('evidence/cn3/huawei.csv'):
  x.update(evidence_type='厂商估算',round=2,scope='shared'if x['seed_id']=='CN04'else 'one_server',grade='B',B_method='T5',source_state='空闲输入功率，CPU深睡',state='reported_idle',raw_observation=x['N_b_W']+' W')
  yield x
def build():
 from history3 import hist
 a=[*hist(),*manual(),*apu(),*read('evidence/field/installed.csv'),*vendor()]
 apply_updates(a)
 return materialize(a)

def materialize(a):
 assert len(groups(a,'reference_id'))==len(a)
 flags=[];bb=[];link=[];mp=[];obs=[];conf=[]
 for x in a:
  k=x['reference_id'];s=x['seed_id'];n=x['N_b_W'];e=x['evidence_type'];bm=x['B_method']
  confirmed={f:x[f] for f in STRICT_FACTS if x.get(f) not in ('',None)}
  proposed=x.get('B_b_W','') if bm in ('T1','T2') else ''
  scope=x.get('scope')or'one_server'
  if scope=='server':scope='one_server'
  x.update(scope=scope,unit={'one_server':'node','shared':'rack','integrated':'node','shared_node_equivalent':'node_equivalent'}[scope],N_port=x['port'],round=x.get('round',2),state=x.get('state') or ('unknown' if bm in ('T1','T2') else 'reported_idle'))
  for f in 'low_W high_W lower_exclusive_W upper_exclusive_W G_b_W C_b_W DRAM_W details driver policy temperature_C sample_s duration_s steady_window samples memory_type dimms ssd hdd nic psu psu_W redundancy cooling_policy interconnect maximum_cards background model_context requests channels'.split():x.setdefault(f,'')
  vk='point'if n else 'interval'if x['low_W'] and x['high_W'] else 'bound'if x['lower_exclusive_W']or x['upper_exclusive_W']else 'missing'
  exp=yes(x.get('estimate')) or e in ('厂商估算','模型外推','比例折算')
  event=bool(vk!='missing' and not exp)
  src=x['family']
  if k=='F07':src='Perlmutter'
  if k=='N06':src='STH8U'
  group='STH' if src.startswith('STH')else src
  platform='Perlmutter'if k in ('F07','N01','N02') else 'XE9680'if k in ('F08','F09','F13')else s or x.get('config_id')or k
  config='Perlmutter'if k in ('F07','N01','N02')else 'S05'if k=='S05g'else x.get('config_id') or x.get('physical_config') or k
  x.update(family=src,independence_cluster=group,platform_id=platform,physical_config=config,value_kind=vk,estimate=exp,reference_type='厂商工具'if e=='厂商估算'else'证书'if e=='认证汇总'else'估算'if exp else '试验'if event else'缺口',planning_W=round(float(n)) if n else '',can_use_Nb=bool(n and x['grade'] in ('A','B') and x['state'] in ('reported_idle','resident_unknown','S0','S1')),search_status='核查原文或工具',confirmed_state=x.get('confirmed_state')or 'unknown',can_derive_B=yes(x.get('can_derive_B')),can_connect_gpu=yes(x.get('can_connect_gpu')))
  if k in ('N01','N02'):x.update(sample_s=1,nic='4 Cassini')
  if k=='N03':x.update(sample_s=0.1,channels='WT310E')
  if k=='N04':x.update(duration_s=240,steady_window='测试前后台就绪，P85')
  if k=='N05':x.update(sample_s=60)
  if k=='N06':x.update(nic='10 ConnectX-7')
  if k=='N09':x.update(duration_s='2×300',requests='无处理',model_context='持有',policy='禁CPU深睡')
  if k=='S06':x.update(dimms=16,memory_type='DDR4')
  if k=='S05g' or k=='S05':x.update(psu=10,psu_W=3200,redundancy='5+5')
  if k=='S11':x.update(psu=4)
  if k=='Z02':x.update(dimms=8,ssd=4)
  if k=='Z01':x.update(psu=4,psu_W=3000)
  if k=='Z03':x.update(psu=1,psu_W=700)
  # yes requires positive evidence. A reported idle label alone does not establish host quiescence.
  x.update({f:'unknown'for f in STRICT_FACTS})
  x.update(powered_on='yes'if event or k=='N09'else'unknown',host_idle_confirmed='no'if x['state']=='running'else'unknown',installed_confirmed='yes'if x['cards']and event else 'unknown',all_S0_evidence='no'if k in ('N07','N08','N09')else'unknown',direct_measured='yes'if event and n and e not in ('约数','图表数字')else'no'if exp else'unknown',window_known='yes'if k in ('N04','N09')else'unknown',power_policy_known='yes'if k=='N09'else'unknown')
  x.update(confirmed)
  strict_ok=strict(x) and not exp
  x.update(can_use_N0=strict_ok,N0_W=n if strict_ok else'',missing_N0=' '.join(strict_gaps(x)))
  if bm in ('T1','T2') and proposed in ('',None) and n and x['G_b_W']:
   proposed=round(float(n)-float(x['G_b_W']),6)
  for field in ('B_b_W','R_b_W','B_grade','B_use','remainder_after_DRAM_W'):
   if field in x:x['source_table_'+field]=x.pop(field)
  flags.append({f:x[f]for f in ['reference_id','scope','N_port','confirmed_state',*STRICT_FACTS,'can_use_N0','missing_N0','source_id','url','locator','limitations']})
  g=x['G_b_W'];c=x['C_b_W'];d=x['DRAM_W']
  b=round(float(n)-float(g),6) if n and g and bm=='T3'else ''
  res=round(b-float(c),6) if b and c else ''
  rem=round(res-float(d),6)if res and d else ''
  assert not b or b>0
  reason='异源或模型拼和不作实测'if bm=='T4'else '缺整机或匹配全卡读数'if bm=='T5'else '缺同窗同权保证或非线性汇总'
  if scope=='integrated':reason='集成共域，不扣卡'
  if scope=='shared':reason='整柜含共享负荷，不能按独服扣卡'
  if bm in ('T1','T2'):
   if not yes(x['can_derive_B']):x['B_gap']=x.get('B_gap') or '缺差额推导授权'
   x.update(admission(dict(x,B_b_W=proposed)))
   reason=x['B_gap']
  else:
   x.update(admission(dict(x,B_gap=reason)))
  wh={f:x[f]for f in 'reference_id seed_id physical_config platform_id family independence_cluster round scope unit model accelerator board cards cpu cpu_count dram_GB cooling state source_state N_port statistic raw_observation N_b_W planning_W low_W high_W lower_exclusive_W upper_exclusive_W grade evidence_type reference_type estimate value_kind can_use_Nb N0_W can_use_N0 can_derive_B B_method can_connect_gpu search_status source_id url locator details limitations missing_N0'.split()}
  wh.update({f:x.get(f,'')for f in ('memory_type','driver','policy','psu','psu_W','psu_label','factory_psu','rerun_psu','node_count','npu_per_node','confirmed_state',*STRICT_FACTS)})
  wh.update(B_gap=reason)
  # Carry independent source values for a second check against the component table.
  if bm in ('T1','T2'):
   wh.update({f:x.get(f,'') for f in (*B_FIELDS,'G_b_W','B_b_W')})
  obs.append(wh)
  base={f:x[f]for f in 'reference_id seed_id physical_config model scope unit state N_port N_b_W G_b_W C_b_W DRAM_W statistic source_id family url locator B_method can_derive_B can_connect_gpu limitations'.split()}
  base.update(B_b_W='',B_summary_W=b,B_summary_round_W=round(b)if b else '',R_b_W='',R_summary_W=res,after_DRAM_summary_W=rem,grade='B'if b else'D',evidence_type='说明性差额' if b else'无可用同步差额',B_gap=reason,G_port={'N01':'LDMS GPU','N02':'LDMS GPU','N03':'NVML','N04':'DCGM/SMI并列','F03':'Cray 分项','F04':'12V_GPU0','F14':'CSM 等效','Z05':'汇总板卡'}.get(k,''),CPU_port='Cray节点CPU汇总'if k in ('N01','N02','F03')else'perf RAPL' if k=='N03'else'',CPU_scope='原表CPU，插槽完整性待核' if c else'未知',DRAM_scope='独立列，保留于R' if d else'未确认独立域',power_unit='W',next_field=reason+'，需同态同机全路和全卡、CPU域、共同时间戳')
  base.update({f:x.get(f,'')for f in (*B_FIELDS,'cards','can_use_N0','N0_W','node_count','npu_per_node') if f!='G_port' or x.get(f)})
  if x['can_derive_B']:
   base.update(B_b_W=x['B_b_W'],grade='A',evidence_type='同步推导',B_gap='',next_field='另核CPU与DRAM功率域' if x['can_connect_gpu'] else '核对GPU模型功率域兼容性')
  if bm=='T4':
   base.update(model_only_N_W=n,model_only_G_W=g,model_only_B_W=round(float(n)-float(g),6))
   for f in ('N_b_W','G_b_W','C_b_W','DRAM_W'):base[f]=''
  bb.append(base)
  link.append(dict(**base,eligible=x['can_connect_gpu'],interface_gap=reason or ('' if x['can_connect_gpu'] else '缺少 GPU 模型同功率域确认')))
  mp.append(dict(reference_id=k,seed_id=s,round=x['round'],historical=k.startswith(('N','X')),physical_config=config,platform_id=platform,experiment_family=src,conservative_cluster=group,configuration=x['model']+' '+x['accelerator'],relation='冻结方向对应子型' if s else '历史或扩展，另列',unit=x['unit'],family_rule='同评测站合并敏感性。不同来源同Perlmutter合并。证书及工具不作独立装机试验'))
 out('audit/strict.csv',flags);out('scope/mapping.csv',mp)
 out('scope/extension.csv',[z for z in mp if not z['seed_id'] and not z['historical']])
 out('evidence/observations.csv',a);out('parameters/whole.csv',obs);out('parameters/non_gpu.csv',bb)
 out('parameters/integrated_shared.csv',[z for z in obs if z['scope']!='one_server'])
 out('results/step4_interface.csv',link)
 out('audit/conflicts.csv',[dict(source_keys=z[0],issue=z[1],decision=z[2])for z in [
 ('E43','165–180W 装卡不明','排除整机实装标签'),('CN950','4.1kW 超节点与单机边界未清','排除'),('E30 E54 CN13','A5峰值与M5空闲','峰值排除，M5进扩展'),('S10 L10Full','500W+与屏幕读数存在通道和时点疑义','保留弱量级，不认严格界'),
 ('F08 F09 F13 GL16','XE9680子型和任务分卡混杂','非Gaudi，不改实装数，隔离高值'),('F07 N01 N02','范围与旧点不交','同平台不同试验，分列，不能拼成分布'),('L05 L05Full','同一评测，极值时戳异常','两个观察只计一次'),('S07 S08','卡侧ROCm与服务器边界不同','只加八物理模块，不推整机'),('GL18 L16','配置器许可门槛，同系资料缺实装证据','仅见evidence/host_advisor'),('N06 L02','同篇评测','仅一项下界'),('ASUS0 S06','电源、风道与无卡配置证据不匹配','不可估真实安装增量'),('F10','卡最小功率与总量不一致','隔离模型拼和')]])
 print(len(obs),Counter(x['reference_type'] for x in obs))
if __name__=='__main__':build()
