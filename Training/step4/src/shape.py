"""Within-job expression study, conditional on the measured support; never a predictor."""
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace as NS
import argparse,sys,os,csv,math
import numpy as np
import pandas as pd

def read(p):
    with p.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def emit(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    d=pd.DataFrame(data)
    d.to_csv(p,index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.15g')
def div(a,b):
    return np.divide(a,b,out=np.full_like(a,np.nan,dtype=float),where=b>1e-7)
def weighted(y,s):
    return y@s/s.sum()
def avg(x,a,b):
    w,j=x.sums(a,b)
    return j/w if w>1e-8 else np.nan

# Post hoc conditioning. Patches use half-open support and optional equal-energy cycles.
def stair(x,pieces):
    # List of disjoint plateaus; anything outside the patches retains measured energy.
    if not pieces:return lambda t:x.integ(t)[1]
    a,b,h=np.asarray(pieces,dtype=float).T
    assert np.all(np.isfinite(h)) and min(h)>=0 and np.all(b>=a) and np.all(b[:-1]<=a[1:]+1e-7)
    va,ja=x.integ(a);vb,jb=x.integ(b)
    d=np.r_[0,np.cumsum((vb-va)*h-(jb-ja))]
    def cum(t):
        j=np.searchsorted(a,t,'right')-1;i=j.clip(min=0)
        vc,jc=x.integ(np.minimum(t,b[i]))
        return x.integ(t)[1]+np.where(j<0,0,d[i]+h[i]*(vc-va[i])-(jc-ja[i]))
    return cum
def split_cycles(x,p,a,b):
    # Cycle lows start at measured first valley. Last segment may be clipped for G.
    l=math.floor((a-p.lo)/p.T)-1;r=math.ceil((b-p.lo)/p.T)+1
    t=p.lo+np.arange(l,r)*p.T
    z=np.column_stack((t,t+p.L)).ravel()
    k=(z>a+1e-8)&(z<b-1e-8)
    z=np.r_[a,z[k],b]
    low=(((z[:-1]+z[1:])*.5-p.lo)%p.T)<p.L
    return z[:-1],z[1:],np.where(low,p.PL,p.PH)
def clipchain(x,c,a,b):
    # Keep only whole original cycles, never impute across censored ends.
    m=(x.e[c.u]>=a-1e-8)&(x.e[c.v]<=b+1e-8)
    if m.sum()<3:return None
    q=NS(**{k:getattr(c,k)[m] for k in 'T D H L eh el PH PL amp u v z'.split()})
    q.lo=x.e[q.u[0]];q.hi=x.e[q.v[-1]]
    return q
def estimate(x,c):
    n=len(c.T);T=(c.hi-c.lo)/n;L=c.L.sum()/n;H=T-L
    PL=c.el.sum()/c.L.sum();PH=c.eh.sum()/c.H.sum();D=H/T
    assert (L>0 and H>0 and PH>0 and PL>=0)
    return NS(lo=c.lo,hi=c.hi,n=n,PL=PL,PH=PH,L=L,H=H,T=T,D=D,mu=D*PH+(1-D)*PL)
def check_chain(x,c,idx,dest):
    p=estimate(x,c);n=p.n;early=n//2
    fitJ=p.L*p.PL+p.H*p.PH
    drift=np.median(c.T[early:])/np.median(c.T[:early])-1
    iqr=lambda a:np.subtract(*np.quantile(a,[.75,.25]))
    stable=n>=6 and abs(drift)<=.20 and iqr(c.T)<=.20*np.median(c.T) and iqr(c.D)<=.15 and iqr(c.amp)<=.30*np.median(c.amp)
    w,j=x.sums(p.lo,p.hi)
    assert abs(w-p.T*n)<1e-6 and abs(j-fitJ*n)<1e-4
    row=dict(run_id=x.key,chain_id=idx,start_s=p.lo,end_s=p.hi,n=n,rule='local70' if x.s else 'main',
           T_s=p.T,tL_s=p.L,tH_s=p.H,PL_W=p.PL,PH_W=p.PH,D=p.D,level_W=p.mu,amp_W=p.PH-p.PL,
           drift_pct=drift*100,T_iqr_s=iqr(c.T),stable=bool(stable),energy_J=j,formula_J=n*p.T*p.mu,
           residual_J=n*fitJ-j,valid_s=w,median_dt_s=x.dt)
    for name,vs,est in [('T_s',c.T,p.T),('tH_s',c.H,p.H),('tL_s',c.L,p.L),('D_pp',100*c.D,100*p.D),
                        ('PH_W',c.PH,p.PH),('PL_W',c.PL,p.PL),('amp_W',c.amp,p.PH-p.PL),('J',c.el+c.eh,fitJ)]:
        row['mae_'+name]=np.mean(abs(vs-est))
    rec=dest['cycles']
    for i,u in enumerate(c.u):
        rec.append(dict(run_id=x.key,chain_id=idx,cycle=i+1,start_s=x.e[u],end_low_s=x.e[c.z[i]],end_s=x.e[c.v[i]],
                        T_s=c.T[i],D=c.D[i],PH_W=c.PH[i],PL_W=c.PL[i],actual_J=c.el[i]+c.eh[i],fit_J=fitJ,
                        actual_identity_error_J=c.T[i]*(c.D[i]*c.PH[i]+(1-c.D[i])*c.PL[i])-c.el[i]-c.eh[i],
                        fit_error_J=fitJ-c.el[i]-c.eh[i]))
    dest['chains'].append(row)
    return p

class Modes:
    def __init__(self,x,main,chains,dest):
        self.x=x;self.dest=dest
        self.chains=chains
        u=x.e[main.i];v=x.e[main.j]
        # Head defined by intersection of qualifying low events and first 300 s.
        g=(u<300);self.d=d=(np.minimum(v[g],300)-u[g]).sum()
        j=x.sums(u[g],np.minimum(v[g],300))[1].sum()
        self.body=(x.J[-1]-j)/(x.sec-d) if x.sec>d+1e-7 else x.mu
        self.head=j/d if d>0 else self.body
        self.e=(self.body-self.head)*d/3600.
        assert self.head>=0 and self.body>=0
        if d>0:
            i=int(np.searchsorted(x.V,d))-1
            self.post=x.e[i]+d-x.V[i]
            assert abs(x.integ(self.post)[0]-d)<1.e-6
        else:self.post=0.
        # Right record boundary has no externally given end.
        self.lows=[(a,b) for a,b in zip(u,v) if a>=300 and b<x.end-1e-7 and (not x.s or b-a>=30)]
        self.modes={};self.info={};self.log=[]
    def put(self,name,segments,branch='',why='',closure=True):
        x=self.x;powers=[];valid=0
        for k,t in enumerate(sorted(segments,key=lambda d:d['a'])):
            a=t['a'];b=t['b'];w,j=x.sums(a,b)
            valid+=w
            cyc=t.get('p')
            if cyc is not None:
                lo,hi,y=split_cycles(x,cyc,a,b)
                scale=t.get('ratio',1.)
                energies=x.sums(lo,hi)[0]*y*scale
                powers.extend(zip(lo,hi,y*scale))
                z=energies.sum()
                if name!='G':assert abs(j-z)<.0001,(x.key,name,j-z)
            else:
                powers.append((a,b,t['mu']));z=w*t['mu']
            self.dest['intervals'].append(dict(run_id=x.key,method=name,order=k+1,stage=t['label'],start_s=a,end_s=b,valid_s=w,
                level_W=t['mu'],observed_J=j,estimated_J=z,change_J=z-j,
                phase_low_s=cyc.lo if cyc else None,T_s=cyc.T if cyc else None,tL_s=cyc.L if cyc else None,
                PL_W=cyc.PL*scale if cyc else None,PH_W=cyc.PH*scale if cyc else None,ratio=scale if cyc else None))
        f=stair(x,powers)
        if not name.startswith('s_') and name!='rare':
            assert abs(x.sec-valid)<1e-6,(x.key,name,x.sec,valid)
        de=float(f(x.end)-f(0.)-x.J[-1])
        if closure:assert abs(de)<.0001,(x.key,name,de)
        self.info[name]=dict(run_id=x.key,method=name,actual_branch=branch or name,fallback_reason=why,
           n_intervals=len(segments),n_chain=sum('p' in t for t in segments),valid_s=x.sec,span_s=x.end,
           head_s=self.d,head_equiv_end_s=self.post,head_W=self.head,body_W=self.body,head_e_Wh=self.e,full_W=x.mu,
           total_delta_J=de,domain='node4_mean' if x.s else 'export4')
        self.modes[name]=f
    def region(self,lo,hi,level,patch,local=False):
        x=self.x
        chains=([clipchain(x,c,lo,hi) for c in self.chains] if local else self.chains) if level in ('E','P') else []
        pieces=[]
        for c in chains:
            if c is None:continue
            p=estimate(x,c)
            pieces.append(dict(a=p.lo,b=p.hi,mu=p.mu,label='chain',**({'p':p} if patch else {})))
        if level in ('L','P'):
            for a,b in self.lows:
                a=max(lo,a);b=min(hi,b)
                if a>=b-1e-7 or any(q['a']<b-1e-7 and q['b']>a+1e-7 for q in pieces):continue
                pieces.append(dict(a=a,b=b,label='long_low',mu=avg(x,a,b)))
        pieces.sort(key=lambda t:t['a'])
        # Within one region the ordinary portions share their weighted mean.
        ends=[lo]+[q['b'] for q in pieces]
        starts=[q['a'] for q in pieces]+[hi]
        w,j=x.sums(ends,starts);assert min(w)>=-1e-7
        if local:base=j.sum()/w.sum() if w.sum()>1e-7 else None
        else:
            # Keep equivalent startup energy fixed. Refit only the level outside head and patches.
            resid=x.J[-1]-self.head*self.d-sum((q['b']-q['a'])*q['mu'] for q in pieces)
            base=resid/w.sum() if w.sum()>1e-7 else None
        for a,b,s in zip(ends,starts,w):
            if b>a+1e-7 and s>1e-7:
                pieces.append(dict(a=a,b=b,mu=base,label='ordinary'))
        return pieces
    def generate(self,episodes,rare):
        x=self.x
        full=[dict(label='constant',a=0.,b=x.end,mu=x.mu)]
        self.put('F',full)
        self.put('H',[dict(label='headless',a=0.,b=x.end,mu=self.body)],'H' if self.d else 'F','' if self.d else '无合格首谷',False)
        head=[dict(label='start',a=0.,b=self.post,mu=self.head)] if self.d else []
        self.put('A',head+[dict(label='ordinary',a=self.post,b=x.end,mu=self.body)],'A' if head else 'F','' if head else '无合格首谷')
        if self.chains:
            p=estimate(x,max(self.chains,key=lambda c:len(c.T)))
            a,b,y=split_cycles(x,p,0.,x.end)
            scale=x.J[-1]/(x.sums(a,b)[0]@y)
            self.put('G',[dict(label='global',a=0.,b=x.end,mu=x.mu,p=p,ratio=scale)])
        else:self.put('G',full,'F','无合格链')
        def run(local):
            for m in (['F'] if local else [])+['L','E','EC','P','PC']:
                regions=episodes if local else [(self.post,x.end)]
                seg=[s for a,b in regions for s in self.region(a,b,m[0],m.endswith('C'),local)]
                haslow=any(t['label']=='long_low' for t in seg)
                haswave=any(t['label']=='chain' for t in seg)
                branch=('P' if haslow else 'E')+('C' if m.endswith('C') else '') if haswave else 'L' if haslow else 'F' if local or not head else 'A'
                why=[]
                if m[0] in 'LP' and not haslow:why.append('无独立长台')
                if m[0] in 'EP' and not haswave:why.append('无合格链')
                if not local and not head:why.append('无合格首谷')
                prefix='s_' if local else ''
                self.put(prefix+m,seg if local else head+seg,prefix+branch,'|'.join(why))
        run(False)
        if episodes:run(True)
        if rare:self.put('rare',[dict(label='rare_fill',a=a,b=b,mu=z) for a,b,z in rare],closure=False)
        self.dest['branches'].extend(self.info.values())
        return self.modes


def bins(x,d,o=0):
    if d==0:
        a=np.array([0.]);b=np.array([x.end])
    else:
        a=np.arange(o,x.end,d,dtype=float);b=np.minimum(a+d,x.end)
    w,j=x.sums(a,b);tail=b-a<d-1e-7
    if d>=60:
        t=a[:,None]+np.arange(0,d,60)
        m=np.min(x.sums(t,t+60)[0],axis=1)/60
    else:m=w/(b-a)
    valid=(~tail)&(m>=.95-1e-8) if d else w>1e-7
    strict=(~tail)&(m>=.99-1e-8)
    return NS(a=a,b=b,w=w,y=div(j,w),min_cov=m,ok=valid,strict=strict,tail=tail,o=o,d=d)
def metrics(g,est,eligible,n):
    k=np.flatnonzero(eligible);s=g.w[k];y=g.y[k];p=est[k];h=s.sum()
    q=dict(n_windows=len(k),valid_s=h,card_h=h*4*n/3600)
    if not len(k):return dict(**q,status='无合格窗')
    e=p-y;absolute=np.abs(e);i=np.argmax(absolute);adj=np.diff(k)==1
    def ramp(z):
        return np.max(np.abs(np.diff(z)[adj])) if adj.any() else None
    def delta(a,b):
        return a-b if a is not None and b is not None else None
    q.update(status='ok',mae_W=weighted(absolute,s),bias_W=weighted(e,s),worst_W=absolute[i],
            worst_start_s=g.a[k[i]],worst_end_s=g.b[k[i]],actual_kWh=y@s/3.6e6,estimated_kWh=p@s/3.6e6,
            signed_kWh=e@s/3.6e6,abs_kWh=np.abs(e@s/3.6e6),sum_abs_kWh=absolute@s/3.6e6,
            group_delta_kWh=n*(e@s/3.6e6),rel_pct=100*(e@s)/(y@s) if y@s>1e-5 else None)
    if g.d and len(k):
        q.update(peak_W=y.max(),est_peak_W=p.max(),peak_bias_W=p.max()-y.max(),min_W=y.min(),est_min_W=p.min(),
                 ramp_W=ramp(y),est_ramp_W=ramp(p),ramp_bias_W=delta(ramp(p),ramp(y)),adjacent_pairs=adj.sum())
        if len(k)>1:q.update(swing_W=np.ptp(y),est_swing_W=np.ptp(p))
    return q
def score(x,item,modes,dest):
    common=dict(run_id=x.key,domain='node4_mean' if x.s else 'export4',source=item['source'],business=item['task'],
        cards=4*x.n,gpu=item['hardware'])
    specs=[(0,0),(60,0),(900,0),(3600,0),(900,30),(3600,30)]
    if x.dt<=1 and x.s:specs.append((1,0))
    for d,o in specs:
        g=bins(x,d,o)
        by={name:div(f(g.b)-f(g.a),g.w) for name,f in modes.items()}
        masks={'whole' if not d else ('shift30' if o else 'main'):g.ok}
        if d>=60 and not o:
            masks['tail']=g.tail&(g.w>1e-7)
            masks['cov99']=g.strict
            if d==60:
                ng=15
                masks['matched15']=np.repeat(np.pad(g.ok,(0,(-len(g.ok))%ng)).reshape(-1,ng).all(axis=1),ng)[:len(g.ok)]
        for name,y in by.items():
            for key,mask in masks.items():
                dest['scores'].append(dict(**common,method=name,scale_s=d,origin_s=o,slice=key,**metrics(g,y,mask,x.n)))
        keep=np.arange(len(g.a)) if d!=1 else np.flatnonzero((x.key=='N10742937')&(g.a>=11640)&(g.b<=11880))
        for i in keep:
            row=dict(run_id=x.key,domain=common['domain'],scale_s=d,origin_s=o,start_s=g.a[i],end_s=g.b[i],valid_s=g.w[i],
               tail=g.tail[i],min_cov=g.min_cov[i],eligible=g.ok[i],eligible99=g.strict[i] if d else None,actual_W=g.y[i])
            row.update({k+'_W':v[i] for k,v in by.items()})
            dest['windows' if d!=1 else 'detail937'].append(row)
            if d==60:
                dest['overlay'].append(dict(run_id=x.key,start_s=g.a[i],end_s=g.b[i],valid_s=g.w[i],
                          actual_W=g.y[i],post_W=by['PC'][i],eligible=g.ok[i]))

def x_history(R,O,tr,rec,dest):
    # Relearn the historical M1 and M2 parameters on prefix only. Do not call the old power predictor.
    streams=tr.rawdata(rec,R);full=tr.Trace(rec,streams)
    pre=tr.Trace(rec,streams,full.end/2)
    main=tr.getlow(pre,'main')
    c=tr.best(tr.packs(pre,main))
    a=pre.e[main.i];b=np.minimum(pre.e[main.j],300.)
    v,j=pre.sums(a[b>a],b[b>a])
    body=(pre.J[-1]-j.sum())/(pre.sec-v.sum())
    cut=full.test_start
    ylo,yhi=full.mask();sel=(yhi>cut)
    k=full.key
    hdr=dict(run_id=k,train_end_s=pre.end,test_start_s=cut,true_half_s=full.end/2,domain='export4',n_prefix_dips=len(a),
             T_s=np.median(c.T) if c else None,n_prefix_cycles=len(c.T) if c else None,
             head_s=v.sum(),body_W=body,dt_s=pre.dt,phase_high_s=pre.e[c.z[0]] if c else None)
    if c:
        p=NS(T=np.median(c.T),PL=c.el.sum()/c.L.sum(),PH=c.eh.sum()/c.H.sum(),D=np.median(c.D),
             phi=pre.e[c.z[0]])
        p.L=p.T*(1-p.D)
        hdr.update(PL_W=p.PL,PH_W=p.PH,D=p.D)
    curves={'M1':lambda t:body*full.integ(np.maximum(cut,t))[0]}
    if c:
        for name,phase in zip(('M2','phase1','phase2','phase3'),(0,.25,.50,.75)):
            p.lo=p.phi+p.T*phase-p.L
            lo,hi,yy=split_cycles(full,p,0.,full.end)
            curves[name]=stair(full,list(zip(lo,hi,yy)))
    for d in (60,900):
        for o in (0,30):
            g=bins(full,d,o)
            a=np.maximum(cut,g.a);b=np.maximum(cut,g.b)
            g.w,j=full.sums(a,b)
            g.y=div(j,g.w)
            minute=np.arange(o,full.end,60.)
            w=full.sums(np.maximum(cut,minute),np.maximum(cut,minute+60))[0]
            for th in ([.95] if o else [.95,.99]):
                m=(w>=60*th-1.e-7)&(minute>=full.end/2)&(minute+60<=full.end+1e-7)
                quarters=np.pad(m,(0,(-len(m))%15)).reshape(-1,15).all(1)
                ok=quarters if d==900 else np.repeat(quarters,15)[:len(m)]
                for name in ('M1','M2','phase1','phase2','phase3'):
                    row=dict(**hdr,scale_s=d,origin_s=o,cov=th,method=name)
                    if name not in curves:
                        row.update(status='前半无合格链',n_windows=0)
                    else:
                        est=div(curves[name](b)-curves[name](a),g.w)
                        row.update(metrics(g,est,ok,1))
                        for i in np.flatnonzero(ok):
                            dest['x04_windows'].append(dict(run_id=k,method=name,scale_s=d,origin_s=o,cov=th,
                                  start_s=g.a[i],end_s=g.b[i],valid_s=g.w[i],actual_W=g.y[i],estimated_W=est[i]))
                    dest['x04_B'].append(row)

def link_gaps(x,main,m,episodes,dest):
    # Exploratory sensitivity after seeing the 988 failure. Step3 bridge rule,
    # never evaluate through missing support. No modification of original P or PC.
    aa=main.a;bb=main.b
    link=(x.e[aa[1:]]-x.e[bb[:-1]]<=.5+1e-7)&(x.V[aa[1:]]==x.V[bb[:-1]])
    cuts=np.r_[0,np.flatnonzero(~link)+1,len(aa)]
    prev=m.lows;linked=[]
    for i,j in zip(cuts,cuts[1:]):
        if j<=i:continue
        l=aa[i];r=bb[j-1];u=x.e[l];v=x.e[r];s=x.V[r]-x.V[l]
        if s>=30 and u>=300 and v<x.end-1e-7:
            linked.append((u,v))
            dest['gap_rule'].append(dict(run_id=x.key,start_s=u,end_s=v,valid_s=s,fragments=j-i,gap_s=v-u-s,mean_W=(x.J[r]-x.J[l])/s))
    m.lows=linked
    for lbl in ['L','P','PC']:
        seg=[s for a,b in episodes for s in m.region(a,b,lbl[0],lbl.endswith('C'),True)]
        haswave=any(t['label']=='chain' for t in seg);haslow=any(t['label']=='long_low' for t in seg)
        actual=('P' if haslow else 'E')+('C' if lbl.endswith('C') else '') if haswave else ('L' if haslow else 'F')
        m.put('s_gap'+lbl,seg,branch='s_gap'+actual,why='探索性缺口敏感性，分组不计缺失时长')
        dest['branches'].append(m.info['s_gap'+lbl])
    m.lows=prev

def study(R,O):
    S=R/'Training/step3'
    sys.path.insert(0,str(S/'revision/src'))
    import raw
    tr=raw.setup(R)
    U=S/'revision/results'
    runs={r['run_id']:r for r in read(U/'jobs.csv') if r['quality']!='PASS_LIMITED'}
    assert len(runs)==168
    ep=defaultdict(list);rare=defaultdict(list);nc=defaultdict(int)
    for r in read(U/'episodes.csv'):
        if r['rule']=='short60':
            ep[r['run_id']].append((float(r['start_s']),float(r['end_s'])))
    for r in read(U/'omit/events.csv'):
        if r['rule']=='local70' and r['size']=='short' and r['near60']=='isolated':
            nc[r['run_id']]+=1
            if r['reason']=='eligible':rare[r['run_id']].append((float(r['start_s']),float(r['end_s']),float(r['median_W'])))
    dest=defaultdict(list)
    for h,(key,item) in enumerate(runs.items()):
        x=raw.load(O,key,R);x.block=np.cumsum(~x.ok);x.q=tr.wq(x.p,x.v,[.05,.5,.95])
        main=tr.getlow(x,'main');rule=tr.getlow(x,'local70') if x.s else main
        q=tr.packs(x,rule)
        chains=[c for c in (clipchain(x,c,300,x.end) for c in q.chains) if c is not None]
        for idx,c in enumerate(chains):check_chain(x,c,idx+1,dest)
        m=Modes(x,main,chains,dest)
        modes=m.generate(ep[key],rare[key])
        if ep[key]:link_gaps(x,main,m,ep[key],dest)
        score(x,item,modes,dest)
        visible=x.dt*2<5
        edge=x.w[x.ok]*np.abs(x.slope[x.ok])*.5
        fine=dict(run_id=key,source=item['source'],task=item['task'],cards=4*x.n,gpu=item['hardware'],
           valid_s=x.sec,gap_s=x.end-x.sec,dt_s=x.dt,original_peak_W=(x.p[x.ok]+edge).max(),
           original_min_W=(x.p[x.ok]-edge).min(),n_main=len(main.i),main_min_s=main.floor,short_visible=visible,
           isolated_short=nc[key] if visible else None,eligible_rare=len(rare[key]) if visible else None,
           rare_s=sum(b-a for a,b,z in rare[key]) if visible else None,chain_rule='local70' if x.s else 'main',
           n_chain=len(chains),cycles=sum(len(c.T) for c in chains),chain_s=sum(c.hi-c.lo for c in chains),
           n_long=len(m.lows),long_s=sum(b-a for a,b in m.lows),short60=len(ep[key]),short60_s=sum(x.sums(a,b)[0] for a,b in ep[key]),
           head_s=m.d,head_deficit_Wh=m.e)
        dest['support'].append(fine)
        if h%25==0:print('shape',h,key,flush=True)
    for rec in tr.catalogue(R):
        if rec['run_id'] in ['X04_083','X04_019','X04_068','X04_116','X04_014']:x_history(R,O,tr,rec,dest)
    for name,data in dest.items():emit(O/'results/shape'/(name+'.csv'),data)
    return dest


def aggregate(O,dest):
    base=O/'results/shape'
    s=pd.DataFrame(dest['scores'])
    pop=pd.DataFrame(dest['support'])
    # Paired scores, never interpreted as independent windows.
    z=s[s.status=='ok'].copy()
    keys=['run_id','scale_s','origin_s','slice']
    pairs='F:A H:A F:G A:L A:E A:P A:PC L:P E:P E:EC EC:PC P:PC G:PC s_F:s_L s_F:s_P s_L:s_P s_P:s_PC s_F:s_PC s_E:s_P s_E:s_EC s_L:s_gapL s_P:s_gapP s_PC:s_gapPC s_gapP:s_gapPC'.split()
    groups=[]
    for pair in pairs:
        left,right=pair.split(':')
        keep=z[z.method==left].copy()
        new=z[z.method==right]
        both=keep.merge(new,on=keys,suffixes=('','_r'),validate='one_to_one')
        assert np.max(abs(both.valid_s-both.valid_s_r))<1e-5
        groups.append(both)
    df=pd.concat(groups)
    comp=[]
    for percard in (False,True):
        labels='source business method method_r scale_s origin_s slice'.split()+(['cards'] if percard else [])
        for k,d in df.groupby(labels,sort=True):
            source,business,f,t,sc,o,sl,*n=k
            if sl not in ['whole','main']:continue
            hdr=dict(source=source,business=business,cards=n[0] if n else 'all',reference=f,candidate=t,
                     scale_s=sc,origin_s=o,slice=sl,n_common=len(d),n_windows=d.n_windows.sum(),card_h=d.card_h.sum())
            for metric in (['abs_kWh'] if sc==0 else ['mae_W','worst_W','abs_kWh']):
                eps=1e-5 if metric.endswith('W') else 1e-8
                x=d[metric].to_numpy();y=d[metric+'_r'].to_numpy()
                gain=x-y;worst=int(gain.argmin());best=int(gain.argmax())
                comp.append(dict(**hdr,metric=metric,ref_mean=x.mean(),candidate_mean=y.mean(),mean_gain=gain.mean(),
                    median_gain=np.median(gain),q25_gain=np.quantile(gain,.25),q75_gain=np.quantile(gain,.75),
                    best_gain=gain[best],best_case=d.iloc[best].run_id,worst_gain=gain[worst],worst_case=d.iloc[worst].run_id,
                    wins=(gain>eps).sum(),ties=(abs(gain)<=eps).sum(),losses=(gain<-eps).sum(),
                    card_h_gain=weighted(gain,d.card_h.to_numpy()),
                    **({'loss_gt'+str(a)+'W':(gain<-a).sum() for a in [10,50,100]} if metric.endswith('W') else {})))
    emit(base/'comparisons.csv',comp)
    tol=[]
    for (source,biz,mode,sc,sl),d in z.groupby(['source','business','method','scale_s','slice'],sort=True):
        if sl not in ('main','matched15','shift30','cov99'):continue
        for metric in ('mae_W','worst_W'):
            y=d[metric]
            r=dict(source=source,business=biz,method=mode,scale_s=sc,slice=sl,metric=metric,n_scored=len(y),
                  n_pool=((pop.source==source)&(pop.task==biz)).sum(),mean_W=y.mean(),median_W=y.median(),
                  q25_W=y.quantile(.25),q75_W=y.quantile(.75),max_W=y.max(),worst=d.loc[y.idxmax(),'run_id'],
                  card_h_mean_W=weighted(y.to_numpy(),d.card_h.to_numpy()))
            tol.append(dict(**r,**{'le_'+str(a)+'W':(y<=a).sum() for a in [10,50,100]}))
    emit(base/'tolerance.csv',tol)
    bysupport=[]
    for name,col in [('chain','n_chain'),('long','n_long'),('short60','short60'),('rare','eligible_rare')]:
        for (source,biz),d in pop.groupby(['source','task'],sort=True):
            covered=d[d[col]>0]
            if not len(covered):continue
            eligible=z[(z.run_id.isin(covered.run_id))&(z.slice.isin(['main','whole']))]
            for (t,sc),rows in eligible.groupby(['method','scale_s'],sort=True):
                bysupport.append(dict(support=name,source=source,business=biz,n_all=len(d),n_known=d[col].notna().sum(),
                          n_active=len(covered),method=t,scale_s=sc,n_scored=len(rows),n_windows=rows.n_windows.sum(),
                          mean_mae_W=rows.mae_W.mean(),mean_bias_W=rows.bias_W.mean(),mean_abs_kWh=rows.abs_kWh.mean(),
                          max_abs_kWh=rows.abs_kWh.max(),worst_W=rows.worst_W.max(),worst_case=rows.loc[rows.worst_W.idxmax(),'run_id'],
                          mean_worst_W=rows.worst_W.mean(),worst_start_s=rows.loc[rows.worst_W.idxmax(),'worst_start_s']))
    emit(base/'by_support.csv',bysupport)
    diag=[]
    chain=pd.DataFrame(dest['chains'])
    for rec in dest['support']:
        k=rec['run_id'];cs=chain[chain.run_id==k]
        if not len(cs):continue
        p=dict(run_id=k,source=rec['source'],business=rec['task'],cards=rec['cards'],n=len(cs),cycles=cs.n.sum(),
               stable=int(cs.stable.sum()),chain_s=cs.valid_s.sum(),valid_s=rec['valid_s'],chain_pct=100*cs.valid_s.sum()/rec['valid_s'])
        for field in ['T_s','tL_s','tH_s','D','PL_W','PH_W','amp_W']+[k for k in cs if k.startswith('mae_')]:
            p[field]=weighted(cs[field].to_numpy(),cs.n.to_numpy())
        diag.append(p)
    emit(base/'chain_jobs.csv',diag)
    parm=[]
    for (source,biz,cards),d in pd.DataFrame(diag).groupby(['source','business','cards'],sort=True):
        for field in ['T_s','tL_s','tH_s','D','PL_W','PH_W','amp_W','chain_pct']+[k for k in d if k.startswith('mae_')]:
            v=d[field]
            parm.append(dict(source=source,business=biz,cards=cards,parameter=field,n_jobs=len(d),
                             mean=v.mean(),median=v.median(),q25=v.quantile(.25),q75=v.quantile(.75),minimum=v.min(),maximum=v.max()))
    emit(base/'chain_distribution.csv',parm)
def main():
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=Path('../..'));p.add_argument('--out',type=Path,default=Path('.'))
    a=p.parse_args();R=a.repo.resolve();O=a.out.resolve()
    assert O==Path.cwd() or O.is_relative_to(Path.cwd())
    out=study(R,O)
    aggregate(O,out)
    print('Tables', {k:len(v) for k,v in out.items()})
if __name__=='__main__':main()

