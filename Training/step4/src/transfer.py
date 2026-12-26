"""Conditionally transfer joint shapes without using any holdout label. Generate, seal, then compare."""
from common4 import *
prior='--prior' in sys.argv
if prior:sys.argv.remove('--prior')
R,O,D=cli()
import raw
M=raw.setup(R);J=jobs(D);V=O/'results/transfer';W=O/'results/shape'
groups=group(read(W/'chains.csv'))
cj={r['run_id']:r for r in read(W/'chain_jobs.csv') if int(r['n'])}
cases={r['run_id']:r for r in read(O/'results/fit/case_params.csv')}
if prior:
 V=O/'results/prior_transfer';cases={r['target_key']:r for r in read(O/'results/fit/registry.csv') if r['registry_id']=='prior-'+r['target_key']+'-B1-F' and r['actual_keys']=='business' and r['donor_ids']}
 assert len(cases)==22,len(cases)
protocol='prior' if prior else 'same'
def arr(g):return np.array(g,dtype=float)
def phase_blocks(k):
 x=raw.load(O,k,R)
 # Historical shape prior. Completed five-minute blocks only. No learned finish.
 end=int(x.end//300)*300
 base=[];t=np.arange(0,end+1,300.)
 v,e=x.integ(t);p=np.diff(e)/np.diff(v)
 assert np.isfinite(p).all()
 body=4*float(J[k]['per_card_headless_W'])
 chains=[]
 for c in groups[k]:
  a,b,T,L,P,Q=map(float,(c['start_s'],c['end_s'],c['T_s'],c['tL_s'],c['PH_W'],c['PL_W']))
  if a>=end:continue
  assert a>=300-1e-5 and b<=x.end+1e-4 and T>L>0
  chains.append((a,min(b,end),T,L,P,Q))
 assert all(a[1]<=b[0]+1e-6 for a,b in zip(chains,chains[1:]))
 half=.5*x.w*np.abs(x.slope)
 return p,chains,body,(x.p-half)[x.ok].min(),(x.p+half)[x.ok].max()
def expand(r,phase):
 p,ch,body,rmin,rmax=r;g=[]
 for j,w in enumerate(p):
  a=300*j;b=a+300
  if phase<0:g.append((a,b,w));continue
  q=[a,b]
  cc=[(l,h,T,L,P,Q) for l,h,T,L,P,Q in ch if l<b and h>a]
  for l,h,T,L,P,Q in cc:
   s=max(l,a);u=min(h,b)
   q.extend([s,u])
   h0=l-phase*T
   for n in range(int((s-h0)//T)-1,int((u-h0)//T)+2):
    for d in [0,L]:
     k=h0+n*T+d
     if s+1e-7<k<u-1e-7:q.append(k)
  q=sorted(set(q));local=[]
  for lo,hi in zip(q,q[1:]):
   m=(lo+hi)/2;z=w
   for l,h,T,L,P,Q in cc:
    if l<=m<h:
     z=Q if ((m-l)/T+phase)%1<L/T else P
     break
   local.append((lo,hi,z))
  # Preserve the allocated block energy, including edge cycles.
  f=300*w/sum((hi-lo)*v for lo,hi,v in local)
  for lo,hi,z in local:g.append((lo,hi,z*f))
 g.append((len(p)*300,86400.,body))
 return arr(g)
def median_rep(hist):
 m=np.median([r[0] for r in hist.values()])
 return min(hist,key=lambda k:(abs(hist[k][0]-m),k))
def generate(hist):
 rep=median_rep(hist);F=np.mean([r[0] for r in hist.values()])
 f={'constant':arr([[0,86400,F]]),'blocks':expand(hist[rep][1],-1)}
 b=f['blocks'];assert len(b)>=3
 f['matched']=arr([b[0],(300.,b[-1,0],b[1:-1,2].mean()),b[-1]])
 for i in range(4):f['phase'+str(i)]=expand(hist[rep][1],i*.25)
 return rep,f
def digestout(rep,f):
 return hashlib.sha256(rep.encode()+b''.join(i.tobytes() for i in f.values())).hexdigest()
def prepare():
 # Each run is processed separately as potential history. No array of the test run is passed to generate.
 profiles={k:(4*float(x['per_card_full_W']),phase_blocks(k)) for k,x in J.items()}
 known=defaultdict(set)
 for r in read(O/'audit/splits.csv'):
  if r['protocol']==protocol and r['role']=='train':known[r['split_id']].add(r['run_id'])
 templates={};plans=[];details=[];bounds=[];params=['T_s','D','PH_W','PL_W','tH_s','tL_s','amp_W']
 for k,c in cases.items():
  hist=c['donor_ids'].split('|')
  assert set(hist)<=known[protocol+'-'+k] and k not in hist
  pool={s:profiles[s] for s in hist}
  rep,fs=generate(pool)
  assert abs(fs['constant'][0,2]-float(c['full_W']))<1e-4
  dg=digestout(rep,fs)
  shadow=dict(profiles);shadow[k]=('erased','poison');again,trial=generate({s:shadow[s] for s in hist})
  assert digestout(again,trial)==dg
  present=[s for s in hist if s in cj];call=2*len(present)>len(hist)
  z=dict(run_id=k,split_id=protocol+'-'+k,donors='|'.join(hist),representative=rep,chain_donors='|'.join(present),threshold='strict majority',predict_chain=int(call),support=len(present),n=len(hist),share=len(present)/len(hist),plan_s=86400,after_history_W=profiles[rep][1][2],masked_same=True,digest=dg)
  if present:
   for p in params:z['estimate_'+p]=np.mean([float(cj[h][p]) for h in present])
  for method,f in fs.items():
   assert np.all(f[:,2]>=0) and abs(np.diff(f[:,:2]).sum()-86400)<1e-6
   assert np.allclose(f[1:,0],f[:-1,1],atol=1e-8)
   z['plan4_kWh_'+method]=(np.diff(f[:,:2])[:,0]@f[:,2])/3.6e6
   if method.startswith('phase') or method=='matched':assert abs(z['plan4_kWh_'+method]-z['plan4_kWh_blocks'])<1e-8
   if method=='constant' or (rep,method) in templates:continue
   if method.startswith('phase'):
    low,high=pool[rep][1][3:];mu=fs['blocks'][:-1,2];part=f[:-1];ids0=((part[:,0]+part[:,1])/600).astype(int)
    centre=mu[ids0];delta=part[:,2]-centre
    allowable=np.minimum(1.,np.where(delta>0,(high-centre)/np.maximum(delta,1e-9),(centre-low)/np.maximum(-delta,1e-9)))
    factor=np.ones(len(mu));np.minimum.at(factor,ids0,allowable)
    bounded=centre+delta*factor[ids0];ds=part[:,1]-part[:,0]
    residual=abs((bounded-part[:,2])@ds)
    assert bounded.min()>=low-1e-5 and bounded.max()<=high+1e-5 and residual<1e-5
    bounds.append(dict(donor=rep,method=method,observed_min_W=low,observed_peak_W=high,unrestricted_min_W=part[:,2].min(),unrestricted_peak_W=part[:,2].max(),high_excess_W=max(0,part[:,2].max()-high),low_excess_W=max(0,low-part[:,2].min()),n_adjusted=sum(factor<1-1e-8),min_factor=factor.min(),bounded_min_W=bounded.min(),bounded_peak_W=bounded.max(),residual_J=residual))
   templates[rep,method]=f
   for a,b,w in f:details.append((rep,method,a,b,w))
  plans.append(z)
 write(V/'amplitude.csv',bounds)
 write(V/'sealed.csv',plans);write(V/'templates.csv',details,['representative','method','start_s','end_s','power_W'])
 return plans,params,templates
def integrate(x,f,edges):
 # Integral of predicted plateaux on the shared support. Edges can fall in gaps.
 ends=f[:,1];p=f[:,2]
 v=x.integ(np.r_[0,ends])[0];energy=np.r_[0,np.cumsum(p*np.diff(v))]
 i=np.searchsorted(ends,edges,'left').clip(0,len(p)-1)
 return np.diff(energy[i]+p[i]*(x.integ(edges)[0]-v[i]))
def stats(p,sec,idx,th):
 ok=np.diff(idx)==1
 ramp=np.abs(np.diff(p))[ok]
 high=p>=th-1e-6
 runs=np.split(sec,np.flatnonzero(~ok|(np.diff(high)!=0))+1)
 return dict(peak=p.max(),floor=p.min(),amp=np.ptp(p),p95=M.wq(p,sec,[.95])[0],ramp=ramp.max() if len(ramp) else np.nan,residence=max(map(sum,runs)),duty=100*sec[high].sum()/sec.sum())
def evaluate():
 plans,params,templates=prepare()
 scores=[];truth=[];minute=[];dist=[];paired=[]
 special={'N10742833','N10742834','N10742937','N10742981','N10742982','N10742988','N10742992','N10742993','N10742994','N10742995','N10742996','N10743003','X04_083','X04_014','X04_019','X04_068','X04_116'}
 for z in plans:
  k=z['run_id'];r=J[k];x=raw.load(O,k,R);c=cases[k];rep=z['representative']
  a=dict(run_id=k,source=r['source'],business=r['task'],gpu=r['hardware'],cards=int(r['active_cards']))
  t=dict(**a,observed_chain=int(k in cj),predict_chain=z['predict_chain'],status=('predicted' if z['predict_chain'] else 'no_call')+('_visible' if k in cj else '_unseen'),conditional=int(k in cj and z['support']>0),donor=z['representative'],donor_has_chain=int(rep in cj))
  if t['conditional']:
   for p in params:
    t['actual_'+p]=float(cj[k][p]);t['ae_'+p]=abs(z['estimate_'+p]-t['actual_'+p])*(100 if p=='D' else 1)
  truth.append(t)
  assert x.end<86400
  edges=np.r_[np.arange(0,x.end,60.),x.end];v,j=x.integ(edges);v=np.diff(v);j=np.diff(j)
  n=len(v);ok=(v>=57-1e-7)&(np.diff(edges)>=60-1e-7)
  F=float(c['full_W']);h=float(c['body_W']);d=float(c['d_s'] or 0);e=float(c['e_Wh'] or 0)
  fs={'constant':arr([[0,86400,F]])}
  for name in ['blocks','matched','phase0','phase1','phase2','phase3']:fs[name]=templates[rep,name]
  pred={name:integrate(x,f,edges) for name,f in fs.items()}
  if d>0 and h-3600*e/d>=0:pred['entry']=v*h-np.diff(x.integ(np.minimum(edges,d))[0])*3600*e/d
  else:pred['entry']=v*h
  if k in special:
   for l,(aa,bb) in enumerate(zip(edges,edges[1:])):
    minute.append(dict(**a,start_s=aa,end_s=bb,valid_s=v[l],eligible=ok[l],actual_W=j[l]/v[l] if v[l] else None,**{m:b[l]/v[l] if v[l] else None for m,b in pred.items()}))
  for size in [1,15,60]:
   m=n//size
   def merge(y):return y[:m*size].reshape(m,size).sum(1)[idx]
   idx=np.where(ok[:m*size].reshape(m,size).all(1))[0]
   if not len(idx):continue
   sec=merge(v);actual=merge(j)/sec;tt=stats(actual,sec,idx,F)
   points=(np.arange(100)+.5)/100;u=M.wq(actual,sec,points)
   keep={}
   for name,b in pred.items():
    y=merge(b)/sec
    if name=='constant':
     assert np.abs(y-F).max()<1e-6
     y=np.full_like(y,F)
    w=stats(y,sec,idx,F);p=M.wq(y,sec,points)
    if name=='constant':assert abs(w['duty']-100)<1e-6
    detail=dict(**a,scale_s=60*size,method=name,donor=rep,n=len(idx),valid_s=sec.sum(),card_h=sec.sum()*x.n*4/3600,ldc_W=np.mean(abs(p-u)),abs_group_kWh=abs((y-actual)@sec)*x.n/3.6e6,all_abs_group_kWh=abs(b.sum()-j.sum())*x.n/3.6e6,offset0_mae_W=abs(y-actual)@sec/sec.sum(),offset0_worst_W=max(abs(y-actual)))
    for s in tt:detail['actual_'+s]=tt[s];detail['pred_'+s]=w[s];detail['ae_'+s]=abs(w[s]-tt[s])
    scores.append(detail);keep[name]=detail
    if k in special and size==1:
     for pt,b0,b1 in zip(points,u,p):dist.append((k,name,1-pt,b0,b1))
   for start,end in [('constant','blocks'),('entry','blocks'),('matched','blocks')]+[('blocks','phase'+str(i)) for i in range(4)]+[('constant','entry')]:
    paired.append(dict(**a,scale_s=60*size,reference=start,candidate=end,card_h=keep[start]['card_h'],**{col:keep[start][col]-keep[end][col] for col in ['ldc_W','abs_group_kWh','ae_peak','ae_ramp','ae_residence','ae_duty','offset0_mae_W','offset0_worst_W']}))
 write(V/'truth.csv',truth);write(V/'scores.csv',scores);write(V/'minutes.csv',minute);write(V/'duration.csv',dist,['run_id','method','exceedance','actual_W','pred_W'])
 d=pd.DataFrame(paired);write(V/'paired.csv',d)
 write(V/'summary.csv',summarize(d,['source','business','scale_s','reference','candidate'],['ldc_W','abs_group_kWh','ae_peak','ae_ramp','ae_residence','ae_duty','offset0_mae_W','offset0_worst_W'],paired=True))
 print(pd.DataFrame(truth).groupby(['source','business'])[['observed_chain','predict_chain','conditional','donor_has_chain']].sum())
 print(d[(d.scale_s==60)&d.candidate.isin(['blocks','phase0'])].groupby(['business','candidate'])[['ldc_W','ae_duty','ae_ramp','offset0_mae_W']].mean())
if __name__=='__main__':evaluate()
