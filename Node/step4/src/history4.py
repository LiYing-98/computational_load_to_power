"""Reconcile working files against the kit's actual Git blobs, read the original tables and papers."""
from common4 import *
import fitz,zipfile,io,itertools,difflib
import pandas as pd
def blob(z):return hashlib.sha1(b'blob '+str(len(z)).encode()+b'\0'+z).hexdigest()
def reconcile():
 ans=[];diffs=[]
 for row in read('inputs/repository_manifest.csv'):
  f=row['path'];p=REPO/f;a,b,c=f.split('/',2);d=p.read_bytes()
  same=blob(d)==row['git_blob'];note='与登记对象逐字节一致'
  if same:q=p
  else:
   q=REPO/a/b/{('CPU','step3'):'.runtime/public_step3/files',('Node','step1'):'.runtime/public_node1/files',('Node','step2'):'.runtime/public_node2_20261220/Node/step2',('Node','step3'):'.runtime/node3_release/Node/step3'}[a,b]/c
   if p.suffix=='.md':
    u=q.read_text(encoding='utf-8-sig');v=p.read_text(encoding='utf-8-sig')
    note='原公开说明与本地版措辞、链接或脱敏范围不同。采用本地研究及数据'
    if f.startswith('Node/step2'):note='本地包说明与发布导读分离，使用发布导读及原始配对表'
    if f.startswith('Node/step3'):note='采用 c3eaf79 对应的专项修订，保留基准口径'
    for tag,i,j,k,l in difflib.SequenceMatcher(None,u.splitlines(),v.splitlines(),autojunk=False).get_opcodes():
     if tag!='equal':diffs.append(dict(path=f,change=tag,baseline_lines=f'{i+1}..{j}',working_lines=f'{k+1}..{l}',status=note))
   else:
    key='reference_id'if b=='step3'else 'summary_id'
    old={z[key]:z for z in read(q)};new={z[key]:z for z in read(p)}
    assert old.keys()==new.keys()
    changes=set()
    for rid,r in new.items():
     for k in sorted(set(r)|set(old[rid])):
      if r.get(k)==old[rid].get(k):continue
      changes.add(k)
      diffs.append(dict(path=f,change='field',id=rid,column=k,before=old[rid].get(k),after=r.get(k),status='新增字段'if k not in old[rid]else'更新'))
    assert not changes & set(next(iter(old.values()))) & set('C_W G_W N_W C_b_W G_b_W N_b_W B_b_W R_b_W state'.split()),changes
    note='ID与功率无变化。'+('本地表保留更多测量、时间和硬件字段'if b=='step1'else'采用修订后的硬件、计量和拒用依据')
  assert blob(q.read_bytes())==row['git_blob'],q
  ans.append(dict(**row,local_sha256=sha(p),observed_blob=blob(d),status='exact'if same else'reviewed',matched_archive=str(q.relative_to(REPO).as_posix()),bytes=len(d),baseline_bytes=q.stat().st_size,decision=note))
 out('audit/upstream.csv',ans);out('audit/upstream_changes.csv',diffs)
 s3=read('../step3/results/step4_interface.csv')
 whole={r['reference_id']:r for r in read('../step3/parameters/whole.csv')};part={r['reference_id']:r for r in read('../step3/parameters/non_gpu.csv')}
 ix=[]
 for r in s3:
  k=r['reference_id'];w=whole[k];b=part[k]
  assert all(r[t]==b[t]for t in b)
  assert r['state']==w['state']and r['N_port']==w['N_port']and not r['B_b_W']and not r['R_b_W']
  ix.append(dict(reference_id=k,cpu=w['cpu'],count=w['cpu_count'],model=w['model'],meter=r['CPU_port'],C_b_W=r['C_b_W'],family=w['family'],scope=w['scope'],port=w['N_port'],state=w['state'],matched=True,old_eligible=r['eligible'],CPU_review='原报条件参考，另核状态和插槽' if r['C_b_W'] else '无CPU分项',url=r['url'],locator=r['locator'],reason=r['B_gap']))
 assert len(ix)==67;out('audit/interface_upstream.csv',ix)
 print('baseline',Counter(r['status']for r in ans))
def original():
 def page(f,n):return fitz.open('pdf',(R/f).read_bytes())[n-1].get_text()
 per=page('../step3/evidence/raw/N01',9)
 assert '52.3' in per and '52.8'in per and 'Idle (Node 2)'in per
 frontier=page('../step3/evidence/field/raw/OLCF.pdf',9)
 assert re.search(r'CPU power, idle value of ≈ 35 W',frontier)
 assertions=[]
 for s,f,num,words in [
 ('Perlmutter','../step3/evidence/raw/N01',9,['Idle (Node 1)','Idle (Node 2)','52.3','52.8']),
 ('Frontier','../step3/evidence/field/raw/OLCF.pdf',9,['cpu_power','35 W','620 W']),
 ('vinnana','../step3/.runtime/hwrev/N03.pdf',9,['4210','384 GB RAM','DDR4']),
 ('vinnana','../step3/.runtime/hwrev/N03.pdf',12,['46.967','314.693','50.255']),
 ('Kestrel','../../CPU/step2/01_sources/references/paper.pdf',34,['64.1 W','4.8 W']),
 ('Kestrel','../../CPU/step2/01_sources/references/paper.pdf',35,['338.6 W','11 seconds']),
 ('Kestrel','../../CPU/step2/01_sources/references/paper.pdf',36,['cpu-0','63.5','cpu-1','65.9']),
 ('Blackwell','../step3/evidence/raw/N09',2,['8558','512 GB','0.30.0','RAPL','10 Hz','1.5 s']),
 ('Blackwell','../step3/evidence/raw/N09',3,['Poisson','300 s','61%','two CPU sockets']),
 ('Blackwell','../step3/evidence/raw/N09',6,['other users','tens of watts'])]:
  x=page(f,num).replace('\n',' ');assert all(u in x for u in words),(s,num)
  assertions.append(dict(study=s,path=f,page=num,sha256=sha(f),checks=' | '.join(words),passed=True))
 out('audit/page_checks.csv',assertions)
 vin=[];ref={};base=46.967
 for n in (11,12):
  t=page('../step3/.runtime/hwrev/N03.pdf',n)
  def vals(name):return list(map(float,t.split(name+'\n',1)[1].splitlines()[:3]))
  for i,(v,sd,node,sec) in enumerate(zip(vals('(CPUs) Avg. power draw [W]'),vals('(CPUs) Std. dev. of avg. power draw [W]'),vals('(Yokogawa) Avg. power draw [W]'),vals('Avg. Exec. time [s]'))):
   g=2**i
   if n==11:ref[g]=v
   vin.append(dict(id=f'V{n}_{g}',host='vinnana',table=n-10,page=n,active_GPU=g,added_processes=(g*8 if n==12 else 0),replicates=10,mean_s=sec,CPU_W=v,sd_W=sd,node_W=node,idle_reported_W=base,vs_idle_W=round(v-base,3),vs_training_W=round(v-ref[g],3)if n==12 else '',scope='训练或混部，表均值差，非服务态'))
 assert [vin[1]['vs_idle_W'],vin[4]['vs_idle_W'],vin[4]['vs_training_W']]==[20.396,88.539,68.143]
 out('audit/vinnana.csv',vin)
 bw=read('../step1/analysis_literature.csv')
 t=page('../step3/evidence/raw/N09',5).split('TABLE III')[1].split('System\n',1)[1].replace(',','').splitlines()
 for m,rows in groups(bw,'model').items():
  assert t.pop(0)==m[0]
  for r in rows:
   for k in 'req_s G_W C_W D_W other_reported_W N_W output_tokens_per_s mJ_tok'.split():assert float(t.pop(0))==float(r[k]),k
   assert abs(float(r['closure_gap_W']))<=2 and int(float(r['reported_windows']))==3
   assert r['source_sha256']==sha('../step3/evidence/raw/N09')
 out('audit/blackwell.csv',bw)
 # Independent graphical check of A.18: read two fitted lines, never treat PDF vertices as observations.
 p=fitz.open(REPO/'CPU/step2/01_sources/references/paper.pdf')[35].get_drawings()
 z=[]
 for i,(line,x) in enumerate([(25,63.5),(27,65.9)]):
  vals=[60+(p[12]['rect'].y0-a.y)*10/(p[12]['rect'].y0-p[14]['rect'].y0)for a in p[line]['items'][0][1:]]
  assert abs(vals[0]-x)<.06
  z.append(dict(trace='cpu-'+str(i),legend_W=x,fit_left_W=round(vals[0],3),fit_right_W=round(vals[1],3),fit_midpoint_W=round(st.mean(vals),3),method='图A.18 图例与拟合线左端近似一致，中点并非图例值；矢量拟合线，纵轴60及70 W校准，非原始样点'))
 out('audit/kestrel_idle_plot.csv',z)
 print(z)
def legacy():
 a=pd.read_parquet(REPO/'CPU/step1/01_data/paired_run_master.parquet')
 b=a[a.is_stable & a.P_proxy_W.notna()]
 assert len(a)==694 and len(b)==274 and set(b.steady_cpu_keys)=={'0|1|2'} and set(b.steady_dram_keys)=={'0|2'}
 assert not a[a.gpu_model=='B200'].P_proxy_W.notna().any()
 ml=[]
 for r in b.itertuples():
  p=(r.steady_zone0_J+r.steady_zone2_J)/r.steady_duration_s
  assert abs(p-r.P_proxy_W)<1e-7
  ml.append(dict(id=r.run_id,session=str(r.date_day),model=r.model_id,task=r.task,cards=r.num_gpus,cap=r.max_num_seqs,block=r.scan_group_id,split=r.split,seconds=r.steady_duration_s,start=r.steady_start_unix_s,end=r.steady_end_unix_s,P_W=p,J0=r.steady_zone0_J,J1=r.steady_zone1_J,J2=r.steady_zone2_J,topology='0+2 假设，1隔离，实装未知',scope='请求充分供应，上限非到达率'))
 out('audit/mlenergy.csv',ml)
 out('audit/ml_scan.csv',[dict(block=k[0],n=len(rs),caps=len({r['cap']for r in rs}),span_W=max(r['P_W']for r in rs)-min(r['P_W']for r in rs),end_minus_start_W=sorted(rs,key=lambda r:r['cap'])[-1]['P_W']-sorted(rs,key=lambda r:r['cap'])[0]['P_W']if len(rs)>1 else '',reason='主机未确认，不计同机')for k,rs in groups(ml,'block').items()])
 tp=read('../../CPU/step3/02_data_audit/tokenpowerbench_run_audit.csv')
 z=zipfile.ZipFile(REPO/'CPU/step3/01_sources/raw/S01/snapshot.zip')
 assert sum(k.endswith('.json') and '/results/'in k for k in z.namelist())==182
 rows=[]
 for t in tp:
  buf=z.read(t['archive_member'])
  assert hashlib.sha256(buf).hexdigest()==t['raw_sha256']
  _,model,i=t['record_locator'].split('/')
  r=json.loads(buf)[model][int(i)]
  p=float(t['package0_W'])+float(t['package1_W'])
  assert abs(p-r['cpu_avg_power'])<1e-7 and abs(r['cpu_energy']/r['duration']-p)<1e-6
  assert p>0 or r['dram_avg_power']==r['total_avg_power']==0
  rows.append(dict(id=t['run_id'],model=model,engine=t['engine'],batch=t['batch'],seconds=r['duration'],P0=t['package0_W'],P1=t['package1_W'],cpu_raw_W=r['cpu_avg_power'],cpu_proxy_W=p if p>0 else '',reason='两域分别过滤，实装及同步待核'if p else '全零不可用，无法区分权限、读失败、硬件缺失或过滤',locator=t['archive_member']+'#'+t['record_locator']))
 assert len(rows)==185 and sum(bool(x['cpu_proxy_W'])for x in rows)==9;out('audit/tokenpowerbench.csv',rows)
 print('ML',len(ml),len(groups(ml,'block')),'TokenPowerBench',len(rows))
if __name__=='__main__':reconcile();original();legacy()
