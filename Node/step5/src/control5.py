"""Secondary host-only SERT controls. Never a node residual."""
from common5 import *
import numpy as np
def main():
 q=read('../step3/parameters/host_control.csv')
 keep='reference_id source_id pd_id brand_name series sku n_cpu cores n_dimm memory_GB n_ssd n_hdd n_psu psu_rating_W sert_idle_W class configuration eligible'.split()
 s=[{k:x[k]for k in keep}for x in q]
 out('parameters/host_control.csv',s)
 fields='n_cpu cores n_dimm memory_GB n_ssd n_hdd n_psu psu_rating_W'.split();rows=[];scores=[]
 for (cl,),v in groups(s,'class').items():
  g=[r for r in v if yes(r['eligible'])and all(r[k]for k in fields+['series','brand_name','sert_idle_W'])]
  for (vendor,),test in groups(g,'brand_name').items():
   train=[r for r in g if r['brand_name']!=vendor and r['series']not in {t['series']for t in test} and r['pd_id']not in {t['pd_id']for t in test}]
   if len(set(t['pd_id']for t in train))<10:continue
   y=np.array([float(r['sert_idle_W'])for r in train]);wt=Counter(t['pd_id']for t in train);sw=np.array([wt[t['pd_id']]**-.5 for t in train])
   for kind,cols in [('median',[]),('CPU',fields[:2]),('CPU_cap',fields[:2]+['memory_GB']),('CPU_count',fields[:3]),('CPU_DIMM_capacity',fields[:4]),('all',fields)]:
    mat=lambda z:np.array([[1]+[float(r[c])for c in cols]for r in z])
    if cols:pred=mat(test)@np.linalg.lstsq(mat(train)*sw[:,None],y*sw,rcond=None)[0]
    else:pred=[st.median(st.median(float(r['sert_idle_W'])for r in q)for q in groups(train,'pd_id').values())]*len(test)
    for r,p in zip(test,pred):rows.append(dict(record=r['reference_id'],target='SERT idle N only',model=kind,family=cl,held_brand=vendor,pd=r['pd_id'],training_products=len(wt),truth=r['sert_idle_W'],pred=p,error=p-float(r['sert_idle_W'])))
  for (m,),g2 in groups([x for x in rows if x['family']==cl],'model').items():
   err=[x['error']for x in g2];ab=list(map(abs,err));by=groups(g2,'pd')
   scores.append(dict(family=cl,model=m,all_rows=len(v),complete=len(g),tested=len(err),products=len(by),brands=len(groups(g2,'held_brand')),MAE_product=st.mean(st.mean(abs(y['error'])for y in a)for a in by.values()),MAE_W=st.mean(ab),bias_W=st.mean(err),P90_W=pct(ab),max_W=max(ab)))
 out('validation/control_predictions.csv',rows);out('validation/control_metrics.csv',scores)
 # Paired host-only comparisons, known inventory only
 pairs=[]
 for a in s:
  for b in s:
   if a['pd_id']!=b['pd_id'] or a['sku']!=b['sku'] or a['reference_id']>=b['reference_id']:continue
   for key in ['memory_GB','n_dimm']:
    if all(a[k] and b[k] and (a[k]==b[k])==(key!=k)for k in fields):
     x,y=sorted([a,b],key=lambda r:float(r[key]))
     pairs.append(dict(pd=x['pd_id'],factor=key,from_id=x['reference_id'],to_id=y['reference_id'],before=x[key],after=y[key],dN_W=float(y['sert_idle_W'])-float(x['sert_idle_W']),limitation='登记字段控制；DIMM型号、未列选件和固件可变'))
 out('validation/host_pairs.csv',pairs,['pd','factor','from_id','to_id','dN_W'])
 print([(r['family'][:9],r['model'],r['products'],round(r['MAE_product'],1))for r in scores],Counter(r['factor']for r in pairs))
if __name__=='__main__':main()
