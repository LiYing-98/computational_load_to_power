"""Hypothetical planning arithmetic and, separately, published two-rate deltas.
No input metadata here can promote a source or enter fitted power parameters."""
from common4 import *
from ledger4 import scale,shared,account,gpu_total,math_close
def output(k,rows):
 out('results/scenarios_'+k+'.csv',rows)
def dimensions():
 rows=[]
 for n in (100,1000):
  for e in (5,10,20,50):
   h=8760;r=scale(dict(nodes=n,bias_W=e,hours=h))
   rows.append(dict(nodes=n,error_per_node_W=e,hours=h,kW=r['bias_kW'],MWh=r['bias_MWh'],node_hours=n*h,
                    value_type='共同正偏差假设',equal_bias_cut_error_kW=0,
                    before_only_cut_error_kW=r['bias_kW'],opposite_cut_error_kW=2*r['bias_kW']))
 assert rows[5]['MWh']==87.6 and rows[5]['kW']==10
 output('scale',rows)
def published():
 a=read('audit/blackwell.csv')
 obs=[];sc=[];holdout=[]
 for (model,),z in groups(a,'model').items():
  by={int(x['req_s']):x for x in z}
  for u,v in [(4,8),(8,4)]:
   x,y=by[u],by[v]
   assert x['scope_id']==y['scope_id'] and x['deployment']==y['deployment']
   for t in x,y:
    assert yes(t['all_cards_scope_supported'])and yes(t['cpu_scope_supported'])
    assert int(t['gpu_installed'])==2 and int(float(t['reported_windows']))==3 and int(float(t['window_s']))==300
   p=dict(value_type='同表汇总之差',source=x['citation'],study=x['source_id'],same_evidence_group=model,
          host=x['scope_id'],model=model,deployment=x['deployment'],gpu_installed=x['gpu_installed'],
          gpu_active=x['model_gpu_count'],from_summary=x['summary_id'],to_summary=y['summary_id'],
          rate_before=u,rate_after=v,unit='W/台',stat='各档三窗均值，单窗300s，反向只调换算术方向')
   for c in ('N','C','G'):
    f,t=[int(row[c+'_W'])for row in (x,y)]
    p.update({c+'_before_W':f,c+'_after_W':t,'d'+c+'_W':t-f,'cut_'+c+'_W':f-t})
   dr=p['dN_W']-p['dG_W']-p['dC_W']
   assert dr==int(y['R_GC_W'])-int(x['R_GC_W'])
   p.update(dR_backsolve_W=dr,independent_R=False,independent_prediction=False,
            reported_parts_minus_N_delta_W=int(y['rounded_component_sum_minus_system_W'])-int(x['rounded_component_sum_minus_system_W']))
   obs.append(p)
   # Independently recompute the common adjacent fold. CPU uses no information
   # from held-out means. The optional node diagnostic uses observed GPU deltas.
   if u==4:
    levels=(1,2,16)
    train=[(math.log2(l),float(by[l]['C_W']))for l in levels]
    mx=st.mean(k for k,yc in train);my=st.mean(yc for k,yc in train)
    slope=sum((k-mx)*(yc-my)for k,yc in train)/sum((k-mx)**2 for k,yc in train)
    for method,dc in [('M2',0),('M3',slope)]:
     xdiag=p['dG_W']+dc
     holdout.append(dict(model=model,mode='K for CPU / X for node',method=method,train_rates='1 2 16',held_out='4 8',
       train_keys=' '.join(by[l]['summary_id']for l in levels),test_keys=x['summary_id']+' '+y['summary_id'],
       dC22_pred_W=dc,dC22_reported_W=p['dC_W'],dC22_error_W=dc-p['dC_W'],
       assumed_dR_W=0,observed_dG_W=p['dG_W'],dN_diag_W=xdiag,dN_reported_W=p['dN_W'],
       cut8to4_error_W=xdiag-p['dN_W'],note='倒序端点削减误差，只诊断，非独立整机预报'))
   for n in (1,100,1000):
    for key,frozen in [('G',p['dG_W']),('G+C',p['dG_W']+p['dC_W'])]:
     err=frozen-p['dN_W']
     sc.append(dict(model=model,rate_before=u,rate_after=v,nodes=n,method=key,
         value_type='复制原表档差的诊断假设',dN_reference_kW=p['dN_W']*n/1000,
         dN_approx_kW=frozen*n/1000,dN_error_kW=err*n/1000,cut_reference_kW=-p['dN_W']*n/1000,
         cut_error_kW=-err*n/1000,dCPU_ignored_error_kW=(-p['dC_W']*n/1000 if key=='G'else 0),
         hours_after_change=1,energy_change_error_MWh=err*n/1e6))
 assert len(obs)==4
 for i in [0,2]:
  for k in 'dC_W dG_W dN_W dR_backsolve_W'.split():assert obs[i][k]==-obs[i+1][k]
 assert sorted((r['dN_W'],r['dC_W'],r['dG_W'],r['dR_backsolve_W'])for r in obs if r['rate_before']==4)==[(47,0,34,13),(76,28,45,3)]
 output('published',obs);output('published_scale',sc)
 output('holdout',holdout)

# Synthetic watts for independent checks. No hidden model lookup.
def plan():
 profiles={}
 def add(k,state,active,instances,tasks,cpu,rest,card):
  ids=list(range(len(card)))
  assert 0<=active<=len(ids)
  g=gpu_total(ids,dict(enumerate(card)))
  assert g==gpu_total(ids,total=g)
  profiles[k]=dict(key=k,model=k[0],state=state,instances=instances,tasks=tasks,installed=len(ids),participating=active,
                   card_W=' '.join(map(str,card)),C_W=cpu,G_W=g,R_W=rest,B_W=cpu+rest,N_W=cpu+rest+g,
                   evidence='合成算例，不作供体')
 add('A0','S0',0,0,0,80,140,[20]*4)
 add('A1','S1',4,1,0,115,155,[40]*4)
 add('AL','S2低档',4,1,1,130,165,[160]*4)
 add('AH','S2高档',4,1,1,160,180,[250]*4)
 add('AP','S2两卡',2,1,1,140,165,[250,250,20,20])
 add('B0','S0',0,0,0,110,200,[25]*2)
 add('B1','S1',2,1,0,150,210,[55]*2)
 add('BH','S2高档',2,1,1,210,250,[300]*2)
 both=shared(dict(host_ids=['A','A'],tasks=['job1','job2'],base_by_host_W={'A':80}))
 assert both['hosts']==1 and both['shared_assignments']==1 and both['base_total_W']==80
 add('AJ','S1双服务',4,2,0,80+45,160,[45]*4)
 for eta,label in [(-10,'m'),(0,'o'),(10,'p')]:
  add('AX'+label,'S2共机',4,2,2,both['base_total_W']+45+25+30+eta,185,[225]*4)
 output('profiles',profiles.values())
 return profiles

def anchors(profiles):
 a,b,c=(profiles[k]for k in ('A0','A1','AH'))
 base=dict(host_id='A',deployment_1='full',deployment_2='full',compatible01=True,compatible02=True,compatible12=True,all_gpu=True)
 for i,x in enumerate((a,b,c)):
  base['S%d_label'%i]='S%d'%i;base['complete%d'%i]=True
  for k in ('C','G','N'):
   if i==2 and k=='N':continue
   base[k+str(i)+'_W']=x[k+'_W']
  if i<2:
   base['anchor%d_matched'%i]=True;base['boundary%d2'%i]=True
   base['dR%d2_W'%i]=c['R_W']-x['R_W']
 rows=[]
 for name,chg,expected in [
   ('已知分项',{},1340),('缺余项',dict(dR02_W=None,dR12_W=None),None),
   ('缺基准卡表',dict(G0_W=None,G1_W=None),None),('缺基准CPU',dict(C0_W=None,C1_W=None),None),
   ('部分卡缺测',dict(all_gpu=False),None),
   ('仅非卡合计增量',dict(C0_W=None,C1_W=None,C2_W=None,dR02_W=None,dR12_W=None,dB02_W=120,dB12_W=70),1340),
   ('只用S1并假设余项不变',dict(N0_W=None,dR02_W=None,dR12_W=0),1315)]:
  d=dict(base,**chg);r=account(d)
  assert r['N2_W']==expected
  rows.append(dict(test=name,evidence='合成算例',**d,**r))
 output('anchors',rows)

def groupscale(profiles):
 # Case + disjoint segment ID enumerate powered physical hosts, including zero-task hosts.
 cases=[]
 for n in (100,1000):cases.append(('全开'+str(n),n,8760,[('AH','A1',n,10)]))
 cases.extend([
  ('混合机型',1000,2000,[('AH','AL',400,10),('BH','B0',300,20),('B1','B1',200,5),('A0','A0',100,5)]),
  ('部分开机',1000,2000,[('A1','A1',600,5),('AH','A1',100,10)]),
  ('双卡参与',100,2000,[('AP','A0',100,10)]),
  ('双任务未知交互',100,2000,[('AXo','AJ',100,10)])])
 for key in ('AXm','AXo','AXp'):cases.append(('共享'+key,100,2000,[(key,'AJ',100,10)]))
 cases.extend([('纯卸载',100,2000,[('AH','A0',100,10)]),('运行降档',100,2000,[('AH','AL',100,10)]),
               ('运行升档',100,2000,[('AL','AH',100,10)]),('就绪卸载',100,2000,[('A1','A0',100,10)])])
 detail=[];totals=[]
 for case,installed,h,parts in cases:
  unknown=case=='双任务未知交互'
  n=sum(z[2]for z in parts);assert n<=installed
  offset=0;ss=[]
  for i,(start,end,count,e)in enumerate(parts):
   a,b=profiles[start],profiles[end]
   assert a['model']==b['model'] and a['installed']==b['installed']
   assert start[:2]!='AX' or end=='AJ'
   s=dict(case=case,first_node=offset+1,last_node=offset+count,nodes=count,hours=h,node_hours=h*count,
       start_profile='AX?' if unknown else start,end_profile=end,instances=count*a['instances'],tasks=count*a['tasks'],
       cards_on_nodes=count*a['installed'],cards_participating=count*a['participating'],bias_per_node_W=e,
       bias_kW=count*e/1000,bias_MWh=count*h*e/1e6,value_type='情景')
   offset+=count
   if not unknown:
    for label in 'CGNR':
     x=a[label+'_W']*count/1000;y=b[label+'_W']*count/1000
     s.update({label+'_before_kW':x,label+'_after_kW':y,'cut_'+label+'_kW':x-y})
    assert math_close(s['cut_N_kW'],sum(s['cut_'+x+'_kW']for x in 'GCR'))
   ss.append(s);detail.append(s)
  assert offset==n
  def total(k):return round(sum(x[k]for x in ss),8)
  t=dict(case=case,installed=installed,powered=n,off_nodes=installed-n,off_standby_W_each=8 if n<installed else '',
         off_standby_kW=(installed-n)*8/1000,hours=h,powered_node_hours=n*h,tasks=total('tasks'),instances=total('instances'),
         bias_kW=total('bias_kW'),bias_MWh=total('bias_MWh'),value_type='情景',reason='交互量待补，点值拒答'if unknown else '稳态端点比较')
  if not unknown:
   for key in ss[0]:
    if key.endswith('_kW')and key!='bias_kW':t[key]=total(key)
   for kind in 'CGNR':t['d'+kind+'_kW']=-t['cut_'+kind+'_kW']
   t.update(C_before_MWh=t['C_before_kW']*h/1000,N_before_MWh=t['N_before_kW']*h/1000,
            cut_error_omit_CPU_kW=-t['cut_C_kW'],cut_error_omit_CPU_and_R_kW=round(t['cut_G_kW']-t['cut_N_kW'],8),
            cut_error_omit_CPU_MWh_at_1h=-t['cut_C_kW']/1000)
  totals.append(t)
 assert totals[0]['cut_C_kW']==4.5 and totals[1]['cut_N_kW']==910
 assert totals[2]['bias_kW']==11.5 and totals[3]['off_standby_kW']==2.4
 assert 'N_before_kW'not in totals[5]
 output('fleet_detail',detail);output('fleet',totals)
def lag_scenarios(profiles):
 rows=[]
 for action,end in [('降低需求','AL'),('排空保留服务','A1'),('排空并卸载','A0')]:
  for delay in (0,60,300):
   for n in (100,1000):
    item=dict(action=action,nodes=n,delay_s=delay,horizon_s=900,kind='合成假设，延迟期间维持原负荷，此后阶跃切换，不含恢复')
    for kind in 'CN':
     k=kind+'_W'
     cut=n*(profiles['AH'][k]-profiles[end][k])/1000
     item[kind+'_steady_cut_kW']=cut
     item[kind+'_effective_cut_kW']=cut*(900-delay)/900
     item[kind+'_saved_MWh']=cut*(900-delay)/3.6e6
     item[kind+'_optimistic_error_MWh']=cut*delay/3.6e6
    rows.append(item)
 output('delay',rows)
if __name__=='__main__':
 dimensions();published();p=plan();anchors(p);groupscale(p);lag_scenarios(p)
 print('Scenarios passed',[(k,len(read('results/scenarios_'+k+'.csv')))for k in ('scale','published','published_scale','holdout','profiles','anchors','fleet_detail','fleet','delay')])
