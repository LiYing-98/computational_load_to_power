from evidence4 import *
def sheet(k):return read('evidence/'+k+'.csv')
H={x['host_id']:x for x in sheet('hosts')};W={x['window_id']:x for x in sheet('windows')};P=sheet('pairs')
def link():
 from approval4 import load_register
 review=load_register(R)
 def fields(z,keys):return {k:z.get(k,'') for k in keys.split()}
 deps='source_id host_id deployment_id mode model precision engine tp gpu_active instances policy session_id task added_processes'.split()
 out('evidence/deployments.csv',[dict(zip(deps,k),windows=len(a),proof='仅按明示条件分层，缺值不保证相同',first_window=a[0]['window_id'])for k,a in groups(W.values(),*deps).items()])
 paths=[];states=[]
 common=dict(eligible_node=False,eligible_residual=False,eligible_cpu=False,can_dC01=False,can_dC12=False,can_dC02=False,can_dC22=False,node_gap='未同时取得同机同状态、全卡基准与独立剩余项变化',R_gap='缺同窗同权全机、全卡和可信全封装',unit='',pair_grade='E')
 for r,x in ref.items():
  s='H'+r if x['C_b_W']else'';v=aud[r]
  a=dict(common,row_type='upstream',row_id='U_'+r,reference_id=r,cpu_record_id=s,window_ids=s,source_id=s or 'Node3/'+x['source_id'],source_url=x['url'],host_id=s,platform=x['model'],physical_config=x['physical_config'],cpu_model=v['cpu'],sockets=v['count'],to_state=x['state'],value_type='历史原报/条件值，非准入',reported_W=x['C_b_W']if r!='F03'else'',estimated_W=x['C_b_W']if r=='F03'else'',statistic=x['statistic'],state_quality='原报有限',meter_class='其他已知边界'if s else'不可用',reason=(W[s]['reason']if s else'无该参考态可信封装'),next_field=x['next_field'],N_origin=x['direct_measured'],upstream_N_W=x['N_b_W'],upstream_G_W=x['G_b_W'],N_b_W=x['N_b_W']if x['direct_measured']=='yes'else'',G_b_W=x['G_b_W']if x['direct_measured']=='yes'else'',N_est_W=x['N_b_W']if x['direct_measured']=='no'else x['model_only_N_W'],G_est_W=x['model_only_G_W'],**fields(x,'N_port G_port CPU_port CPU_scope DRAM_scope B_b_W R_b_W'))
  a['unit']='W/台' if x['scope']=='one_server' else ('W/'+x['unit'] if x['unit'] and x['scope'] else '')
  paths.append(a)
 def obs(b,a=None,p=None):
  h=H.get(b['host_id'],{});p=p or {};id=b['window_id']
  z=dict(common,**fields(b,'source_id host_id deployment_id meter_class CPU_port CPU_scope DRAM_scope state_quality policy'),**fields(h,'platform cpu_model gpu_model gpu_installed'),sockets=h.get('sockets_installed',''),physical_config=h.get('host_evidence_id',''),row_id='P_'+p['pair_id']if a else'W_'+id,row_type='candidate_pair'if a else'observation',cpu_record_id=id,window_ids=a['window_id']+' '+id if a else id,to_state=b['state'],statistic=b['stat'],duration_s=b['duration_s'],effective_s=b['covered_s'],value_type=b['status'],source_window=id,CPU_after_W=b['CPU_mean_W'],raw_unit=b['raw_unit'],raw_value=b['cpu_raw_value'],reason=b['reason']or'仅原机汇总，策略未知，禁外推',next_field='同机逐封装、后台、就绪和请求日志',host_scope=h.get('host_id_quality','无可用主机键'),other_limit=b['state_proof'],mode=b['mode'],rate_after=b['plan_rate_req_s'],baseline_relation=b['reference_id'])
  if b['source_id']=='Kpaper':z.update(platform='Kestrel 平台原报',cpu_model='EPYC 9554 平台参考')
  def typed(u):
   raw=u['cpu_raw_value']if u['raw_unit'] in ('W','W/颗')else''
   est=u.get('cpu_est_W')or(raw if u['status']=='approximate'or '估读'in u['stat']or u['source_id']=='I9686'else'')
   proxy=u['cpu_proxy_W']
   return raw if not est and not proxy and u['status']!='invalid'else'',est,proxy
  y,e,v=typed(b)
  if a:
   z.update(fields(p,'pair_id pair_grade pair_kind baseline_id dependency_group valid_controls proxy_delta_W reported_delta_W estimated_delta_W can_dC01 can_dC12 can_dC02 can_dC22 dC01_W dC12_W dC02_W dC22_W'))
   z.update(from_state=a['state'],rate_before=a['plan_rate_req_s'],from_deployment_id=a['deployment_id'],stat_before=a['stat'],duration_before_s=a['duration_s'],CPU_before_W=a['CPU_mean_W'],value_type='对照，差值按专列分层',reason=p['reason'],state_quality=p['state_quality'],proxy_after_W=v,estimated_after_W=e,reported_after_W=y)
   z['reported_before_W'],z['estimated_before_W'],z['proxy_before_W']=typed(a)
   for k in ('reported','estimated','proxy'):z[k+'_W']=z[k+'_delta_W']
  else:z.update(reported_W=y,estimated_W=e,proxy_W=v)
  z.update(unit=p['unit'] if a else b['display_unit'],meter_scope_key=b['meter_scope_key'],from_unit=p.get('from_unit',''),to_unit=b['display_unit'],boundary_gap=p.get('boundary_gap',''))
  if a and p['boundary_gap']:
   z.update(reason=p['reason'],eligible_cpu=False)
  if b['source_id']=='Kpaper'and b['state']=='reported_idle':
   z.update(scenario_W=128.2,scenario_unit='W/台',scenario_condition='2×64.1，跨机参照，严禁当作运行窗基线')
  review.apply(z)
  return z
 for w in W.values():
  a=obs(w);states.append(a)
  if not w['reference_id']:paths.append(a)
 for p in P:paths.append(obs(W[p['to_window_id']],W[p['from_window_id']],p))
 out('results/step5_interface.csv',paths,header('step5_interface'))
 out('parameters/states.csv',states)
 out('parameters/approved.csv',[r for r in states if r['eligible_cpu']],list(states[0]))
 out('parameters/contrasts.csv',[r for r in paths if r['row_type']=='candidate_pair'])
 assert len({x['row_id'] for x in paths})==len(paths)
 print('interface',len(paths),Counter(x['row_type']for x in paths))
def coverage():
 from approval4 import load_register,DELTAS,OUTCOMES
 review=load_register(R)
 out('revision/b1_outcomes.csv',review.outcomes,OUTCOMES)
 I={r['target_id'][:4]:r for r in read('idle/target_map.csv')}
 rows=[]
 gq={r['target_id']:r['search_id'] for r in sheet('search')if r['search_id'].startswith('W_seed')}
 for t in targets:
  d=t['target_id'][:4];a=t['target'];n=int(d[1:]);ok=t['applicability']=='server'
  need=dict(C0='无业务无驻留、逐包稳定窗与策略',C1='预热就绪、零到达、积压与未完成均零',C2='明确部署、实装与逐路同步原值',dC01='同机S0及就绪窗',dC12='同部署就绪窗及运行窗',dC02='同机无服务及运行窗',dC22='同部署同策略运行两档及控制条件')[a]
  search=(gq.get(d,'')+' '+I[d]['search_ids']).strip();evid='';limit=''
  if n in (67,68):search+=' R_S02';evid='S02'if a in ('C2','dC22')else'';limit='双路原报均值，后台未逐档核实；持模整机比不代表CPU'
  if n in (90,91,92,97,98,102,103,104):search+=' R_S09';evid='KNLR312v2'if a in ('C2','dC22','dC12')else'Kpaper'if a=='C0'else'';limit='平台参照或双域代理，不保证配置，采集与服务事件不全'
  if n in (93,94):search+=' '+('R_S03'if n==93 else'R_S01');evid=('ML'if n==93 else'TP')if a=='C2'else'';limit='主机与域映射不明'
  if n in (95,96,100,101):search+=' W_h100_0 W_dom_0';limit='仅给卡型无法锁定主机和CPU策略'
  if n in (63,64)or 'F03'in t['reference_id'].split():
   if a=='C0':evid=' '.join('H'+x for x in t['reference_id'].split() if x in ('N01','N02','N03','F03'));limit='原报空闲，缺服务和边界证明'
  hits=review.hits(t) if ok else []
  if hits:evid=' '.join(hits)
  rows.append(dict(t,group_id=d,applicable=ok,formal_available=bool(hits),evidence_hint=evid if ok else'',search_ids=search.strip(),gap='' if hits else ('；'.join(filter(None,[limit,need]))if ok else t['reason']),lookup='指定规划目标获准' if hits else '拒用'if ok else'分列'))
 out('parameters/coverage.csv',rows)
 out('parameters/coverage_counts.csv',[dict(target=k[0],directions=len(g),applicable=sum(r['applicable']for r in g),clues=sum(bool(r['evidence_hint']) for r in g),admitted=sum(r['formal_available']for r in g),excluded=sum(not r['applicable']for r in g))for k,g in groups(rows,'target').items()])
 ext=[]
 for h,r in H.items():
  ww=[x for x in W.values()if x['host_id']==h];pp=[x for x in P if x['host_id']==h]
  z=r['source_id'];rnd=0 if z.startswith('H')or z in ('KNLR312v2','S02')else 1 if z in ('I7313','J1','J2','J3')else 3 if z=='OP'else 2
  matched=[p for p in pp if p['pair_id'] in review.grants['delta']]
  # Independent three-state evidence must be joined on the very same ready window.
  ready={p['to_window_id'] for p in matched if review.grants['delta'][p['pair_id']]['target']=='dC01'}
  running={p['from_window_id'] for p in matched if review.grants['delta'][p['pair_id']]['target']=='dC12'}
  ext.append(dict(host_id=h,source_id=z,round=rnd,cpu=r['cpu_model'],platform=r['platform'],group_evidence=r['host_id_quality'],windows=len(ww),states=' | '.join(sorted({x['state'] for x in ww})),candidate_contrasts=len(pp),strict_C0=sum(x['state']=='S0' and x['window_id']in review.grants['original'] for x in ww),formal_pairs=len(matched),independent_LLM_all_states=bool(ready & running)))
 out('audit/identities.csv',ext)
 out('scope/extension.csv',[x for x in ext if x['round']])
 out('audit/rounds.csv',[dict(round=k,groups=sum(r['round']==k for r in ext),searches=sum(r['round']==str(k)for r in sheet('search')),strict_C0=sum(r['strict_C0']for r in ext if r['round']==k),within_group_contrasts=sum(r['candidate_contrasts']for r in ext if r['round']==k),verified_new_LLM_pairs=sum(r['formal_pairs']for r in ext if r['round']==k),note='按来源首次进入本轮的归属，非精确发现时刻；组包含单芯片、实验簇，非独立样本。0为历史材料与其新复算')for k in range(4)])
 rows=[]
 for (s,k,h,unit),g in groups(P,'source_id','pair_kind','host_id','unit').items():
  for f in ('proxy_delta_W','reported_delta_W','estimated_delta_W','scenario_delta_W',*(d+'_W' for d in DELTAS)):
   formal=f.startswith('dC')
   if formal:
    members=[x for x in g if review.grants['delta'].get(x['pair_id'],{}).get('target')==f[:-2]]
    v=[float(review.grants['delta'][a['pair_id']]['power_W']) for a in members]
   else:
    members=g
    v=[float(a[f])for a in g if a[f]]
   if not v:continue
   rows.append(dict(source=s,host=h,contrast=k,column=f,unit=unit,deployments=len({W[x['to_window_id']]['deployment_id']for x in members} - {''}),n=len(v),reference_windows=len(set(x['baseline_id']for x in members)),dependency_groups=len(set(x['dependency_group']for x in members)),mean=st.mean(v),median=st.median(v),p10=pct(v,.1),p90=pct(v,.9),minimum=min(v),maximum=max(v),negative=sum(q<0 for q in v),zero=sum(q==0 for q in v),formal=len(v) if formal else 0))
 out('parameters/pair_summary.csv',rows)
def validate():
 pr=join('predictions')+read('validation/extra_predictions.csv')
 assert len({x['prediction_id']for x in pr})==len(pr)
 out('validation/predictions.csv',pr,header('predictions'))
 print('predictions',len(pr),sum(yes(x['available'])for x in pr))
 r=[]
 for (ev,t,m),g in groups(pr,'evaluation_id','target','model_id').items():
  v=[x for x in g if yes(x['available'])];e=[float(x['error_W']) for x in v];abs_e=list(map(abs,e))
  row=dict(evaluation=ev,target=t,model=m,cases=len(g),predicted=len(v),coverage=len(v)/len(g),distinct_known_hosts=len({x['host_id']for x in v}-{ '','MLunknown'}))
  if e:
   assert all(abs(float(x['prediction_W'])-float(x['truth_W'])-float(x['error_W']))<.00001 for x in v)
   row.update(MAE_W=st.mean(abs_e),bias_W=st.mean(e),P90_W=pct(abs_e,.9),max_abs_W=max(abs_e),worst=v[abs_e.index(max(abs_e))]['prediction_id'])
   if row['distinct_known_hosts']:
    row['host_equal_MAE_W']=st.mean(st.mean(abs(float(x['error_W'])) for x in b)for b in groups(v,'host_id').values())
  r.append(row)
 out('validation/summary.csv',r)
if __name__=='__main__':link();coverage();validate()
