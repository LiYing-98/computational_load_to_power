"""Independent published-CSV checks. Use --before for the untouched review baseline."""
from pathlib import Path
import sys,statistics as st,math,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common4 import *
old='--before'in sys.argv
D=R/'.runtime/revision_before/public'if old else R
def data(name):return read(D/(name+'.csv'))
results=[]
def check(id,got,expect,tol=0):
 ok=math.isclose(got,expect,abs_tol=tol,rel_tol=0) if tol else got==expect
 results.append(dict(id=id,expected=expect,actual=got,passed=ok,tolerance=tol))
for f,n in [('parameters/states',10),('parameters/contrasts',5),('results/step5_interface',15),('analysis_pairs',1),('parameters/pair_summary',1)]:
 z=[r for r in data(f) if r.get('source_id',r.get('source'))=='J4']
 check('A1_'+f,sum(r['unit']=='W/通道'for r in z),n);check('size_'+f,len(z),n)
 if n>1:check('raw_'+f,all(r['raw_unit']=='W'and all(r['eligible_'+s]=='False'for s in ('cpu','node','residual'))for r in z),True)
joint=data('kestrel/joint_errors');metrics=data('kestrel/joint_metrics')
for (mode,key),g in groups(joint,'mode','model_id').items():
 a=[float(v[0]['dC22_abs_err_W']) for v in groups(g,'pair').values()]
 row=next(x for x in metrics if (x['mode'],x['method'])==(mode,key))
 check('A2_'+mode+key,float(row['dC22_P90_W']),st.quantiles(a,n=10,method='inclusive')[8],1e-6)
 check('A2_abs_'+mode+key,float(row['C2_MAE_W']),st.mean(float(x['C2_abs_err_W'])for x in g),1e-6)
 check('A2_pairmean_'+mode+key,float(row['dC22_MAE_W']),st.mean(a),1e-6)
if not old:
 from meter4 import unit_for,pair_boundary,normalize_pair,annotate
 missing=[annotate(dict(CPU_port='RAPL 编号域',source_id=s,CPU_scope=k,raw_unit='W'),{})['display_unit'] for s,k in [('ML',''),('new','未知'),('new','按来源，不推定独立全包')]]
 check('no_scope_from_port',missing,['','',''])
 aux=[data('newpairs/'+f) for f in ('counter_sensitivity','greenlab_descriptive')]
 check('J4_auxiliary_units',[sum(x.get('unit')=='W/通道' for x in g)for g in aux],[10,18])
 from paired4 import joint_summary
 def make(scope,raw='W'):return dict(meter_scope_key=scope,raw_unit=raw,host_id='X',source_id='test',CPU_port='P')
 for scope,u in [('one_channel','W/通道'),('all_packages','W/台'),('per_chip','W/颗'),('unknown',''),('','')]:
  check('scope_'+scope,unit_for(make(scope)),u)
 for tag,a,b in [('raw',make('all_packages'),make('all_packages','J')),('channel',make('one_channel'),make('all_packages')),('unknown',make('unknown'),make('unknown')),('port',make('all_packages'),dict(make('all_packages'),CPU_port='Q'))]:
  p={'reason':'test','proxy_delta_W':3.2,'valid_controls':True,'can_dC12':True,'dC12_W':3.2}
  normalize_pair(p,a,b)
  check('reject_'+tag,not p['proxy_delta_W']and not p['can_dC12']and p['dC12_W']==''and bool(p['boundary_gap']),True)
 check('true_zero',pair_boundary(make('one_channel'),make('one_channel'))[0],'W/通道')
 zi=data('results/step5_interface')
 check('IJAVA',[(x['unit'],x['CPU_after_W'])for x in zi if x['eligible_cpu']=='True'],[('W/台','20.85')])
 check('Kpaper',set(x['unit']for x in zi if x['source_id']=='Kpaper')=={'W/颗'}, True)
 check('raw_j4_keys',all(x['unit']=='W/通道'for x in data('newpairs/contrasts')if x['source_id']=='J4'),True)
 for i,(k,v) in enumerate([('window_id',joint[0]['window_id']),('scan','other'),('dC22_truth_W','2'),('dC22_pred_W','99'),('dC22_abs_err_W','1'),('pair','other'),('model_id','other'),('mode','other')]):
  bad=copy.deepcopy(joint[:2]);bad[1][k]=v
  try:joint_summary(bad);rejected=False
  except ValueError:rejected=True
  check('error_'+k,rejected,True)
 for name,bad in [('missing',joint[:1]),('extra',joint[:2]+joint[:1]),('invalid_abs',[dict(z,dC22_abs_err_W='0')for z in joint[:2]])]:
  try:joint_summary(bad);rejected=False
  except ValueError:rejected=True
  check(name,rejected,True)
 c=[]
 for i,num in enumerate([0,1,1,7]):
  pair=f'a{i}__b{i}'
  c.extend(dict(joint[0],pair=pair,window_id=w,dC22_abs_err_W=num,dC22_truth_W=-num,dC22_pred_W=0)for w in pair.split('__'))
 q=joint_summary(c);check('distinct_pairs_equal_values',q['pairs'],4);check('linear_p90',q['dC22_P90_W'],5.2,1e-8)
out('revision/baseline/ab_regression.csv'if old else'revision/a_regression.csv',results)
fail=[r['id']for r in results if not r['passed']]
print('checks',len(results),'failed',fail)
if fail:sys.exit(1)
