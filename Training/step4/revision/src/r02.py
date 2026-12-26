"""R02. Fixed-template replay, curve review, and diagnostic-only counterfactuals."""
import csv,hashlib,json,math,sys,os,argparse
from collections import defaultdict
from pathlib import Path
import numpy as np
import pandas as pd
BASE=Path(__file__).resolve().parents[1]
METHODS=['constant','matched','blocks']
WAVES=['phase'+str(i) for i in range(4)]
DECOMP=['A','B','C','D','Cp','Dp']
GREEN='#00786d';BLUE='#1e587c';DARK='#14354d';LIGHT='#7296ae';AMBER='#bd6b0f';RED='#aa413a'
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))
def frame(f):
    return pd.read_csv(f,float_precision='round_trip',keep_default_na=False)
def write(f,table,cols=None):
    f.parent.mkdir(parents=True,exist_ok=True)
    q=table if isinstance(table,pd.DataFrame) else pd.DataFrame(table)
    if cols:
        c=cols.split();q=q[c+[k for k in q if k not in c]]
    q.to_csv(f,index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.17g')
def grouped(tab,key):
    d=defaultdict(list)
    for row in tab:d[key(row)].append(row)
    return d
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def filehash(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def setup():
    global O,S,D,H,U,A,F,R,X
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../../..'));p.add_argument('--out',type=Path,default=Path('.'))
    p.add_argument('--part',choices=['all','seal','view','score'],default='all')
    o=p.parse_args();R=o.repo.resolve();O=o.out.resolve();assert O==BASE or BASE in O.parents
    S=R/'Training/step4';D=S/'results';H=R/'Training/step3';U=O/'results';A=O/'audit';F=O/'figures';X=U/'r02'
    for folder in [A,F,X,O/'.runtime/r02_mpl']:folder.mkdir(parents=True,exist_ok=True)
    os.environ['MPLCONFIGDIR']=str(O/'.runtime/r02_mpl')
    return o.part

def drawlib():
    import matplotlib as mpl
    mpl.use('Agg')
    from matplotlib.font_manager import fontManager,FontProperties
    font=Path('C:/Windows/Fonts/msyh.ttc')
    if font.exists():fontManager.addfont(font)
    mpl.rcParams.update({'font.family':FontProperties(fname=str(font)).get_name() if font.exists() else 'Noto Sans CJK SC',
       'font.size':9,'axes.unicode_minus':False,'axes.edgecolor':'#b0bfcb','axes.spines.top':False,'axes.spines.right':False,
       'axes.axisbelow':True,'grid.alpha':.26,'axes.labelcolor':DARK,'axes.titlelocation':'left','axes.titleweight':'bold',
       'axes.titlecolor':DARK,'text.color':DARK,'xtick.color':DARK,'ytick.color':DARK})
    import matplotlib.pyplot as plt
    return plt
def base_jobs():
    return {r['run_id']:r for r in rows(D/'jobs.csv') if r['source']=='S01' and r['task']=='SD' and r['quality']=='full'}
def olddir(pr):return D/('transfer' if pr=='same' else 'prior_transfer')

# Each call has the training IDs fixed independently in audit/splits. No score or P is loaded.
def predict(req,hist,allowed,templates):
    ids=sorted(i for i in allowed if hist[i]['gpu']==req['gpu'] and hist[i]['business']==req['business']
        and hist[i]['active_cards']==req['active_cards'] and hist[i]['group_id']!=req['group_id']
        and (not req['cut'] or hist[i]['end_local']<req['cut']))
    if not ids:return {'ids':ids,'branch':'no_same_business_history'}
    values=[hist[i]['level'] for i in ids];m=np.median(values)
    rep=min(ids,key=lambda i:(abs(hist[i]['level']-m),i));power=float(np.mean(values))
    curves={method:templates[rep,method] for method in ['matched','blocks']+WAVES}
    curves['constant']=[(0.,86400.,power)]
    return dict(ids=ids,rep=rep,branch='exact',plan_s=86400,base_s=604800,level=power,
                weights=[1/len(ids)]*len(ids),template_weight=1,curves=curves)

def seal():
    jobs=base_jobs();assert len(jobs)==25
    history={r['run_id']:4*float(r['per_card_full_W']) for r in rows(H/'revision/results/jobs.csv') if r['run_id'] in jobs}
    source={k:dict(r,level=history[k]) for k,r in jobs.items()}
    folds=grouped(rows(S/'audit/splits.csv'),lambda r:r['split_id'])
    reg={r['registry_id']:r for r in rows(D/'fit/registry.csv')}
    iso=[];locked=[];ev=[];don=[];plan=[]
    for pr in ['same','prior']:
        folder=olddir(pr)
        old={r['run_id']:r for r in rows(folder/'sealed.csv') if r['run_id'] in jobs}
        templates=defaultdict(list)
        for z in rows(folder/'templates.csv'):
            if z['representative'] in jobs:
                templates[z['representative'],z['method']].append(tuple(float(z[k]) for k in ['start_s','end_s','power_W']))
        for key,target in sorted(jobs.items()):
            sid=pr+'-'+key
            fold=folds[sid];held=[x for x in fold if x['role']=='test']
            assert {x['group_id'] for x in held}=={target['group_id']}
            pool={x['run_id'] for x in fold if x['role']=='train' and x['run_id'] in jobs}
            cut=target['start_local'] if pr=='prior' else ''
            assert key not in pool
            req=dict(target,cut=cut,level=history[key],mask='held',dips='held',events='held')
            normal=predict(req,source,pool,templates)
            dg=digest(normal)
            kset='gpu active_cards business group_id cut'.split()
            for mode in ['delete','replace']:
                ghost={k:v for k,v in source.items() if k!=key}
                shadow={k:req[k] for k in kset}
                if mode=='replace':
                    shadow.update({k:'invalid' for k in req if k not in kset});ghost[key]=shadow
                after=digest(predict(shadow,ghost,pool,templates))
                iso.append(dict(protocol=pr,split_id=sid,target_group=target['group_id'],permitted_fields='|'.join(kset),
                  donor_ids='|'.join(normal['ids']),history_cutoff=cut,masked_fields=mode+' all other fields and target profile incl W,end,masks,dips,labels',
                  original_digest=dg,masked_digest=after,same_output=int(dg==after),failure_reason='',evidence='results/r02/locked.csv'))
                assert dg==after
            meta=dict(protocol=pr,run_id=key,split_id=sid,cards=int(target['active_cards']),decision_local=cut,
                    branch=normal['branch'],n_candidates=len(normal['ids']),donor_ids='|'.join(normal['ids']),digest=dg)
            if not normal['ids']:
                assert key not in old;locked.append(meta);continue
            rep=normal['rep'];orig=old[key];rg=reg[sid+'-B1-F'];fn=normal['curves']
            assert orig['representative']==rep and int(orig['plan_s'])==86400
            assert sorted(orig['donors'].split('|'))==sorted(rg['donor_ids'].split('|'))==normal['ids']
            assert rg['actual_keys']=='business' and abs(float(rg['full_W'])-normal['level'])<1e-6
            for k,weight in zip(normal['ids'],normal['weights']):
                don.append(dict(protocol=pr,run_id=key,donor=k,donor_group=jobs[k]['group_id'],ended_local=jobs[k]['end_local'],
                    readable_at=jobs[k]['readable_at'],cutoff=cut,constant_weight=weight,template_weight=int(k==rep),history_W4=history[k]))
            block=fn['blocks'];m=fn['matched']
            assert len(m)==3 and len(block)>=3 and block[0]==m[0] and block[-1]==m[-1]
            assert all(abs(a-300*i)<1e-8 and b-a==300 for i,(a,b,h) in enumerate(block[:-1]))
            assert abs(np.mean([v[2] for v in block[1:-1]])-m[1][2])<1e-6
            assert abs(m[-1][2]-float(orig['after_history_W']))<1e-6
            locked.append(dict(**meta,representative=rep,rep_ended_local=jobs[rep]['end_local'],readable_at=jobs[rep]['readable_at'],
                  constant_W4=normal['level'],n_blocks=len(block)-1,complete_s=block[-1][0],fallback_W4=block[-1][2],
                  historic_digest=orig['digest'],B1_registry=sid+'-B1-F',plan_s=86400,B1_plan_s=604800))
            for method,curve in fn.items():
                arr=np.array(curve)
                assert arr[0,0]==0 and arr[-1,1]==86400 and np.all(arr[:,1]>arr[:,0]) and np.max(np.abs(arr[1:,0]-arr[:-1,1]),initial=0)<1e-6
                E=sum((b-a)*z for a,b,z in curve)/3600000
                assert abs(E-float(orig['plan4_kWh_'+method]))<1e-6
                plan.append(dict(protocol=pr,run_id=key,method=method,representative=rep,plan_s=86400,kWh4=E,
                   archive_kWh4=orig['plan4_kWh_'+method],B1_168h_kWh4=E*7 if method=='constant' else None))
                if method in METHODS:
                    for a,b,z in curve:
                        ev.append(dict(protocol=pr,run_id=key,method=method,representative=rep,start_s=a,end_s=b,power_W4=z,
                            fallback=int(method!='constant' and a==block[-1][0])))
    write(X/'locked.csv',locked);write(X/'events.csv',ev);write(X/'weights.csv',don);write(X/'plan.csv',plan)
    write(A/'r02_isolation.csv',iso)
    stamp={p.name:filehash(p) for p in (X/'locked.csv',X/'events.csv',X/'weights.csv',X/'plan.csv',A/'r02_isolation.csv')}
    stamp.update({p:filehash(olddir(p)/'templates.csv') for p in ('same','prior')})
    (A/'r02_lock.json').write_text(json.dumps(stamp,indent=2)+'\n',encoding='utf-8')
    print('R02 locked',len(locked),len(iso),flush=True)
def recover():
    stamp=json.loads((A/'r02_lock.json').read_text(encoding='utf8'))
    for k,v in stamp.items():
        p=olddir(k)/'templates.csv' if k in ['same','prior'] else (A if k.startswith('r02') else X)/k
        assert filehash(p)==v
    locked=frame(X/'locked.csv').query('n_candidates>0').copy()
    for key in ['complete_s','n_blocks','constant_W4','fallback_W4']:locked[key]=pd.to_numeric(locked[key])
    return locked,frame(X/'events.csv')


def view():
    lock,events=recover()
    plt=drawlib()
    original=pd.read_csv(D/'shape/windows.csv',float_precision='round_trip')
    minute=original[(original.run_id.isin(lock.run_id))&(original.scale_s==60)&(original.origin_s==0)].copy()
    minute=minute[['run_id','start_s','end_s','valid_s','eligible','actual_W']]
    support=pd.read_csv(H/'results/support.csv',float_precision='round_trip')
    curves=[]
    for rec in lock.itertuples():
        d=minute[minute.run_id==rec.run_id].copy()
        d['protocol']=rec.protocol;d['representative']=rec.representative;d['cards']=rec.cards
        e=events[(events.run_id==rec.run_id)&(events.protocol==rec.protocol)]
        assert d.start_s.iat[0]==0 and (np.diff(d.start_s)==60).all() and d.end_s.iat[-1]<86400
        for method in METHODS:
            y=e[e.method==method];i=np.searchsorted(y.end_s,d.start_s,side='right')
            assert np.all(y.start_s.to_numpy()[i]<=d.start_s) and np.all(y.end_s.to_numpy()[i]>=d.end_s)
            d[method+'_W4']=y.power_W4.to_numpy()[i]
        d['fallback_s']=np.where(d.start_s>=rec.complete_s,d.valid_s,0.)
        curves.append(d)
    df=pd.concat(curves)
    write(X/'minutes.csv',df)
    # Scatter observed minute means. Predictions hold on plan time even where samples are absent.
    idx=[]
    def panel(a,d,lim):
        from matplotlib.collections import LineCollection
        t=d.start_s.to_numpy()/60;u=d.end_s.to_numpy()/60
        a.set_xlim(0,lim);a.set_ylim(0,2970);a.set_yticks([0,1000,2000])
        a.grid(axis='y')
        for k,color,ls in [('constant',LIGHT,':'),('matched',AMBER,'--'),('blocks',GREEN,'-')]:
            a.stairs(d[k+'_W4'],np.r_[t,u[-1]],baseline=None,color=color,lw=1.5 if k=='blocks' else 1.35,ls=ls)
        q=support[support.run_id==d.run_id.iat[0]]
        left=q.start_s.to_numpy()/60;right=q.end_s.to_numpy()/60
        seg=[];invalid=[]
        for t1,t2 in zip(left,right):
            a0=max(0,int(t1));a1=min(len(d),math.ceil(t2))
            p=d.actual_W.to_numpy()
            for i in range(a0,a1):
                if np.isfinite(p[i]) and t1<u[i] and t[i]<t2:
                    seg.append([(max(t1,t[i]),p[i]),(min(t2,u[i]),p[i])])
        a.add_collection(LineCollection(seg,colors=DARK,lw=1.6,zorder=5))
        bad=d[~d.eligible]
        if len(bad):a.scatter((bad.start_s+bad.end_s)/120,np.full(len(bad),115),marker='|',s=30,color=RED)
        a.text(.01,.962,d.run_id.iat[0]+'    '+str(d.cards.iat[0])+' 卡    代表 '+d.representative.iat[0][-3:],
               transform=a.transAxes,va='top',fontsize=8.5,bbox={'fc':'white','alpha':.88,'ec':'none','pad':1})
    def header(fig,title):
        from matplotlib.lines import Line2D
        fig.text(.042,.967,title,va='center',fontsize=14,weight='bold')
        fig.legend(handles=[Line2D([],[],color=c,ls=ls,lw=1.9,label=l) for c,ls,l in
            [(DARK,'-','实测分钟均值'),(LIGHT,':','同档历史常值'),(AMBER,'--','同代表平台'),(GREEN,'-','同代表分段')]],
            loc='center left',bbox_to_anchor=(.038,.922),ncol=4,frameon=False)
        fig.text(.57,.922,'红色短线标未入主分的分钟及尾段，缺口保留原时标。',color=RED,va='center',size=9)
        fig.supylabel('S01 H100 · 每节点四卡功率（W）',fontsize=10,x=.012)
        fig.supxlabel('相对记录起点（分钟）   ·   300 秒历史块，计划在展示区间外仍可延续',fontsize=10,y=.016)
    for cards,g in lock[lock.protocol=='same'].groupby('cards'):
        records=list(g.sort_values(['representative','run_id']).itertuples())
        end=math.ceil(max(df[df.run_id.isin(g.run_id)].end_s)/600)*10
        m=math.ceil(len(records)/2)
        fig,ax=plt.subplots(m,2,figsize=(12,2.21*m+1.42),squeeze=False)
        fig.subplots_adjust(left=.077,right=.981,bottom=.106,top=.86,hspace=.27,wspace=.15)
        header(fig,f'同档留一  /  {cards} 卡扩散训练  ·  {len(g)} 次作业，实测与原预测')
        for i,a in enumerate(ax.flat):
            if i>=len(records):a.set_visible(False);continue
            k=records[i].run_id;d=df[(df.run_id==k)&(df.protocol=='same')]
            panel(a,d,end)
            idx.append(dict(figure=f'figures/r02_same{cards}.png',panel=i+1,protocol='same',run_id=k,data='results/r02/minutes.csv'))
        fig.savefig(F/f'r02_same{cards}.png',dpi=144);plt.close(fig)
    for cards,g in lock[lock.protocol=='prior'].groupby('cards'):
        records=list(g.sort_values(['representative','run_id']).itertuples())
        end=math.ceil(max(df[df.run_id.isin(g.run_id)].end_s)/600)*10
        fig,ax=plt.subplots(len(g),2,figsize=(12,1.93*len(g)+1.68),squeeze=False)
        fig.subplots_adjust(left=.077,right=.981,bottom=.114,top=.838,hspace=.30,wspace=.15)
        header(fig,f'同一目标，改变历史范围  /  {cards} 卡扩散训练  ·  左列同档留一，右列只取先结束者')
        for i,r in enumerate(records):
            for j,pr in enumerate(['same','prior']):
                d=df[(df.run_id==r.run_id)&(df.protocol==pr)]
                panel(ax[i,j],d,end)
                idx.append(dict(figure=f'figures/r02_prior{cards}.png',panel=i*2+j+1,protocol=pr,run_id=r.run_id,data='results/r02/minutes.csv'))
        fig.savefig(F/f'r02_prior{cards}.png',dpi=144);plt.close(fig)
    # Fixed 120-second slices. Leave missing parts blank, even when the gap is subsecond.
    chain=frame(D/'shape/chains.csv')
    keys=['N10742981','N10742982']
    anchor=[max(0.,math.floor(chain[chain.run_id==k].start_s.min())-10.) for k in keys]
    fig,ax=plt.subplots(3,2,figsize=(12,8.1))
    fig.subplots_adjust(left=.078,right=.984,bottom=.105,top=.868,hspace=.44,wspace=.15)
    header(fig,'16 卡扩散训练  /  同档留一全程和原记录局部')
    local=[]
    for j,k in enumerate(keys):
        d=df[(df.run_id==k)&(df.protocol=='same')];panel(ax[0,j],d,130)
        idx.append(dict(figure='figures/r02_local.png',panel=j+1,protocol='same',run_id=k,data='results/r02/minutes.csv'))
        mesh=S/'.runtime/mesh'/(k+'.npz')
        with np.load(mesh) as a:
            t=a['e'];p=a['p'];ok=a['ok'];slope=a['slope']
            rawL=p-.5*slope*np.diff(t);rawR=p+.5*slope*np.diff(t)
        for i,lo in enumerate([anchor[j],int(sum(anchor)/2)],start=1):
            a=ax[i,j];hi=lo+120
            z=(t[:-1]<hi)&(t[1:]>lo)
            left=np.maximum(lo,t[:-1][z]);right=np.minimum(hi,t[1:][z]);good=ok[z]
            xx=np.column_stack((left,right)).reshape(-1)
            yy=np.column_stack((rawL[z]+slope[z]*(left-t[:-1][z]),rawR[z]+slope[z]*(right-t[1:][z]))).reshape(-1)
            yy[~np.repeat(good,2)]=np.nan
            a.plot(xx,yy,c=DARK,lw=1.2)
            a.grid(axis='y');a.set_xlim(lo,hi);a.set_ylim(0,3000);a.set_yticks([0,1000,2000]);a.set_xticks(np.arange(lo,hi+1,20))
            a.set_title(k+('   首条严格链附近（秒）' if i==1 else '   两作业相同相对时刻（秒）'),size=10,pad=5)
            idx.append(dict(figure='figures/r02_local.png',panel=i*2+j+1,protocol='same',run_id=k,data='results/r02/local_index.csv'))
            local.append(dict(run_id=k,panel=i*2+j+1,start_s=lo,end_s=hi,input_mesh_sha256=filehash(mesh),valid_s=np.sum((right-left)[good]),
               missing_s=np.sum((right-left)[~good]),first_chain_s=chain[chain.run_id==k].start_s.min(),
               evidence='Training/step3/revision/src/raw.py + Training/step4/.runtime/mesh/'+k+'.npz'))
    fig._supxlabel.set_text('上排为相对分钟，下两排为相对秒  ·  原始线性片段裁切，缺口留白  ·  非逐卡极值')
    fig.savefig(F/'r02_local.png',dpi=144);plt.close(fig)
    write(X/'local_index.csv',local);write(X/'view_index.csv',idx)
    (A/'r02_view.json').write_text(json.dumps({f.name:filehash(f) for f in sorted(F.glob('r02_*.png')) if f.name not in ['r02_error.png','r02_order.png']}|{'minutes.csv':filehash(X/'minutes.csv')},indent=2)+'\n',encoding='utf8')
    print('R02 images',len(idx),flush=True)


def diagnose(y,p,z,w,n):
    """All six cases share one centre per series. This is never fed to predict()."""
    mu,m,zbar=map(lambda a:np.average(a,weights=w),(y,p,z))
    dev=m-mu
    s=y-mu;h=p-m;v=z-zbar
    wave={'A':p,'B':mu+h,'C':m+s,'D':mu+s,'Cp':m+v,'Dp':mu+v}
    e=p-y
    level=dev**2;shape=np.average((h-s)**2,weights=w);total=np.average(e**2,weights=w)
    J=e*w*n/14400000
    ident=len(w)>1
    valid=ident and total>1.e-10
    u=dict(n_windows=len(w),valid_s=w.sum(),card_h=w.sum()*n/3600,mean_y_W4=mu,mean_p_W4=m,bias_W4=dev,
      mse_A_W4sq=total,level_mse_W4sq=level,shape_mse_W4sq=shape,closure_W4sq=total-level-shape,
      shape_identifiable=int(ident),group_mae_kW=np.average(abs(e),weights=w)*n/4000,
      sum_abs_kWh=abs(J).sum(),net_abs_kWh=abs(J.sum()),signed_kWh=J.sum(),mean_post_W4=zbar,
      level_share_pct=100*level/total if valid else None,shape_share_pct=100*shape/total if valid else None,
      wape_pct=100*(abs(e)@w)/(y@w) if y@w>0 else None,level_bias_kW=dev*n/4000,
      actual_group_kWh=y@w*n/14400000,positive=int((e>1.e-5).sum()),negative=int((e< -1.e-5).sum()),
      max_actual_W4=max(y),min_actual_W4=min(y),actual_swing_W4=np.ptp(y) if ident else None,
      forecast_swing_W4=np.ptp(p) if ident else None,comment='single_window_level_only' if not ident else ('zero_MSE' if not valid else ''))
    for k,q in wave.items():
        u['mae_'+k+'_W4']=np.average(abs(q-y),weights=w)
        u['worst_'+k+'_W4']=abs(q-y).max()
    assert abs(u['closure_W4sq'])<1e-6 and u['mae_D_W4']<1e-7 and abs(u['mae_C_W4']-abs(dev))<1e-7
    return u,wave
def diagnostics():
    lab=[];wtab=[]
    for case,y,p,v,s0 in [
      ('D01',[1000,1300,1000],[1100,1000,1100],[900,875,875],[1010,1260,1030]),
      ('D02_level',[300]*3,[380]*3,[900]*3,[300]*3),
      ('D02_shape',[200,400,600],[600,400,200],[900]*3,[250,420,530]),
      ('D02_single',[420],[300],[850],[380]),
      ('D02_exact',[200,300],[200,300],[900,900],[220,280])]:
        t,q=diagnose(*[np.array(a,float) for a in (y,p,s0,v)],16)
        lab.append(dict(case=case,**t))
        for i in range(len(y)):
            wtab.append(dict(case=case,window=i+1,valid_s=v[i],actual_W4=y[i],P_W4=s0[i],**{k:q[k][i] for k in q}))
    write(A/'r02_synthetic.csv',lab);write(A/'r02_synthetic_windows.csv',wtab)
def temporal(a,b,starts):
    # No splicing across omitted clock bins.
    adj=np.diff(starts)==900
    x=np.diff(a)[adj];y=np.diff(b)[adj]
    sig=lambda z:np.where(abs(z)<=1e-5,0,np.sign(z))
    return dict(adjacent=len(x),direction_same=int((sig(x)==sig(y)).sum()),direction_opposite=int((sig(x)*sig(y)<0).sum()),
       ramp_mae_W4=np.mean(abs(y-x)) if len(x) else None,
       same_sign_active=int((sig(x)*sig(y)>0).sum()),observed_move_pred_flat=int(((sig(x)!=0)&(sig(y)==0)).sum()))
def atomic(g):
    r=g.iloc[0];w=g.valid_s.to_numpy();total=w.sum()
    u=dict(start_s=r.start_s,end_s=g.end_s.iat[-1],valid_s=total,fallback_s=g.fallback_s.sum(),
           eligible=int(len(g)==15 and g.eligible.all()),eligible99=int(len(g)==15 and g.eligible99.all()),
           tail=int(g.end_s.iat[-1]-r.start_s<900-1.e-7),min_cov=g.min_cov.min())
    for f in ['actual_W','P_W']+[k+'_W4' for k in METHODS]:
        if not total:u[f]=np.nan;continue
        p=g[f].to_numpy(float)
        assert np.isfinite(p[w>0]).all()
        u[f]=np.average(p[w>0],weights=w[w>0])
    u['can_differ']=int(((abs(g.matched_W4-g.blocks_W4)>1.e-5)&(g.valid_s>0)).any())
    u['differ_900']=int(abs(u['matched_W4']-u['blocks_W4'])>1.e-5)
    return u
def compute():
    diagnostics()
    lock,ev=recover()
    assert filehash(X/'minutes.csv')==json.loads((A/'r02_view.json').read_text(encoding='utf8'))['minutes.csv']
    data=pd.read_csv(X/'minutes.csv',float_precision='round_trip')
    orig=pd.read_csv(D/'shape/windows.csv',float_precision='round_trip')
    orig=orig[(orig.run_id.isin(lock.run_id))&(orig.origin_s==0)]
    tab=orig[orig.scale_s==60][['run_id','start_s','eligible99','min_cov','P_W']]
    data=data.merge(tab,on=['run_id','start_s'],validate='many_to_one')
    branches={r['run_id']:r for r in rows(D/'shape/branches.csv') if r['method']=='P'}
    archive={pr:frame(olddir(pr)/'scores.csv') for pr in ['same','prior']}
    original={(pr,r.run_id,r.method):r for pr,d in archive.items() for r in d[(d.scale_s==900)&(d.business=='SD')].itertuples()}
    prior=lock[lock.protocol=='prior'].set_index('run_id').representative.to_dict()
    jobs=[];windows=[];pairs=[];audit=[];phase=[];hcheck=[]
    for rec in lock.itertuples():
        pr=rec.protocol;k=rec.run_id;cards=rec.cards
        g=data[(data.run_id==k)&(data.protocol==pr)].sort_values('start_s')
        q=pd.DataFrame([atomic(t) for _,t in g.groupby(g.start_s//900)])
        ref=orig[(orig.run_id==k)&(orig.scale_s==900)].sort_values('start_s')
        assert np.array_equal(q.eligible,ref.eligible) and np.array_equal(q.start_s,ref.start_s)
        assert np.max(abs(q.valid_s.to_numpy()-ref.valid_s.to_numpy()))<1e-6
        for f in ('actual_W','P_W'):assert np.nanmax(abs(q[f].to_numpy()-ref[f].to_numpy()))<1e-5
        ok=q.eligible==1;t=q[ok];assert len(t)
        pbranch=branches[k]
        header=dict(protocol=pr,run_id=k,representative=rec.representative,cards=cards)
        for method in METHODS:
            col=method+'_W4'
            y=t.actual_W.to_numpy();z=t.P_W.to_numpy();v=t.valid_s.to_numpy()
            p=t[col].to_numpy();starts=t.start_s.to_numpy()
            j,wave=diagnose(y,p,z,v,cards)
            sign=(q[col]-q.actual_W)*q.valid_s*cards/14400000
            meta=dict(**header,method=method)
            j.update(n_candidates=rec.n_candidates,fallback_s=t.fallback_s.sum() if method!='constant' else 0,
                visible_abs_kWh=abs(sign.sum()),worst_window=starts[np.argmax(abs(p-y))],
                rep_ended_local=rec.rep_ended_local,cutoff_local=rec.decision_local,
                readable_at='',P_branch=pbranch['actual_branch'],P_reason=pbranch['fallback_reason'],
                shared_group=prior.get(k,''),visible_s=q.valid_s.sum(),visible_signed_kWh=sign.sum(),
                visible_sum_abs_kWh=abs(sign).sum(),tail_s=q[q['tail']==1].valid_s.sum(),tail_signed_kWh=sign[q['tail']==1].sum(),
                excluded_full_s=q[(~ok)&(q['tail']==0)].valid_s.sum(),excluded_signed_kWh=sign[~ok].sum(),
                visible_fallback_s=q.fallback_s.sum() if method!='constant' else 0,
                template_blocks=rec.n_blocks if method!='constant' else None,
                complete_template_s=rec.complete_s if method!='constant' else None,
                matched_blocks_local_differences=t.can_differ.sum(),matched_blocks_changed_windows=t.differ_900.sum(),
                **temporal(y,p,starts))
            for name in DECOMP:
                j['worst_'+name+'_start_s']=starts[np.argmax(abs(wave[name]-y))]
            anchor=original[pr,k,method]
            for measure,new,old in [('window_count',len(t),anchor.n),('valid_s',v.sum(),anchor.valid_s),
                      ('MAE_W4',j['mae_A_W4'],anchor.offset0_mae_W),('worst_W4',j['worst_A_W4'],anchor.offset0_worst_W),
                      ('net_abs_kWh',j['net_abs_kWh'],anchor.abs_group_kWh),('visible_abs_kWh',j['visible_abs_kWh'],anchor.all_abs_group_kWh)]:
                diff=abs(new-float(old));tol=1.e-9 if measure.endswith('kWh') else 1.e-5
                assert diff<=tol,(k,pr,method,measure,diff)
                audit.append(dict(**meta,metric=measure,original=old,revised=new,abs_diff=diff,tolerance=tol))
            contours=[]
            for i,o in q.iterrows():
                vals={};flags=[];fault=[]
                if o.eligible:
                    idx=int(ok[:i].sum())
                    vals={m+'_W4':y0[idx] for m,y0 in wave.items()}
                    for name,xx in vals.items():
                        if xx<min(y)-1e-5 or xx>max(y)+1e-5:flags.append(name)
                        if xx<0:fault.append(name)
                contours.append(dict(**meta,origin_s=0,start_s=o.start_s,end_s=o.end_s,valid_s=o.valid_s,
                        eligible=int(o.eligible),actual_W4=o.actual_W,predicted_W4=o[col],post_P_W4=o.P_W,**vals,
                        fallback_s=o.fallback_s if method!='constant' else 0,signed_group_kWh=sign[i],
                        P_branch=pbranch['actual_branch'],tail=int(o['tail']),min_cov=o.min_cov,
                        can_differ=int(o.can_differ),differ_900=int(o.differ_900),outside_observed_range='|'.join(flags),
                        below_zero='|'.join(fault),reason='tail' if o['tail'] else 'coverage' if not o.eligible else ''))
            cohorts=['prior11'] if pr=='prior' else ['same25']+(['same11'] if k in prior else [])
            for cohort in cohorts:
                jobs.append(dict(**meta,cohort=cohort,**j))
                windows.extend(dict(**d,cohort=cohort) for d in contours)
            for gr,t0 in q.groupby(q.start_s//3600):
                use=len(t0)==4 and t0.eligible.all()
                hcheck.append(dict(**meta,start_s=gr*3600,end_s=t0.end_s.iat[-1],valid_s=t0.valid_s.sum(),
                    eligible=int(use),eligible_quarters=t0.eligible.sum(),actual_W4=np.average(t0.actual_W,weights=t0.valid_s) if use else None,
                    predicted_W4=np.average(t0[col],weights=t0.valid_s) if use else None,signed_group_kWh=sign.loc[t0.index].sum()))
    js=pd.DataFrame(jobs);ws=pd.DataFrame(windows)
    key=['run_id','method','start_s','end_s']
    d=ws[(ws.eligible==1)&(ws.cohort=='same11')].merge(ws[(ws.eligible==1)&(ws.cohort=='prior11')],on=key,validate='one_to_one',suffixes=('_same','_prior'))
    assert len(d)==3*82
    for met in ['actual_W4','valid_s','post_P_W4']:assert np.allclose(d[met+'_same'],d[met+'_prior'],rtol=0,atol=1e-7)
    write(U/'r02_windows.csv',ws,'protocol cohort run_id representative cards method origin_s start_s end_s valid_s eligible actual_W4 predicted_W4 post_P_W4 A_W4 B_W4 C_W4 D_W4 Cp_W4 Dp_W4 fallback_s signed_group_kWh')
    write(U/'r02_jobs.csv',js,'protocol cohort run_id representative n_candidates cards method n_windows valid_s card_h fallback_s mean_y_W4 mean_p_W4 bias_W4 mae_A_W4 mae_B_W4 mae_C_W4 mae_D_W4 mae_Cp_W4 mae_Dp_W4 mse_A_W4sq level_mse_W4sq shape_mse_W4sq closure_W4sq shape_identifiable group_mae_kW sum_abs_kWh net_abs_kWh visible_abs_kWh worst_window')
    write(X/'common.csv',d);write(X/'hour.csv',hcheck);write(A/'r02_archive.csv',audit)
    return js,ws


def aggregate(jobs,windows):
    results=[];comparisons=[];time=[];diagnostic=[]
    for cohort,d in jobs.groupby('cohort'):
        subsets=[('all',d),('two_plus',d[d.n_windows>=2]),('one',d[d.n_windows==1])]
        subsets.extend(('cards_'+str(c),g) for c,g in d.groupby('cards'))
        if cohort!='same25':
            for r in sorted(d.shared_group.unique()):
                subsets.append(('prior_rep_'+r,d[d.shared_group==r]))
                subsets.append(('exclude_'+r,d[d.shared_group!=r]))
        for name,sub in subsets:
            if not len(sub):continue
            same=sub[sub.method=='blocks']
            basis=dict(protocol=same.protocol.iat[0],cohort=cohort,group=name)
            n=len(same)
            for method,g in sub.groupby('method'):
                for wt in ['job','representative','card_h']:
                    if wt=='job':w=np.ones(len(g))
                    if wt=='representative':w=1/g.groupby('representative').run_id.transform('count').to_numpy()
                    if wt=='card_h':w=g.card_h.to_numpy()
                    def av(k):
                        v=g[k].notna()
                        return np.average(g[k][v],weights=w[v]) if v.any() else None
                    row=dict(**basis,method=method,weighting=wt,n=n,n_windows=g.n_windows.sum(),reps=g.representative.nunique(),
                    card_h=g.card_h.sum(),valid_s=g.valid_s.sum(),multi_window=int((g.n_windows>1).sum()),n_fallback=int((g.fallback_s>0).sum()),
                    n_different=g.matched_blocks_changed_windows.sum(),n_can_differ=g.matched_blocks_local_differences.sum(),
                    n_bias_positive=(g.bias_W4>1.e-5).sum(),n_bias_negative=(g.bias_W4< -1.e-5).sum(),
                    n_level_dominant=(g.level_share_pct>50).sum(),n_shape_dominant=(g.shape_share_pct>50).sum(),
                    sum_abs_kWh=g.sum_abs_kWh.sum(),net_abs_kWh=g.net_abs_kWh.sum(),visible_abs_kWh=g.visible_abs_kWh.sum(),
                    signed_kWh=g.signed_kWh.sum(),visible_signed_kWh=g.visible_signed_kWh.sum(),
                    worst=g.loc[g.worst_A_W4.idxmax(),'run_id'],worst_W4=g.worst_A_W4.max())
                    for k in ['mae_'+k+'_W4' for k in DECOMP]+['bias_W4','level_mse_W4sq','shape_mse_W4sq','mse_A_W4sq','wape_pct','level_share_pct']:
                        row[k]=av(k)
                    if wt!='card_h':row['group_mae_kW']=av('group_mae_kW')
                    h=g[g.shape_identifiable==1]
                    if len(h):
                        v=w[g.shape_identifiable==1]
                        if wt=='representative':v=1/h.groupby('representative').run_id.transform('count').to_numpy()
                        row['multi_pooled_level_pct']=100*(h.level_mse_W4sq@v)/(h.mse_A_W4sq@v) if (h.mse_A_W4sq@v)>1e-10 else None
                    results.append(row)
            for ref,cand in [('constant','matched'),('constant','blocks'),('matched','blocks')]:
                l=sub[sub.method==ref].sort_values('run_id');r=sub[sub.method==cand].sort_values('run_id')
                assert np.all(l.run_id.to_numpy()==r.run_id.to_numpy())
                for col in ['mae_A_W4','group_mae_kW','worst_A_W4','sum_abs_kWh','net_abs_kWh','visible_abs_kWh']:
                    x=l[col].to_numpy();y=r[col].to_numpy()
                    unit='W' if col.endswith('W4') else ('kW' if col.endswith('kW') else 'kWh')
                    tol=1.e-5 if unit=='W' else (1.e-8 if unit=='kW' else 1.e-9)
                    for wt in (['job','card_h','representative'] if unit=='W' else ['job','representative']):
                        if wt=='job':v=np.ones(n)
                        if wt=='card_h':v=r.card_h.to_numpy()
                        if wt=='representative':
                            if ref=='constant':continue
                            v=1/r.groupby('representative').run_id.transform('count').to_numpy()
                        avg=lambda s:np.average(s,weights=v)
                        gain=x-y
                        comparisons.append(dict(task='R02',**basis,domain='node4_mean' if unit=='W' else 'group',
                            scale_s=0 if col=='visible_abs_kWh' else 900,metric=col,unit=unit,reference=ref,candidate=cand,weighting=wt,
                            n_total=n,n_reference=n,n_candidate=n,n_common=n,n_common_windows=r.n_windows.sum() if col!='visible_abs_kWh' else n,
                            n_fallback=(r.fallback_s>0).sum() if col!='visible_abs_kWh' else (r.visible_fallback_s>0).sum(),n_abstain=0,
                            mean_ref=avg(x),mean_candidate=avg(y),mean_gain=avg(gain),median_gain=np.median(gain),
                            q25_gain=np.quantile(gain,.25),q75_gain=np.quantile(gain,.75),
                            wins=(gain>tol).sum(),ties=(abs(gain)<=tol).sum(),losses=(gain< -tol).sum(),
                            worst_id=r.run_id.iat[gain.argmin()],worst_loss=max(0,-gain.min()),evidence='results/r02_jobs.csv'))
            for candidate in ['B','C','Cp','Dp']:
                r=same[same.shape_identifiable==1]
                if not len(r):continue
                x=r.mae_A_W4.to_numpy();y=r['mae_'+candidate+'_W4'].to_numpy();g=x-y
                diagnostic.append(dict(**basis,candidate=candidate,n=len(g),n_windows=r.n_windows.sum(),
                    mean_ref=x.mean(),mean_candidate=y.mean(),mean_gain=g.mean(),median=np.median(g),
                    q25=np.quantile(g,.25),q75=np.quantile(g,.75),wins=(g>1e-5).sum(),ties=(abs(g)<=1e-5).sum(),
                    losses=(g< -1e-5).sum(),worst_case=r.run_id.iat[g.argmin()],worst_gain=g.min()))
    write(X/'summary.csv',results);write(X/'diagnostic_gain.csv',diagnostic);write(U/'r02_comparisons.csv',comparisons)
    # Extra descriptive decomposition, no time shift or threshold search.
    for (cohort,k),g in windows[(windows.method=='blocks')&(windows.eligible==1)].groupby(['cohort','run_id']):
        if len(g)<2:continue
        y=g.actual_W4.to_numpy();p=g.A_W4.to_numpy();v=g.valid_s.to_numpy();w=v/v.sum()
        s=y-y@w;h=p-p@w
        sy=math.sqrt((s*s)@w);sp=math.sqrt((h*h)@w)
        scale=(sy-sp)**2;align=2*(sy*sp-(s*h)@w)
        err=((h-s)**2)@w
        assert abs(scale+align-err)<1.e-6
        low_y=s<0;low_p=h<0
        time.append(dict(cohort=cohort,run_id=k,cards=g.cards.iat[0],representative=g.representative.iat[0],n=len(y),
            actual_sd_W4=sy,pred_sd_W4=sp,amplitude_MSE=scale,unaligned_MSE=align,shape_MSE=err,
            below_mean_actual_s=v[low_y].sum(),below_mean_pred_s=v[low_p].sum(),below_mean_both_s=v[low_p&low_y].sum(),
            first_delta_W4=p[0]-y[0],first_shape_MSE_pct=100*(h[0]-s[0])**2*w[0]/err if err>1.e-10 else None,
            signed_bias_without_first_W4=np.average((p-y)[1:],weights=w[1:]),
            mae_without_first_W4=np.average(abs(p-y)[1:],weights=w[1:]),correlation=(s*h)@w/(sy*sp) if sy>1e-5 and sp>1e-5 else None))
    write(X/'timing.csv',time)
def period():
    # Reintegrate fixed period templates on the archived valid-time blocks.
    support=pd.read_csv(H/'results/support.csv',float_precision='round_trip')
    src=pd.read_csv(D/'shape/windows.csv',float_precision='round_trip')
    q=src[(src.scale_s==900)&(src.eligible)]
    lock,_=recover();ar=[];closures=[];dif=[];mov=[];all_min=frame(X/"minutes.csv")
    for pr,tab in lock.groupby('protocol'):
        tpl=pd.read_csv(olddir(pr)/'templates.csv',float_precision='round_trip')
        tpl=tpl[tpl.representative.isin(tab.representative)]
        old=frame(olddir(pr)/'scores.csv')
        for rep,t in tpl.groupby('representative'):
            by={m:g[['start_s','end_s','power_W']].to_numpy() for m,g in t.groupby('method')}
            b=by['blocks'][:-1];ne=len(b)
            for phase in WAVES:
                a=by[phase][:-1];idx=((a[:,0]+a[:,1])/600).astype(int)
                jj=np.bincount(idx,weights=(a[:,1]-a[:,0])*a[:,2],minlength=ne)
                closures.append(dict(protocol=pr,representative=rep,phase=phase,n=ne,max_J=np.max(abs(jj-300*b[:,2]))))
            for rec in tab[tab.representative==rep].itertuples():
                k=rec.run_id
                valid=support[support.run_id==k];left=valid.start_s.to_numpy();right=valid.end_s.to_numpy()
                prefix=np.r_[0,np.cumsum(right-left)]
                def valid_prefix(t):
                    i=right.searchsorted(t,'right');u=np.minimum(i,len(left)-1)
                    return prefix[i]+np.where(i<len(left),np.maximum(0,t-left[u]),0)
                for origin,g in q[q.run_id==k].groupby('origin_s'):
                    l=g.start_s.to_numpy();r=g.end_s.to_numpy();v=g.valid_s.to_numpy();y=g.actual_W.to_numpy()
                    assert np.max(abs(valid_prefix(r)-valid_prefix(l)-v))<1e-6
                    preds={}
                    for m in METHODS[1:]+WAVES:
                        t=by[m];energy=np.r_[0,np.cumsum(np.diff(valid_prefix(np.r_[0,t[:,1]]))*t[:,2])]
                        def E(tt):
                            i=t[:,1].searchsorted(tt,'left')
                            return energy[i]+(valid_prefix(tt)-valid_prefix(t[i,0]))*t[i,2]
                        p=(E(r)-E(l))/v;preds[m]=p
                        mae=np.average(abs(p-y),weights=v);diff=None
                        if not origin:
                            before=old[(old.run_id==k)&(old.method==m)&(old.scale_s==900)].offset0_mae_W.iat[0]
                            diff=mae-float(before)
                            assert abs(diff)<1.e-5,(k,m,diff)
                        ar.append(dict(protocol=pr,run_id=k,representative=rep,origin_s=origin,method=m,n=len(v),
                           mae_W4=mae,historical_delta_W4=diff,max_vs_blocks_W4=max(abs(p-preds['blocks'])) if m!='matched' else None))
                    for i,a in enumerate(l):
                        dif.append(dict(protocol=pr,run_id=k,origin_s=origin,start_s=a,valid_s=v[i],actual_W4=y[i],**{m:p[i] for m,p in preds.items()}))
                if pr=='same':
                    h=all_min[(all_min.run_id==k)&(all_min.protocol=='same')].copy()
                    edges=np.r_[h.start_s.to_numpy(),h.end_s.iat[-1]]
                    vv=h.valid_s.to_numpy();act=h.actual_W.to_numpy(dtype=float)
                    jj={'matched':h.matched_W4.to_numpy()*vv,'blocks':h.blocks_W4.to_numpy()*vv}
                    for m in WAVES:
                        t=by[m];energy=np.r_[0,np.cumsum(np.diff(valid_prefix(np.r_[0,t[:,1]]))*t[:,2])]
                        jj[m]=np.diff(E(edges))
                    for shift in range(15):
                        imax=shift+15*((len(vv)-shift)//15)
                        idx=np.arange(shift,imax).reshape(-1,15)
                        idx=idx[h.eligible.to_numpy(bool)[idx].all(axis=1)]
                        if not len(idx):continue
                        sec=vv[idx].sum(1)
                        y=(act[idx]*vv[idx]).sum(1)/sec
                        p={m:a[idx].sum(1)/sec for m,a in jj.items()}
                        mov.append(dict(run_id=k,offset_min=shift,n=len(idx),valid_s=sec.sum(),**{m:np.average(abs(y-d),weights=sec) for m,d in p.items()}))
    mov=pd.DataFrame(mov);write(X/'offset_jobs.csv',mov)
    common=set.intersection(*(set(g.run_id) for _,g in mov.groupby('offset_min')))
    off=[]
    for shift,tab in mov.groupby('offset_min'):
        for scope,sub in [('all_available',tab),('common',tab[tab.run_id.isin(common)])]:
            off.append(dict(scope=scope,offset_min=shift,n_jobs=len(sub),n_windows=sub.n.sum(),stage_gain=(sub.matched-sub.blocks).mean(),
                      cycle_gain=(sub.blocks-sub[WAVES].mean(axis=1)).mean(),**sub[['matched','blocks']+WAVES].mean().to_dict()))
    write(X/'offset.csv',off)
    write(X/'phase_jobs.csv',ar);write(X/'phase_block_closure.csv',closures);write(X/'phase_windows.csv',dif)
def local():
    pairs=pd.read_csv(D/'mechanism/adjacent.csv');structure=pd.read_csv(D/'shape/chain_jobs.csv')
    w=pd.read_csv(D/'shape/windows.csv');out=[]
    for key in ['N10742981','N10742982']:
        g=pairs[(pairs.run_id==key)&(pairs.rule=='all60')]
        t=w[(w.run_id==key)&(w.scale_s==0)].iloc[0];r=structure[structure.run_id==key].iloc[0]
        duration=g.H_s.sum()+g.L_s.sum();e=g.high_J.sum()+g.low_J.sum()
        out.append(dict(run_id=key,n=len(g),mean_H_s=g.H_s.mean(),mean_L_s=g.L_s.mean(),T_s=duration/len(g),
                 D=g.H_s.sum()/duration,high_W4=g.high_J.sum()/g.H_s.sum(),low_W4=g.low_J.sum()/g.L_s.sum(),
                 pair_mean_W4=e/duration,pair_coverage_pct=100*duration/t.valid_s,pair_s=duration,strict_chain_n=r.n,
                 strict_cycles=r.cycles,strict_coverage_pct=r.chain_pct,full_W4=t.actual_W,whole_valid_s=t.valid_s,
                 remainder_W4=(t.actual_W*t.valid_s-e)/(t.valid_s-duration),group_kWh=t.valid_s*t.actual_W*4/3600000))
    write(X/'local.csv',out)


def draw(js,ws):
    plt=drawlib()
    j=js[(js.cohort=='prior11')&(js.method=='blocks')].copy().sort_values('run_id')
    g=js[(js.cohort=='prior11')&(js.method=='matched')].copy().sort_values('run_id')
    fig,ax=plt.subplots(1,3,figsize=(12.2,6.4),width_ratios=[1.26,1.05,1])
    fig.subplots_adjust(left=.13,right=.98,top=.80,bottom=.16,wspace=.23)
    fig.text(.028,.932,'同一历史参照，分段与功率校准的价值因任务而异',size=16,weight='bold')
    fig.text(.028,.869,'S01 H100 扩散训练   /   11 次先结束上限   /   按原起点对齐，每节点四卡刻钟误差   /   标签为作业号后三位',size=10,color=BLUE)
    y=np.arange(len(j));tags=[k[-3:]+'   '+str(n)+' 窗' for k,n in zip(j.run_id,j.n_windows)]
    for t in ax:
        t.set_yticks(y,tags if t==ax[0] else []);t.set_ylim(10.6,-.6)
        t.axhline(4.5,lw=1,color='#bdc9d0');t.axhline(8.5,lw=1,color='#bdc9d0')
        t.grid(axis='x')
    a,b,c=ax
    for n,w in enumerate(['8 卡 / 951','32 卡 / 992','64 卡 / 000']):
        fig.text(.023,[.668,.412,.221][n],w,rotation=90,ha='center',va='center',size=9,color=BLUE,weight='bold')
    a.set_title('水平偏差与形态残差',pad=12)
    a.barh(y-.15,j.bias_W4,.25,color=RED,label='水平偏差')
    a.barh(y+.15,j.mae_B_W4.where(j.n_windows>1),.25,color=BLUE,label='形态 MAE')
    a.axvline(0,c=DARK,lw=.8);a.legend(loc='upper left',fontsize=8,frameon=False);a.set_xlabel('带符号偏差或绝对误差（W）')
    a.set_xlim(-400,175)
    b.set_title('平方误差中水平项占比',pad=12)
    b.barh(y,j.level_share_pct,.56,color=BLUE)
    b.barh(y,j.shape_share_pct,.56,color='#cbdde6',left=j.level_share_pct)
    for i,z in enumerate(j.level_share_pct):
        if np.isfinite(z):b.text(97 if z<75 else 3,i,f'{z:.1f}%',color=DARK if z<75 else 'white',ha='right' if z<75 else 'left',va='center',size=8.4)
        else:b.text(3,i,'单窗，形态不可判',va='center',size=8.5,color=AMBER)
    b.set_xlim(0,100);b.set_xlabel('水平项（深蓝）与形态项（%）')
    c.set_title('同代表平台换成分段',pad=12)
    gain=g.mae_A_W4.to_numpy()-j.mae_A_W4.to_numpy()
    c.barh(y,gain,.55,color=[GREEN if r>0 else RED for r in gain])
    for i,z in enumerate(gain):
        c.text(z+(2 if z>0 else -2),i,f'{z:+.1f}',va='center',ha='left' if z>0 else 'right',fontsize=8.2)
    c.set_xlim(-62,111);c.axvline(0,c=DARK,lw=.8);c.set_xlabel('MAE 改善（W），正值为降低')
    fig.text(.028,.041,'形态 MAE 为保留分段起伏、换用同窗实测均值后的残差。单窗只能判断水平。先结束时点不证明当时已能读取记录。',color=BLUE)
    fig.savefig(F/'r02_error.png',dpi=144);plt.close(fig)
    fig=plt.figure(figsize=(12,7.1))
    gs=fig.add_gridspec(2,4,left=.08,right=.98,bottom=.13,top=.83,hspace=.52,wspace=.35)
    fig.text(.037,.937,'同一个 32 卡代表能跟上升降方向，也会持续低估',fontsize=16,weight='bold')
    fig.text(.037,.879,'S01 H100 先结束参照 N10742992   /   上排仅画共同合格刻钟，横轴为相对分钟，灰色区域不评价',fontsize=10,color=BLUE)
    for i,k in enumerate(['N10742993','N10742994','N10742995','N10742996']):
        a=fig.add_subplot(gs[0,i])
        z=ws[(ws.run_id==k)&(ws.cohort=='prior11')&(ws.method=='blocks')&(ws.eligible==1)]
        edges=np.r_[z.start_s,z.end_s.iat[-1]]/60
        a.set_title(k);a.stairs(z.actual_W4*.008,edges,baseline=None,lw=2,color=BLUE,label='实测')
        a.stairs(z.A_W4*.008,edges,baseline=None,lw=1.8,color=RED,ls='--',label='分段')
        if edges[-1]<60:a.axvspan(edges[-1],60,color='#eef2f6')
        a.set_ylim(12,19);a.grid(axis='y');a.set_xlim(0,60);a.set_xticks([0,15,30,45,60])
        if i==0:a.set_ylabel('整组刻钟均值（kW）');a.legend(frameon=False,loc='upper left',fontsize=8)
    a=fig.add_subplot(gs[1,:2])
    z=frame(X/'offset.csv');z=z[z.scope=='common'];a.set_title('同档留一 22 次  /  平移刻钟起点')
    for field,col,label in [('stage_gain',GREEN,'保留分段'),('cycle_gain',AMBER,'再加周期，四相位等权')]:
        a.plot(z.offset_min,z[field],marker='o',ms=3.3,c=col,label=label)
    a.set_ylim(-5,58);a.set_xlabel('首个完整刻钟起点相对记录起点（分钟）');a.set_ylabel('MAE 降低（W / 节点四卡）')
    a.grid(axis='y');a.legend(loc='upper left',frameon=False,ncol=2,fontsize=8)
    b=fig.add_subplot(gs[1,2:]);b.set_title('先结束 11 次  /  三种整组电量差绝对值的合计')
    for i,(t,label,col) in enumerate([(g,'同代表平台',LIGHT),(j,'分段',GREEN)]):
        values=[t[q].sum() for q in ['sum_abs_kWh','net_abs_kWh','visible_abs_kWh']]
        bar=b.bar(np.arange(3)+(i-.5)*.38,values,.37,color=col,label=label)
        b.bar_label(bar,fmt='%.2f',padding=2,size=8.4)
    b.set_ylim(0,14);b.set_ylabel('绝对差之和（kWh）');b.set_xticks(np.arange(3),['逐窗取绝对值','作业内先抵消','全可见先抵消']);b.grid(axis='y');b.legend(ncol=2,frameon=False,fontsize=8)
    fig.text(.037,.032,'左下保留所有偏移均能评分的同一批目标，重叠时窗不累加。右下前两项只取合格刻钟，全可见还计入其余可见秒与尾窗。',color=BLUE)
    fig.savefig(F/'r02_order.png',dpi=144);plt.close(fig)
if __name__=='__main__':
    part=setup()
    if part in ('all','seal'):seal()
    if part in ('all','view'):view()
    if part in ('all','score'):
        js,ws=compute();aggregate(js,ws);period();local();draw(js,ws)
        print('R02 complete',len(js),len(ws))

