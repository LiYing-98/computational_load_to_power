"""Z06/07 independent SQLite joins and negative tests. References only after production."""
import sys,argparse,sqlite3,itertools,statistics as st,unicodedata
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from baseline import *
from z07 import index,split
from z06 import validate
out=Path(sys.argv[sys.argv.index('--out')+1]).resolve()
log=[]
def confirm(k,name,src,layer,scope,unit,target,observed,why,evidence,tol=0):
 delta=float(observed)-float(target)
 if abs(delta)>tol:raise ValueError((name,target,observed))
 log.append(dict(check_id=k,metric=name,source_ref=src,evidence_level=layer,sample_scope=scope,weighting='按键计数或同一键对照',unit=unit,reference_value=target,recomputed_value=observed,delta=delta,tolerance=tol,tolerance_basis='整数精确' if not tol else '显示精度或浮点误差',explanation=why,evidence_path=evidence))
def expect_bad(fn):
 try:fn()
 except (AssertionError,KeyError,ValueError):return
 raise AssertionError('未拒绝异常')
def normalized(s):
 for group in [('明确','已知','已确定','可确定'),('实测','测量'),('给定','给出','提供'),('要求','需要','必须'),('无法','不能','不可')]:
  for v in group[1:]:s=s.replace(v,group[0])
 return ''.join(x for x in unicodedata.normalize('NFKC',s) if x.isalnum())
def semantic(r):
 for x,y in [('omission_cost','required_condition'),('coverage','dispersion')]:
  assert normalized(r[x])!=normalized(r[y])
def atomic():
 a=rows(out/'results/inputs.csv');b=rows(out/'results/input_map.csv')
 old=rows(S/'results/inputs.csv')
 src='Training/step2/results/inputs.csv'
 assert len({x['target'] for x in a})==11
 for k in ['required_condition','coverage']:
  col='omission_cost' if k=='required_condition' else 'dispersion'
  confirm('Z06','旧表重复 '+k,src,'原表逐行审查','11×5','行',55,sum(x[k]==x[col] for x in old),'配对字段原样重复','results/input_map.csv')
  confirm('Z06','修订重复 '+k,src,'修订表复核','全量修订字段','行',0,sum(x[k]==x[col] for x in a),'分别表述适用、遗漏影响、支持分母和离散','results/inputs.csv')
 assert {r['input_id'] for r in a}=={r['input_id'] for r in b}
 assert {(r['source_row'],r['old_target'],r['old_availability']) for r in b}=={(str(i),x['target'],x['availability']) for i,x in enumerate(old,2)}
 for r in b:r['source_row']=int(r['source_row'])
 validate(a,b,old)
 for x in a:
  semantic(x)
  assert not any(m in x['feature'] for m in ['、','，','/'])
  if x['role'] in ['候选必需','条件必需','口径必需']:
   assert x['availability']=='用户事前给出' and not any(m in x['feature'] for m in ('实际','实测','吞吐','标定'))
  if x['feature_key'] in ['b','r','p','proxy','n','g','c','duration','event','thr']:assert x['role']=='仅事后核算'
  if x['feature_key']=='mb':assert x['unit']=='样本/副本/微步'
  if x['feature_key']=='seq':assert x['unit']=='词元/序列'
 expect_bad(lambda:validate([dict(a[0],unit='W')]+a[1:],b,old))
 expect_bad(lambda:validate(a,b[1:],old))
 expect_bad(lambda:validate(a,b+[b[0]],old))
 expect_bad(lambda:semantic(dict(a[0],omission_cost='已知硬件型号',required_condition='明确硬件型号')))
 expect_bad(lambda:semantic(dict(a[0],dispersion='实测记录数',coverage='测量记录数')))
 for i,x in enumerate(rows(out/'results/input_evidence.csv')):
  ev=rows(S/x['evidence_path'])
  checks=[lambda v:v['study']=='core',lambda v:v['config_id'].startswith('LoRA') and v['rule_id']=='relative',
     lambda v:v['study']=='boards' and v['unit']=='ResNet loop',lambda v:v['same_board']=='False',
     lambda v:v['gpu_sku'] in ('H100','H200') and v['workload']=='W3',
     lambda v:v['origin_s']=='0' and v['scale_s']=='60' and v['representation']=='whole' and v['rule_id']=='matched',
     lambda v:v['origin_s']=='0' and v['scale_s']=='900' and v['representation']=='whole' and v['rule_id']=='matched',
     lambda v:v['position']=='full',lambda v:all(v[w] for w in ('N_W','G_W')),lambda v:all(v[w] for w in ('N_W','G_W','C_W')),
     lambda v:v['port']=='ac' and int(v['multiple'])==3 and float(v['threshold'])==.95 and int(v['usable'])>0]
  vals=[float(r[x['statistic']]) for r in ev if checks[i](r)]
  confirm('Z06',x['target']+' 有效数',x['evidence_path'],'来源明细重新筛选',x['group_ref'],'条',int(x['effective']),len(vals),'参照样本，不解释字段因果','results/input_evidence.csv')
  if vals:assert [min(vals),st.median(vals),max(vals)]==[float(x[k]) for k in ('minimum','median','maximum')]
  else:assert not x['median']
def sql_check():
 db=sqlite3.connect(':memory:')
 def tab(t,data,keys,pk):
  db.execute('CREATE TABLE '+t+' ('+', '.join(k+' TEXT' for k in keys)+', PRIMARY KEY ('+pk+'))')
  db.executemany('INSERT INTO '+t+' VALUES ('+','.join('?' for k in keys)+')',[[r[k] for k in keys] for r in data])
 tab('win',[r for r in rows(T/'data/windows.csv') if r['source_id']=='S04'],['window_id','run_id','hardware_id','channel_id','coverage','mean_W'],'window_id')
 tab('hw',rows(T/'data/hardware.csv'),['hardware_id'],'hardware_id')
 tab('neww',rows(S/'data/windows.csv'),['window_id','hardware_id','mean_W','eligible'],'window_id')
 tab('newh',rows(S/'data/hardware.csv'),['hardware_id'],'hardware_id')
 counts=index(rows(out/'prior/hardware_counts.csv'),'port')
 corr=rows(out/'prior/corrections.csv')
 for tag,h in counts.items():
  z=next(x for x in corr if x['check_id']=='R01' and x['original_key'].startswith(tag))
  vals=db.execute("""select count(*),count(h.hardware_id),sum(cast(w.coverage as real)>=0.95),
   sum((cast(w.coverage as real)>=0.95) and (h.hardware_id is not null)),count(h2.hardware_id),
   sum((n.eligible in ('1','True')) and (h2.hardware_id is not null)),count(distinct case when h.hardware_id is null then w.run_id end)
   from win w left join hw h on h.hardware_id=w.hardware_id left join neww n on w.window_id=n.window_id
   left join newh h2 on h2.hardware_id=n.hardware_id where w.channel_id=?""",(tag,)).fetchone()
  for k,v in zip('total_before linked_before eligible_before linked_eligible_before linked_after linked_eligible_after missing_attempts'.split(),vals):
   assert int(h[k])==int(z[k])==v,(tag,k,v)
  assert int(h['total_after'])==int(z['total_after'])==vals[0]
  assert int(h['eligible_after'])==int(z['eligible_after'])==vals[2]
 ref=K/'reference/out'
 for r in rows(ref/'18_prior_hardware.csv'):
  tag=r['channel_id'];ok=int(r['oldLinked']=='True')
  data=db.execute("""select count(*),count(distinct w.run_id),sum(cast(w.coverage as real)>=0.95),
   max(abs(w.mean_W-n.mean_W)),count(h2.hardware_id) from win w left join hw h on h.hardware_id=w.hardware_id
   left join neww n on w.window_id=n.window_id left join newh h2 on h2.hardware_id=n.hardware_id
   where w.channel_id=? and (h.hardware_id is not null)=?""",(tag,ok)).fetchone()
  assert data[0]==data[-1]
  for key,z in zip(('rows','attempts','eligible','max_discrepancy_W'),data):
   confirm('Z07',key,'reference/out/18_prior_hardware.csv','两阶段统一表 SQL 左连接及审查对照',f'{tag} 原命中={ok}','W' if key.endswith('_W') else '个',r[key],z,'与分支表独立对照，旧表按覆盖率筛选','prior/hardware_counts.csv')
 for r in rows(ref/'19_prior_sources.csv'):
  name=r['table'];src=T/(name+'.csv');m=S/'prior'/('map_'+Path(name).name+'.csv')
  a=rows(src);b=rows(m);key=next(iter(a[0]))
  assert len(a)==len(b)
  z=next(x for x in corr if x['check_id']=='R02' and x['old_source_key']==name)
  for p in [x for x in rows(out/'prior/paths.csv') if x['old_source_key']==name]:
   assert len(a)==int(p['matched'])==int(p['rows'])==int(z['total_before'])==int(z['total_after'])
   assert sum(not x['source_id'] for x in a)==int(p['original_missing'])==int(z['before'])
   assert int(z['after'])==int(p['unresolved'])==0
  count=Counter(x[key] for x in a);assert set(count.values())=={1}
  for k,v in [('rows',len(a)),('unique',len(count)),('missing_before',sum(not x['source_id'] for x in a)),('missing_after',sum(not x['source_id'] for x in b)),
     ('key_mismatch',sum(a[int(x['source_row'])-2][key]!=x[key] for x in b)),('source_mismatch',sum(x['original_source_id'] not in ('',x['source_id']) for x in b))]:
   confirm('Z07',k,'reference/out/19_prior_sources.csv','按旧键与行号反查',name,'行',r[k],v,'公开及本地路径另见 paths.csv','prior/paths.csv')
 assert all((R/x[k]).is_file() for x in rows(out/'prior/corrections.csv') if x['check_id']=='R02' for k in ['upstream_repo_path','mapping_repo_path'])
 expect_bad(lambda:index([{'k':'a'},{'k':'a'}],'k'))
 expect_bad(lambda:split('x||y'))
 expect_bad(lambda:index([{'k':'a'}],'k')['absent'])
 db.close()
atomic();sql_check()
(out/'audit').mkdir(parents=True,exist_ok=True)
save(out/'audit/check_z67.csv',log)
print('Z06/07 PASS, checks',len(log),'negative cases 8')
