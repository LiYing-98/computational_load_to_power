"""Independent checks. No imports of data-prep, modelling or production acceptance code."""
from pathlib import Path
import collections,statistics,csv,json,zipfile,datetime,hashlib,sys,re,math
D=Path(__file__).resolve().parents[1]
sys.path.append(str(D.parents[2]/'.deps'))
import fitz
def read(f):
 with (D/(f+'.csv')).open(encoding='utf-8-sig',newline='')as h:return list(csv.DictReader(h))
def digest(p):
 with (D/p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def idx(xs,key):
 z={r[key]:r for r in xs}
 assert len(z)==len(xs)and '' not in z,key
 return z
def group(xs,key):
 z=collections.defaultdict(list)
 for x in xs:z[x[key]].append(x)
 return z
def close(x,y,tol=1e-6):
 assert abs(float(x)-float(y))<=tol,(x,y)
def text(p,page):
 with fitz.open(D/p,filetype='pdf')as f:return f[page-1].get_text()
summary={}
def frozen():
 lock=json.loads((D/'scope/lock.json').read_bytes())
 for path,h in lock['files'].items():assert digest(path)==h
 t=idx(read('scope/targets_v1'),'target_id')
 assert len(t)==728 and sum(x['applicability']=='server'for x in t.values())==659
 before=json.loads((D/'.runtime/before.json').read_bytes()) if (D/'.runtime/before.json').exists()else{}
 inp=read('audit/upstream')
 assert len(inp)==20
 for row in inp:
  path=row['path']
  assert digest(D.parents[1]/path)==row['local_sha256']
  if before:assert before[path]==row['local_sha256']
 summary['upstream_notes']=dict(locked_files=len(lock['files']),upstream_rehashed=len(inp),prior_fingerprints_present=bool(before),targets=len(t),eligible_demands=659)
def raw_trial(z,win,m):
 # First S2 window of each run. Parse only cumulative top-level microjoules.
 t0=datetime.datetime.fromisoformat(win['clock_origin']);start=float(win['from_ts']);end=float(win['to_ts'])
 E=sec=0;last=None
 original=[n for n in z.namelist() if n.startswith(m['member'].split('{')[0]) and n.endswith('.log')]
 assert len(original)==1
 with z.open(original[0]) as f:
  for line in f:
   words=line.split()
   if not words or words[0].startswith(b'#'):continue
   t=(datetime.datetime.fromisoformat(words[0].decode())-t0).total_seconds()
   now=(t,int(words[2]),int(words[4]))
   if last:
    s=t-last[0];k=max(0.,min(end,t)-max(start,last[0]))
    if 0<s<.30 and now[1]>last[1]and now[2]>last[2]:
     E+=k/s*(now[1]+now[2]-last[1]-last[2])*1e-6;sec+=k
   if t>=end:break
   last=now
 close(sec,win['covered_s'],1e-5)
 close(E/sec,win['cpu_proxy_W'],1e-5)
 return round(E/sec,7)
def nlr(w,u,p):
 data=[x for x in w.values()if x['source_id']=='KNLR312v2']
 assert len(data)==3640
 by=group([x for x in data if x['state']=='S2'],'mode')
 y={}
 for x in data:
  ids=x['window_id'];a=u[ids]
  assert len(a)==2 and {i['counter_name']for i in a}=={'cpu-0','cpu-1'}
  assert len({i['valid_s']for i in a})==1 and not any(i['socket_id']for i in a)
  y[ids]=sum(float(i['value'])for i in a)/float(a[0]['valid_s'])
  close(y[ids],x['cpu_proxy_W'])
 hist=idx(read('kestrel/legacy'),'mode')
 quiet={r['mode']:r for r in read('kestrel/quiet_summary')if r['subset']=='main'and r['field']=='active_minus_post_W'}
 summary['NLR']={}
 with zipfile.ZipFile(D/'../../CPU/step2/01_data/raw/dataset.zip')as z:
  for m,n in zip(('rate','finite','offline'),(200,1024,1200)):
   g=by[m];assert len(g)==n and len({x['host_id']for x in g})==1
   vals=[y[x['window_id']]for x in g];med=statistics.median(vals)
   close(med,hist[m]['CPU_only_median_W'])
   a=sorted(y[x['window_id']]for x in g if x['assignment']=='development')
   const=a[(len(a)-1)//2]
   errors=[abs(y[x['window_id']]-const)for x in g if x['assignment']=='holdout']
   close(statistics.mean(errors),hist[m]['MAE_W'],1e-5)
   first=raw_trial(z,g[0],u[g[0]['window_id']][0])
   record=dict(n=n,proxy_median_W=round(med,7),first_raw_recalc_W=first,legacy_MAE_W=round(statistics.mean(errors),7),test=len(errors))
   if m in quiet:
    q=[r for r in p if r['mode']==m and r['pair_kind']=='quiet_candidate_to_S2']
    deltas=[y[r['to_window_id']]-y[r['from_window_id']]for r in q]
    close(statistics.median(deltas),quiet[m]['median'])
    assert len(q)==int(quiet[m]['supported'])
    main={x['pair_id']:x for x in read('kestrel/quiet_pairs')if x['pair_id']}
    assert all('True' in (main[r['pair_id']]['post_overlap_this_call'],main[r['pair_id']]['post_overlap_other_call'])for r in q)
    record.update(n_quiet=len(q),median_gap_W=round(statistics.median(deltas),7),overlap_all=True)
   summary['NLR'][m]=record
 intervals=[r for r in p if r['pair_kind'].startswith('S2_to_S2') and float(r['time_gap_s'])>300]
 assert all(r['valid_controls']=='False' for r in intervals)
 summary['long_comparisons']=len(intervals)
def papers(w,u):
 a=[x for x in u['IJAVA_0'] if x['domain']=='package']
 assert len(a)==2 and sorted(float(x['value'])for x in a)==[10.31,10.54]
 close(w['IJAVA_0']['CPU_mean_W'],sum(float(x['value'])for x in a))
 summary['IJAVA_package_sum_W']=sum(float(x['value'])for x in a)
 b=text('../step3/evidence/raw/N09',5).split('TABLE III',1)[1].replace(',','')
 summ=idx(read('validation/blackwell_summary'),'dep')
 summary['Blackwell']={}
 for name,dep in [('Qwen3.8-27B','BWQ'),('gpt-oss-20b','BWG')]:
  flat=list(map(int,b.split(name,1)[1].split()[:40]));cpu=flat[2::8];node=flat[5::8]
  assert flat[::8]==[1,2,4,8,16]
  reported=[x for x in w.values()if x['deployment_id']==dep]
  assert len(reported)==5 and cpu==[float(r['cpu_raw_value'])for r in sorted(reported,key=lambda a:float(a['plan_rate_req_s']))]
  stats=dict(mean_W=statistics.mean(cpu),one_MAE_W=statistics.mean(abs(c-cpu[0])for c in cpu[1:]),CPU_4_8=cpu[3]-cpu[2],node_4_8=node[3]-node[2])
  for k,v in stats.items():close(v,summ[dep][k])
  summary['Blackwell'][name]=stats
 b=text('.runtime/h100/infra.pdf',9).split('GPT-OSS-120B',1)[1].split('Fig. 6.',1)[0]
 flat=[float(s)for s in b.split()if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',s)]
 assert len(flat)==80
 vals=read('parameters/orfeo_serving');assert len(vals)==8
 for i,row in enumerate(vals):
  a,g,tps,_,_,_,c,_,_,_=flat[i*10:i*10+10]
  assert a+g==8
  close(row['CPU_est_W'],(c*3600)*(tps/1000))
  assert float(row['CPU_lo_W'])<=float(row['CPU_est_W'])<=float(row['CPU_hi_W'])
  assert not w[row['id']]['CPU_mean_W']
 m=read('orfeo/minutes');assert len(m)==15
 for row in m:
  vals={x['socket_id']:float(x['value'])for x in u[row['window_id']]}
  close(vals['0']+vals['1'],row['total_W']);close(vals['-'],row['summary_W'])
  assert float(row['effective_s'])>=57 and not w[row['window_id']]['CPU_mean_W']
 summary['ORFEO']=dict(conditional_estimates=8,telemetry_minutes=len(m),max_abs_summary_gap_W=round(max(abs(float(x['total_W'])-float(x['summary_W']))for x in m),7))
def isolation(w):
 membership=group(read('kestrel/membership'),'fold_id');fold=idx(read('kestrel/folds'),'fold_id')
 assert set(fold)==set(membership)
 for k,g in membership.items():
  a=[x for x in g if x['role']!='test'];b=[x for x in g if x['role']=='test']
  assert len(a)==int(fold[k]['training_windows']) and len(b)==int(fold[k]['test_windows'])
  parents=lambda x:{z for item in x for z in item['parents'].split()}
  assert not parents(a)&parents(b)
  if fold[k]['mode']=='P':assert not {x['host_id']for x in a}&{x['host_id']for x in b}
  if fold[k]['validation']in('hold_quiet','hold_load','one_low'):assert not {x['planned_demand']for x in a}&{x['planned_demand']for x in b}
 extra=read('validation/extra_folds')
 for r in extra:
  tr=set(r['calibration'].split());te=set(r['test'].split())
  assert tr and te and not tr&te and (tr|te)<=w.keys()
  if r['fold_id'].startswith('ML'):assert not {w[x]['model']for x in tr}&{w[x]['model']for x in te}
 j=read('newpairs/predictions')
 assert not {z for x in j for z in x['test_window_ids'].split()}&{z for x in j for z in x['calibration_windows'].split()}
 summary['separation']=dict(NLR_folds=len(fold),BW_ML_folds=len(extra),desktop_rows=len(j),shared_parent_in_same_fold=0)
def interface(w,p):
 a=read('results/step5_interface')
 idx(a,'row_id')
 old=idx(read('../step3/results/step4_interface'),'reference_id')
 up=idx([x for x in a if x['row_type']=='upstream'],'reference_id')
 assert len(up)==67 and up.keys()==old.keys()
 for k,r in up.items():
  assert r['upstream_N_W']==old[k]['N_b_W'] and r['upstream_G_W']==old[k]['G_b_W']
  assert r['estimated_W'if k=='F03'else'reported_W']==old[k]['C_b_W']
 observations=idx([x for x in a if x['row_type']!='candidate_pair'and x['cpu_record_id']],'cpu_record_id')
 assert observations.keys()==w.keys()
 pairs=idx([x for x in a if x['row_type']=='candidate_pair'],'pair_id')
 assert pairs.keys()=={x['pair_id']for x in p}
 for x in p:
  y=pairs[x['pair_id']]
  assert y['window_ids'].split()==[x['from_window_id'],x['to_window_id']]
  expected=[x[k]for k in ('proxy_delta_W','reported_delta_W','estimated_delta_W') if x[k]]
  actual=[y[k]for k in ('proxy_delta_W','reported_delta_W','estimated_delta_W') if y[k]]
  assert expected==actual
 assert [x['cpu_record_id'] for x in a if x['eligible_cpu']=='True']==['IJAVA_0']
 for x in a:
  assert x['eligible_node']==x['eligible_residual']=='False'
  assert not any(x[k]for k in ('B_b_W','R_b_W','dC01_W','dC02_W','dC12_W','dC22_W'))
  assert x['row_type']=='upstream' or not x['reference_id']
  if x['source_id']=='TP' and x['raw_value'] and not float(x['raw_value']):
   assert not x['proxy_W'] and not x['reported_W']
 summary['interface']=dict(rows=len(a),references=len(up),linked_windows=len(observations),linked_pairs=len(pairs),eligible_original_machine=1,node=0,residual=0)
def main():
 frozen()
 w=idx(read('evidence/windows'),'window_id')
 h=idx(read('evidence/hosts'),'host_id')
 s=idx(read('evidence/sources'),'source_id')
 p=read('evidence/pairs');idx(p,'pair_id')
 r=read('evidence/socket_readings');idx(r,'row_id');u=group(r,'window_id')
 assert set(u)<=w.keys()
 assert all(x['source_id']in s and (not x['host_id']or x['host_id']in h)for x in w.values())
 assert [k for k,v in w.items() if v['CPU_mean_W']]==['IJAVA_0']
 assert len({(x['from_window_id'],x['to_window_id'])for x in p})==len(p)
 dif=[]
 for x in p:
  a=w[x['from_window_id']];b=w[x['to_window_id']]
  for k in ('host_id','source_id'):assert x[k] and x[k]==a[k]==b[k]
  if x['pair_grade']=='C':assert a['deployment_id']==b['deployment_id']and a['state']==b['state']=='S2'
  for t in ('01','12','02','22'):assert x['can_dC'+t]=='False'and x['dC'+t+'_W']==''
  keys=[(m,k) for m,k in [('proxy_delta_W','cpu_proxy_W'),('estimated_delta_W','cpu_raw_value'if x['source_id']=='IPOLICY'else'cpu_est_W'),('reported_delta_W','cpu_raw_value')]if x[m]]
  assert len(keys)==1
  m,k=keys[0];dif.append(abs(float(x[m])-(float(b[k])-float(a[k]))))
  if x['other_delta_W']:close(x[m],x['other_delta_W'])
 assert max(dif)<1e-7
 summary['integrity']=dict(sources=len(s),hosts_or_groups=len(h),windows=len(w),channels=len(r),candidate_pairs=len(p),max_abs_difference_W=max(dif),formal_pairs=0)
 nlr(w,u,p);papers(w,u);isolation(w);interface(w,p)
 summary['status']='PASS'
 (D/'tests/independent.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(summary)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Use standard Python without -O')
 main()
