"""Audit the change set against the frozen public release. No access to the kit or cache."""
from common4 import *
def audit():
 if not __debug__:raise RuntimeError('assertions required')
 base=R/'revision/baseline'
 files={x['path']:x['public_sha256']for x in read(base/'files.csv')}
 changes=[]
 def add(task,where,key,what,old,new,evidence,effect):
  changes.append(dict(task=task,path=where,key=key,field=what,before=old,after=new,evidence=evidence,effect=effect))
 def get(path):return read('revision/'+path+'.csv')
 # Prove unchanged original interface fields, allowing only the 15 named unit changes.
 meta=json.loads((base/'interface.json').read_bytes())
 assert files['results/step5_interface.csv']==meta['source_sha256']
 names=meta['fields'];raw=read('results/step5_interface.csv')
 rows=[[('W/台' if r['source_id']=='J4'and k=='unit' else r[k]) for k in names]for r in raw]
 assert len(rows)==meta['rows']==8197
 assert hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==meta['sorted_rows_sha256']
 j=get('baseline/j4');assert len(j)==32
 for (f,),prior in groups(j,'path').items():
  new=[r for r in read(f)if r.get('source_id',r.get('source'))=='J4']
  assert len(new)==len(prior)
  for r in prior:
   t,=[x for x in new if x.get('row_id','')==r['row_id']]
   assert r['unit']=='W/台' and t['unit']=='W/通道'
   vals=['proxy_W','proxy_before_W','proxy_after_W','proxy_delta_W','raw_value','raw_unit'] if r['row_id'] else ['minimum','maximum','min_W','max_W']
   assert all(r[k]==t.get(k,'')for k in vals if k in r)
   trace=' | '.join(k+'='+r[k]for k in vals if r.get(k))
   add('A1',f,r['row_id']or 'J4 / '+r['contrast'],'unit',r['unit'],t['unit'],'newpairs/contrasts.csv；唯一 PACKAGE_ENERGY 通道；'+trace,'仅改分母，原值、符号与资格均保留')
 for f,label,n in [('newpairs/counter_sensitivity.csv','J4 / window_id',10),('newpairs/greenlab_descriptive.csv','J4 / model + task',18)]:
  details=read(f)
  assert len(details)==n and all(r['unit']=='W/通道'for r in details)
  add('A1',f,label,'unit','无独立单位列','W/通道','源表封装单通道；'+str(n)+' 行','辅助表注明展示分母，不并入预试配对')
 for old,f in [('joint_metrics','kestrel/joint_metrics.csv'),('05_models','figures/05_models.csv'),('analysis_models','analysis_models.csv')]:
  prior=get('baseline/'+old);now=read(f);assert len(prior)==len(now)
  assert sha(base/(old+'.csv'))==files[f]
  for r in prior:
   t,=[x for x in now if (x['mode'],x.get('method'))==(r['mode'],r.get('method'))]
   for k in r:
    if k in ['mode','method','scope']:continue
    delta=abs(float(t[k])-float(r[k]))
    if 'P90'not in k:assert delta<=1e-6;continue
    assert (delta>1e-6)==(r['mode']=='finite')
    add('A2',f,r['mode']+'/'+r.get('method',k.split('_dC')[0]),k,r[k],t[k],'kestrel/joint_errors.csv → '+r['pairs']+' 对，每对一次；与 metrics.csv 复核','有限请求插值修正，MAE 不变' if delta>1e-6 else '同源误差范围内不变')
 b1=get('b1_regression')
 bytest={x['test']:x for x in b1}
 for b,ids in zip(get('b1_before'),['14','11 12','37 59','59','13 20 33'],strict=True):
  matched=[bytest['B1_'+k]for k in ids.split()]
  add('B1','lookup.py / src/interface4.py / src/approval4.py',b['test'],'隔离验证',b['actual'],' | '.join(x['test']+' '+x['check']+' '+x['actual']for x in matched),'revision/b1_before.csv → b1_regression.csv；'+b['change'],'新夹具验证同类行为，真实授权与命中不变')
 outcomes=get('b1_outcomes')
 assert [(x['record_id'],x['scope'])for x in outcomes if yes(x['effective'])]==[('IJAVA_0','original')]
 cov=read('parameters/coverage.csv')
 assert len(cov)==728 and sum(yes(x['applicable'])for x in cov)==659 and not any(yes(x['formal_available'])for x in cov)
 add('B1','approval/reviews.csv','IJAVA_0','原机 / 事前 / 正式增量 / 节点 / 余项','1 / 0 / 0 / 0 / 0','1 / 0 / 0 / 0 / 0','revision/b1_outcomes.csv，parameters/coverage.csv','取消生产快照断言，资格隔离，不扩大真实覆盖')
 b2=get('b2_results')
 before={x['id']:x for x in get('b2_baseline')}
 assert len(b2)==len(before)and len({x['id']for x in b2})==len(b2)
 for x in b2:
  y=before[x['id']];assert y['inputs']==x['inputs'] and y['expected']==x['expected']
  assert y['ledger_sha256']==files['src/ledger4.py'] and x['ledger_sha256']==sha('src/ledger4.py')
  add('B2','src/ledger4.py',x['id'],'合成样例',y['actual'],x['actual'],'revision/b2_baseline.csv → b2_results.csv；同主机、同域、可信物理插槽映射','行为保留' if yes(y['passed'])else '修复边界处理；不据此认定实测重复')
 out('revision/changes.csv',changes)
 guards=[f for f in files if f.endswith('predictions.csv')and not f.startswith('templates/')]
 guards+=['tests/ledger_results.csv','tests/lookup_results.csv','results/planning_answers.csv','kestrel/windows.csv','kestrel/metrics.csv','kestrel/joint_errors.csv','audit/blackwell.csv','parameters/orfeo_serving.csv','scope/targets_v1.csv','parameters/coverage.csv']
 assert all(sha(f)==files[f]for f in guards),[f for f in guards if sha(f)!=files[f]]
 counts={}
 for scope,items in [('A',get('a_regression')),('B1',b1),('B2',b2)]:
  assert items and all(yes(x['passed'])for x in items)
  counts[scope]=len(items)
 assert len(read('tests/ledger_results.csv'))==98 and len(read('tests/lookup_results.csv'))==85
 assert len(get('c1_summary'))==3 and sum(int(x['n'])for x in get('c1_summary'))==493
 assert sum(int(x['pairs'])for x in read('analysis_models.csv'))==247
 assert len(get('c3_changes'))==8 and len(get('c4_intervals'))==8 and int(get('c4_summary')[0]['matching_474'])==8
 assert all(int(x['n'])==495 for x in get('c2_summary')if x['mode']=='pooled')
 for name in ('09_calibration','10_precision'):
  assert get(name) and (R/f'revision/{name}.svg').stat().st_size>5000 and (R/f'revision/{name}.png').read_bytes()[:4]==b'\x89PNG'
 info=dict(status='PASS',baseline='b4a9213',changes_by_check=dict(Counter(x['task']for x in changes)),old_differences=dict(A=sum(not yes(r['passed'])for r in get('baseline/ab_regression')),B1=sum(yes(r['problem'])for r in get('b1_before')),B2=sum(not yes(x['passed'])for x in before.values())),passed=counts,unchanged_sha256={f:files[f]for f in guards},same_legacy_fields_except_J4_unit=8197,original_planning_examples=18,added_figures=2)
 save('revision/acceptance.json',info);print(counts)
if __name__=='__main__':audit()
