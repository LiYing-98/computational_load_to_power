"""R4 step B. Paired, mask-exact comparison of already locked policies."""
from guard import P,K,O,B,sha,rows,save,table
from select_policy import SCHEMES,POLICIES,choose
import json,struct,math,itertools,collections
from math import fsum
VIEWS=('native','service')
EPS=1e-9
def sortby(rr,key):
 b=collections.defaultdict(list)
 for x in rr:b[x[key]].append(x)
 return b
def measured():
 masks=collections.defaultdict(list)
 for a in rows(P/'results/meter/masks.csv'):
  if a['mask']!='joint':continue
  j=a['run_id'];l=int(a['start_us']);r=int(a['end_us'])
  assert r>l>=0 and round(1e6*float(a['valid_s']))==r-l
  masks[j].append((l,r))
 for v in masks.values():
  v.sort()
  assert all(b<=c for (_,b),(c,_) in zip(v,v[1:]))
 out=[]
 for a in rows(P/'results/windows.csv'):
  if (a['scale_s'],a['eligible'],a['is_tail'])!=('900','1','0'):continue
  j=a['run_id'];t=float(a['start_s']);u=float(a['end_s']);s=float(a['valid_s'])
  assert u-t==900 and t%900==0 and a['origin_s']=='0' and 855-1e-7<=s<=900
  lo,hi=round(t*1e6),round(u*1e6)
  pieces=[(max(lo,l),min(hi,r)) for l,r in masks[j] if r>lo and l<hi]
  sig=sha(b''.join(struct.pack('<qq',l,r) for l,r in pieces))
  mu=sum(r-l for l,r in pieces)
  assert sig==a['support_sha256'] and abs(s-mu/1e6)<1e-9,(j,t,s,mu,sig)
  h=sum(max(0,min(r,300_000_000)-l) for l,r in pieces)/1e6
  assert 0<=h<=s+EPS and h<=300 and (not t or h==0)
  out.append(dict(run_id=j,business=a['business'],node_count=int(a['nodes']),start_s=int(t),end_s=int(u),valid_s=s,head_valid_s=h,
      observed_W=float(a['cpu_W']),support_sha256=sig,joint_fragments=len(pieces),valid_us=mu))
 assert len(out)==len({(a['run_id'],a['start_s']) for a in out})
 table(O/'audit/support.csv',out)
 return sortby(out,'run_id')
def prediction(run,head,s,h):
 assert 0<=h<=s and s>0
 return run if head is None else run+(head-run)*h/s
def predict_one(j,n,s,h,y,body,first):
 x=prediction(body,first,s,h);e=x-y;net=e*n*s/3_600_000
 assert math.isfinite(e) and n>0 and y>0
 return dict(run_id=j,node_count=n,valid_s=s,head_valid_s=h,observed_W=y,predicted_W=x,error_W=e,net_kWh=net,abs_kWh=abs(net))
def score(A):
 blocks=sortby(A,'run_id')
 dur=fsum(a['valid_s'] for a in A);ns=fsum(a['valid_s']*a['node_count'] for a in A)
 def avgjob(f):
  return fsum(fsum(f(z)*z['valid_s'] for z in b)/fsum(z['valid_s'] for z in b) for b in blocks.values())/len(blocks)
 return dict(jobs=len(blocks),windows=len(A),valid_s=dur,node_h=ns/3600,
  MAE_job_W=avgjob(lambda z:abs(z['error_W'])),bias_job_W=avgjob(lambda z:z['error_W']),
  MAPE_job_pct=avgjob(lambda z:100*abs(z['error_W'])/z['observed_W']),
  MAE_time_W=fsum(a['valid_s']*abs(a['error_W']) for a in A)/dur,
  MAE_node_time_W=fsum(a['valid_s']*a['node_count']*abs(a['error_W']) for a in A)/ns,
  bias_time_W=fsum(a['valid_s']*a['error_W'] for a in A)/dur,
  bias_node_time_W=fsum(a['valid_s']*a['node_count']*a['error_W'] for a in A)/ns,
  net_group_kWh=fsum(a['net_kWh'] for a in A),abs_group_kWh=fsum(a['abs_kWh'] for a in A),
  observed_group_kWh=fsum(a['valid_s']*a['node_count']*a['observed_W'] for a in A)/3600000)
def w04():
 data=json.loads((K/'fixtures/research.json').read_text(encoding='utf-8-sig'))['W04'];out=[]
 for job in data:
  m=choose('LoRA_only',job['business'])
  a,b=(job['C3B300_run_W'],job['C3B300_head_W']) if m=='C3B300' else (job['C1_W'],None)
  for w in job['windows']:
   out.append(predict_one(job['run_id'],job['nodes'],w['valid_s'],w['head_valid_s'],w['observed_W'],a,b))
 sc=score(out)
 save(O/'tests/W04.json',dict(predicted_W=[a['predicted_W'] for a in out],
       **{k:sc[k] for k in ('MAE_job_W','MAE_time_W','MAE_node_time_W','net_group_kWh','abs_group_kWh')}))
def compare():
 lock=json.loads((O/'audit/selection_lock.json').read_bytes());f=O/'results/selection.csv'
 assert sha(f)==lock['selection_sha256'] and sha(B/'src/select_policy.py')==lock['script_sha256']
 sel=rows(f);W=measured()
 assert len(W)==46
 cover=[];out=[]
 for scheme in SCHEMES:
  by=sortby([a for a in sel if a['scheme']==scheme],'run_id')
  assert by.keys()==W.keys()
  for j,choices in by.items():
   assert {a['policy'] for a in choices}==set(POLICIES) and len(choices)==3
   eligible={v:all(a[v]=='1' for a in choices) for v in VIEWS}
   for a in choices:
    assert all(a['business']==z['business'] and int(a['nodes'])==z['node_count'] and int(a['start_s'])<=z['start_s']<z['end_s']<=int(a['end_s']) for z in W[j])
    c=dict(scheme=scheme,policy=a['policy'],run_id=j,business=a['business'],fold=a['fold'],requested=a['method'],executed=a['executed_method'],
          branch=a['branch'],params_id=a['params_id'],reason=a['fallback_reason'])
    cover.append(dict(**c,observed_windows=len(W[j]),served_windows=int(a['service'])*len(W[j]),native_windows=int(a['native'])*len(W[j]),
          paired_native=int(eligible['native'])*len(W[j]),paired_service=int(eligible['service'])*len(W[j]),node_count=a['nodes'],
          eligible_seconds=fsum(w['valid_s'] for w in W[j]),history_n=a['history_n'],same_business_n=a['same_business_n'],parameter_jobs=a['jobs']))
    for v in VIEWS:
     if not eligible[v]:continue
     for w in W[j]:
      s=w['valid_s'];h=w['head_valid_s']
      first=float(a['head_W']) if a['executed_method']=='C3B300' else None
      rec=predict_one(j,w['node_count'],s,h,w['observed_W'],float(a['run_W']),first)
      out.append({**c,'view':v,**w,**rec,'run_W':a['run_W'],'head_W':a['head_W'],'used_head_s':h if first is not None else 0})
 cover.sort(key=lambda x:(x['scheme'],x['policy'],x['run_id']))
 table(O/'results/coverage.csv',cover);table(O/'results/windows.csv',out)
 return out
def summarize(out):
 metrics=[];jobs=[]
 for scheme,view in itertools.product(SCHEMES,VIEWS):
  T=[a for a in out if a['scheme']==scheme and a['view']==view]
  for period in ('q15','first','later'):
   kk=dict(scheme=scheme,view=view,period=period)
   subset=[w for w in T if period=='q15' or (w['start_s']==0)==(period=='first')]
   matched=None;reference={}
   for p in POLICIES:
    R=[z for z in subset if z['policy']==p]
    key={(z['fold'],z['run_id'],z['start_s'],z['end_s'],z['support_sha256'],z['valid_s'],z['node_count'],z['observed_W']) for z in R}
    assert len(key)==len(R) and (matched is None or key==matched)
    matched=key;ss=[]
    for j,C in sortby(R,'run_id').items():
     c=C[0];m=score(C)
     if p=='C1':reference[j]=m
     r=reference[j];d=m['MAE_job_W']-r['MAE_job_W']
     comp='win' if d< -EPS else 'loss' if d>EPS else 'tie'
     ss.append(dict(**kk,policy=p,run_id=j,business=c['business'],fold=c['fold'],node_count=c['node_count'],**m,
       C1_MAE_W=r['MAE_job_W'],delta_MAE_W=d,vs_C1=comp,delta_abs_kWh=m['abs_group_kWh']-r['abs_group_kWh'],
       delta_net_kWh=m['net_group_kWh']-r['net_group_kWh'],delta_bias_W=m['bias_job_W']-r['bias_job_W'],
       branch=c['branch'],executed=c['executed'],params_id=c['params_id'],max_window_abs_W=max(abs(z['error_W']) for z in C)))
    jobs.extend(ss)
    for b in ('ALL','LoRA','SD'):
     bybiz=lambda z:b=='ALL' or z['business']==b
     g=list(filter(bybiz,ss));A=list(filter(bybiz,R));m=score(A)
     n=collections.Counter(z['vs_C1'] for z in g)
     worst=max(g,key=lambda z:z['MAE_job_W']);bad=max(g,key=lambda z:z['delta_MAE_W']);best=min(g,key=lambda z:z['delta_MAE_W'])
     elec=max(g,key=lambda z:z['abs_group_kWh'])
     assert len(g)==m['jobs'] and abs(m['MAE_job_W']-fsum(z['MAE_job_W'] for z in g)/len(g))<=EPS
     def tied(field,extreme,tol):
      return '|'.join(sorted(z['run_id'] for z in g if abs(z[field]-extreme[field])<=tol))
     wjobs=tied('MAE_job_W',worst,EPS)
     ejobs=tied('abs_group_kWh',elec,1e-12)
     harmed=tied('delta_MAE_W',bad,EPS) if n['loss'] else ''
     helped=tied('delta_MAE_W',best,EPS) if n['win'] else ''
     metrics.append(dict(**kk,policy=p,business=b,**m,win=n['win'],tie=n['tie'],loss=n['loss'],worst_job=wjobs.split('|')[0],worst_ids=wjobs,
      worst_MAE_W=worst['MAE_job_W'],worst_abs_energy_job=ejobs.split('|')[0],worst_energy_ids=ejobs,worst_abs_kWh=elec['abs_group_kWh'],
      most_harmed_job=harmed.split('|')[0],harmed_ids=harmed,max_loss_W=bad['delta_MAE_W'] if n['loss'] else '',
      most_improved_job=helped.split('|')[0],improved_ids=helped,max_gain_W=-best['delta_MAE_W'] if n['win'] else '',
      fallback_jobs=sum(z['branch']=='fallback' for z in g),duration_longest_s=max(z['valid_s'] for z in g)))
 assert len(metrics)==108
 table(O/'results/metrics.csv',metrics);table(O/'results/job_scores.csv',jobs)
 print(len(out),'windows',len(jobs),'job-periods',len(metrics),'aggregates')
if __name__=='__main__':
 summarize(compare());w04()
