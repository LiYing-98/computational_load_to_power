"""R04. Link by asset and measurement, never by platform name alone."""
from common_rev import *
import numpy as np
import pandas as pd

def get(n):
 return pd.read_csv(P/n,encoding='utf-8-sig')

def put(t,n):
 p=O/n;p.parent.mkdir(exist_ok=True,parents=True)
 t.to_csv(p,index=False,encoding='utf-8-sig',float_format='%.10f',lineterminator='\n')

def weighted_hardware(d,hd):
 """The broad comparison is SERT idle. Protocol H is conditional on declared options."""
 df=pd.DataFrame(d)
 assert df.reference_id.is_unique and hd.reference_id.is_unique
 assert hd.groupby('platform').fold.nunique().max()==1
 assert set(hd.method)=={'Huber'} and set(hd.split)=={'platform'}
 x=hd.merge(df[['reference_id','platform','same_hardware','sert_idle_W','H_by_protocol_W',
                'H_by_rule','class','pd_id','test_inventory_confirmed']],
            on=['reference_id','platform','same_hardware'],validate='1:1')
 assert len(x)==len(hd)==len(df)==969
 protocol=x.H_by_protocol_W.ne('')
 assert protocol.equals(x.H_by_rule.eq('True')) and protocol.equals(x['class'].eq('rack_declared_APA_removed_by_rule'))
 assert set(x.test_inventory_confirmed)=={'unknown'}
 assert np.allclose(x.actual_W.astype(float),x.sert_idle_W.astype(float),rtol=0,atol=1e-7)
 assert np.allclose(x.loc[protocol,'actual_W'].astype(float),x.loc[protocol,'H_by_protocol_W'].astype(float),rtol=0,atol=1e-7)
 x['signed_W']=x.pred_W.astype(float)-x.actual_W.astype(float)
 x['abs_W']=x.signed_W.abs()
 x['relative_pct']=100*x.abs_W/x.actual_W.astype(float)
 assert np.allclose(x.abs_W,x.abs_error_W.astype(float),rtol=0,atol=1e-7)
 assert np.allclose(x.relative_pct,x.APE_pct.astype(float),rtol=0,atol=1e-6)
 m=['abs_W','relative_pct','signed_W']
 k=x.groupby(['platform','same_hardware'])[m].mean().reset_index()
 by_platform=k.groupby('platform')[m].mean().reset_index()
 by_platform['config_rows']=by_platform.platform.map(x.platform.value_counts())
 by_platform['hardware_keys']=by_platform.platform.map(k.platform.value_counts())
 put(by_platform,'results/transfer/sert_platform.csv')
 overall=by_platform[m].mean()
 assert (round(overall.abs_W,2),round(overall.relative_pct,2))==(76.27,30.94)
 return dict(folds=int(hd.fold.nunique()),hardware_keys=len(k),SERT_platform_MAE_W=overall.abs_W,
             SERT_platform_MAPE_pct=overall.relative_pct,SERT_platform_bias_W=overall.signed_W,
             SERT_row_MAE_W=x.abs_W.mean(),SERT_row_MAPE_pct=x.relative_pct.mean(),
             protocol_count=int(protocol.sum()),protocol_ids=int(x.loc[protocol,'pd_id'].nunique()),
             protocol_groups=int(x.loc[protocol,'platform'].nunique()),H_blank=int((~protocol).sum()),
             inspected_inventory=0,transfer=False)

def run():
 refs=rows(K/'inputs/prior.csv')
 for t in refs:assert sha(F/t['path'])==t['sha256']
 def prior(k):return rows(F/refs[k-1]['path'])
 n3=R/'Node/step3';n6=R/'Node/step6/results'
 extra=[n3/'evidence/host_raw/epa.json',n3/'validation/host_L3_platform.csv',n6/'coverage.csv',n6/'handoff_rows.csv']
 cool=R/'Node/step5/cooling'
 extra.extend([n3/'audit/host_revision_flags.csv',cool/'hosts.csv',cool/'windows.csv',cool/'pairs.csv',
               R/'Node/step5/results/step6_interface.csv'])
 table('audit/transfer_inputs.csv',refs+[dict(path=p.relative_to(R).as_posix(),sha256=sha(p),role='本地补充核验，不替代指定输入') for p in extra])
 e=read(extra[0]);db={str(v['pd_id']):v for v in e};assert len(db)==len(e)
 d=prior(4);assert len(set((x['pd_id'],x['configuration']) for x in d))==len(d)
 fields={'processor':'processor_model_name_@','n_cpu':'installed_processors_for_@','n_dimm':'installed_num_dimms_for_@','memory_GB':'installed_memory_for_@_gb','n_ssd':'num_solid_state_drives_ssds_@','n_hdd':'number_rotational_drives_@','n_psu':'num_power_supplies_for_@','psu_redundant':'@_redundant_power_supply','liquid_delivery':'liquid_cooling_capability_enabled_on_shipment','sert_idle_W':'sert_idle_measurement_watts_@'}
 items=[]
 fields.update(psu_rating_W='power_supply_rated_output_@_w',n_redundant='number_of_psu_for_redundancy_@')
 issues={r['reference_id']:r for r in rows(extra[4])}
 for x in d:
  code=x['configuration'];suffix=(code if code=='typical_or_single' else code+'_end_performance')+'_configuration'
  e=db[x['pd_id']];v={k:x[k] for k in ['reference_id','pd_id','configuration','platform','ram_bad','psu_bad','class','test_inventory_confirmed']}
  v.update(H_by_protocol_W=x['H_by_protocol_W'],H_by_rule=x['H_by_rule'],
           sockets_supported=x['sockets_supported'],issue=issues.get(x['reference_id'],{}).get('issue',''))
  for name,pat in fields.items():
   raw=e.get(pat.replace('@',suffix))
   raw='' if raw is None else str(raw).strip()
   val=x[name].strip()
   match=val==raw
   if not match and val and raw:
    try: match=abs(float(raw)-float(val))<1e-7
    except ValueError:match=False
   v[name]=val;v[name+'_status']='absent' if not raw and not val else 'match' if match else 'check'
   if not match:v[name+'_orig']=raw
  items.append(v)
 t=pd.DataFrame(items);put(t,'results/transfer/host_match.csv')
 fields_out=[]
 for k in fields:
  s=t[k+'_status'];fields_out.append(dict(field=k,total=len(t),present=(t[k]!='').sum(),matched=(s=='match').sum(),missing=(s=='absent').sum(),difference=(s=='check').sum(),rule=fields[k]))
 table('results/transfer/field_check.csv',fields_out)
 assert set(issues)<=set(t.reference_id)
 hh=weighted_hardware(d,pd.DataFrame(rows(extra[1])))
 hh.update(controls=len(t),pd_id=t.pd_id.nunique(),platforms=t.platform.nunique(),config=t.configuration.value_counts().to_dict(),class_count=t['class'].value_counts().to_dict(),memory_bad=(t.ram_bad=='True').sum().item(),psu_bad=(t.psu_bad=='True').sum().item(),issue_rows=len(issues),issue_groups=t[t.issue!=''].platform.nunique())
 cpu=t[t.processor.str.contains(r'\bEPYC 9554\b') & (t.n_cpu=='2')]
 put(cpu,'results/transfer/similar_cpu.csv')
 h=pd.DataFrame(prior(2));v=pd.DataFrame(prior(5));stress=prior(6)
 assert set(h.reference_id)==set(v.reference_id) and not h[['can_use_N0','can_derive_B','can_connect_gpu']].eq('True').any().any()
 hh.update(stress=len(stress),stress_validated=sum(x['is_validation']=='True' for x in stress),B_summary=sum(int(i!='') for i in v.B_summary_W),R_summary=sum(int(i!='') for i in v.R_summary_W))
 assert not hh['stress_validated']
 assert all(not r['U_W'] for r in stress)
 assert not v[['can_derive_B','can_connect_gpu','can_use_N0']].eq('True').any().any()
 pp=get('audit/paper_columns.csv')
 z=v[v.reference_id=='N03'].iloc[0];idle=pp[pp.condition=='idle'].iloc[0]
 assert abs(float(z.N_b_W)-idle.source_N_W)<1e-6 and abs(float(z.G_b_W)-float(idle.gpu_values_or_total))<1e-6
 ha=rows(extra[3]);assert len(ha)==18329
 upstream={r['row_id']:r for r in rows(extra[8])}
 assert len(upstream)==len({r['row_id'] for r in ha})==len(ha)
 permissions='can_compute_B can_compute_R can_delta_B can_delta_R can_plan can_use_calibration can_connect_gpu can_validate_node'.split()
 for r in ha:
  original=upstream[r['row_id']]
  assert all(r[k]==original[k]=='False' for k in permissions)
  assert r['permissions_open']=='0' and r['link_verified']=='True' and r['formal']=='False'
  assert all(r[k]==original[k] for k in ['source_id','family_id','host_id','deployment_id','row_type'])
 c=[r for r in rows(extra[2]) if r['stage']=='Step5' and r['object']=='component'];assert len(c)==6
 for x in c:
  req=[r for r in ha if r['row_type']=='demand' and r['use_mode']==x['mode'] and r['component'].startswith(x['route'])]
  applicable=[r for r in req if r['applicable']=='True']
  hits=[r for r in applicable if r['has_numeric']=='True']
  assert len(req)==int(x['total']) and len(applicable)==int(x['applicable'])==824
  assert len(hits)==int(x['hits'])==(6 if x['mode']=='X' else 0) and int(x['formal_allowed'])==0
  x['rechecked_hits']=' '.join(r['row_id'] for r in hits)
 table('results/transfer/eligibility.csv',c)
 w=pd.DataFrame(prior(9));loo=prior(14);assert w.window_id.is_unique and len(w)==10 and len(loo)==30
 assert len({(x['holdout'],x['method']) for x in loo})==30
 assert set(w['reported_windows'])=={'3'} and set(w.individual_window_s)=={'300'}
 assert set(w.host_id)=={'BW'} and set(w.installed_gpus)=={'2'}
 assert set(w.boundary)=={'BMC_IPMI'} and len(w.groupby(['deployment_id','plan_req_s']))==10
 for col in ['N_W','G_W','C_W','B_W','R_W']:w[col]=w[col].astype(float)
 assert (w.B_W==w.N_W-w.G_W).all() and (w.R_W==w.B_W-w.C_W).all() and (w.eligible_B=='False').all() and (w.eligible_R=='False').all()
 folds=[]
 for x in loo:
  i=w[w.window_id==x['holdout']].iloc[0];u=w[w.window_id!=x['holdout']]
  if x['method']!='all_B':u=u[u.deployment_id==i.deployment_id]
  assert set(u.window_id)==set(x['train_keys'].split())
  assert x['deployment']==i.deployment_id and int(x['train_count'])==len(u) and x['formal']=='false'
  assert all(float(x[k])==i[k] for k in ['N_W','G_W','C_W','B_W','R_W'])
  eb,ec,er=[u[k].mean()-i[k] for k in ['B_W','C_W','R_W']]
  assert abs(eb-float(x['eB_W']))<1e-6 and abs(ec+er-eb)<1e-6
  if x['method']=='deployment_CR':assert abs(ec-float(x['eC_W']))<1e-6 and abs(er-float(x['eR_W']))<1e-6
  folds.append(dict(holdout=x['holdout'],method=x['method'],deployment=x['deployment'],donors=len(u),eB_W=eb,eC_arithmetic=ec,eR_arithmetic=er,abs_W=abs(eb),share_pct=100*abs(eb)/i.N_W,cancel_W=abs(ec)+abs(er)-abs(eb),opposite=ec*er<0,donor_ids=' '.join(sorted(u.window_id)),source=i.raw_locator,req_s=i.plan_req_s,model=i.model,active=i.active_gpus,installed=i.installed_gpus))
 f=pd.DataFrame(folds);put(f,'results/transfer/holdouts.csv')
 out=[]
 for (k,group),u in pd.concat([f,f.assign(deployment='both')]).groupby(['method','deployment']):
  out.append(dict(method=k,group=group,n=len(u),MAE=u.abs_W.mean(),bias=u.eB_W.mean(),worst=u.abs_W.max(),mean_share_N_pct=u.share_pct.mean(),opposite=u.opposite.sum(),mean_cancel=u.cancel_W.mean(),C_arithmetic_MAE=u.eC_arithmetic.abs().mean(),R_arithmetic_MAE=u.eR_arithmetic.abs().mean()))
 put(pd.DataFrame(out),'results/transfer/performance.csv')
 a=w.groupby('deployment_id')[['N_W','G_W','C_W','B_W','R_W']].mean()
 put(a.reset_index(),'results/transfer/deployment.csv')
 check_sources(pp,z,h,extra,ha,hh)
 decisions()
 save('results/transfer/hardware.json',hh);print(hh);print(a);print('unmatched',[(r['field'],r['difference'])for r in fields_out if r['difference']])

def check_sources(pp,z,h,extra,ha,hh):
 """Pair repeated publications by host, condition and reported columns. No label transfer."""
 assert pp.shape[0]==23 and not pp.duplicated(['host','condition']).any()
 idle=pp[(pp.family=='VIN')&(pp.condition=='idle')].iloc[0]
 assert z.model==idle.host and z.B_method=='T3' and '1820-02142500023K' in z.url
 assert abs(float(z.C_b_W)-idle.source_C_W)<1e-9
 assert abs(float(z.B_summary_W)-float(z.N_b_W)+float(z.G_b_W))<1e-9
 assert abs(float(z.R_summary_W)-float(z.B_summary_W)+float(z.C_b_W))<1e-9
 repeated=[dict(family='Vinnana',host=idle.host,condition=idle.condition,source='Node3 N03',
                table=idle.report_locator,other_key='N03',N_W=z.N_b_W,G_W=z.G_b_W,C_report_W=z.C_b_W,
                B_table_W=z.B_summary_W,state=z.state,independent_increment=0)]
 hosts={r['host_id']:r for r in rows(extra[5])}
 assert set(hosts)=={'CML','CMA'}
 for key,r in hosts.items():
  [b]=h[h.reference_id==r['step3_reference']].to_dict('records')
  assert b['family']==r['family_id']=='Latif_HGX' and b['cards']==r['installed_gpus']=='8'
  assert b['state']=='reported_idle' and b['N_port']=='IPMI' and not b['G_b_W']
  r['idle_reported_N_W']=b['N_b_W']
 table('results/transfer/latif_hosts.csv',list(hosts.values()))
 layers=rows(extra[6])
 assert len(layers)==len(pp[pp.family=='S02'])==16 and len({(r['host_id'],r['model']) for r in layers})==16
 for r in layers:
  assert r['state']=='training' and r['boundary']=='BMC_IPMI' and r['installed_gpus']=='8'
  assert not r['C_W'] and '2507.16781v1' in r['raw_locator']
  [p]=pp[(pp.host==r['host_id'])&(pp.condition==r['model'])].to_dict('records')
  assert int(r['N_W'])==p['source_N_W'] and int(r['G_W'])==float(p['gpu_values_or_total'])
  assert int(r['B_W'])==int(r['N_W'])-int(r['G_W']) and float(r['duration_s'])==p['nominal_s']
  repeated.append(dict(family='Latif_HGX',host=p['host'],condition=p['condition'],source='Node5 cooling',
                       table=p['report_locator'],other_key=r['window_id'],N_W=r['N_W'],G_W=r['G_W'],
                       C_report_W=None,B_table_W=r['B_W'],state=r['state'],independent_increment=0))
 table('results/transfer/source_links.csv',repeated)
 paired=rows(extra[7])
 cross=[]
 for p in paired:
  lo,hi=[next(v for v in repeated if v['host']==host and v['condition']==p['model']) for host in ['CML','CMA']]
  diff={f'delta{k}':int(hi[k])-int(lo[k]) for k in ('N_W','G_W','B_table_W')}
  assert all(diff[k]==float(p[k.replace('_table','')]) for k in diff)
  cross.append(dict(pair=p['pair_id'],condition=p['model'],training_only=True,**diff))
 assert len(cross)==8
 table('results/transfer/latif_pairs.csv',cross)
 ks=get('audit/kestrel.csv')
 assert len(ks)==46 and (ks.N_count==0).all()
 census=get('audit/component_census.csv')
 assert not census[['NG','NGC','NG_proxy']].any().any()
 # Family-level indexing only. Missing host IDs are not physical links.
 labels=pd.DataFrame(ha)
 labels=labels[(labels.row_type!='demand') & labels.family_id.ne('')]
 groups=[]
 for (fam,source),u in labels.groupby(['family_id','source_id']):
  groups.append(dict(family=fam,source=source,rows=len(u),host_texts=u.host_id[u.host_id!=''].nunique(),
                     missing_id=(u.host_id=='').sum(),states='|'.join(sorted({s for s in u.state if s})),
                     boundaries='|'.join(sorted({s for s in u.boundary if s})),
                     formal=int((u.formal=='True').sum())))
 table('results/transfer/families.csv',groups)
 hh.update(duplicated_means=len(repeated),latif_B_mean_delta_W=sum(x['deltaB_table_W'] for x in cross)/len(cross),
           kestrel_runs_no_N=len(ks),handoff_records=len(ha),permission_checks=len(ha)*8,
           independently_eligible_training_inference_pairs=0)

def decisions():
 """Review matrix per evidence family. Scope is this historical archive only."""
 evidence=[
 ('训练 Vinnana / Node3 N03','Koszczal Table 3','同一报告设备','四卡 RTX 5000','原报空闲重复','整机、卡和 CPU 表值相同，交集未知','same_source','保留硬件与全卡扣减方法','同一空闲记录，不能作为独立推理观察或 S0','source_links.csv'),
 ('训练 Latif / Node5 cooling','Latif_HGX I-II','同两机代号','八卡 HGX H100','训练均值重复','16 行 N、G 和时间逐一相符，缺 C','same_source','只按一次训练资料核算','无新增推理样本或机号','source_links.csv'),
 ('Latif 训练 / Node3 F01 F02','Latif_HGX','原报同机','同族同机型','空闲与训练','空闲缺同步 G、C','state_mismatch','设备和原报空闲说明','N 含全卡与 CPU，不能作剩余基础','latif_hosts.csv'),
 ('Latif CML / CMA','Latif_HGX','异机','同八卡平台，CPU、风扇与冷却不同','同训练任务','IPMI 支路未核，缺 C','confounded','同任务表值差','不同配置且均为训练，不能归因液冷','latif_pairs.csv'),
 ('Node5 BWQ / BWG','Blackwell Table III','同一报告机','实装二卡，分别用二卡和一卡','均为推理，部署不同','原报双封装，IPMI 与共同掩码待核','diagnostic','分部署回顾和抵消核算','没有同域训练端，不能外借值','holdouts.csv'),
 ('Node3 N09 / BWQ','Blackwell','同源报告设备','同型号双卡','持模未证就绪与在线运行','比例折算缺 G、C','state_mismatch','核查驻留定义','持模整机折算不能作 B 或 R','Node/step3/analysis_reference.csv'),
 ('训练 S02 / 推理 S02_v2','Latif_HGX / Blackwell','不同机','八卡 H100 与双卡 Blackwell','训练与推理','同名 IPMI 不证同域，前者无 C','false_key','仅沿用定义','编号相似不能连接','source_links.csv|deployment.csv'),
 ('训练 Kestrel / 推理端','NLR S01 / Node5','未证同机','无完整同配置凭据','执行态定义未对齐','缺独立 N，只有四卡及 CPU 代理','no_label','清单和代理域隔离','不可借推理 B 或包级 R 补缺','Training/step6/audit/kestrel.csv|families.csv'),
 ('训练 Eagle / 推理端','Eagle 295 / 301','未证同机','无完整同配置凭据','业务与独占范围未闭合','iLO 与双卡时基仍待核','diagnostic','共同有效时间算法','双时钟 B* 不转正式 B、R','Training/step6/reports/eagle.md'),
 ('ORFEO 训练线索 / Node5','ORFEO','同名机器线索','未核跨业务实装','缺明确训练事件和业务身份','板级口径与传感器对时不足','unclassified','保留历史线索','无独立训推对照','families.csv|Training/step6/reports/sources.md'),
 ('认证主机 / 实装训练机','EPA / Kestrel','不同记录','CPU 局部相符，卡与辅件未核','SERT 空闲对运行','未核实机全路和装卡差 U','inventory_gap','配置字段与分层验证','主机 H 和 U=0 压力值不入 B 或 R','similar_cpu.csv|field_check.csv'),
 ('同机训练与推理','same_asset','无合格同机对','须有同一资产和装卡证明','要求真实训练和推理事件各自可识别','同一测点与 CPU 域，运行条件可比较','no_pair','仅共用采集和分组方法','同源训练或同机两项推理不能补足另一业务','source_links.csv|families.csv'),
 ('同配置不同机的训练与推理','matched_hardware','无合格机对','须逐项确认 CPU、DIMM、卡、存储、互连、散热','要同态可比','需同域同窗或可追溯等价计量','no_pair','保留留机设计','零合格组，不能填跨机误差','families.csv|eligibility.csv'),
 ('跨平台训练与推理','cross_platform','异机','配置与仪表多项变化','缺可比对照','AC、DC、IPMI 和代理不可替代','no_transfer','计量公式和资格判断','零独立平台留出支持','eligibility.csv|families.csv')]
 names='source_pair origin_key physical_match configuration_match state_match measurement_match status'.split()
 matrix=[dict(dict(zip(names,r[:7],strict=True)),structure_only=True,reuse_allowed=r[7],limits=r[8],
              evidence='|'.join(k if '/' in k else 'results/transfer/'+k for k in r[9].split('|')),
              transferable_W=None,approved=False) for r in evidence]
 table('results/transfer.csv',matrix)
 options=[
 ('shared_running','Y=m(h,s)','同配置、同域和相容运行状态','同机换业务与留机对照均无可复现的额外业务偏差','Blackwell 仅换推理部署，B 相差 53.6 W','保留为待测最简模型'),
 ('shared_base','Y=a(h,s0)+d(h,s,b)','另需独立同域同机基准和业务标识','基准可单独识别，业务修正独立留出有益','F01/F02 空闲 N 无全卡，N09 未证就绪','不可识别'),
 ('separate_running','Y=m(h,s,b)','同域硬件及业务、部署标识','每个业务有足够独立作业和留机支持','Latif 同机换业务可出现大差，现无同步推理对照','分库保留，参数留空')]
 trials=[]
 for target,scope in [('B','共同 NG，已含 CPU'),('R','共同 NGC，完整封装'),('R_proxy','共同 NGC_proxy，同一代理域')]:
  for mode,formula,shared,gate,counter,decision in options:
   trials.append(dict(target=target,scope=scope,strategy=mode,formula=formula,fields=shared,gate=gate,
                      counterexample=counter,decision=decision,qualified_pairs=0,shared_W=None,
                      external_MAE_W=None,approved=False))
 table('results/transfer/strategies.csv',trials)

if __name__=='__main__':run()
