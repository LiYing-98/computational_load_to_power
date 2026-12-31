"""python -B review_params.py ROOT > parameter_checks.json. No L inference, no dispatch edits.
Use a matching complete repository. The C test configurations are temporary copies.
"""
import sys,tempfile,json,hashlib
from pathlib import Path
from copy import deepcopy
from collections import Counter
root=Path(sys.argv[1]).resolve()
rev=root/'JointPower/step2/revision'
sys.path.insert(0,str(root))
from JointPower.step2.revision.src import bridge as b,hosts as h,guard,plant,profiles
from JointPower.step2.revision import resolve_bindings
from JointPower.step1.revision_1_3_2.src import catalog
res=dict(scope='C, original business, static parser + B3 + training + professional facility + input parameter ledger only')
if (rev/'audit/parameter_index.json').exists():
 rows=b.read(rev/'audit/parameter_index.json')
 refs=[];sources={};bad=[]
 for t in rows:
  if t['kind'] not in ('input','recommended','experiment'):continue
  loc=t['source']
  if loc not in sources:
   d=b.read(rev/loc); d=d if type(d)==list else d.get('cases',d.get('tests'))
   sources[loc]={a['id']:a for a in d}
  assert b.sha(rev/loc)==t['evidence_sha256']
  for k,v in t['tests'].items():
   z=sources[loc][v]
   refs.append(v)
   assert z['status']=='PASS'
   if (k in ('baseline','change') and z['negative']) or (k=='invalid' and not z['negative']):
    bad.append(dict(parameter=t['id'],test=v,negative=z['negative'],expected=z['expected'],actual=z['actual']))
 res['coverage']={'categories':dict(Counter(r['kind']for r in rows)),'references':len(refs),'unique':len(set(refs)),'wrong_polarity':bad}
with tempfile.TemporaryDirectory()as td:
 dst=Path(td)
 orig=b.read(rev/'configs/C.json');host=b.read(rev/'configs/hosts_C.json');site=b.read(rev/'configs/site_C.json')
 def resolve(cfg=orig,p=host,s=site):
  b.save(dst/'C.json',cfg);b.save(dst/'hosts_C.json',p);b.save(dst/'site_C.json',s)
  sel=resolve_bindings(None,dst/'C.json')
  bs,C,P,config=b.data(dst/'C.json')
  ledger=h.ledger(P,config,C,sel,bs,900)
  return sel,bs,C,P,ledger
 q=deepcopy(orig);pr=q['profiles']['P0399'];pr['features']={k:v for k,v in pr['features'].items() if k.startswith(('x_deployment_','x_workload_'))}
 variants={}
 for model in ('Qwen/Qwen3-14B','Qwen/Qwen3-8B'):
  version=next(v for m,v in catalog.CONFIG if m==model)
  pr['context']={'model_profile':dict(model_id=model,config_revision=version,adopt_benchmark=True,basis='isolated test only')}
  z=resolve(q)[0]['Mixed']
  variants[model]=dict(version=version,static=z['available'],precision=z['values'][h.gpu.PREC],params_B=z['values'][h.gpu.T],shape=z['values'].get('x_model_num_layers'))
 res['legal_joint_change']=variants
 typed=deepcopy(orig)
 typed['profiles']['P0399']['context']={'model_profile':dict(model_id='Qwen/Qwen3-14B',config_revision='40c069824f4251a91eefaf281ebe4c544efd3e18',adopt_benchmark=False,basis={'limit_W':1})}
 try:
  sel,bs,C,P,l=resolve(typed)
  res['unused_nested_basis']={'accepted':True,'static':sel['Mixed']['available'],'profile_adopt':sel['Mixed']['auxiliary']['model_profile']['adopt_benchmark'],'receipt':[x for x in l if x['path'].endswith('model_profile.basis.limit_W') and x.get('group')=='Mixed']}
 except ValueError as e:res['unused_nested_basis']={'accepted':False,'error':str(e)}
 res['concurrency']={}
 for n in (128,64):
  c=deepcopy(orig);c['profiles']['P0399']['features'][h.gpu.C]=n
  sel,bs,C,P,l=resolve(c);z=sel['Mixed']
  out=h.gpu.raw.predict_many('B3',[.5],h.gpu._validate(z['values'],'B3'))[0]
  res['concurrency'][n]=dict(k=out['k'],derived=z['values']['x_p5_max_num_seqs_per_gpu'],raw=[x['original']for x in l if x['path'].endswith('.'+h.gpu.C)])
 res['limits']={}
 for cap in ('omitted',None,750,650,1000,0,True):
  p=deepcopy(host)
  if cap=='omitted':del p['limit_W']
  else:p['limit_W']=cap
  try:
   sel,bs,C,P,l=resolve(orig,p);T=h.table(P,[5],bs)[5];res['limits'][str(cap)]={k:T[k]for k in ('limit_W','limit_source','precap_W','used_W','Cp_W')}
  except ValueError as e:res['limits'][str(cap)]=str(e)
 res['stress']={}
 for stress in (None,'low','high'):
  e=guard.options('probe',stress,None)
  table=h.table(h.read('C'),[63,64,65,128,1024])
  profiles.train_profile(table,e['factor']if e else 1.,h.UPPER)
  res['stress'][str(stress)]={n:[x['method'],x['factor'],x['scenario_pre_W'],x['scenario_W']]for n,x in table.items()}
 res['start_C']={}
 for t in (24,25):
  s=deepcopy(site);s['initial']['T_C']=t
  _,bs,C,_,_=resolve(s=s)
  s=C['site']; wx=plant.weather(s,bs.start,bs.iso(900))[0]
  y=plant.bind(s,bs.start)(s,bs.start,900,11.600229788408623,wx,{},plant.initial(s,bs.start))
  res['start_C'][t]=y['center_kW']
 res['dtype_checks']={}
 for ctx in ({'dtype':'bf61'}, {'kv-cache-dtype':'bfloat16','dtype':'fp8'}, {'dtype':'bfloat16'}):
  typed=deepcopy(orig);typed['profiles']['P0399']['context']={'deployment_dtype':ctx}
  try:
   sel,bs,C,P,l=resolve(typed);z=sel['Mixed'];aux=z['auxiliary']
   lock={k:'probe' for k in ('id','end','cuts','run','detail','scenario','weather','history','dependencies')}
   trace=guard.effective(bs,C,P,typed,sel,900,lock,{},None,dst/'C.json')
   res['dtype_checks'][str(ctx)]=dict(accepted=True,static=z['available'],kv_status=aux.get('kv_status'),kv_bytes=aux.get('kv_bytes'),kv_source=aux.get('kv_source'),receipt=[{k:x[k] for k in ('path','effective','consumer','status')}for x in trace['rows']if x.get('group')=='Mixed' and '.context.' in x['path']])
  except ValueError as e:res['dtype_checks'][str(ctx)]=dict(accepted=False,error=str(e))
if (rev/'results').exists():
 res['thermal_ledger']={}
 metadata={r['id']for r in b.read(rev/'audit/parameter_index.json') if r['kind']=='metadata'}
 meta=Counter()
 for file in sorted((rev/'results').glob('*/*/effective.json')):
  rows=b.read(file)['rows'];s={x['path']:x for x in rows}
  meta.update(x['path']for x in rows if x['path'] in metadata and x['status']=='used')
  res['thermal_ledger'][file.relative_to(rev/'results').parent.as_posix()]={k:[s['site.spec.mass.'+k]['effective'],s['site.spec.mass.'+k]['status']] for k in ['mode','k_C','components']}
 res["metadata_marked_used"]=dict(meta)
print(json.dumps(res,ensure_ascii=False,indent=1))
