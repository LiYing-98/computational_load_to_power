"""Secondary X comparisons only. One lab rig, no independent deployment repeats."""
from trace5_series import *

def drift(run):
 # This is within-record variation, no independent train/test score.
 bins=[];drift=[];masks=[]
 for i in range(9):
  a=66+8*i
  name='T5_LL_part'+str(i+1)
  vals=run.compute(a,a+5,mask=masks,tag=name)
  bins.append(dict(mask=name,parent=run.exp,start_s=a,end_s=a+5,**vals))
 sets=[{x['csv_row_left_G']for x in masks if x['mask_key']==r['mask']}|
       {x['csv_row_right_GC']for x in masks if x['mask_key']==r['mask']}for r in bins]
 assert all(a.isdisjoint(b)for a,b in zip(sets,sets[1:]))
 for cost in [1,3,5,6]:
  for fn in (st.mean,st.median):
   for comp in ('B_W','C_W','R_W','R_less_D_W','C+R'):
    def val(x):return x[comp]if comp!='C+R'else x['B_W']
    def avg(k):return fn([x[k]for x in bins[:cost]])
    ref=avg(comp)if comp!='C+R'else avg('C_W')+avg('R_W')
    d=[ref-val(x)for x in bins[6:]]
    drift.append(dict(component=comp,aggregation=fn.__name__,early_n=cost,early_effective_s=5*cost,early_span_s=8*cost-3,
      early='|'.join(x['mask']for x in bins[:cost]),later='|'.join(x['mask']for x in bins[6:]),later_n=3,
      early_W=ref,mean_early_minus_late_W=st.mean(d),mean_abs_drift_W=st.mean(map(abs,d)),max_abs_drift_W=max(map(abs,d)),
      parent=run.exp,independent_later_runs=0,eligible_K=False,reason='同一运行内子窗，1 档且无原始同步证明'))
 wr('internal_5s',bins);wr('internal_5s_intervals',masks);wr('internal_drift',drift)

def compare(w,runs):
 drift(runs['LL'])
 # Only temporally disjoint, distinct mixed-run parents. Never score an LLM-only test.
 seq={i:next(v for v in w if v['window_id']==key('I'+str(i),'run'))for i in range(1,5)}
 truth={i:{k:r[k+'_W']for k in H}for i,r in seq.items()}
 cores={1:10,2:14,3:15,4:17}
 pred=[];splits=[]
 for target,folds in [('B',[(1,),(2,),(3,),(4,)]),('dB',[(1,2),(2,3),(3,4)])]:
  for test in folds:
   train=[i for i in seq if i not in test]
   split='T5_X_'+target+'_I'+'_I'.join(map(str,test))
   sample='__'.join(seq[i]['window_id']for i in test)
   assert not({seq[i]['block_id']for i in train}&{seq[i]['block_id']for i in test})
   for i,v in seq.items():
    splits.append(dict(split_id=split,experiment_id='T5_mixed',use_mode='X',regime='leave_config_out',source_family=FAMILY,host_id=HOST,
     session_id=v['session_id'],deployment_id=v['deployment_id'],parent_block_id=v['block_id'],parent_ids=v['run_id'],
     sample_id=v['window_id'],role='train'if i in train else'test',weight=1,exclusion='混部配置回顾性对照，禁止解释为同部署调档和 K'))
   def contrast(fun):
    return fun(test[-1])-fun(test[0])if len(test)>1 else fun(test[0])
   def obs(k):return contrast(lambda x:truth[x][k])
   def fit(k,rule):
    y=[truth[x][k]for x in train]
    if rule=='linear':
     m,c=st.linear_regression([cores[x]for x in train],y)
     return contrast(lambda x:m*cores[x]+c)
    z=st.mean(y)if rule=='mean'else st.median(y)
    return contrast(lambda x:z)
   for rule in ('mean','median','linear','Clinear_Rmean','Cmean_Rlinear'):
    if '_' in rule:c,r=rule.split('_');p,q=fit('C',c[1:]),fit('R',r[1:]);base=fit('B','linear')
    else:p,q=fit('C',rule),fit('R',rule);base=fit('B',rule)
    if rule in ('mean','linear'):assert abs(base-p-q)<1e-9
    for route in ('direct','split'):
     if route=='direct'and '_' in rule:continue
     y=base if route=='direct'else p+q
     err=y-obs('B');ec=p-obs('C');er=q-obs('R')
     if route=='split':assert abs(ec+er-err)<1e-9
     pred.append(dict(prediction_id=split+'_'+route+'_'+rule,split_id=split,experiment_id='T5_mixed',use_mode='X',regime='leave_config_out',
      route=route,model_id=route+'_'+rule,target=target,sample_id=sample,host_id=HOST,truth_grade='X_proxy_mixed',
      observed_W=obs('B'),predicted_W=y,error_W=err,abs_error_W=abs(err),train_keys='|'.join(seq[x]['window_id']for x in train),
      planned_inputs='logical CPUs for LLM',used_features='LLM logical CPU allocation'if 'linear'in rule else'constant',available=True,
      independent_hosts=0,independent_sessions=0,train_nominal_s=75*len(train),bias_vs_direct_abs_W=abs(err)-abs(base-obs('B')),
      direct_reference='direct_linear'if '_'in rule else'direct_'+rule,eC_W=ec if route=='split'else'',eR_W=er if route=='split'else'',
      conditional_N_error_W=y+obs('G')-obs('N'),can_validate_node=False,
      support='interpolate'if all(min(cores[x]for x in train)<cores[a]<max(cores[x]for x in train)for a in test)else'extrapolate'))
 metrics=[]
 for (tar,method),rs in groups(pred,'target','model_id').items():
  err=[r['error_W']for r in rs];ab=list(map(abs,err));mse=st.mean(x*x for x in err)
  r=dict(target=tar,model=method,n=len(rs),distinct_parent_runs=4,n_qualified_hosts=0,MAE_W=st.mean(ab),bias_W=st.mean(err),max_W=max(ab),
         p90_W=pct(ab),MSE_W2=mse,**{f'over_{p}W':st.mean(x>p for x in ab)for p in (5,10,20,50)})
  if method.startswith('split'):
   r.update(cross_W2=2*st.mean(x['eC_W']*x['eR_W']for x in rs),
      mse_C_W2=st.mean(x['eC_W']**2 for x in rs),mse_R_W2=st.mean(x['eR_W']**2 for x in rs))
   assert abs(mse-r['mse_C_W2']-r['mse_R_W2']-r['cross_W2'])<1e-8
  metrics.append(r)
 wr('mixed_metrics',metrics)
 table('predictions',pred)
 out('trace/splits.csv',splits,header('splits_v1'))
