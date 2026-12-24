"""Exploratory analysis of time-compressed public X04 exports only."""
from common import *
from itertools import combinations
def calculate(o):
 source=pd.read_csv(o/'survey/x04_runs.csv');assert source.run_id.is_unique
 traces=pd.read_csv(o/'survey/x04_curves.csv')
 ref=source.set_index('run_id');tables=defaultdict(list);parts=[]
 for run,a in traces.groupby('run_id'):
  r=ref.loc[run]
  if not int(r.used):continue
  t=a.time_s.to_numpy();t=t-t[0];span=t[-1];p=a.iloc[:,2:6].to_numpy(dtype=float);power=p.sum(1)
  assert np.isfinite(p).all() and (p>=0).all() and np.all(np.diff(t)>0) and np.diff(t).max()<=3*r.dt_s+1e-7
  n=len(t);w=np.diff(t);v=(power[:-1]+power[1:])/2;z=np.argsort(v);med=v[z[np.searchsorted(np.cumsum(w[z]),span/2)]]
  low=v<med*.5;minimum=max(5,2*r.dt_s)
  cut=np.r_[0,1+np.flatnonzero(low[1:]!=low[:-1]),len(v)]
  significant=np.zeros(len(v),bool);long=0
  for i,j in zip(cut,cut[1:]):
   if low[i]:
    dur=t[j]-t[i];keep=dur+1e-7>=minimum
    if keep:significant[i:j]=True;long+=1
    tables['dips'].append(dict(run_id=run,start_s=t[i],end_s=t[j],duration_s=dur,censored=i==0 or j==len(v),mean_W=np.average(v[i:j],weights=w[i:j]),energy_kWh=np.dot(v[i:j],w[i:j])/3.6e6,threshold_W=med*.5,kept=keep,intervals=j-i))
  knots=np.unique(np.r_[t,span*.1,span*.9,np.arange(0,span,30.)]);dt=np.diff(knots)
  mid=knots[:-1]+dt/2
  avg=np.interp(mid,t,power);m=np.average(avg,weights=dt)
  assert abs(m-r.mean_W)<1e-6 and abs(span-r.valid_s)<1e-6
  position=np.digitize(mid,[span*.1,span*.9]);idx=np.searchsorted(t,mid,'right')-1
  sig=np.where(significant[idx],3,position)
  reps={'whole':np.zeros(len(dt),int),'position':position,'dips':sig}
  data={};segments={}
  for rep,key in reps.items():
   y=np.zeros(len(dt))
   for k in np.unique(key):
    here=key==k;ss=dt[here].sum();jj=np.dot(avg[here],dt[here]);y[here]=jj/ss
    tables['states'].append(dict(run_id=run,representation=rep,state='all' if rep=='whole' else ['early','middle','late','long_low'][k],valid_s=ss,mean_W=jj/ss,time_share=ss/span,energy_kWh=jj/3.6e6,energy_share=jj/(m*span)))
   data[rep]=y;segments[rep]=1+np.count_nonzero(np.diff(key))
   assert abs(np.dot(y,dt)/span-m)<1e-6
  base=dict(run_id=run,source_family=r.source_family,quality=r.quality_status,gpu_type=r.gpu_type,method=r.method)
  tables['quality'].append({**base,'model':r.model,'median_dt_s':r.dt_s,'n':n,'span_s':span,'valid_s':r.valid_s,'mean_W':m,'low_s':np.sum(w[low]),'kept_low_s':np.sum(w[significant]),'long_n':long,'low_threshold_W':.5*med,'min_duration_s':minimum,'sampled_card_range_W':np.ptp(np.average((p[1:]+p[:-1])/2,axis=0,weights=w)),'max_simultaneous_export_W':power.max(),'catalog_delta_W':m-r.mean_total_power_w,'energy_delta_Wh':r.energy_kWh*1e3-r.total_energy_wh,'head_s':r.t0_s,'reported_minus_end_s':r.duration_observed_s-r.t1_s,'power_sd_W':np.sqrt(np.average((v-m)**2,weights=w))})
  for origin in (0,30):
   for bs in (60,900):
    starts=np.arange(origin,span,bs);ends=np.minimum(starts+bs,span)
    e=np.searchsorted(knots,starts);good=(ends-starts)>=bs-1e-7
    common=ends<=origin+900*np.floor((span-origin+1e-7)/900)+1e-7
    common&=good
    seconds=np.add.reduceat(dt,e);assert np.max(abs(seconds-(ends-starts)))<1e-6
    raw=np.add.reduceat(avg*dt,e);actual=raw/seconds
    bins=dict(run_id=run,origin_s=origin,scale_s=bs,start_s=starts,end_s=ends,valid_s=seconds,kept=good,common=common,actual_W=actual,energy_kWh=raw/3.6e6)
    for rep,y in data.items():
     calc=np.add.reduceat(y*dt,e)/seconds;bins[rep+'_W']=calc
     for mode,use in [('native',good),('matched',common)]:
      if not use.any():continue
      x=calc[use];u=actual[use];dur=seconds[use];err=abs(x-u);at=starts[use]
      tables['simplification'].append({**base,'origin_s':origin,'scale_s':bs,'rule_id':mode,'representation':rep,'bins_kept':len(x),'valid_s':dur.sum(),'retained_share':dur.sum()/span,'tail_s':seconds[~good].sum(),'tail_kWh':raw[~good].sum()/3.6e6,'segment_count':segments[rep],'weighted_mae_W':np.average(err,weights=dur),'peak_bias_W':x.max()-u.max(),'sum_abs_error_kWh':np.dot(err,dur)/3.6e6,'max_abs_error_W':err.max(),'worst_bin_ref':at[np.argmax(err)],'peak_actual_s':at[np.argmax(u)],'peak_reconstructed_s':at[np.argmax(x)]})
    parts.append(pd.DataFrame(bins))
 for k,v in tables.items():write('extension/'+k,v,o)
 write('extension/bins',pd.concat(parts,ignore_index=True),o)
 b=pd.DataFrame(tables['simplification'])
 summ=b.groupby(['source_family','quality','origin_s','scale_s','rule_id','representation']).agg(records=('run_id','size'),bins=('bins_kept','sum'),median_MAE_W=('weighted_mae_W','median'),worst_W=('max_abs_error_W','max'),median_peak_bias_W=('peak_bias_W','median'),sum_abs_kWh=('sum_abs_error_kWh','sum')).reset_index()
 write('extension/scale_summary',summ,o)
 f=source[source.used==1].copy()
 f['save']=f.checkpoint_interval.replace({'4.0':'4','20.0':'20'})
 keys=['gpu_type','model','source_family','microbatch_size','sequence_length','grad_accum_steps','parallelism','save']
 pairs=[]
 for k,q in f.groupby(keys,dropna=False):
  for (_,a),(_,b) in combinations(q.sort_values('method').iterrows(),2):
   if a.method==b.method:continue
   rich=all(pd.notna(a[x]) and a[x]==b[x] and a[x] not in ['no','Not reported'] for x in ['precision','compute_dtype','save','global_batch_size'])
   pairs.append(dict(zip(keys,k))|dict(left=a.run_id,right=b.run_id,method0=a.method,method1=b.method,P0_W=a.mean_W,P1_W=b.mean_W,delta_W=b.mean_W-a.mean_W,both_main=a.quality_status==b.quality_status=='PASS_MAIN',matched_all_reported=rich,precision_0=a.precision,precision_1=b.precision,dtype_0=a.compute_dtype,dtype_1=b.compute_dtype,global_0=a.global_batch_size,global_1=b.global_batch_size,uncontrolled='物理板、真实数据、有效工作量及未报告配置。不能作因果或节能解释'))
 write('extension/method_pairs',pairs,o)
 pair=pd.DataFrame(pairs)
 summary=pair.groupby(['source_family','both_main','method0','method1']).agg(pairs=('delta_W','size'),all_known=('matched_all_reported','sum'),negative=('delta_W',lambda x:sum(x<0)),median_W=('delta_W','median'),min_W=('delta_W','min'),max_W=('delta_W','max')).reset_index()
 write('extension/method_summary',summary,o)
 # Incremental features. Never compare an unmatched denominator with a filtered population.
 profile=[]
 for scope,g in [('all',f),('main',f[f.quality_status=='PASS_MAIN'])]:
  for base in [['gpu_type','method'],['gpu_type','model','method'],['gpu_type','model']]:
   for item in ['model','method','precision','compute_dtype','microbatch_size','sequence_length','grad_accum_steps','parallelism','save','global_batch_size']:
    if item in base:continue
    q=g[g[item].notna()&~g[item].isin(['no','Not reported'])]
    child=q.groupby(base+[item]).run_id.transform('size');t=q[child>=2]
    u=t[t.groupby(base)[item].transform('nunique')>=2]
    def mad(keys):return abs(u.mean_W-u.groupby(keys).mean_W.transform('median')).mean() if len(u) else None
    profile.append(dict(scope=scope,base='+'.join(base),extra=item,total=len(g),base_repeat_rows=sum(g.groupby(base).run_id.transform('size')>=2),known=len(q),with_repeat_children=len(t),common_rows=len(u),groups=u.groupby(base).ngroups,mean_abs_from_group_median_before_W=mad(base),mean_abs_from_group_median_after_W=mad(base+[item]),limitation='限子组至少两条且至少两个子组。粗分组混模型，非预测误差。'))
 write('extension/input_support',profile,o)
 print(summary.to_string(index=False))
if __name__=='__main__':calculate(outdir())
