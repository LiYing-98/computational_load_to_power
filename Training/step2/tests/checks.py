"""Independent reductions on delivered records. No production imports or output writes."""
import csv, json, statistics,sys,math
from pathlib import Path
from collections import defaultdict
import numpy as np,pandas as pd
o=Path(sys.argv[sys.argv.index('--out')+1])
def read(f):return pd.read_csv(o/(f+'.csv'),low_memory=False)
def unique(f,key):
 a=read(f);assert not a[key].isna().any() and a[key].is_unique,(f,key)
 return a
runs=unique('data/runs','run_id');wins=unique('data/windows','window_id')
channels=unique('data/channels','channel_id');hardware=unique('data/hardware','hardware_id')
assert set(channels.run_id)<=set(runs.run_id) and set(wins.channel_id)<=set(channels.channel_id)
assert set('|'.join(channels.hardware_ids.dropna()).split('|'))<=set(hardware.hardware_id)
for key,col in [('work','work_id'),('events','event_id')]:
 a=unique('data/'+key,col);assert set(a.run_id)<=set(runs.run_id)
assert read('results/components')[['B_W','R_W']].isna().all().all()
for f in ['boards','node','results']:
 a=read(f+'/closure')
 err=abs(a.delta_W-a.sum_power_effect_W-a.sum_time_effect_W-a.sum_undivided_W)
 assert (err<=a.tolerance_W).all()
 print(f,'closure',len(a),err.max())
m=read('node/R01');bad=m[m.old_linked==0];assert (len(bad),bad.run_id.nunique(),bad.eligible.sum())==(69,47,62)
assert m.new_hardware_id.is_unique
assert len(read('prior/retention'))==138 and read('prior/relink').missing_after.sum()==0
# Reconstruct both two-state estimates directly from connected intervals.
f=read('nlr/intervals');js=read('nlr/jobs');js=js[js.window_kind=='full'].set_index('run_id')
maxerr=[]
for (run,rule),q in f.groupby(['run_id','rule_id']):
 t=q.sort_values('start_s')
 assert np.all(t.start_s.to_numpy()[1:]>=t.end_s.to_numpy()[:-1]-1e-8)
 assert abs(sum(t.valid_s)-js.loc[run].valid_s)<1e-5
 maxerr.append(abs(sum(t.energy_kWh)*3.6e6/sum(t.valid_s)-js.loc[run].mean_W))
assert max(maxerr)<1e-6
print('connected segments W',max(maxerr))
for rule in ('relative','fixed'):
 for family in ['LoRA','SD']:
  v=[]
  for size in [2,16]:
   x=f[(f.rule_id==rule)&(f.task==family)&(f.n==size)]
   f0=[];y=[];z=[]
   for run,a in x.groupby('run_id'):
    low=a.label=='deep';seconds=sum(a.valid_s)
    f0.append(math.fsum(a.valid_s[low])/seconds)
    y.append(math.fsum(a.energy_kWh[low])*3600000/seconds)
    z.append(math.fsum(a.energy_kWh[~low])*3600000/seconds)
   q=statistics.mean(f0);v.append((q,statistics.mean(y)/q,statistics.mean(z)/(1-q)))
  (a,b,c),(d,e,h)=v
  # Average the two possible change orders (holding the starting or ending level fixed).
  time=((b-c)*(d-a)+(e-h)*(d-a))/2
  level=((e-b)*(a+d)+(h-c)*(2-a-d))/2
  ck=read('results/closure').set_index('contrast_id').loc[f'{family}-02_to_{family}-16-{rule}_binary-full-job']
  assert max(abs(time-ck.sum_time_effect_W),abs(level-ck.sum_power_effect_W))<1e-6
  print(family,rule,'time',time,'level',level)
# Resum minutes into quarter hours and independently recompute full and matched losses.
for directory in ['nlr','extension']:
 bins=read(directory+'/bins')
 if directory=='nlr':
  b=bins[(bins.representation=='whole')&bins.common].rename(columns={'actual_kWh':'e','bin_start_s':'start_s'})
 else:b=bins[bins.common].rename(columns={'energy_kWh':'e'})
 b=b.copy();b['quarter']=np.floor((b.start_s-b.origin_s)/900)
 fields=['run_id','origin_s','quarter']
 def summarize(scale):return b[b.scale_s==scale].groupby(fields)[['e','valid_s']].sum()
 a=summarize(60);c=summarize(900)
 assert a.index.equals(c.index) and (a.e-c.e).abs().max()<1e-8 and (a.valid_s-c.valid_s).abs().max()<1e-6
 print(directory,'15:1 checks',len(a),(a.e-c.e).abs().max())
 common=bins[bins.kept&bins.common&(bins.origin_s==0)]
 sim=read(directory+'/simplification')
 sim=sim[(sim.rule_id=='matched')&(sim.origin_s==0)].set_index(['run_id','scale_s','representation'])
 diffs=[]
 for (run,size),v in common.groupby(['run_id','scale_s']):
  for rep in ('whole','position','dips'):
   s=sim.loc[(run,size,rep)]
   if directory=='nlr':
    t=v[v.representation==rep];p=t.reconstructed_W
   else:t=v;p=t[rep+'_W']
   u=t.actual_W
   err=math.fsum(abs(x-y)*z for x,y,z in zip(u,p,t.valid_s))
   diffs.extend((abs(err/s.valid_s-s.weighted_mae_W),abs(max(p)-max(u)-s.peak_bias_W),abs(abs(p-u).max()-s.max_abs_error_W),abs(err/3.6e6-s.sum_abs_error_kWh)))
 assert max(diffs)<1e-6
 print(directory,'curve errors',len(diffs),max(diffs))
x=read('extension/method_pairs');z=read('survey/x04_runs').set_index('run_id')
assert len(z)==251 and len(x[x.both_main])==90 and not x.matched_all_reported.any()
assert max(abs(z.loc[v.right].mean_W-z.loc[v.left].mean_W-v.delta_W) for v in x.itertuples())<1e-6
# Cross-branch published figures rechecked by raw aggregation from each attempt.
pts=read('boards/points')
w=pts[pts.hardware_id.eq('BRD063')&pts.phase.eq('core')].groupby('workload').mean_W
assert all(w.size()==3) and abs(w.mean()['W5']-w.mean()['W3']-272.07)<.01
x=pts[pts.workload.eq('W3')&pts.gpu_sku.isin(['H100','H200'])].groupby(['phase','gpu_sku'])[['mean_W','J_per_unit']].mean()
for phase,s in [('core',-1),('steady',1),('resume',-1)]:
 delta=x.loc[(phase,'H200')]-x.loc[(phase,'H100')]
 assert delta.mean_W*s>0 and delta.J_per_unit*s<0
a=read('node/windows');a=a[(a.port=='ac')&(a.eligible==1)&a.config_id.str.contains('S04-llama2')]
p=a.groupby(['config_id','run_id']).mean_W.mean().groupby(level=0).mean()
assert np.max(abs(np.sort(p)-[5085.84,5826.32,7161.65]))<.01
print('Independent numerical review passed',len(runs),len(wins))
