"""Additional shape-only test. Fixed-duration block averages conserve energy; offset probes boundary leakage."""
from common import *
import numpy as np,pandas as pd
from statistics import median
def main():
    seconds=pd.read_csv(O/'results/meter/seconds.csv.gz')
    Q=bins([r for r in read(O/'results/windows.csv') if r['eligible']=='1' and r['scale_s']=='900'])
    A=[];P=[];D=[]
    def blocks(flags):
        g=np.diff(np.r_[0,flags.astype(int),0])
        return list(np.flatnonzero(g<0)-np.flatnonzero(g>0))
    for z in read(O/'results/shape/rhythm.csv'):
        if z['scale_s']!='1' or z['repeats']!='1':continue
        j=z['run_id'];k=int(z['candidate_s'])
        d=seconds[seconds.run_id==j];x=d.cpu_W.to_numpy();v=d.valid_s.to_numpy();n=int(z['nodes'])
        assert np.array_equal(d.start_s,range(len(d)))
        for shift in (0,k//2):
            first=300+shift
            # Partial ending seconds left untouched. Each full candidate block is a local reconstruction.
            end=first+((v.size-1-first)//k)*k
            X=x[first:end].reshape(-1,k);V=v[first:end].reshape(-1,k)
            ok=(V==1).all(axis=1);assert ok.sum()>=3
            B=np.sum(V*X,axis=1)/V.sum(axis=1)
            m=X[ok];mu=B[ok];hi=m>mu[:,None];lo=~hi
            phi=m-mu[:,None];seq=np.flatnonzero(ok);pk=np.argmax(m,axis=1)
            spacing=np.diff(seq*k+pk)[np.diff(seq)==1]
            median_span=[]
            for high in (True,False):
                valid=np.zeros_like(X,dtype=bool);valid[ok]=hi if high else lo
                median_span.append(float(median(blocks(valid.ravel()))))
            changes=np.zeros(len(v));changes[first:end]=((B[:,None]-X)*V).ravel()
            check=math.fsum(changes)/KWH
            assert abs(check)<1e-9
            zd=[];qtime=[];base=dict(run_id=j,business=z['business'],nodes=n,candidate_s=k,offset_s=shift)
            for q in Q[j]:
                t=int(float(q['start_s']));s=float(q['valid_s'])
                change=math.fsum(changes[t:t+900])/s
                P.append(dict(**base,start_s=t,valid_s=s,change_W=change,change_group_kWh=n*s*change/KWH))
                zd.append(change);qtime.append(s)
            for i in range(k):
                D.append(dict(**base,phase_s=i,complete_blocks=len(m),phase_mean_W=mean_at(m[:,i]),
                    demeaned_W=mean_at(phi[:,i]),first_half_W=mean_at(phi[:len(m)//2,i]),second_half_W=mean_at(phi[len(m)//2:,i])))
            A.append(dict(**base,blocks=len(B),clean_blocks=len(m),clean_s=m.size,high_W=mean_at(m[hi]),low_W=mean_at(m[lo]),
                    high_pct=100*hi.mean(),low_pct=100*lo.mean(),high_median_s=median_span[0],low_median_s=median_span[1],
                    contiguous_pairs=len(spacing),peak_spacing_median_s=median(spacing) if len(spacing) else None,
                    peak_spacing_IQR_s=float(np.ptp(np.quantile(spacing,[.25,.75]))) if len(spacing) else None,
                    phase_amplitude_W=np.ptp(phi.mean(axis=0)),smooth_abs_W=abs(changes).sum()/V.sum(),q_MAE_W=weighted(list(map(abs,zd)),qtime),
                    q_max_abs_W=max(map(abs,zd)),full_group_net_kWh=n*check,q_abs_group_kWh=n*sum(abs(a)*s for a,s in zip(zd,qtime))/KWH))
    for k,L in [('cycles_second',A),('cycles_phase',D),('cycles_quarter',P)]:put('results/shape/'+k+'.csv',L)
    print('second lag shape check',len(A),len(P))
def mean_at(x):return float(np.mean(x))
if __name__=='__main__':main()
