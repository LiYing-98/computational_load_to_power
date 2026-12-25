"""Z07. Rebuild hardware joins and check row provenance on two snapshots."""
import argparse, csv,hashlib
from pathlib import Path
from collections import Counter
from baseline import S,T,P,Q,R,Z,rows,sha,save
def index(a,k):
 d={x[k]:x for x in a}
 if len(a)!=len(d) or '' in d:raise ValueError('missing or duplicate '+k)
 return d
def split(x):
 a=x.split('|')
 if not all(a):raise ValueError('empty reference')
 return a
def pack(a):return '|'.join(sorted(set(a)))
def hardware(t,s):
 old=[r for r in rows(t/'node/windows.csv') if r['source_id']=='S04']
 new=[r for r in rows(s/'node/windows.csv') if r['source_version_id']=='S04']
 oldh=index(rows(t/'node/hardware.csv'),'hardware_id')
 newh=index(rows(s/'node/hardware.csv'),'hardware_id')
 ch=index(rows(s/'node/channels.csv'),'channel_id')
 m=index(rows(s/'node/R01.csv'),'window_id');w=index(new,'window_id')
 assert index(old,'window_id').keys()==m.keys()==w.keys()
 files={(r['port'],r['path']):r['git_blob'] for r in rows(s/'node/files.csv') if r['source_version_id']=='S04'}
 out=[]
 for r in old:
  i=r['window_id'];x=m[i];y=w[i];h=r['hardware_id'];port=r['channel_id'];uid=r['run_id']
  eligible=float(r['coverage'])>=.95
  assert eligible==(r['eligible_target']=='N观察窗')==bool(int(x['eligible']))==bool(int(y['eligible']))
  assert port==x['port']==y['port'] and uid==x['run_id']==y['run_id']
  assert h==x['old_hardware_id'] and int(x['old_linked'])==int(h in oldh)
  assert (port+'/'+x['original_path'])==r['raw_locator']==y['source_ref']
  assert x['original_git_blob']==files[port,x['original_path']] and x['curve_key']==y['curve_hash']
  assert x['new_channel_id']==y['channel_id'] and x['new_hardware_id']==y['hardware_id']
  key=uid+'-'+port+'-'+Path(x['original_path']).stem
  assert key==x['new_hardware_id']
  hh=newh[key];c=ch[y['channel_id']]
  assert hh['port']==c['port']==port and hh['locator']==c['device_set_ref']==r['raw_locator']
  assert hh['run_id']==c['run_id']==uid and c['hardware_ids']==key
  assert r['mean_W']==x['old_W']==x['new_W']==y['mean_W'] and float(x['abs_delta_W'])<1e-5
  out.append(dict(window_id=i,port=port,run_id=uid,old_hardware=h,new_hardware=key,old_link=int(h in oldh),new_link=int(key in newh),
   coverage=r['coverage'],old_eligible=int(eligible),new_eligible=y['eligible'],old_W=r['mean_W'],new_W=y['mean_W'],
   original_curve_hash=x['curve_key'],original_power_recalc_abs_delta_W=x['abs_delta_W'],locator_match=True))
 index(out,'new_hardware')
 result=[]
 for port in ['ac','dc']:
  part=[r for r in out if r['port']==port];miss=[r for r in part if not r['old_link']]
  summary=dict(port=port,attempts=len({r['run_id'] for r in part}),missing_attempts=len({r['run_id'] for r in miss}),
      missed=len(miss),missed_eligible=sum(r['old_eligible'] for r in miss),power_changes=sum(r['old_W']!=r['new_W'] for r in part),
      max_original_abs_delta_W=max(float(r['original_power_recalc_abs_delta_W']) for r in part))
  for j,tag in [('old','before'),('new','after')]:
   summary.update({'total_'+tag:len(part),'linked_'+tag:sum(x[j+'_link'] for x in part),
    'eligible_'+tag:sum(int(x[j+'_eligible']) for x in part),
    'linked_eligible_'+tag:sum(x[j+'_link']*int(x[j+'_eligible']) for x in part)})
  result.append(summary)
 return out,result
def derive(t):
 a=index(rows(t/'data/runs.csv'),'run_id')
 src={k:(x['source_id'],x['family_id']) for k,x in a.items()}
 lit=rows(t/'node/literature.csv')
 for r in rows(t/'node/cooling.csv'):
  key=r['key'];assert any(x['source_id']=='S02' and x['original_run_key']==key for x in lit)
  assert key not in src;src[key]=('S02','S02')
 bnl=[]
 for c in rows(t/'node/contrasts.csv'):
  if c['scope']!='文献汇总' or c['target']!='节点中位数':continue
  for side,k in [('left_ref','p0_W'),('right_ref','p1_W')]:
   key=c[side];matches=[r for r in lit if r['original_run_key']==key]
   select=[x for x in matches if x['scope']=='N' and x['unit']=='W' and float(x['value'])==float(c[k])]
   assert len(select)==1 and key not in src
   sid=select[0]['source_id'];src[key]=(sid,sid)
   bnl.append(dict(contrast=c['contrast_id'],side=side,raw_key=key,source_candidates=pack(x['source_id'] for x in matches),
     selected=sid,reason='文献节点中位数，按 W 和原表数值复核；来源族列沿用旧映射的来源代号',value_W=c[k],locator=select[0]['page_table_row']))
 return src,bnl
tables={'data/windows':('window_id',['run_id']),'results/temporal':('trace_id',['run_id']),'results/contrasts':('contrast_id',['left_ref','right_ref']),'results/power_stats':('stat_id',['support_ref'])}
def lineage(t,s,tag):
 src,lit=derive(t)
 summary=[];checked=[]
 tmanifest=index(rows(t/('PUBLIC_MANIFEST.csv' if t==Q else 'reproducibility/outputs.csv')),'path')
 smanifest=index(rows(s/('PUBLIC_MANIFEST.csv' if s==P else 'reproducibility/outputs.csv')),'path')
 for logical,(key,cols) in tables.items():
  old=next(x for x in rows(s/'prior/corrections.csv') if x['check_id']=='R02' and x['upstream_ref']==logical)
  path1=logical+'.csv';path2='prior/map_'+Path(logical).stem+'.csv'
  assert old['correction_path']==path2[:-4]
  repo1='Training/step1/'+path1;repo2='Training/step2/'+path2
  p,q=((R/repo1,R/repo2) if tag=='local' else (t/path1,s/path2))
  assert p==t/path1 and q==s/path2
  assert sha(p)==tmanifest[path1]['sha256'] and sha(q)==smanifest[path2]['sha256']
  a,b=rows(p),rows(q)
  assert list(a[0])[0]==key and list(b[0])[:3]==['source_row',key,'original_source_id']
  assert len(a)==len(b) and index(a,key).keys()==index(b,key).keys()
  index(b,'source_row')
  before=len(checked)
  for j,(x,y) in enumerate(zip(a,b),2):
   assert str(j)==y['source_row'] and x[key]==y[key] and x['source_id']==y['original_source_id']
   refs=[]
   for col in cols:
    assert x[col]==y[col]
    ids=split(x[col]);refs.extend(ids)
    assert pack(src[k][0] for k in ids)==y[col+'_source']
   sid=pack(src[k][0] for k in refs);fam=pack(src[k][1] for k in refs)
   assert int(y['support_n'])==len(refs) and fam==y['families'] and y['source_id']==sid and x['source_id'] in ('',sid)
   checked.append(dict(table=logical,row=j,logical_key=x[key],prior_source=x['source_id'],proven_source=sid,family_ref=fam,
       ref_count=len(refs),distinct_refs=len(set(refs)),set_match=True))
  z=checked[before:]
  summary.append(dict(version=tag,upstream_repo_path=repo1,mapping_repo_path=repo2,old_source_key=logical,old_mapping_key=old['correction_path'],
    upstream_sha256=sha(p),mapping_sha256=sha(q),upstream_header='|'.join(a[0].keys()),mapping_header='|'.join(b[0].keys()),
    key=key,first_row=2,last_row=1+len(a),rows=len(a),unique_keys=len({x[key] for x in a}),original_missing=sum(not x['source_id'] for x in a),
    matched=len(z),conflicts=0,unresolved=sum(not r['proven_source'] for r in z),unresolved_reason='',
    scope='根目录 R' if tag=='local' else '09b2bb1 与 9787341 公开版的同名仓库路径'))
 return summary,checked,lit
def main(out):
 p=out/'prior';p.mkdir(parents=True,exist_ok=True)
 hw,g=hardware(T,S);assert (hw,g)==hardware(Q,P)
 summary,detail,lit=lineage(T,S,'local');other,d2,l2=lineage(Q,P,'public')
 assert detail==d2 and lit==l2
 save(p/'hardware_windows.csv',hw);save(p/'hardware_counts.csv',g)
 save(p/'paths.csv',summary+other);save(p/'row_checks.csv',detail);save(p/'literature_keys.csv',lit)
 revised=rows(S/'prior/corrections.csv')
 newcols='old_source_key old_mapping_key upstream_repo_path mapping_repo_path total_before total_after linked_before linked_after linked_eligible_before linked_eligible_after verification_path field_note'.split()
 for r in revised:
  r.update({k:'' for k in newcols});r.update(old_source_key=r['upstream_ref'],old_mapping_key=r['correction_path'])
  if r['check_id']=='R01':
   u=next(x for x in g if x['port']==r['original_key'][:2])
   r.update({k:u[k] for k in u if k in r})
   r.update(upstream_repo_path='Training/step1/node/windows.csv',mapping_repo_path='Training/step2/node/R01.csv',verification_path='prior/hardware_windows.csv',
     before=u['linked_before'],after=u['linked_after'],lost_eligible=u['missed_eligible'],affected_rows=u['missed'],field_note='before/after 为关联成功数，eligible 为全表合格数，linked_eligible 为交集。尝试与独立作业分开。')
  elif r['check_id']=='R02':
   a=next(x for x in summary if x['old_source_key']==r['old_source_key'])
   r.update({k:a[k] for k in ['upstream_repo_path','mapping_repo_path']})
   r.update(upstream_ref=a['upstream_repo_path'],correction_path=a['mapping_repo_path'],evidence_path='prior/paths.csv',verification_path='prior/row_checks.csv',
    before=a['original_missing'],after=a['unresolved'],total_before=a['rows'],total_after=a['matched'],field_note='before/after 为缺来源行，新增路径相对仓库，验证材料相对专项根目录。')
  else:r['field_note']='沿用原行和未解限制，原证据与修订路径相对原 Step2，历史输入名按原版本。'
 save(p/'corrections.csv',revised)
 print(g,[(r['old_source_key'],r['rows'],r['original_missing'],r['unresolved']) for r in summary])
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=Z);main(a.parse_args().out)
