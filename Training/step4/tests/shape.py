"""Independent overlap, accounting and historical replication checks. No study import."""
from pathlib import Path
import argparse,csv,math
from collections import defaultdict
import numpy as np
import pandas as pd
A=[]
def check(task,case,scope,metric,unit,expected,actual,tol,method,evidence,note='舍入和累加容差'):
    d=abs(expected-actual)
    row=dict(check_id='SH%04d'%(len(A)+1),task=task,case_id=case,scope=scope,metric=metric,unit=unit,
             expected=expected,actual=actual,abs_diff=d,tolerance=tol,method=method,evidence='results/shape/'+evidence+'.csv',
             status='PASS' if d<=tol else 'FAIL',note=note)
    A.append(row)
    if d>tol:print('FAIL',row,flush=True)
def piece_integral(e,p,slope,ok,a,b):
    # Direct trapezoids with two clipped endpoints. Never invoke cumulative mesh methods.
    u=max(e.searchsorted(a,side='right')-1,0);v=min(e.searchsorted(b,side='left'),len(p))
    if v<=u:return 0.,0.
    m=ok[u:v]
    a0=e[u:v][m];b0=e[u+1:v+1][m];z=p[u:v][m];r=slope[u:v][m];mid=.5*(a0+b0)
    l=np.maximum(a,a0);h=np.minimum(b,b0)
    return np.sum(h-l),.5*np.sum((h-l)*((z+(l-mid)*r)+(z+(h-mid)*r)))
def pred_j(r,l,h):
    # Closed form square-wave integral drawn independently from exported thresholds.
    if pd.isna(r.T_s):return (h-l)*r.level_W
    def low(t):
        q,rem=divmod(t-r.phase_low_s,r.T_s)
        return q*r.tL_s+min(rem,r.tL_s)
    w=low(h)-low(l)
    return w*r.PL_W+(h-l-w)*r.PH_W
def mesh_cases(O,S,windows,ints):
    support=pd.read_csv(S/'results/support.csv')
    cases={'N10742937':(11700.,11760.),'N10742988':(4740.,4800.),'X04_083':(3600.,4500.),
           'X04_014':(0.,900.),'N10742766':(0.,900.),'N10742981':(4500.,5400.),'N10742982':(0.,900.)}
    for key,(a,b) in cases.items():
        with np.load(O/'.runtime/mesh'/(key+'.npz')) as data:
            e,p,k,ok=[data[g] for g in ('e','p','slope','ok')]
            n=int(data['n'])
        u=windows[(windows.run_id==key)&(windows.start_s==a)&(windows.end_s==b)&(windows.scale_s==b-a)&(windows.origin_s==0)]
        assert len(u)==1
        base=u.iloc[0];w,y=piece_integral(e,p,k,ok,a,b)
        what=key+' @%d–%d'%(a,b)
        check('T08',key,what,'有效秒','s',w,base.valid_s,1e-6,'逐线段裁切','windows')
        check('T08',key,what,'观测均值','W',y/w,base.actual_W,1e-5,'逐段梯形','windows')
        check('T08',key,what,'组卡时','card h',w*n/900,base.valid_s*4*n/3600,1e-7,'节点×4逐片核算','windows')
        check('T08',key,what,'组电量','kWh',n*y/3.6e6,n*base.actual_W*base.valid_s/3.6e6,1e-8,'逐段梯形','windows')
        valid=[(max(a,r.start_s),min(b,r.end_s)) for r in support[support.run_id==key].itertuples() if r.end_s>a and r.start_s<b]
        for method,g in ints[ints.run_id==key].groupby('method'):
            # Attach eligible observed energy outside each replacement, explicit interval intersections.
            remain=y if method.startswith('s_') or method=='rare' else 0.
            j=0.
            for r in g.itertuples():
                if r.start_s>=b or r.end_s<=a:continue
                for l,h in valid:
                    l=max(l,r.start_s);h=min(h,r.end_s)
                    if l>=h:continue
                    j+=pred_j(r,l,h)
                    if method.startswith('s_') or method=='rare':remain-=piece_integral(e,p,k,ok,l,h)[1]
            check('T08',key,what+' '+method,'表达均值','W',(j+remain)/w,base[method+'_W'],1e-5,'支持块逐段交叠及两态原函数','windows')
def verify(R,O):
    S=R/'Training/step3';U=S/'revision/results'
    read=lambda f:pd.read_csv(O/'results/shape'/(f+'.csv'))
    w=read('windows');z=read('scores');b=read('branches');u=read('support');iv=read('intervals')
    h=pd.read_csv(U/'jobs.csv')
    check('T03','主层','168 主层记录','作业集差','份',0,len(set(u.run_id)^set(h[h.quality!='PASS_LIMITED'].run_id)),0,'集合异或','support')
    j=b[b.method=='F'].merge(h,on='run_id',validate='one_to_one')
    for a,b0,metric,unit,tol in [('head_e_Wh','head_deficit_Wh4','首段亏电','Wh',1e-6),('head_s','head_valley_s','首谷长度','s',1e-6)]:
        check('T03','主层',metric, '历史差最大值',unit,0,np.max(abs(j[a]-j[b0])),tol,'修订作业表复核','branches')
    check('T03','主层','主体','历史差最大值','W',0,np.max(abs(j.body_W-4*j.per_card_headless_W)),1e-5,'修订作业表逐项核对','branches')
    k=b[~b.method.isin(['H','rare'])]
    check('T03','全部等能表达',str(len(k))+' 条','全记录净电差最大值','J',0,k.total_delta_J.abs().max(),1e-4,'逐分支读回','branches')
    cyc=read('cycles')
    observed=(cyc.end_low_s-cyc.start_s)*cyc.PL_W+(cyc.end_s-cyc.end_low_s)*cyc.PH_W
    check('T03','实测两态',str(len(cyc))+' 周期','按时间边界复核最大差','J',0,np.max(abs(observed-cyc.actual_J)),1e-5,'按低段结束切分','cycles')
    m=cyc.groupby(['run_id','chain_id'])[['fit_J','actual_J']].sum()
    check('T03','链内展开',str(len(m))+' 段','逐周期差值求和最大值','J',0,np.max(abs(m.fit_J-m.actual_J)),1e-4,'按链独立求和','cycles')
    minute=w[(w.scale_s==60)&(w.origin_s==0)].copy()
    # Cross check against original independent publication.
    old=pd.read_csv(S/'results/observed.csv');old=old[(old.protocol=='A')&(old.origin_s==0)&(old.scale_s==60)]
    a=minute.merge(old,on=['run_id','start_s'],validate='one_to_one')
    check('T06','全部分钟','逐作业含尾窗','时间键数量','窗',len(old),len(a),0,'Step3 原观测表','windows')
    for c,unit,tol in [('valid_s','s',1e-6),('actual_W','W',1e-5)]:
        check('T06','全部分钟','逐作业含尾窗',c+' 最大差',unit,0,(a[c+'_x']-a[c+'_y']).abs().max(),tol,'Step3 原观测表','windows')
    fields=[t for t in w if t.endswith('_W')]
    for d in [900,3600,0]:
        t=minute.copy()
        t['group']=t.start_s//d*d if d else 0.
        t[fields]=t[fields].multiply(t.valid_s,axis=0)
        m=t.groupby(['run_id','group'])
        ix=m[fields+['valid_s']].sum(min_count=1)
        comp=w[(w.scale_s==d)&(w.origin_s==0)].set_index(['run_id','start_s']).sort_index()
        assert len(ix)==len(comp) and np.all(ix.index.values==comp.index.values)
        v=comp[fields].multiply(comp.valid_s,axis=0)
        assert not (ix[fields].isna().to_numpy()^v.isna().to_numpy()).any()
        check('T06','细到粗','%ds 含残窗'%d,'最大电量差','J',0,np.nanmax(abs(ix[fields].to_numpy()-v.to_numpy())),1e-4,'逐分钟瓦秒和对直接积分','windows')
        check('T06','细到粗','%ds 含残窗'%d,'最大有效秒差','s',0,np.nanmax(abs(ix.valid_s.to_numpy()-comp.valid_s.to_numpy())),1e-6,'逐分钟秒数和','windows')
        if d:
            for name in ['eligible','eligible99']:
                full=(m.size()==d//60)&m[name].all()
                check('T06','细到粗','%ds %s'%(d,name),'合格标签差','个',0,np.sum(full.to_numpy()!=comp[name].to_numpy()),0,'逐分钟掩码取交集','windows')
    c=read('x04_windows')
    old=pd.read_csv(U/'windows.csv')
    old=old[(old.protocol=='B')&old.run_id.isin(c.run_id)]
    q=c.merge(old,on=['run_id','method','start_s','origin_s','scale_s'],validate='many_to_one')
    check('T08','X04前半推后半','共同支持','窗口键','个',len(c),len(q),0,'对照修订历史窗口','x04_windows')
    check('T08','X04前半推后半','五条记录含固定移相','功率最大差','W',0,np.max(abs(q.estimated_W-q.candidate_W)),1e-5,'历史时间窗交叉复核','x04_windows')
    for d,method,exact in [(60,'M1',159.24),(60,'M2',139.50),(900,'M1',7.50),(900,'M2',11.19)]:
        y=c[(c.run_id=='X04_083')&(c.scale_s==d)&(c.method==method)&(c.origin_s==0)&(c['cov']==.95)]
        check('T08','X04_083','%ds %s'%(d,method),'原共同 MAE','W',exact,np.average(abs(y.actual_W-y.estimated_W),weights=y.valid_s),.005,'同窗逐条重算','x04_windows','历史报告保留两位小数')
    x=u[(u.source=='X04')&u.short_visible]
    check('T08','X04可辨门槛','2Δ<5 秒','名单差','份',0,len(set(x.run_id)^{'X04_004','X04_101'}),0,'原检出间隔','support')
    for d,exact in [(60,1506.33),(900,66.41)]:
        q=w[(w.scale_s==d)&(w.origin_s==0)&w.eligible]
        check('T08','short60',str(d)+'s','整段替换最大差','W',exact,abs(q.s_F_W-q.actual_W).max(),.005,'直接逐窗找极值','windows','历史两位小数')
    for v0,expected,name in [(u.short60.sum(),75,'段'),((u.short60>0).sum(),20,'作业'),(u[u.source=='S01'].eligible_rare.sum(),11,'孤立短谷')]:
        check('T08','S01',name,'支持数','个',expected,v0,0,'分作业重计','support')
    mesh_cases(O,S,w,iv)
    out=O/'audit';out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(A).to_csv(out/'check_shape.csv',encoding='utf-8-sig',index=False,lineterminator='\n',float_format='%.15g')
    print(len(A),'checks',sum(r['status']=='FAIL' for r in A),'failed')
    assert all(row['status']=='PASS' for row in A)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=Path('../..'));p.add_argument('--out',type=Path,default=Path('.'))
    t=p.parse_args()
    assert t.out.resolve()==Path.cwd() or t.out.resolve().is_relative_to(Path.cwd())
    verify(t.repo.resolve(),t.out.resolve())

