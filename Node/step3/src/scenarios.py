from common3 import *
def build():
 a=read('parameters/whole.csv');tab={x['reference_id']:x for x in a}
 ps=read('inputs/node2/analysis_parameters.csv');calc=[];diag=[]
 for k,t in [('N05','H100 SXM 80GB'),('N06','B200'),('S06','A100 PCIe 40GB'),('F11','A100 PCIe 40GB'),('F12','A100 PCIe 40GB'),('F01','H100 SXM 80GB'),('F02','H100 SXM 80GB')]:
  r=tab[k]
  for p in ps:
   if p['normalized']!=t or p['state']!='S0' or not p['mid_W'] or p['grade']=='C':continue
   assert p['source_family']!=r['family']
   card=float(p['mid_W']);n=int(r['cards']);g=card*n;lim=bool(r['lower_exclusive_W'])
   b=round(float(r['lower_exclusive_W'] or r['N_b_W'])-g,6)
   calc.append(dict(reference_id=k,seed_id=r['seed_id'],method='M4',B_method='T4',state='reported_idle',boundary=r['N_port'],source_id=r['source_id'],target='B_b',parameter_id=p['parameter_id'],donor_source=p['source_id'],donor_family=p['source_family'],donor_state=p['state'],donor_policy=p['policy'],raw_mid_W=p['mid_W'],cards=n,assumed_G_W=round(g,6),N_b_W=r['N_b_W'],N_lower_exclusive_W=r['lower_exclusive_W'],mid_W=''if lim else b,lower_exclusive_W=b if lim else '',grade='D' if lim else'C',value_kind='bound'if lim else'point',planning_W=''if lim else round(b),formula='N−n×g',condition='假定板型、驱动及功率策略相符，全部卡均为供体S0。原报状态未证。供体每高1W差额低'+str(n)+'W。'+p['applicability'],evidence_type='异源假设',can_connect_gpu=False,independent_truth=False,unit='W/node'))
   if k=='S06':
    diag.append(dict(reference_id=k,H_proxy_source='ASUS0 p5',H_proxy_W=180,N_approx_W=r['N_b_W'],G_proxy_id=p['parameter_id'],G_proxy_W=g,observed_U_W='',U0_stress_N_W=180+g,apparent_gap_W=530-180-g,note='同机型双7763与16×32 GB。装卡与否、PSU、风道、背景及测点未统一，U=0仅压力假设，不得归因风扇'))
 for k,per in [('S01',115),('N06',140),('S05',180)]:
  r=tab[k];lo=float(r['lower_exclusive_W'])
  calc.append(dict(reference_id=k,seed_id=r['seed_id'],method='M4',B_method='T4',state='reported_idle',boundary=r['N_port'],source_id=r['source_id'],target='B_b',parameter_id='local_typical_'+k,raw_mid_W=per,cards=8,assumed_G_W=8*per,N_lower_exclusive_W=lo,lower_exclusive_W=lo-8*per,grade='D',value_kind='bound',formula='若每卡恰为g，B>N下界−8g',condition='同篇典型单卡描述，未证明逐卡同窗。S01取通常范围高端115。是假设的约束，不是B实测下界',unit='W/node',evidence_type='外推假设',can_connect_gpu=False,independent_truth=False))
 for x in read('parameters/host_apa_scenarios.csv'):
  calc.append(dict(reference_id='N10',seed_id='GL25',parameter_id=x['APA_reference_id'],source_id=x['source_id'],method='M3',state='option_only',boundary='SERT_system',target='N_b',grade='C',mid_W=x['conditional_W'],value_kind='scenario',unit='W/node',condition=x['assumption'],formula='H+APA',can_connect_gpu=False,evidence_type='选件假设',independent_truth=False))
 for x in read('evidence/field/model_only.csv'):
  calc.append(dict(reference_id=x['reference_id'],parameter_id='model_only',source_id=x['source_id'],method='M4',B_method='T4',state=x['state'],boundary='model',target='B_b',grade='D',model_only_N_W=x['N_b_W'],model_only_G_W=x['G_b_W'],model_only_B_W=round(float(x['N_b_W'])-float(x['G_b_W']),6),value_kind='model_only',unit='W/node',condition=x['limitations'],formula='N(model)−G(model)',can_connect_gpu=False,evidence_type='隔离模型',independent_truth=False))
 out('parameters/estimates.csv',calc);out('validation/installation.csv',diag)
 out('validation/one_sided.csv',[dict(reference_id=r['reference_id'],bound_W=r['lower_exclusive_W'],test_W=v,violation=v<=float(r['lower_exclusive_W']),shortfall_W=max(float(r['lower_exclusive_W'])-v,0),decision='违反严格界' if v<=float(r['lower_exclusive_W'])else'不违反但不能证实',method='人工预算筛查，非预测误差')for r in a if r['lower_exclusive_W'] for v in (2000,2500,2900,3000,3500)])
 q=read('parameters/non_gpu.csv')
 comp=[]
 for key,ids,what in [('节点差','N01 N02','同表节点，不独立'),('同平台另试验','F07','观测区间单列'),('冷却关联','F01 F02','同时换CPU，IPMI；两机同研究'),('仪表对照','N04','同机两算法，非独立设备'),('任务分配','F09 F13','同一配置同表两列，分配4/8，不足以证明同机切换'),('评测对照','S09 S11 Z01','不同实装 同站PDU'),('汇总差额','F03 F04 F14 Z05 N03','不同测点，逐个报告')]:
  for col in ('N_b_W','B_summary_W','C_b_W','R_summary_W','DRAM_W','after_DRAM_summary_W'):
   byid={r['reference_id']:r for r in q}
   L=[[float(byid[i][col])for i in ids.split()if byid[i][col]]]
   if key=='汇总差额':L=[[x]for x in L[0]]
   if key=='仪表对照'and col=='B_summary_W':L[0].append(float(next(r['alternative_B_W']for r in read('audit/history_recalc.csv') if r['reference_id']=='N04')))
   if key=='同平台另试验'and col=='N_b_W':comp.append(dict(subject=key,IDs=ids,column=col,min_W=tab['F07']['low_W'],max_W=tab['F07']['high_W'],note=what))
   for v in L:
    if v:
     names=ids if key!='汇总差额'else next(i for i in ids.split()if byid[i][col]and float(byid[i][col])==v[0])
     comp.append(dict(subject=key,IDs=names,column=col,n_summary=len(v),distinct_hardware=1 if key in ('仪表对照','任务分配')else len(v),mean_W=round(st.mean(v),6),median_W=st.median(v),min_W=min(v),max_W=max(v),absolute_gap_W=round(max(v)-min(v),6)if len(v)>1 else '',note=what))
 out('validation/comparisons.csv',comp)
 impact=[]
 for k in ('N05','N06','S11','F01','F02','F11','N09'):
  r=tab[k]
  for u in (100,1000):
   for h in (4380,8760):
    impact.append(dict(reference_id=k,scope=r['N_port'],on=u,hours=h,unit_hours=u*h,basis=r['evidence_type'],subtotal_kW=round(float(r['N_b_W'])*u/1000,6)if r['N_b_W']else'',subtotal_MWh=round(float(r['N_b_W'])*u*h/1e6,6)if r['N_b_W']else'',lower_exclusive_kW=float(r['lower_exclusive_W'])*u/1000 if r['lower_exclusive_W']else'',lower_exclusive_MWh=float(r['lower_exclusive_W'])*u*h/1e6 if r['lower_exclusive_W']else'',directional_bias_W=100,delta_kW=u*.1,delta_MWh=u*h/10000,assumption='同型全开机，维持原态，无PUE'))
 out('results/scale.csv',impact)
 mixed=[]
 for k,u,h in [('S11',60,8760),('S09',40,4380),('GL11',20,8760)]:
  power=tab.get(k,{}).get('N_b_W')
  mixed.append(dict(reference_id=k,units=u,hours=h,unit_hours=u*h,installed_cards=8*u,covered=bool(power),subtotal_kW=float(power)*u/1000 if power else'',subtotal_MWh=float(power)*u*h/1e6 if power else'',condition='假定同配置复用两项PDU结果，未覆盖不得入总量'))
 out('results/mixed.csv',mixed)
if __name__=='__main__':build()
