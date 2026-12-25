"""R02 Counterfactuals on identical valid time, using original linear integrals."""
from raw import *
from baseline import rows
from collections import defaultdict,Counter
import math, itertools
def emit(file,keys,data):
 with file.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(keys.split())
  for z in data:w.writerow([('' if not np.isfinite(t) else format(t,'.13g')) if isinstance(t,(float,np.floating)) else t for t in z])
def med(v,w):
 i=np.argsort(v);q=np.cumsum(w[i]);return v[i[np.searchsorted(q,q[-1]/2)]]
def isolation(x,a,b,d):
 # Positive evidence of a neighbour survives censoring, absence requires continuous support.
 v,_=x.sums(a-d,b+d)
 near=np.zeros(len(a),bool)
 near[1:]|=a[1:]-b[:-1]<d
 near[:-1]|=a[1:]-b[:-1]<d
 return np.where(near,'cluster',np.where(v>=b-a+2*d-1e-6,'isolated','unknown'))
def support(x,r,rule,m,l,streams):
 a,b=x.e[r.i],x.e[r.j];n=len(a)
 e=x.e;short=(b-a)<5
 assert np.all(b>a) and np.all(a[1:]>=b[:-1])
 trunc=(r.i==0)|(r.j==len(x.p))|~x.ok[(r.i-1).clip(0)]|~x.ok[r.j.clip(max=len(x.p)-1)]
 edge=(r.i==0)|(r.j==len(x.p))
 ids=[isolation(x,a,b,d) for d in (30,60,90)]
 ref=np.full((n,2),np.nan);why=np.full(n,'eligible',dtype=object)
 # Non-valley support excludes even sub-minimum crossings of either rule.
 mask=x.ok&~m.low&~l.low
 W=mask*x.w
 half=max(60,8*x.dt);minimum=max(3,2*x.dt)
 bounds=np.unique(np.clip([0,300,x.end-60,x.end] if x.s else [0,x.end],0,x.end))
 # Broad clock bands for sensitivity, plus bilateral platform screen for primary.
 stages=[]
 for lo,hi in zip(bounds[:-1],bounds[1:]):
  w=x.part(lo,hi)*mask
  stages.append(np.dot(x.p,w)/w.sum() if w.sum()>0 else np.nan)
 main=np.zeros_like(x.p,bool)
 for i,j in zip(m.i,m.j):main[i:j]=True
 st=[];pos=[];ov=[];det=[]
 for k,(i,j,u,v) in enumerate(zip(r.i,r.j,a,b)):
  band=int(np.searchsorted(bounds,u,'right')-1);lo,hi=bounds[band:band+2]
  st.append(band)
  coincides=bool(main[i:j].any());ov.append(coincides)
  left=max(lo,u-half);right=min(hi,v+half)
  ii=max(0,e.searchsorted(left,'right')-1);jj=e.searchsorted(right)
  # Use original durations within each available flank.
  sl=slice(ii,jj);wp=np.minimum(right,e[ii+1:jj+1])-np.maximum(left,e[ii:jj]);wp*=mask[sl]
  L=wp[:i-ii];H=wp[j-ii:]
  if edge[k]:why[k]='record_edge'
  elif trunc[k]:why[k]='gap_cut'
  elif short[k] and coincides:why[k]='main_long_overlap'
  elif v>hi+1e-7:why[k]='cross_band'
  elif min(L.sum(),H.sum())<minimum:why[k]='weak_flank'
  else:
   y=x.p[sl];le=med(y[:i-ii],L);ri=med(y[j-ii:],H)
   if abs(le-ri)>.10*max(le,ri):why[k]='platform_change'
   else:ref[k]=[med(y,wp),stages[band]]
  pos.append(int(i+np.argmin(x.p[i:j])))
 if n:
  point=x.mid[pos];nc=np.zeros(n,int)
  for t,v,g in streams:
   if g:
    for card in v.T:nc+=(np.interp(point,t,card)<350)
  pw=(x.J[r.j]-x.J[r.i])/(b-a)
  for k,(u,v) in enumerate(zip(a,b)):
   level=ref[k,0];den=level if level>1e-8 else np.nan
   det.append([x.key,rule,u,v,v-u,'short' if short[k] else 'long',bool(trunc[k]),ov[k],*(p[k] for p in ids),st[k],why[k],pw[k],x.p[pos[k]],level,ref[k,1],level-pw[k],100*(level-pw[k])/den,point[k],nc[k],4*x.n,nc[k]==4*x.n])
 return a,b,ref,short,ids,why,np.array(st),det
def windows(x,d,origin,threshold):
 a=np.arange(origin,x.end,d);b=np.minimum(x.end,a+d)
 w,j=x.sums(a,b);v,_=x.sums((a[:,None]+np.arange(0,d,60)).ravel(),(a[:,None]+np.arange(60,d+60,60)).ravel())
 full=b-a>=d-1e-7;enough=(v.reshape(-1,d//60)>=60*threshold-1e-6).all(1)
 masks={'native' if d==60 else 'common':full&enough,'tail':~full&(w>1e-7),'all_valid':w>1e-7,'first900':full&enough&(b<=900+1e-7),'body':full&enough&(a>=300)&(b<=x.end-60+1e-7)}
 if d==60:
  z=(len(a)//15)*15;sel=np.zeros(len(a),bool);sel[:z]=np.repeat((full&enough)[:z].reshape(-1,15).all(1),15);masks['common']=sel
 return a,b,w,j,masks
def change(x,a,b,level,t):
 # Prefix of exact intersections. No uniform averaging across a boundary.
 if not len(a):return np.zeros_like(t),np.zeros_like(t)
 sv,sj=x.integ(a);ev,ej=x.integ(b);dur=ev-sv;loss=level*dur-(ej-sj)
 i=a.searchsorted(t,'right')-1;u=i.clip(min=0)
 w,f=x.integ(np.minimum(t,b[u]))
 return np.where(i>=0,np.r_[0,dur.cumsum()][u]+(w-sv[u]),0),np.where(i>=0,np.r_[0,loss.cumsum()][u]+level[u]*(w-sv[u])-(f-sj[u]),0)
def quiet(x,l,m):
 # Replacing entire continuous quiet two-minute blocks with their own mean keeps energy.
 a=[];b=[];z=[]
 for u in np.arange(0,x.end-120+1e-7,120):
  v=u+120;i=x.e.searchsorted(u,'right')-1;j=x.e.searchsorted(v)
  if not x.ok[i:j].all() or l.low[i:j].any() or m.low[i:j].any() or x.dt*8>120:continue
  _,J=x.sums(u,v);mu=J/120
  t=x.p[i:j];r=abs(x.slope[i:j])*x.w[i:j]/2
  if (t+r).max()-(t-r).min()<=.10*mu:
   a.append(u);b.append(v);z.append(mu)
 return np.array(a),np.array(b),np.array(z)
def compute(task):
 R,O,rec=task
 M=setup(R);x=load(O,rec['run_id'],R);x.q=M.wq(x.p,x.v,[.05,.5,.95])
 main=M.getlow(x,'main');local=M.getlow(x,'local70')
 streams=M.rawdata(rec,R)
 domain='node4_mean' if x.s else 'export4'
 D=[];E=[];C=[];B=[];S=[];Z=[]
 refbase='../results/local_dips.csv'
 levels={(d,o,t):windows(x,d,o,t) for d in [60,900] for o,t in [(0,.95),(30,.95),(0,.99)]}
 def score(family,ref,a,b,lev):
  for (d,o,t),(A,F,w,j,scopes) in levels.items():
   if ref not in ['median','own_mean'] and (o or t>.95):continue
   if (o or t>.95) and family not in ['isolated','cluster','main_long','local_short','short60','long60']:continue
   u=np.r_[A,F[-1]];vv,ee=change(x,a,b,lev,u)
   dw=np.diff(vv);delta=np.diff(ee)
   dp=np.divide(delta,w,out=np.zeros_like(w),where=w>1e-7)
   hit=dw>1e-7
   if not o and t==.95 and ref in ['median','own_mean']:
    for k in np.flatnonzero(hit):
     B.append([x.key,domain,family,d,A[k],F[k],w[k],dw[k],j[k]/w[k],dp[k],delta[k]/3600,bool(scopes['common'][k]),bool(scopes['tail'][k])])
   for name,sel in scopes.items():
    if (o or t>.95) and name not in ['common','native']:continue
    ns=int(sel.sum());z=sel&hit;v=w[sel].sum();h=w[z].sum();energy=j[sel].sum();dj=delta[sel].sum();absj=abs(delta[sel]).sum()
    worst=np.argmax(np.where(sel,abs(dp),-1))
    S.append([x.key,domain,family,ref,'common_elapsed','smooth' if ref=='own_mean' else 'fill',len(a),dw[sel].sum(),d,name,ns,z.sum(),v,dj/3.6e6,100*dj/energy if energy>1e-7 else None,absj/v if v else None,abs(delta[z]).sum()/h if h else None,abs(dp[worst]) if ns else None,A[worst] if z.any() else None,'仅可替换支持，未识别部分不计','按用途核容差','results/omit/events.csv' if ref!='own_mean' else ('results/omit/quiet.csv' if family=='quiet120' else 'results/episodes.csv'),o,t,absj/3.6e6,rec['task'],4*x.n,x.n*dj/3.6e6,h])
 for rule,r in [('local70',local),('main',main)]:
  a,b,refs,short,ids,why,stage,detail=support(x,r,rule,main,local,streams)
  E.extend(detail);good=np.isfinite(refs[:,0])
  cases={'local_short':short,'local_long':~short,'isolated':short&(ids[1]=='isolated'),'cluster':short&(ids[1]=='cluster'),'unknown':short&(ids[1]=='unknown')} if rule=='local70' else {'main_long':~short}
  for fam,sel in cases.items():
   supported=(not (fam in ['local_short','isolated','cluster','unknown'] and 2*x.dt>=5))
   for kind,g in [('detected',sel),('eligible',sel&good)]:
    count=np.bincount((a[g]//900).astype(int),minlength=1)
    C.append([x.key,rec['task'],4*x.n,rule,fam,kind,supported,x.dt,x.sec,g.sum(),g.sum()*3600/x.sec,max(count),int(count.argmax())*900 if g.any() else '',(b[g]-a[g]).sum(),100*(b[g]-a[g]).sum()/x.sec,((why=='gap_cut')&g).sum(),((why=='record_edge')&g).sum(),((why=='platform_change')&g).sum(),((why=='main_long_overlap')&g).sum(),sum(detail[i][-1] for i in np.flatnonzero(g))])
   if not supported or not (sel&good).any():continue
   g=sel&good
   for c,name in enumerate(['median','stage_mean']):score(fam,name,a[g],b[g],refs[g,c])
  if rule=='local70':
   for t,h in zip([30,60,90],ids):
    for state in ['isolated','cluster','unknown']:
     sel=short&(h==state);g=sel&good
     cost=(refs[g,0]*(b[g]-a[g])-x.sums(a[g],b[g])[1]).sum()
     D.append([x.key,rec['task'],t,state,x.dt*2<5,sel.sum(),g.sum(),(b[g]-a[g]).sum(),cost/3600,100*cost/x.J[-1]])
 a,b,lev=quiet(x,local,main)
 if len(a):
  Z.extend([[x.key,u,v,w] for u,v,w in zip(a,b,lev)])
  score('quiet120','own_mean',a,b,lev)
 if rec['task']=='SD':
  for typ in ('short60','long60'):
   runs=[z for z in rows(O/'results/episodes.csv') if z['run_id']==x.key and z['rule']==typ]
   if runs:
    a,b=np.array([[float(z['start_s']),float(z['end_s'])] for z in runs]).T
    assert (a[1:]>=b[:-1]).all()
    w,j=x.sums(a,b);score(typ,'own_mean',a,b,j/w)
 return E,C,S,B,D,Z

if __name__=='__main__':
 R,O=cli();M=setup(R)
 files=[r for r in M.catalogue(R) if r['quality']!='PASS_LIMITED']
 folder=O/'results/omit';folder.mkdir(exist_ok=True,parents=True)
 sets=[[] for _ in range(6)]
 with ProcessPoolExecutor(3) as pool:
  for h,out in enumerate(pool.map(compute,[(R,O,r) for r in files])):
   for total,part in zip(sets,out):total.extend(part)
   if h%20==0:print(h,flush=True)
 E,C,S,B,D,Z=sets
 emit(folder/'events.csv','run_id rule start_s end_s duration_s size censored main_overlap near30 near60 near90 band reason observed_W low_midpoint_W median_W stage_mean_W depth_W depth_pct trough_at_s cards_below350 active_cards simultaneous',E)
 emit(folder/'frequency.csv','run_id task cards rule family subset detectable dt_s valid_s count per_h max_count_900_s max_count_origin_s occupied_s share_pct gap_cut record_edge platform_change main_long_overlap simultaneous_n',C)
 emit(folder.parent/'omission.csv','run_id domain family reference mask scenario n_events affected_s scale_s scope bins affected_bins valid_s delta_kWh delta_pct mae_W affected_mae_W worst_abs_W worst_start_s limitations decision evidence origin_s threshold abs_kWh task cards group_delta_kWh affected_bins_valid_s',S)
 emit(folder/'affected.csv','run_id domain family scale_s start_s end_s valid_s affected_s actual_W delta_W delta_Wh common tail',B)
 emit(folder/'neighborhood.csv','run_id task half_s classification detectable count eligible affected_s delta_Wh delta_pct',D)
 emit(folder/'quiet.csv','run_id start_s end_s equivalent_W',Z)
 print([len(v) for v in sets])
