"""Regenerate root analysis tables even when only the public derived inputs are present."""
from common4 import *
from paired4 import joint_summary,model_rows
def build():
 a=[]
 for (sid,k,col,u),g in groups(read('parameters/pair_summary.csv'),'source','contrast','column','unit').items():
  a.append(dict(source_id=sid,contrast=k,derived_column=col,host_or_group_keys=len({x['host']for x in g}),contrasts=sum(int(x['n'])for x in g),formal=sum(int(x['formal'])for x in g),unit=u,min_W=min(float(x['minimum'])for x in g),max_W=max(float(x['maximum'])for x in g),negative=sum(int(x['negative'])for x in g),zero=sum(int(x['zero'])for x in g)))
 out('analysis_pairs.csv',a)
 metrics=read('kestrel/joint_metrics.csv')
 err=groups(read('kestrel/joint_errors.csv'),'mode','model_id')
 detail={(x['family'],x['method']):x for x in read('kestrel/metrics.csv')if x['evaluation_id']=='K_held_disjoint'and x['target']=='dC22_proxy'}
 assert set(err)=={(r['mode'],r['method'])for r in metrics}
 for x in metrics:
  k=x['mode'],x['method'];z=joint_summary(err[k])
  for v in ('C2_MAE_W','dC22_MAE_W','dC22_P90_W','windows','pairs'):assert abs(float(x[v])-z[v])<1e-6,(k,v)
  for v,V in [('dC22_P90_W','p90_abs_W'),('dC22_MAE_W','MAE_W')]:assert abs(float(detail[k][V])-z[v])<1e-6,(k,v)
 out('analysis_models.csv',model_rows(metrics))
if __name__=='__main__':build()
