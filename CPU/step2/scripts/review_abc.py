"""Independent A-C review using timestamps, counters and mW directly from raw text. No production integration methods."""
from common import *
from datetime import datetime as DT
from collections import deque
def near(x,y,tol=1e-6):
    if abs(x-y)>tol or not np.isfinite(x+y):raise ValueError((x,y))
def verify(z,sub,side):
    first=sub.iloc[0]
    name=first.rapl_member if side=='cpu' else first.nvml_member
    origin=DT.fromisoformat(first.origin)
    rows=[];selected=list(sub.itertuples());i=0
    with z.open(name) as stream:
        top=[stream.readline() for _ in range(3)]
        assert first.job_id in top[0].decode()
        while True:
            line=stream.readline()
            if not line or i==len(selected):break
            if line.startswith(b'#'):continue
            data=line.split()
            stamp=DT.fromisoformat(data[0].decode())
            t=(stamp-origin).total_seconds()
            r=selected[i]
            if t<r.start_s-1:continue
            if t>r.end_s+1:
                i+=1
                if i>=len(selected):break
            rows.append((t,*[float(v) for v in data[2:6]]))
    a=np.array(rows)
    dt=np.diff(a[:,0])
    if side=='cpu':x=np.diff(a[:,[1,3]],axis=0)/1e6/dt[:,None]
    else:x=a[:-1,1:5]/1000
    return np.column_stack((a[:-1,0],a[1:,0],x.sum(1)))[(dt>0)&(dt<.3)&(x>=0).all(1)&np.isfinite(x).all(1)]
def integrate(c,g,lo,hi):
    # Advance the earlier right endpoint; accumulate only positive overlaps.
    a,b=[v[(v[:,0]<hi)&(v[:,1]>lo)] for v in [c,g]]
    i=j=0;dt=x=y=0.
    while i<len(a) and j<len(b):
        u,v,p=a[i];s,t,q=b[j]
        dur=max(0.,min(v,t,hi)-max(u,s,lo))
        dt+=dur;x+=dur*p;y+=dur*q
        if v<=t:i+=1
        if v>=t:j+=1
    return dt,x/dt,y/dt
def main():
    w=pd.read_parquet(A/'window_power.parquet')
    paired=w[w.is_primary&w.eligible_pair]
    summ=pd.read_csv(B/'hardware_session_summary.csv').set_index('family')
    assoc=pd.read_csv(C/'within_between_association.csv')
    scans=pd.read_csv(C/'demand_response_summary.csv')
    result=[];group=[]
    with archive() as z:
        for f,g in paired.groupby('family'):
            ref=summ.loc[f]
            near(g.cpu_W.quantile(.5),ref.cpu_median_W)
            near(np.median(g.cpu_W/(g.cpu_W+g.gpu_W)),ref.median_cpu_share)
            special=w[(w.family==f)&((w.window_type=='startup')|((w.run_id=='offline_000076')&w.is_primary))]
            if f!='offline':
                r=pd.read_csv(B/'state_contrasts.csv')
                near(g.cpu_W.mean()-special.cpu_W.item(),r[(r.family==f)&r.ref_W.notna()].difference_W.item())
            sub=pd.concat([g.iloc[[0,len(g)//2,-1]],special]).sort_values('start_s')
            c=verify(z,sub,'cpu');u=verify(z,sub,'gpu')
            for row in sub.itertuples():
                seconds,p,q=integrate(c,u,row.start_s,row.end_s)
                near(seconds,row.valid_s);near(p,row.cpu_W);near(q,row.gpu_W)
                near(p*seconds,row.cpu_J,1e-4);near(q*seconds,row.gpu_J,1e-4)
                result.append(dict(window_id=row.window_id,seconds=seconds,cpu_W=p,gpu_W=q,abs_error_cpu_W=abs(row.cpu_W-p),abs_error_gpu_W=abs(row.gpu_W-q)))
            obs=[]
            for k,h in g.groupby('scan_group_id'):
                val=h.groupby('demand').cpu_W.median()
                s=scans[(scans.segment=='full')&(scans.scan_group_id==k)].iloc[0]
                near((val.max()-val.min())/val.median()*100,s.cpu_range_pct)
                obs.extend(zip(h.cpu_W-h.cpu_W.mean(),h.gpu_W-h.gpu_W.mean()))
            y,x=np.array(obs).T
            a=assoc[(assoc.family==f)&(assoc.scope=='within')&(assoc.weighting=='run')].iloc[0]
            r=x@y/np.sqrt((x@x)*(y@y));slope=x@y/(x@x)
            near(a.pearson,r);near(a.cpu_per_100W,100*slope)
            group.append(dict(family=f,within_r=r,cpu_per100_W=slope*100,n=len(g)))
    rec=read(A/'measurement_gate.json')
    assert all(sha(R/k)==v for k,v in rec['sha256'].items())
    save(REP/'independent_abc.json',dict(utc=now(),status='passed',raw_windows=result,method='Uncached text measurements, datetime parsing, forward top energy / 1e6, NVML mW / 1000, two pointers, absolute dt cutoff 0.3s in checked samples. Startup included; compare W <=1e-6 and J <=1e-4.',by_family=group,verified=['three medians and component shares','two startup contrasts','all full scan relative ranges','within-group correlation and slope','gate fingerprints']))
    print(len(result),max(i['abs_error_cpu_W'] for i in result),max(i['abs_error_gpu_W'] for i in result))
if __name__=='__main__':main()
