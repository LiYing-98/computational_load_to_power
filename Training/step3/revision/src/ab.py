"""R06. Reuse Step3 fixed rules, re-score matched windows, audit actual branches.
Read-only input root (--repo). All outputs, including figure cache, confined to --out.
No network or training; B fit receives the prefix object only.
"""
from __future__ import annotations
import os
for v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[v]='1'
import sys,csv,json,math,argparse
from collections import defaultdict,Counter
from pathlib import Path
from statistics import mean,median
import numpy as np
import pandas as pd

METHODS=['M0','M1','M1_active','M1_noTail','H3','Hdip','M2','M2L','phase1','phase2','phase3','M3','M4','M4share']
BASIS='Training/step3/results/'
LIMIT=1e-5
def assert_ok(ok,key):
    if not ok: raise ValueError(str(key))
def arg():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../../..'))
    p.add_argument('--out',type=Path,default=Path('.'))
    return p.parse_args()
def fix(x):
    if isinstance(x,(bool,np.bool_)):return int(x)
    if isinstance(x,(float,np.floating)):
        return ('%.13g'%x) if math.isfinite(x) else ''
    return x
def render(frame,p):
    frame.to_csv(p,index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.13g')
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as fd:
        yield from csv.DictReader(fd)
def as_table(obj):
    if not obj:raise RuntimeError('empty table')
    return pd.DataFrame(obj)
def write_rows(p,rows):
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w',encoding='utf-8-sig',newline='') as fd:
        w=csv.DictWriter(fd,fieldnames=fields,lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:fix(v) for k,v in r.items()})
def label(name,lab,par):
    if not par or not par['feasible']:
        return '不适用'
    if name=='M0':return '可见期均值'
    if name=='M1_active':return '累计有效秒矩形' if par['head_s']+par['tail_s']>0 else '无端谷退回均值'
    if name in ('M1','M1_noTail'):
        if lab=='B':return '首谷剔除后常值' if par['head_s']>0 else '无首谷等于M0'
        return ('墙钟首尾矩形' if par['tail_s'] and par['head_s'] else '墙钟首端矩形' if par['head_s'] else '墙钟末端矩形' if par['tail_s'] else '无端谷退回均值')
    if name in ('M4','M4share'):
        if par.get('first_W') is not None:return '末段延续' if lab=='B' else '半窗两段均值'
        if lab=='B':return '外周期顺推' if par.get('outer_s') else '退回主体'
        return '多段共用内参' if name=='M4share' else '已知段界'
    return dict(H3='历史三段',Hdip='历史谷位回填',M2='固定长谷方波',M2L='局部阈值方波',
        phase1='相位偏移1/4',phase2='相位偏移2/4',phase3='相位偏移3/4',M3='抽样平均曲线')[name]
def lock(x):
    r=tr.getlow(x,'main');q=tr.packs(x,r)
    a=defaultdict(list)
    models=cv.fit(x,r,q,lambda k,**row:a[k].append(row))
    fields={p['method']:p for p in a['parameters']}
    if not x.isB:
        fields['M1_active']=dict(fields['M1'],method='M1_active')
        models['M1_active']=None
    return models,fields,r
def active(x,par):
    # Pasted rectangles in cumulative valid time, not in wall time.
    base=par['base_W'];head=par['head_s'];tail=par['tail_s']
    assert_ok(head+tail<=x.sec+1e-7,x.key)
    def F(t):
        v=x.integ(t)[0]
        return (v*base+np.minimum(v,head)*(par['head_W']-base)
                +np.clip(v-x.sec+tail,0,tail)*(par['tail_W']-base))
    return F

def quantities(y,p,w):
    vals=np.asarray(y);obs=np.asarray(p)
    e=(vals-obs)*w
    count=len(vals);denom=w.sum()
    actual=np.ptp(obs) if count>1 else None
    est=np.ptp(vals) if count>1 else None
    error=abs(e).sum()
    return dict(bins=count,valid_s=denom,mae_W=error/denom,signed_kWh=e.sum()/3.6e6,abs_kWh=error/3.6e6,
        obs_swing_W=actual,est_swing_W=est,swing_ratio=(est/actual if count>1 and actual>LIMIT else None),
        peak_bias_W=max(vals)-max(obs),valley_bias_W=min(vals)-min(obs),worst_abs_W=max(abs(vals-obs)),
        level_actual_W=obs@w/denom,level_est_W=vals@w/denom)
def windows(x,lab,origin):
    # Rebuild all original scenarios and distinguish unscored rows. No B bin straddles the split.
    minute,quarter=cv.arrangement(x,lab,origin)
    for g in [minute,quarter]:
        if origin:continue
        ok=g.after & (g.w>1e-7)
        g.sel['first']=(g.sel['common'] if g.scale==900 else g.sel['native']) & (g.l==0)
        g.sel['middle']=(g.sel['common'] if g.scale==900 else g.sel['native']) & (g.l>=300) & (g.h<=x.end-60+1e-8)
        g.sel['observed']=ok
    return minute,quarter
def refcurve(F,g):
    return np.divide(F(g.h)-F(g.l),g.w,out=np.full(len(g.w),np.nan),where=g.w>1e-7)
def rule_note(m,lab,p):
    if p and not p.get('feasible'):return p['limits']
    if not p:
        if lab=='B' and m in ('H3','Hdip','M1_active','M1_noTail'):return '完整记录专用'
        if m=='M4share':return '可用周期组不足两组'
        return '主方波不可用'
    if m=='M1_active':return '仅同窗闭合检验'
    if m in ('M1','M1_noTail') and lab=='B':return '不核首刻钟，不贴末段'
    if m in ('M4','M4share') and lab=='B':return p['limits']
    return p.get('limits','')
class AB:
    def __init__(self,repo,out):
        self.repo=repo
        self.out=out
        self.R=out/'results'
        self.src=repo/'Training/step3/results'
        self.tables=defaultdict(list)
        self.model_ids={}
        self.winfile=None
    def add(self,name,**row):
        self.tables[name].append(row)
    def one(self,rec):
        k=rec['run_id']
        x0=tr.rawdata(rec,self.repo)
        full=tr.Trace(rec,x0)
        assert_ok(abs(full.end-rec['span'])<1e-5 and abs(full.mu-rec['mean'])<1e-4,k)
        meta=dict(source=rec['source'],task=rec['task'],cards=4*full.n,hardware=rec['hardware'])
        base=dict(run_id=k,domain='node4_mean' if full.s else 'export4')
        for lab in ['A','B']:
            pre=tr.Trace(rec,x0,full.end/2) if lab=='B' else full
            models,par,r=lock(pre)
            x=cv.heldout(full,r,lambda *a,**kw:None)[0] if lab=='B' else full
            root=dict(base,protocol=lab)
            anchor=x.test_start if lab=='B' else 0.
            common=windows(x,lab,0)
            shifted=windows(x,lab,30)
            avail=sum(common[1].sel['common'])
            n60=sum(common[0].sel['native'])
            for name in METHODS:
                p=par.get(name)
                ok=name in models
                kind=label(name,lab,p)
                if name=='M1' and lab=='B' and p['head_s']>=pre.sec-1e-9:kind='无剩余主体退回均值'
                assert_ok(ok==(kind!='不适用'),(name,lab,k))
                branch=dict(run_id=k,protocol=lab,method=name,feasible=ok,actual_branch=kind,
                    parameter_source=(BASIS+'parameters.csv#'+p['param_id'] if p and name!='M1_active'
                                      else BASIS+'parameters.csv#'+k+'-A-M1' if name=='M1_active' and p else ''),
                    cutoff_s=pre.end,true_extrapolation=(kind=='外周期顺推' if name.startswith('M4') else None),fallback_reason=rule_note(name,lab,p),
                    evidence='results/scores.csv' if ok else 'results/branches.csv',
                    **meta,domain=base['domain'],score_from_s=anchor,span_s=x.end,pre_lt300=pre.end<300,
                    fit_valid_s=pre.sec,period_s=p.get('T_s') if p else None,
                    head_s=p.get('head_s') if p else None,tail_s=p.get('tail_s') if p else None,
                    groups=p.get('episode_count') if p else None,outer_s=p.get('outer_s') if p else None,
                    n_cycles=p.get('n_cycles') if p else None,base_W=p.get('base_W') if p else None,
                    common_quarters=avail if ok else None,native_minutes=n60 if ok else None,
                    coverage_note=('无合格刻钟' if not avail else '仅一刻钟' if avail==1 else '多刻钟') if ok else '无分支')
                self.add('branches',**branch)
                if not ok:continue
                model=models[name]
                seed=None
                if name=='M3':
                    _,pars,c,seed=model.F
                    paths=[cv.exposed(x,cv.drawn(c,pars,seed+j,x.end)[0]) for j in range(20)]
                elif name=='M1_active':
                    paths=[active(x,p)]
                else:
                    paths=[cv.exposed(x,model.F)]
                for origin,grid in [(0,common),(30,shifted)]:
                    for g in grid:
                        ys=np.array([refcurve(F,g) for F in paths])
                        avg=ys.mean(axis=0)
                        scale=g.scale
                        for i in np.flatnonzero(g.after | g.cross):
                            used='|'.join(t for t,m in g.sel.items() if m[i])
                            bad='' if used else ('切点交叉' if g.cross[i] else '无有效时段' if g.w[i]<1e-7 else '未入共同支持')
                            if g.cross[i] or g.w[i]<1e-7:
                                guess=diff=None
                            else:
                                guess=avg[i];diff=(guess-g.actual[i])*g.w[i]/3600
                            self.winfile.writerow((k,base['domain'],lab,name,'whole' if lab=='A' else 'post',
                               k+'-'+lab,scale,origin,fix(g.l[i]),fix(g.h[i]),fix(g.w[i]),int(g.tail[i]),int(g.l[i]==0),
                               used,fix(g.actual[i]),fix(guess),fix(diff),bad))
                        for scope,selected in g.sel.items():
                            if not np.any(selected):continue
                            w=g.w[selected];actual=g.actual[selected];candidate=avg[selected]
                            key=f'{k}-{lab}-{scope}-{scale}'
                            info=dict(**root,method=name,branch=kind,split='whole' if lab=='A' else 'post',
                               scope=scope,support=key,scale_s=scale)
                            q=quantities(candidate,actual,w)
                            limit='单箱不核振幅' if len(w)==1 else '幅差近零' if q['obs_swing_W']<=LIMIT else ''
                            self.add('scores',**info,**q,limits=limit,evidence='results/windows.csv',
                               **meta,origin_s=origin,worst_start_s=g.l[selected][np.argmax(abs(actual-candidate))])
                            if name=='M3':
                                for j,path in enumerate(ys):
                                    self.add('draws',**info,seed=seed+j,**quantities(path[selected],actual,w))
                # A entire run, B observed second half and fixed inner diagnostic.
                for scope,left,right in [('whole',anchor,x.end),('body',max(300,anchor),x.end-60)]:
                    if right<=left:continue
                    valid,joule=x.sums(left,right)
                    if valid<=1e-7:continue
                    energy=mean(float(fn(right)-fn(left)) for fn in paths)
                    estimate=energy/valid
                    self.add('intervals',**root,method=name,branch=kind,scope=scope,start_s=left,end_s=right,
                             valid_s=valid,actual_W=joule/valid,candidate_W=estimate,delta_Wh=(energy-joule)/3600,
                             actual_kWh=joule/3.6e6,estimated_kWh=energy/3.6e6,**meta)
        self.endpoint(full)
        if k=='N10742981':self.calibration(x,models['M2'].p,common)
    def endpoint(self,x):
        model,par,_=lock(x)
        p=par['M1']
        f=cv.exposed(x,model['M1'].F)
        v=active(x,p)
        a,b=p['head_s'],p['tail_s']
        dhead=a-x.sums(0,a)[0];dtail=b-x.sums(x.end-b,x.end)[0]
        lost=(dhead*(p['base_W']-p['head_W'])+dtail*(p['base_W']-p['tail_W']))/3600
        for scope,l,h in [('whole',0,x.end),('first900',0,min(x.end,900)),('tail900',900*math.floor(x.end/900),x.end),
                          ('first60',0,min(x.end,60)),('end60',max(0,x.end-60),x.end),('tail60',60*math.floor(x.end/60),x.end)]:
            valid,e=x.sums(l,h)
            old=(f(h)-f(l)-e)/3600 if valid>1e-7 else None
            adj=(v(h)-v(l)-e)/3600 if valid>1e-7 else None
            self.add('m1',run_id=x.key,scope=scope,start_s=l,end_s=h,valid_s=valid,
                    actual_kWh=e/3.6e6 if valid>1e-7 else None,wall_error_Wh=old,active_error_Wh=adj,
                    wall_error_W=old*3600/valid if old is not None else None,active_error_W=adj*3600/valid if adj is not None else None,
                    head_missing_s=dhead,tail_missing_s=dtail,formula_whole_Wh=lost,source=x.info['source'],
                    task=x.info['task'],cards=4*x.n)

    def calibration(self,x,p,grid):
        # Post-hoc decomposition only. Group boundaries and levels NEVER enter lock().
        blocks=[(float(r['start_s']),float(r['end_s'])) for r in read(self.src/'groups.csv')
                if r['run_id']==x.key and float(r['limit_s'])==60 and int(r['n'])>=2]
        assert_ok(all(h<=l1 for (_,h),(l1,_) in zip(blocks,blocks[1:])),blocks)
        for g in grid:
            s=g.sel['common'];l=g.l[s];h=g.h[s];w=g.w[s];e=g.e[s]
            span=g.scale
            div=round(span/p.T)
            exact=tr.NS(**(vars(p)|dict(T=span/div)))
            def wave(par,masked):
                f=cv.fixed(par)
                if masked:f=cv.exposed(x,f)
                return (f(h)-f(l))/(w if masked else span)
            aw=np.zeros_like(w);ae=np.zeros_like(e)
            for a,b in blocks:
                lo,hi=l.clip(a,b),h.clip(a,b)
                wr,er=x.sums(lo,hi)
                aw+=wr;ae+=er
            inside=ae.sum()/aw.sum();outside=(e-ae).sum()/(w-aw).sum()
            for i in range(len(l)):
                self.add('mechanism',run_id=x.key,protocol='诊断',scope='B共同窗事后分解',scale_s=span,
                    start_s=l[i],end_s=h[i],valid_s=w[i],actual_W=e[i]/w[i],n_periods=span/p.T,
                    T_s=p.T,closest_T_s=exact.T,PH_W=p.PH,PL_W=p.PL,duty=p.D,phi_s=p.phi,
                    fixed_W=wave(p,True)[i],no_gap_W=wave(p,False)[i],
                    harmonic_W=wave(exact,True)[i],harmonic_full_W=wave(exact,False)[i],
                    dense_s=aw[i],dense_share=aw[i]/w[i],dense_mean_W=inside,outside_mean_W=outside,
                    posterior_W=outside+(inside-outside)*aw[i]/w[i],
                    local_dense_W=ae[i]/aw[i] if aw[i]>1e-7 else None,
                    local_outside_W=(e[i]-ae[i])/(w[i]-aw[i]) if w[i]-aw[i]>1e-7 else None)
    def finish(self):
        frames={k:pd.DataFrame(rows) for k,rows in self.tables.items()}
        f=frames['scores'];b=frames['branches'];s=frames['draws']
        for name,col in [('M0','improvement_W'),('M1','vs_M1_W')]:
            base=f[f.method==name].set_index('support')
            assert_ok(base.index.is_unique,name)
            assert_ok((f.bins==f.support.map(base.bins)).all(),name)
            f[col]=f.support.map(base.mae_W)-f.mae_W
            assert_ok(f[col].notna().all(),col)
        cols='run_id domain protocol method branch split scope support scale_s bins valid_s mae_W signed_kWh abs_kWh obs_swing_W est_swing_W swing_ratio improvement_W limits evidence'.split()
        frames['scores']=f[cols+[k for k in f if k not in cols]]
        z=s.groupby('support').mae_W
        d=z.quantile([.05,.25,.5,.75,.95]).unstack()
        d.columns=['P05_W','q25_W','median_W','q75_W','P95_W']
        d['draws']=z.size()
        d['mean_single_W']=z.mean()
        d['best_W']=z.min();d['worst_W']=z.max()
        g=f[f.method=='M3'].set_index('support')
        d=g[['run_id','domain','protocol','scope','scale_s','bins','valid_s','mae_W','improvement_W','vs_M1_W','source','cards','task']].join(d)
        d['single_minus_curve_W']=d.mean_single_W-d.mae_W
        assert_ok((d.single_minus_curve_W>=-LIMIT).all() and (d.draws==20).all(),'M3 draws')
        frames['distribution']=d.reset_index()
        frames['pairs']=pair_summary(f,b)
        frames['history']=history(f,s,self.src)
        keep=['N10742981','X04_083','N10742994']
        frames['cases']=f[f.run_id.isin(keep)]
        for k,v in frames.items():
            render(v,(self.R if k in ('scores','branches') else self.R/'ab')/(k+'.csv'))
        return frames

def card_mix(cards):
    return '|'.join(f'{int(k)}={v}' for k,v in sorted(Counter(cards).items()))
def pair_summary(f,b):
    # Same exact support and same time weights, equal importance per job.
    result=[]
    for fieldset in [['source'],['source','task'],['source','task','cards']]:
        def idx(k):return k if isinstance(k,tuple) else (k,)
        def groups(t,fields):return {idx(k):v for k,v in t.groupby(fields if len(fields)>1 else fields[0],sort=True)}
        for group,bb in groups(b,fieldset).items():
            mask=np.ones(len(f),dtype=bool)
            for field,val in zip(fieldset,group):mask &= (f[field].to_numpy()==val)
            ff=f[mask]
            gg=groups(ff,['protocol','scale_s','scope','method'])
            for lab,method in groups(bb,['protocol','method']):
                bbm=bb[(bb.protocol==lab)&(bb.method==method)]
                ok=bbm[bbm.feasible]
                if not len(ok) and method not in ('M2','M2L','M3','M4'):continue
                for scale in [60,900]:
                    for scope in ['common','native','shift30','cov99','tail','first','middle','observed']:
                        if lab=='B' and scope=='first':continue
                        v=gg.get((lab,scale,scope,method))
                        baseline=gg.get((lab,scale,scope,'M0'))
                        common=len(v) if v is not None else 0
                        lost=len(ok)-common
                        row=dict(source=group[0],task=group[1] if len(group)>1 else 'ALL',
                            cards=group[2] if len(group)>2 else 'ALL',protocol=lab,scale_s=scale,scope=scope,method=method,
                            total=len(bbm),valid_jobs=len(baseline) if baseline is not None else 0,
                            feasible=len(ok),common=common,total_mix=card_mix(bbm.cards),common_mix=card_mix(v.cards) if common else '',
                            unavailable=len(bbm)-len(ok),no_window=lost,loss_key='branches.csv#fallback_reason/coverage_note',
                            bins=int(v.bins.sum()) if common else 0,single=int(sum(v.bins==1)) if common else 0)
                        result.append(row)
                        if not common:continue
                        def stat(z):
                            return np.quantile(z,[.25,.50,.75])
                        row['valid_s']=v.valid_s.sum()
                        row['mae_q25_W'],row['mae_med_W'],row['mae_q75_W']=stat(v.mae_W)
                        row['mae_avg_W']=v.mae_W.mean()
                        row['signed_kWh_med']=v.signed_kWh.median()
                        row['abs_kWh_med']=v.abs_kWh.median()
                        row['swing_n']=v.swing_ratio.notna().sum()
                        if row['swing_n']:row['swing_ratio_med']=v.swing_ratio.dropna().median()
                        row['all_bins_needed_W']=v.worst_abs_W.max()
                        row['max_run_MAE_W']=v.mae_W.max()
                        row['worst_run']=v.run_id.loc[v.worst_abs_W.idxmax()]
                        for name,col in [('M0','improvement_W'),('M1','vs_M1_W')]:
                            a=v[col].to_numpy()
                            row[name+'_q25_W'],row[name+'_med_W'],row[name+'_q75_W']=stat(a)
                            row[name+'_avg_W']=a.mean()
                            row[name+'_better']=sum(a>LIMIT)
                            row[name+'_tie']=sum(abs(a)<=LIMIT)
                            row[name+'_worse']=sum(a< -LIMIT)
                            row[name+'_max_loss_W']=max(-min(a),0.)
    return pd.DataFrame(result)

def history(f,s,src):
    # Old rows are matched by actual support, not by a potentially different sample set.
    result=[]
    for frame,key in [(f,'scores'),(s,'sim_scores')]:
        old=pd.read_csv(src/(key+'.csv')).rename(columns={'support_id':'support'})
        join=['support','method']+(['seed'] if key=='sim_scores' else [])
        a=old.merge(frame,on=join,how='left',suffixes=('_old','_new'),validate='1:1')
        assert_ok(a.mae_W.notna().all(),key)
        for name,l,r in [('mae_W','error_mae_W','mae_W'),('n_bins','n_bins','bins'),
                         ('seconds','valid_s_old','valid_s_new'),('signed_kWh','energy_bias_kWh','signed_kWh'),
                         ('absolute_kWh','abs_bin_kWh','abs_kWh')]:
            diff=abs(a[l]-a[r])
            result.append(dict(table=key,quantity=name,old_rows=len(old),new_rows=len(frame),
                extra_rows=len(frame)-len(old),max_abs_delta=diff.max(),worst_key=a.support.loc[diff.idxmax()]))
    return pd.DataFrame(result)

def run(repo,out):
    global tr,cv
    sys.path.insert(0,str(repo/'Training/step3/src'))
    import traces as tr
    import curves as cv
    for p in ['results/ab','reports','figures','.runtime/ab/mpl']:(out/p).mkdir(parents=True,exist_ok=True)
    os.environ['MPLCONFIGDIR']=str((out/'.runtime/ab/mpl').resolve())
    recs=tr.catalogue(repo)
    ab=AB(repo,out)
    with (out/'results/windows.csv').open('w',encoding='utf-8-sig',newline='') as file:
        ab.winfile=csv.writer(file,lineterminator='\n')
        ab.winfile.writerow('run_id domain protocol method split mask scale_s origin_s start_s end_s valid_s tail first used actual_W candidate_W delta_Wh exclusion'.split())
        for i,rec in enumerate(recs):
            if rec['quality']=='PASS_LIMITED':continue
            ab.one(rec)
            if i%30==0:print(i,rec['run_id'],flush=True)
    frames=ab.finish()
    print('R06', {k:len(v) for k,v in frames.items()},flush=True)
    return frames

if __name__=='__main__':
    args=arg()
    run(args.repo,args.out)
    from ab_report import build
    build(args.out)
