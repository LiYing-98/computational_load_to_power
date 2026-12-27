"""Descriptive information loss only. Never import these target-based descriptions in estimation."""
from common import *
import numpy as np,pandas as pd
from statistics import median
def mean(x,d):return float(np.dot(x,d)/sum(d))
def corr(x,y):
    if len(x)<3 or np.std(x)<1e-9 or np.std(y)<1e-9:return None
    return float(np.corrcoef(x,y)[0,1])
def rhythm(x,ok,scale):
    # only complete eligible bins, pairwise deletion by lag, no imputation of missing values
    m=len(x);long=scale==60;start=2 if long else 3
    stop=min(120,m//(3 if long else 4))
    if stop<=start or (not long and ok.sum()<180):return dict(reason='short')
    k=3 if long else 61
    sm=np.convolve(np.where(ok,x,0),np.ones(k),mode='same')/np.maximum(1,np.convolve(ok,np.ones(k),mode='same'))
    v=x-sm if not long else x
    def c(lo,hi,lag):
        a=v[lo:hi];use=ok[lo:hi];b=use[:-lag]&use[lag:]
        return corr(a[:-lag][b],a[lag:][b])
    scores={t:c(0,m,t) for t in range(start-1,stop+2)}
    peaks=[t for t in range(start,stop+1) if all(scores[i] is not None for i in [t-1,t,t+1])
           and scores[t]>scores[t-1] and scores[t]>scores[t+1]]
    if not peaks:return dict(reason='no_local_max')
    p=max(peaks,key=scores.get)
    left=c(0,m//2,p);right=c(m//2,m,p)
    return dict(candidate_s=p*scale,r=scores[p],r1=left,r2=right,pairs=int(np.sum(ok[p:]&ok[:-p])),
        repeats=int(left is not None and right is not None and min(left,right)>=.3),reason='descriptive_peak_only')
def runs(mask,good):
    # Each lapse of coverage breaks the event. Full 1-second bins define short-event duration.
    a=mask&good
    b=np.diff(np.r_[0,a.astype(int),0])
    return [(int(i),int(j)) for i,j in zip(np.flatnonzero(b==1),np.flatnonzero(b==-1))]
def contrast(mins,k):
    a=mins.cpu_W.to_numpy();d=mins.valid_s.to_numpy()
    ok=mins.eligible.to_numpy().astype(bool)
    q=[]
    for t in range(5+k,len(a)-k+1):
        if not ok[t-k:t+k].all():continue
        l=a[t-k:t];r=a[t:t+k]
        if min(l)>max(r) or max(l)<min(r):
            left=mean(l,d[t-k:t]);right=mean(r,d[t:t+k])
            q.append(dict(at_s=t*60,width_min=k,pre_W=left,post_W=right,delta_W=right-left))
    return sorted(q,key=lambda z:(-abs(z['delta_W']),z['at_s']))
def main():
    assert digest(S/'audit/reading.md')==load(S/'audit/reading_time.json')['sha256']
    for z in read(O/'figures/atlas_index.csv'):
        assert (O/z['path']).is_file()
    J=keyed(O/'results/jobs.csv')
    W=pd.read_csv(O/'results/windows.csv')
    SE=pd.read_csv(O/'results/meter/seconds.csv.gz')
    S0=keyed(O/'figures/panels.csv'); observations=[];shape=[];simp=[];steps=[];osc=[];events=[];lags=[];selects=[];align=[]
    note={
     'A01':'起点较低，CPU 较早升高，GPU 后段多次回落。','A02':'首分钟低点位置与下探程度不同，需查结尾。','A03':'启动附近多级变化，主体 CPU 看似平稳。',
     'A04':'接近半小时的多次记录，起点低而平均线相近。','A05':'长段 GPU 下探重复，CPU 尖峰在刻钟上弱化。',
     'A06':'多组宽波形，局部时段有较大起伏。','A07':'除起点外查数次尖峰与逐机差异。','A08':'长短两类作业的四卡曲线差异较大，CPU 差较小。',
     'A09':'可见完整刻钟很少，不能凭单窗断定稳定。'}
    for j,a in J.items():
        n=int(a['hosts']);info=dict(run_id=j,business=a['business'],nodes=n)
        full=float(a['cpu_proxy_mean_W']);span=float(a['span_s']);sec=float(a['valid_s'])
        u=W[W.run_id==j];m=u[u.scale_s==60].reset_index(drop=True);q=u[(u.scale_s==900)&(u.eligible==1)]
        d=m.valid_s.to_numpy();p=m.cpu_W.to_numpy();t=m.start_s.to_numpy()
        im=m.eligible.to_numpy().astype(bool)
        assert np.allclose(t,np.arange(len(m))*60) and np.all(im[:-1]) and not im[-1]
        body=t>=300;cc=mean(p[body],d[body]);early=mean(p[~body],d[~body])
        c3=np.where(body,cc,early);W0=np.full_like(t,full);W1=np.full_like(t,cc)
        methods={'post_full':W0,'post_body':W1,'post_300':c3}
        allsteps={}
        for k in (3,5):
            a0=contrast(m,k);allsteps[k]=a0
            for rank,z in enumerate(a0):steps.append(dict(**info,rank=rank+1,**z))
            ps=c3.copy()
            if a0:
                before=t<a0[0]['at_s']
                for mask in (body&before,body&~before):ps[mask]=mean(p[mask],d[mask])
            methods['post_step'+str(k)]=ps
        second=SE[SE.run_id==j];x=second.cpu_W.to_numpy();dx=second.valid_s.to_numpy();ts=second.start_s.to_numpy()
        ok=(dx>=.95)&(ts+1<=span+1e-8)
        # restrict short pulse estimates to gap-free seconds. Keep other support at observation.
        continuous=(dx==1)&(ts>=300)
        for scale in (1,60):
            px,ox=(x[300:],ok[300:]) if scale==1 else (p[5:],im[5:])
            z=rhythm(px,ox,scale)
            lags.append(dict(**info,scale_s=scale,eligible_bins=int(sum(ox)),**z))
        remove={}
        for h in (5,10,20):
            for sign in ('high','low'):
                trig=(x>cc+h) if sign=='high' else (x<cc-h)
                parts=runs(trig,continuous)
                duration=[b-l for l,b in parts];gaps=np.diff([l for l,b in parts])
                mask=trig&continuous;short=np.zeros(len(x),dtype=bool)
                for l,b in parts:
                    if b-l<=5:short[l:b]=True
                dv=(cc-x)*dx
                if h==10:
                    remove[sign]=short
                    for k,(l,b) in enumerate(parts):
                        events.append(dict(**info,sign=sign,event_no=k+1,start_s=l,end_s=b,duration_s=b-l,
                            mean_W=float(x[l:b].mean()),min_W=min(x[l:b]),max_W=max(x[l:b]),
                            spacing_s=l-parts[k-1][0] if k else None,delta_vs_body_kWh=float(-dv[l:b].sum()/KWH)))
                osc.append(dict(**info,threshold_W=h,sign=sign,body_mean_W=cc,events=len(parts),duration_s=sum(duration),
                    eligible_s=int(sum(continuous)),time_share=float(mask.sum()/continuous.sum()),mean_W=float(x[mask].mean()) if mask.any() else None,
                    event_median_s=median(duration) if parts else None,max_s=max(duration,default=None),short_s=int(sum(short)),
                    spacing_median_s=float(np.median(gaps)) if len(gaps) else None,spacing_IQR_s=float(np.ptp(np.percentile(gaps,[25,75]))) if len(gaps) else None,
                    delta_if_omitted_kWh_node=float(dv[mask].sum()/KWH),short_delta_if_omitted_kWh_node=float(dv[short].sum()/KWH)))
        def collapse(z):
            return p+np.bincount(ts//60,weights=np.where(z,(cc-x)*dx,0.),minlength=len(p))/d
        methods['erase_brief']=collapse(remove['high']|remove['low'])
        methods['erase_dips']=collapse(remove['low'])
        methods['erase_peaks']=collapse(remove['high'])
        for sign in ('high','low'):
            z=body&im&((p>cc+10) if sign=='high' else (p<cc-10))
            methods['erase_min_'+sign]=np.where(z,cc,p)
        # Directly rebucket observed seconds to test the two resolutions.
        sumd=np.bincount(ts//60,weights=dx,minlength=len(p))
        e=np.bincount(ts//60,weights=x*dx,minlength=len(p))
        assert max(abs(sumd-d))<1e-6 and max(abs(e/d-p))<1e-5
        qp=q.cpu_W.to_numpy();qd=q.valid_s.to_numpy();idx=(q.start_s.to_numpy()/60).astype('int64')
        def quarters(v):return np.array([mean(v[k:k+15],d[k:k+15]) for k in idx])
        assert max(abs(quarters(p)-qp))<1e-5
        for name,est in methods.items():
            qest=quarters(est);de=est-p;net=float(de@d/KWH)
            simp.append(dict(**info,method=name,minutes=int(sum(im)),quarters=len(qd),full_valid_s=sec,
              mae_min_W=mean(np.abs(de[im]),d[im]),mae_q_W=mean(abs(qest-qp),qd),max_q_W=max(abs(qest-qp)),
              first_q_error_W=qest[0]-qp[0],first_group_kWh=(qest[0]-qp[0])*qd[0]*n/KWH,
              full_net_kWh_node=net,full_net_kWh_group=net*n,full_signed_pct=100*net*KWH/(full*sec),
              sum_min_abs_kWh_node=float(abs(de)@d/KWH),sum_q_abs_kWh_node=float(abs(qest-qp)@qd/KWH),
              q_support_s=float(qd.sum()),known_after_only=1))
        for z1,z2 in zip(q.itertuples(),list(q.itertuples())[1:]):
            if z1.end_s==z2.start_s:
                dc=z2.cpu_W-z1.cpu_W;dg=z2.gpu4_W-z1.gpu4_W
                align.append(dict(**info,start_s=z1.start_s,next_s=z2.start_s,cpu_delta_W=dc,gpu4_delta_W=dg,
                    abs_product=abs(dc*dg),direction='opposite' if dc*dg<0 else ('same' if dc*dg>0 else 'flat')))
        seq=[z for z in simp if z['run_id']==j and z['method']=='post_body'][0]
        peak_idx=int(np.nanargmax(np.where(ok,x,np.nan)))
        gate=allsteps[3][0] if allsteps[3] else {}
        row=dict(**info,figure_id=S0[j]['figure_id'],minutes=int(sum(im)),quarters=len(qp),full_W=full,head300_W=early,body300_W=cc,
          body_minus_start_W=cc-early,first_q_W=qp[0],later_q_W=mean(qp[1:],qd[1:]) if len(qp)>1 else None,
          first_minus_later_W=qp[0]-mean(qp[1:],qd[1:]) if len(qp)>1 else None,
          first_if_body_error_W=seq['first_q_error_W'],first_omission_vs_segmented_W=cc-quarters(c3)[0],
          full_omission_group_kWh=seq['full_net_kWh_group'],full_omission_pct=seq['full_signed_pct'],
          q_abs_dev_W=mean(abs(qp-full),qd),min_abs_dev_W=mean(abs(p[im]-full),d[im]),
          body_min_abs_dev_W=mean(abs(p[im&body]-cc),d[im&body]),body_min_p05_W=np.quantile(p[im&body],.05),body_min_p95_W=np.quantile(p[im&body],.95),
          n_step3=len(allsteps[3]),n_step5=len(allsteps[5]),largest_step3_s=gate.get('at_s'),largest_step3_W=gate.get('delta_W'),
          largest_step5_W=allsteps[5][0]['delta_W'] if allsteps[5] else None,
          max_second_s=peak_idx,max_second_W=x[peak_idx],max_second_gpu_W=second.iloc[peak_idx].gpu4_W,seconds95=int(ok.sum()))
        shape.append(row)
        ob=dict(figure_id=row['figure_id'],run_id=j,slot=S0[j]['slot'],initial_read=note[row['figure_id']],interval='0 to span; first 360s',
            measurement='CPU_proxy_W and GPU actual_W',source='figures/panels.csv',test='results/shape/job.csv',
            body_minus_head_W=row['body_minus_start_W'],quarter_count=len(qp),quarter_mad_W=row['q_abs_dev_W'],
            next_check='single_quarter' if len(qp)<2 else 'paired windows available')
        observations.append(ob)
    def pick(name,ls,f,rev=True):
        k=sorted(ls,key=lambda z:(f(z)*(-1 if rev else 1),z['run_id'],z.get('start_s',0)))
        if not k:return
        z=k[0];selects.append(dict(test=name,denominator=len(ls),run_id=z['run_id'],observed=f(z),
              at_s=z.get('start_s',z.get('largest_step3_s') if 'step' in name else 0),business=z['business'],nodes=z['nodes']))
    pick('stable_q',[z for z in shape if z['quarters']>=2],lambda z:z['q_abs_dev_W'],False)
    pick('largest_step3',[z for z in shape if z['n_step3']],lambda z:abs(z['largest_step3_W']))
    pick('opposite',[z for z in align if z['direction']=='opposite'],lambda z:z['abs_product'])
    pick('omit_head',shape,lambda z:abs(z['first_omission_vs_segmented_W']))
    pick('max_1s',shape,lambda z:z['max_second_W'])
    selects[-1]['at_s']=next(z['max_second_s'] for z in shape if z['run_id']==selects[-1]['run_id'])
    for n,L in [('job',shape),('simplification',simp),('steps',steps),('rhythm',lags),('events',events),('excursions',osc),
                ('directions',align),('selection',selects)]:put('results/shape/'+n+'.csv',L)
    put('figures/observations.csv',observations)
    print('cases',[(z['test'],z['run_id'],round(z['observed'],4),z['denominator']) for z in selects])
    print('events',len(events),'steps',len(steps),'comparisons',len(simp))
if __name__=='__main__':main()
