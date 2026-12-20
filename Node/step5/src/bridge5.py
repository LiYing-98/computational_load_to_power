from common5 import *
from ledger5 import scale,account
def scales():
 a=[];b=[];cases=[]
 def emit(group,meaning,inputs,link='',alt='',note='仅比例情景，无迁移及可兑现承诺'):
  z=scale(inputs);assert z['accepted']
  a.append(dict(group=group,quantity=meaning,reference=link,alternative=alt,**inputs,**z,scope=note))
 bw=read('evidence/bw_windows.csv');p=read('evidence/bw_pairs.csv')
 for x in bw:
  n,g,c,bb,r=[float(x[k+'_W'])for k in 'NGCBR']
  assert n==account(dict(Gt=g,Bt=bb))['Nt']==account(dict(Gt=g,Ct=c,Rt=r))['Nt']
  for count in [100,1000]:
   for y in 'NBR':
    emit('端点等比例',y,dict(nodes=count,power_each=float(x[y+'_W']),hours=1),x['window_id'],x['window_id'])
 for x in p:
  for count in (100,1000):
   for k in 'NGCBR':
    v=float(x['delta'+k+'_W'])
    emit('升档端点差','d'+k,dict(nodes=count,bias_W=v,hours=.25),x['pair_id'])
    emit('回降削减对照','cut'+k,dict(nodes=count,bias_W=v,hours=.25),x['pair_id'],note='由高请求档倒算至低请求档，负值为增耗，不代表实测过程')
  for e in [-10,0,10]:
   err=-float(x['deltaB_W']);b.append(dict(case='dB=0',key=x['pair_id'],eG=e,eB=err,eN=e+err,measured_dN=x['deltaN_W'],can_validate_node=False))
 for count in [100,1000]:
  for e in [10,-10]:emit('共享偏差','eN',dict(nodes=count,hours=8760,bias_W=e))
  for x,y in [(10,10),(10,-10),(-10,10)]:emit('削减偏差','eCut',dict(nodes=count,hours=8760,before_bias_W=x,after_bias_W=y))
 for r in read('parameters/rack.csv'):emit('A3二选一','N',dict(racks=2,hours=1,power_W_per_rack=float(r['N_b_W'])),r['reference_id'],'A3')
 for k,n,m in [('BWG',600,450),('BWQ',400,200)]:
  x=next(x for x in bw if x['deployment_id']==k and x['plan_req_s']=='8')
  for y in 'NGBR':
   emit('混合部分开机',y,dict(fleet=n,active_nodes=m,hours=8,power_each=float(x[y+'_W'])),x['window_id'])
 for y in 'NGBR':
  rows=[x for x in a if x['group']=='混合部分开机'and x['quantity']==y]
  cases.append(dict(group='1000台中650台开机',component=y,refs='|'.join(x['reference']for x in rows),active=650,kW=sum(x['power_kW']for x in rows),MWh_8h=sum(x['energy_MWh']for x in rows),note='仅开机部分，未开机部分另计'))
 for m in [1,2,4]:
  emit('同机共享给定基载','B_shared',dict(nodes=100,shared_B_W=500,services_each=m,hours=1),'illustrative','shared',note='假设已知每台共享基载500 W，每台计一次，动态量拒答')
 for r in read('validation/bw_predictions.csv'):
  if r['regime']=='level':
   for eg in [-50,0,50]:
    b.append(dict(case='absolute',key=r['prediction_id'],eG=eg,eB=float(r['error_W']),eN=eg+float(r['error_W']),can_validate_node=False))
 out('results/scale.csv',a);out('results/mixed.csv',cases);out('validation/gpu_error.csv',b)
 files=['step8/README.md','step8/02_feature_engineering/feature_contract.json','step8_exp_1_2/reports/prediction_api.md','step8_exp_1_2/reproducibility/acceptance.json']
 out('audit/gpu_contract.csv',[dict(path=f,sha256=sha(REPO/f),scope='GPU稳态总W' if f.startswith('step8/')else'配对k，需绝对锚点与一致的并发/吞吐定义',qualification='未找到独立全路整机、全卡完整映射、时间一致、训练隔离且具备事前输入的组合。未调用预测或重训。') for f in files])
def interface():
 data=[];wins={r['window_id']:r for r in read('evidence/windows.csv')};pairs={r['pair_id']:r for r in read('evidence/pairs.csv')};reqs={r['target_id']:r for r in read('scope/targets_v1.csv')}
 flags='can_compute_B can_compute_R can_delta_B can_delta_R can_plan can_use_calibration can_connect_gpu can_validate_node'.split()
 def add(i,typ,v,kind,comp,**opts):
  row={k:v.get(k,'')for k in ('source_id','family_id','host_id','deployment_id','state','from_state','to_state','boundary','installed_gpus','active_gpus','statistic','start_utc','end_utc','duration_s','plan_req_s','model','from_rate','to_rate','from_window','to_window','session_id','run_id','block_id')}
  row.update(row_id=i,row_type=typ,value_type=kind,component=comp,unit='W/台',use_mode='X',count_unit='node',cpu_scope=v.get('C_scope')or'见来源域，未准入',dram_scope=v.get('dram_scope')or'留在剩余项，勿另加',gpu_scope=v.get('G_scope')or'按来源，物理全卡待核',reason=v.get('exclusion')or v.get('reason'),next_measurement='1 同步全路N、全卡G与事件；2 双封装C和映射；3 重复、换机',**dict.fromkeys(flags,False))
  row.update(opts);data.append(row)
 for r in read('parameters/base.csv'):
  k=r['reference_id'];is_est=yes(r['estimate']);v=r['N_b_W']
  add('ref_'+k,'reference',r,'scenario'if is_est else'reported_N'if v else'missing_or_limit','N',upstream_refs=k,record_keys=k,family_id=r['family'],count_unit=r['unit'],unit={'node':'W/台','rack':'W/柜','node_equivalent':'W/等效台'}[r['unit']],installed_gpus=r['cards'],method=r['reference_kind'],boundary=r['N_port'],measured_W=''if is_est else v,scenario_W=v if is_est else'',lower_exclusive_W=r['lower_exclusive_W'],dependencies='parameters/base.csv',alternative_group='A3'if r['unit']=='rack'else k,reason=r['reason'])
  if r['scenario_B_W']:add('model_'+k,'reference',r,'scenario','B',scenario_W=r['scenario_B_W'],dependencies=k,formula='component model only',alternative_group=k)
 for i,x in wins.items():
  group=x['source_id'];grade=x['evidence_grade'];details='evidence/windows.csv#'+i
  unit='W/等效台' if i=='L5-F14'else'W/柜内测点组'if group=='T5UTIL' else'W/计量口径'if group.startswith('CT-')else'W/台'
  bw=group=='S02';op=group=='O5P';oo=group=='O5N'
  opts=dict(record_keys=i,unit=unit,count_unit='node_equivalent' if i=='L5-F14'else'meter_group'if group.startswith('CT-')or group=='T5UTIL'else'node',method=grade,alternative_group=i,dependencies=details,can_compute_B=yes(x['eligible_B']),can_compute_R=yes(x['eligible_R']),duration_s=x['duration_s']or x.get('nominal_total_s'),boundary=x.get('boundary')or grade)
  if oo:opts['source_id']='O5N'
  vals=[]
  for k in 'BR':
   w=x.get(k+'_W')or x.get(k+'_proxy_W')or x.get('B_NG_W'if k=='B'else'R_NGC_W')
   if w:
    mask=x['mask_NG'if k=='B'else'mask_NGC']or x.get('mask_id')or x.get('joined_mask')
    status='reported_difference'if bw else'inverted_estimate'if op else'telemetry_X'if oo else'table_arithmetic'if group.startswith('L5-')else'proxy'
    vals.append(k);valid=x['valid_NG_s'if k=='B'else'valid_NGC_s'] or x.get('observed_s')
    add('x_'+i+'_'+k,'window',x,status,k,**opts,derived_W=w,validity_mask=mask,valid_s=valid,formula=('3.6*T*'if op else'')+('(N-G)'if k=='B'else'(N-G-C)'),lower_W=x.get(k+'_lo_W')or x.get(k+'_lo'),upper_W=x.get(k+'_hi_W')or x.get(k+'_hi'),B_on_NGC_W=x['B_NGC_W']if k=='R'else'',eligible_X_95=(float(valid)>=.95*float(x['duration_s']))if oo else x.get('passed95'))
  if not vals:add('x_'+i,'incomplete',x,'arithmetic_only'if x.get('B_arithmetic_W')else'missing','B R',**opts,validity_mask=x.get('mask_X'))
 for i,x in pairs.items():
  for k in 'BR':
   w=x['delta'+k+'_W']or x.get('delta'+k+'_proxy_W')
   if not w:continue
   add('dx_'+i+'_'+k,'contrast',x,'reported_endpoint'if x['source_id']=='S02'else 'conditional_endpoint','d'+k,baseline_id=x['from_window'],record_keys=i,validity_mask=x['validity_mask'],signed_delta_W=w,cut_W=-float(w)if x['contrast']=='22'else None,formula='after-before',dependencies='evidence/pairs.csv#'+i,alternative_group=i,method=x['contrast'],eligible_X_95=x.get('passed95'))
 for r in read('history/tpb_conditional_X.csv'):
  for k in 'BR':
   i=r['run_id'];add('tp_'+i+k,'proxy',r,'proxy',k,source_id='S01',family_id='TokenPowerBench',record_keys=i,dependencies='history/tpb_conditional_X.csv',derived_W=r['signed_X_W'if k=='B'else 'X_minus_package_proxy_W'],boundary='IPMI candidate',state='offline',formula='candidate IPMI − visible GPU'+(' − package proxy'if k=='R'else''),alternative_group=i,reason=r['measurement'])
 for r in read('validation/all_targets.csv'):
  i=r['target_id'];v=reqs[i];ok=yes(r['formal'])
  add('req_'+i,'demand',v,'approved'if ok else'reference_link'if r['keys']else'missing'if yes(r['applicable'])else'not_applicable',r['quantity'],target_id=i,source_id=r['source_id'],use_mode=r['mode'],upstream_refs=v['step3_refs'],count_unit=v['unit'],unit='W/柜'if v['unit']=='rack'else'W/等效台'if v['unit']=='node_equivalent'else'W/台',record_keys=r['keys'],state=v['to_state'],predicted_W=r['predicted_W'],reason=r['reason'],dependencies='validation/all_targets.csv#'+i,alternative_group=v['group_id']+'_'+r['mode']+'_'+v['quantity'][1:],can_plan=yes(r['transfer']),can_use_calibration=ok and r['mode']=='K',plan_req_s=v['planned_level'])
 assert len(set(r['row_id']for r in data))==len(data)
 out('results/step6_interface.csv',data,header('step6_interface'))
 names='行键 行类别 预登记需求键 来源键 来源族 历史键 原窗或配对键 主机键 部署键 状态 起态 末态 共用基准 时间掩码 计量边界 计数单位 实装卡数 参与卡数 封装范围 内存归属 统计量 算法或口径 信息模式 证据类别 分项 单位 独立原报W 推导或代理W 预测W 情景W 下界W 上界W 基准W 有符号变化W 反向削减对照W 公式 依赖 互斥组 卡域 冻结GPU版本 标定键 正式可算B 正式可算R 正式差B 正式差R 可规划 可标定 可接GPU 可验独立节点 限制 补测顺序'.split()
 assert len(names)==len(header('step6_interface'))
 title=dict(zip(header('step6_interface'),names));title.update(start_utc='UTC起点',end_utc='UTC右开端',duration_s='名义时长或原报总秒',session_id='会话',run_id='运行',block_id='同父块',plan_req_s='计划率或起末档',model='模型',from_rate='起始率',to_rate='终点率',from_window='起点窗',to_window='终点窗',lower_exclusive_W='严格大于原报下界',valid_s='交集有效秒',B_on_NGC_W='三路重算B',eligible_X_95='95%时长筛选，仅X')
 keys=list(read('results/step6_interface.csv')[0])
 out('results/field_dictionary.csv',[dict(field=k,definition=title[k],type='bool'if k.startswith(('can_','eligible_'))else'numeric'if k.endswith(('_W','_s'))and k!='plan_req_s'else'text',blank='未知、不适用或无授权；不得补零',rule='正式资格，缺一拒用'if k in flags else'与相同record_keys和dependencies回连，互斥行不可累加')for k in keys])
 print('interface',len(data),len(keys))
if __name__=='__main__':scales();interface()
