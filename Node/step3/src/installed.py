"""Prospective masking on known parameter records and genuinely hidden installed-system evidence."""
from common3 import *
import numpy as np
sys.path.insert(0,str(R))
import lookup
def ids(rs,k='reference_id'):return ' '.join(sorted(set(r[k] for r in rs)))
def build():
 a=read('parameters/whole.csv')
 test=[r for r in a if r['reference_type']=='试验'and r['value_kind']=='point'and r['scope']=='one_server']
 L1='accelerator board cards'.split();L2=L1+'cpu cpu_count dram_GB'.split();L3=L2+'model cooling'.split()
 ls={'L1':L1,'L2':L2,'L3':L3}
 review={'S09','S11','Z01'}
 def meter(r):
  k=r['reference_id']
  if k in review:return '208V_APC_STH'
  return r['N_port']+'_'+r['statistic'] if r['N_port'] not in ('unknown','review')and r['evidence_type']=='原文汇总'else ''
 # Full disclosure of records considered for the leave-out experiment
 manifest=[]
 for mode,col in [('strict_channel','independence_cluster'),('experiment_only','family')]:
  for x in test:
   train=[z for z in test if z[col]!=x[col]and z['platform_id']!=x['platform_id']]
   manifest.append(dict(mode=mode,reference_id=x['reference_id'],hold=x[col],config=x['physical_config'],platform=x['platform_id'],train_refs=ids(train),train_groups=ids(train,col),channel=meter(x),train_platforms=ids(train,'platform_id')))
 out('validation/installed_folds.csv',manifest)
 full=[r for r in test if all(r[k]and '未说明' not in r[k]for k in L3)]
 mask=[];d=lookup.database()
 for r in [i for i in a if i['scope']=='one_server' and i['value_kind']=='point'and i['state']=='reported_idle']:
  for level,cols in ls.items():
   q={('cards_per_node' if k=='cards'else k):r[k] for k in cols if r[k] and '未说明'not in r[k]}
   q.update(target='N_b',boundary=r['N_port'],state=r['state'],unit='node',level=level)
   hits=[z for z in d if z['N_b_W']and lookup.matches(q,z)]
   mask.append(dict(reference_id=r['reference_id'],input_level=level,fields=json.dumps(q,ensure_ascii=False),missing=' '.join(k for k in cols if not r[k]or'未说明'in r[k]),complete_at_level=all(r[k]and '未说明'not in r[k]for k in cols),same_full_subset=r in full,reference_type=r['reference_type'],M0_descriptive_hits=len(hits),M0_ids=ids(hits),single_config=len(set(z['physical_config']for z in hits))==1,point_conflict=len(set(float(z['N_b_W'])for z in hits))>1,usage='库内找回，允许多分支，含本机，无误差评价。L3为部分结构字段，非完整BOM'))
 out('validation/masking.csv',mask)
 out('validation/masking_summary.csv',[dict(pool=pool,level=l,n=len(v),complete=sum(r['complete_at_level']for r in v),unambiguous_config=sum(r['single_config'] for r in v),conflicts=sum(r['point_conflict']for r in v),any_hit=sum(bool(r['M0_descriptive_hits'])for r in v))for pool,co in [('natural',mask),('measured_natural',[r for r in mask if r['reference_type']=='试验']),('paired_core_fields',[r for r in mask if r['same_full_subset']])] for (l,),v in groups(co,'input_level').items()])
 z={x['reference_id']:x for x in test}
 pred=[]
 for g in manifest:
  x=z[g['reference_id']];train=[z[k]for k in g['train_refs'].split()]
  compatible=[v for v in train if g['channel'] and meter(v)==g['channel'] and v['state']==x['state']]
  for level,fields in ls.items():
   for method in ('M0','M1_global','M1_group'):
    donors=list(compatible);path='同端口与同类统计'
    if method=='M0':
     donors=[v for v in donors if all(v[j]==x[j]and x[j] for j in fields+['model']) and level=='L3']
     path+='→完整同机型限定'
    if method=='M1_group':
     exact=[]
     for fs in [fields,['board','cards'],['cards']]:
      exact=[v for v in compatible if all(x[j]and x[j]==v[j]for j in fs)]
      if exact:path+='→'+'+'.join(fs);break
     donors=exact
    values=[st.median([st.median([float(i['N_b_W']) for i in items])for items in groups(v,'family').values()])for v in groups(donors,'platform_id').values()]
    y=st.median(values)if values else None;t=float(x['N_b_W'])
    pred.append(dict(**g,method=method,target='N_b',L=level,path=path,actual_W=t,estimate_W=y,donors=ids(donors),platforms=len(values),observed_donor_low_W=min(values)if len(values)>1 else '',observed_donor_high_W=max(values)if len(values)>1 else '',error_W=round(y-t,6)if y else'',abs_W=round(abs(y-t),6) if y else'',reason=''if y else'无独立同定义供体'if not compatible else'缺匹配字段或组',interpretation='评测同站，平台案例敏感性'if g['mode']=='experiment_only'else '保守来源整组留出'))
 out('validation/installed_predictions.csv',pred)
 m=[]
 for (mode,method,level),v in groups(pred,'mode','method','L').items():
  hit=[i for i in v if i['estimate_W']]
  for weight in ['platform','config']:
   metrics={}
   if hit:
    gr=groups(hit,weight)
    errors=[st.mean(i['abs_W']for i in vals)for vals in gr.values()]
    metrics=dict(MAE_W=st.mean(errors),MedAE_W=st.median(errors),max_W=max(errors),P90_W=np.percentile(errors,90),bias_W=st.mean(st.mean(i['error_W'] for i in vals)for vals in gr.values()),MAPE_pct=st.mean(st.mean(i['abs_W']/i['actual_W']*100 for i in vals) for vals in gr.values()))
   m.append(dict(mode=mode,method=method,L=level,weight=weight,n=len(groups(v,weight)),predicted=len(groups(hit,weight)),record_n=len(v),record_pred=len(hit),record_coverage_pct=100*len(hit)/len(v),coverage_pct=100*len(groups(hit,weight))/len(groups(v,weight)),sample=ids(hit),**metrics,interpretation='不可评价'if not hit else '同站三机，非异源，分位不稳定'))
 out('validation/installed_metrics.csv',m)
 print('installed',len(test),'full core',len(full),[(x['mode'],x['method'],x['predicted'],x.get('MAE_W'))for x in m if x['L']=='L1'and x['weight']=='platform'])
if __name__=='__main__':build()
