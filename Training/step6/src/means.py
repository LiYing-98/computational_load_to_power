"""Paper means only. Hold out a task on both hosts before obtaining its observed mean."""
from base import *
import pandas as pd, statistics as st
from decimal import Decimal as D
assert (B/'audit/visual.md').exists()
m=rows(O/'results/published.csv');v={a['condition']:a for a in m if a['family']=='VIN'}
def field(x,c):return D(x[c+'_mean_gap_W'])
p=[]
for k in (1,2,4):
 a,b=[v[s+str(k)] for s in ['plain','mixed']]
 for c in ['B','R']:
  y=field(a,c);z=field(b,c);idle=field(v['idle'],c)
  p.append(dict(k=k,quantity=c+'_mean_gap',idle_W=idle,plain_W=y,mixed_W=z,increment_W=y-idle,idle_share_pct=100*idle/y,extra_processes=b['extra_processes'],mixed_minus_plain_W=z-y,wrong_omission_W=a['omitted_idle_W'],wrong_plain_W=y+D(a['omitted_idle_W']),bound_on_difference_W=D('.006') if c=='R' else D('.005')))
table('results/means/vin.csv',p)
a=[x for x in m if x['family']=='S02']
def score(x):return D(x['source_N_W'])-D(x['G_total_W'])
def key(x):return x['condition'],x['host']
pairs=[];pred=[];locks=[]
for x in a:
 task,h=key(x);fam=x['group']
 if h=='CMA':
  y=next(t for t in a if key(t)==(task,'CML'))
  p={k:D(x[k])-D(y[k]) for k in ['source_N_W','G_total_W']}
  dy=score(x)-score(y);assert dy==p['source_N_W']-p['G_total_W']
  pairs.append(dict(condition=task,family=fam,CML_B=score(y),CMA_B=score(x),dN=p['source_N_W'],dG=p['G_total_W'],dB=dy,rounding_lower=dy-2,rounding_upper=dy+2))
 for mode in ['same_host','other_host']:
  for model,est in [('mean',st.mean),('median',st.median)]:
   def predict(train):
    j=sorted([t for t in train if t['condition']!=task and t['group']==fam and ((t['host']==h)==(mode=='same_host'))],key=key)
    assert len(j)==(4 if fam=='LLM_QLoRA' else 2)
    return dict(condition=task,host=h,regime=mode,model=model,group=fam,donors='|'.join('@'.join(key(t)) for t in j),n=len(j),prediction_W=est(list(map(score,j))))
   r=predict(a);assert r==predict([y for y in reversed(a) if y['condition']!=task])
   lock=sha(json.dumps(r,default=str,sort_keys=True).encode())
   locks.append(dict(**r,lock=lock,removed_both_and_reversed='unchanged',time_order='unavailable_retrospective'))
   e=r['prediction_W']-score(x);pred.append(dict(**r,lock=lock,reported_B_W=score(x),error_W=e,abs_W=abs(e),abs_share_N_pct=abs(e)*100/D(x['source_N_W'])))
table('results/means/paired.csv',pairs);table('results/means/locks.csv',locks);table('results/means/loo.csv',pred)
s=[];hist=rows(F/'Node/step5/cooling/metrics.csv')
for z in hist:
 sel=[x for x in pred if x['regime']==z['regime'] and x['model']==z['model_id'] and (not z['task'] or x['group']==z['task']) and (not z['host_id'] or x['host']==z['host_id'])]
 if not sel:continue
 worst=max(sel,key=lambda t:t['abs_W']);mae=st.mean(x['abs_W'] for x in sel)
 assert abs(mae-D(z['MAE_W']))<D('1e-8') and len(sel)==int(z['n'])
 s.append(dict(group=z['task'] or 'ALL',host=z['host_id'] or 'both',regime=z['regime'],model=z['model_id'],n=len(sel),MAE_W=mae,bias_W=st.mean(x['error_W'] for x in sel),mean_abs_share_N_pct=st.mean(x['abs_share_N_pct'] for x in sel),worst_W=worst['abs_W'],worst='@'.join(key(worst)),archive_MAE_W=z['MAE_W'],delta_W=mae-D(z['MAE_W'])))
table('results/means/check.csv',s)
assert len(s)==28 and len(pred)==64
print(len(pred),len(s))
