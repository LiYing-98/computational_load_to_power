"""Within-batch comparisons. Every pair retains both run IDs. No inferential resampling of hosts."""
from common import *
import numpy as np,pandas as pd
from statistics import median
def pearson(x,y,w=None):
    x=np.asarray(x,float);y=np.asarray(y,float)
    if len(x)<3:return None
    w=np.ones(len(x)) if w is None else np.asarray(w,float)
    x=x-np.average(x,weights=w);y=y-np.average(y,weights=w)
    v=math.sqrt(float((w*x)@x)*float((w*y)@y))
    return float((w*x)@y)/v if v>1e-10 else None
def label(r):return 'insufficient' if r is None else ('weak' if abs(r)<.3 else 'positive' if r>0 else 'negative')
def main():
    J=keyed(O/'results/jobs.csv'); G=keyed(O/'audit/groups.csv')
    allids=sorted(J); aliases={t['host_id']:t['alias'] for t in read(O/'figures/host_key.csv')}
    H={j:{t['host_id']:float(t['measured_W']) for t in rows} for j,rows in bins([r for r in read(O/'results/hosts.csv') if r['position']=='full']).items()}
    U={j:{t['host_id']:float(t['gpu4_W']) for t in rows} for j,rows in bins([r for r in read(O/'results/hosts.csv') if r['position']=='full']).items()}
    active=keyed(O/'results/shape/job.csv')
    W=pd.read_csv(O/'results/windows.csv')
    sec=pd.read_csv(O/'results/meter/seconds.csv.gz')
    ctrl=[];reused=[];leave=[];grid=[];contrast=[];cross=[];ranges=[];matched=[];exposure=[]
    def n(j):return int(J[j]['hosts'])
    def business(j):return J[j]['business']
    def C(j):return float(J[j]['cpu_proxy_mean_W'])
    def hosts(s):return set.union(*(set(H[j]) for j in s))
    def group(t,k):return [j for j in allids if (t=='all' or business(j)==t) and (k==0 or n(j)==k)]
    def rng(xs):return max(xs)-min(xs)
    def factor(factor,controls,comparison,unit,ids,direction,diff,sens,confound,grade,src):
        ctrl.append(dict(factor=factor,matched_conditions=controls,comparison=comparison,sample_unit=unit,jobs=len(ids),hosts=len(hosts(ids)) if ids else 0,
                  direction=direction,delta_W=diff,sensitivity=sens,confounding=confound,evidence_grade=grade,evidence='results/'+src))
    oldhosts=keyed(T/'step2/revision/results/z12/cpu_hosts.csv','host_id')
    oldjobs=keyed(T/'step2/revision/results/z12/cpu_jobs.csv')
    base={(z['task'],z['gpu_count']):z for z in read(T/'step2/revision/results/z12/cpu_groups.csv')}
    ref={(z['run_id'],z['host_id']):z for z in read(T/'step2/revision/results/z12/cpu_observations.csv')}
    for j in allids:
        b=H[j];m=median(b.values());med_g=median(U[j].values())
        close(rng(b.values()),oldjobs[j]['range_W'],1e-5)
        close(rng(U[j].values()),oldjobs[j]['G4_range_W'],1e-5)
        ranges.append(dict(run_id=j,nodes=n(j),business=business(j),median_W=m,mean_W=C(j),range_W=rng(b.values()),gpu_range_W=rng(U[j].values()),
                      min_host=aliases[min(b,key=b.get)],max_host=aliases[max(b,key=b.get)],mean_without_max_W=avg(x for h,x in b.items() if h!=max(b,key=b.get))))
        for h,p in sorted(b.items()):
            close(p-m,ref[j,h]['C_vs_median_W'],1e-5)
            exposure.append(dict(run_id=j,alias=aliases[h],business=business(j),nodes=n(j),full_W=p,vs_median_W=p-m,
                gpu4_W=U[j][h],gpu_vs_median_W=U[j][h]-med_g,is_max=int(p==max(b.values())),
                rank_desc=1+sum(x>p for x in b.values()),role='unknown'))
    for h in sorted(aliases):
        ids=[j for j in allids if h in H[j]]
        a=[H[j][h]-median(H[j].values()) for j in ids]
        valid=[v for v,j in zip(a,ids) if n(j)>1]
        assert len(ids)==int(oldhosts[h]['jobs'])
        reused.append(dict(host_id=h,alias=aliases[h],jobs=len(ids),configs=len({J[j]['planned_config'] for j in ids}),runs='|'.join(ids),
                  multi_jobs=len(valid),max_job_count=sum(H[j][h]==max(H[j].values()) for j in ids if n(j)>1),
                  mean_vs_med_W=avg(valid),min_vs_med_W=min(valid,default=None),max_vs_med_W=max(valid,default=None),
                  shared_codes_verified='within S01 source',role='unknown'))
    for a,b in itertools.combinations(allids,2):
        intersection=set(H[a])&set(H[b]);over=G[a]['start_local']<G[b]['end_local'] and G[b]['start_local']<G[a]['end_local']
        matched.append(dict(left=a,right=b,left_type=business(a),right_type=business(b),left_n=n(a),right_n=n(b),shared=len(intersection),
             overlap_in_time=int(over),host_time_collision=int(over and len(intersection)>0),
             intersection='|'.join(sorted(aliases[k] for k in intersection)),union_size=len(set(H[a])|set(H[b])),
             screen='same_business' if business(a)==business(b) else 'different_business'))
    for t in ('all','LoRA','SD'):
        for k in [0,1,2,4,8,16]:
            ids=group(t,k)
            if not ids:continue
            values=[C(j) for j in ids];m=median(values)
            sets=[set(H[j]) for j in ids];hf=[rng(H[j].values()) for j in ids]
            c=collections.Counter(h for j in ids for h in H[j])
            info=dict(business=t,nodes=k or 'all')
            level=dict(**info,jobs=len(ids),hosts=len(hosts(ids)),machine_runs=sum(c.values()),all_shared=len(set.intersection(*sets)),
               reused=sum(v>1 for v in c.values()),max_repeats=max(c.values()),mean_W=avg(values),p50_W=m,minimum_W=min(values),
               maximum_W=max(values),sd_W=float(np.std(values,ddof=1)),range_job_W=rng(values),range_host_p50_W=median(hf),
               range_host_max_W=max(hf),group_mean_kW=avg(C(j)*n(j)/1000 for j in ids),
               head_W=avg(float(active[j]['head300_W']) for j in ids),body_W=avg(float(active[j]['body300_W']) for j in ids),
               min_valid_s=min(float(J[j]['valid_s']) for j in ids),max_valid_s=max(float(J[j]['valid_s']) for j in ids),
               runs='|'.join(ids))
            grid.append(level)
            if t!='all':
                ref0=base[t,str(4*k) if k else 'all']
                for x,y in [('jobs','jobs'),('hosts','hosts'),('common','all_shared'),('observations','machine_runs')]:assert int(ref0[x])==level[y]
                for x,y in [('job_median_W','p50_W'),('range_median_W','range_host_p50_W')]:close(ref0[x],level[y],1e-5)
            for h in sorted(hosts(ids)):
                new=[[v for hh,v in H[j].items() if hh!=h] for j in ids]
                kept=[v for v in new if v]
                leave.append(dict(**info,excluded=aliases[h],touched=c[h],original_jobs=len(ids),jobs_remaining=len(kept),
                    orig_mean_W=avg(values),new_mean_W=avg(avg(v) for v in kept),
                    mean_delta_W=avg(avg(v) for v in kept)-avg(values) if kept else None,
                    old_range_median_W=median(hf),new_range_median_W=median(rng(v) for v in kept) if kept else None))
    pairs=[]
    def compare(key,kind,g0,g1):
        change=[];hp=[];job_matched=[];same=hosts(g0)&hosts(g1)
        for a,b in itertools.product(g0,g1):
            shared=set(H[a])&set(H[b]);delta=C(b)-C(a);change.append(delta)
            same_d=avg(H[b][h]-H[a][h] for h in sorted(shared))
            if shared:job_matched.append(same_d)
            pairs.append(dict(comparison=key,left=a,right=b,shared=len(shared),cpu_diff_W=delta,group_diff_kW=(n(b)*C(b)-n(a)*C(a))/1000,
                  on_shared_W=same_d,opposite=int(kind=='business' and delta<0),uncontrolled='job time, role, input workload, background'))
        for h in sorted(same):
            left=[j for j in g0 if h in H[j]];right=[j for j in g1 if h in H[j]]
            x=avg(H[j][h] for j in left);y=avg(H[j][h] for j in right);hp.append(y-x)
            cross.append(dict(comparison=key,alias=aliases[h],left_runs='|'.join(left),right_runs='|'.join(right),
                   left_W=x,right_W=y,delta_W=y-x,unit='shared alias equal, within-cell run mean'))
        lo=[]
        for h in sorted(hosts(g0+g1)):
            def without(ids):
                return avg(avg(v for k,v in H[j].items() if k!=h) for j in ids if n(j)>1 or h not in H[j])
            x,y=without(g0),without(g1)
            if x is not None and y is not None:
                lo.append(y-x);contrast.append(dict(comparison=key,excluded=aliases[h],delta_W=y-x))
        z=dict(comparison=key,kind=kind,left_jobs=len(g0),right_jobs=len(g1),left_hosts=len(hosts(g0)),right_hosts=len(hosts(g1)),
              shared_hosts=len(same),cartesian=len(change),negative=sum(x<0 for x in change),
              mean_diff_W=avg(change),median_level_diff_W=median(C(i) for i in g1)-median(C(i) for i in g0),
              pair_min_W=min(change),pair_max_W=max(change),direct_pairs_shared=len(job_matched),pair_shared_W=avg(job_matched),
              host_equal_diff_W=avg(hp),host_pairs_negative=sum(x<0 for x in hp),
              loo_min_W=min(lo) if lo else None,loo_max_W=max(lo) if lo else None,
              group_diff_kW=(avg(n(i)*C(i) for i in g1)-avg(n(i)*C(i) for i in g0))/1000,
              body_diff_W=avg(float(active[i]['body300_W']) for i in g1)-avg(float(active[i]['body300_W']) for i in g0))
        if kind=='business':c='same total cards, platform, 4 cards/host';d='LoRA minus SD';g='model, data, time, offload, load, host selection'
        else:c='same business, platform, 4 cards/host';d='larger minus smaller';g='global batch, progress, duration, parallelism, host mix'
        factor(kind,c,key,'original job',g0+g1,d,z['mean_diff_W'],'shared aliases='+str(len(hp))+'; see comparisons.csv',g,'descriptive','factors/comparisons.csv')
        return z
    levels=[compare('LoRA-SD_'+str(k),'business',group('SD',k),group('LoRA',k)) for k in [2,4,8,16]]
    for t in ['LoRA','SD']:
        for l,r in itertools.combinations(sorted(set(n(i) for i in group(t,0))),2):
            levels.append(compare(f'{t}_{r}-{l}','nodes',group(t,l),group(t,r)))
    factor('active_cards','within Kestrel','one supported layout','job',allids,'constant 4',None,'4 observed GPU streams','no partial-card contrast','not_identified','jobs.csv')
    for k,c in [('offload','ZeRO-3 paper context only'),('loader','threads, storage, preprocessing not known'),('role','rank, affinity, competing processes, policy not logged'),('checkpoint','event timestamps absent')]:
        factor(k,'same business needed','toggle','job',allids,'unknown',None,c,'unobserved or collinear','not_identified','jobs.csv')
    factor('reuse','same source code, contemporaneous within-job deviation','median-centered host','job × code',allids,
           'heterogeneous',None,'leave each host once','role, affinity and policy','association','factors/host_history.csv')
    for k,v in [('grids',grid),('comparisons',levels),('pairs',pairs),('paired_hosts',cross),('host_history',reused),('host_ranges',ranges),('exposure',exposure),
                ('leave_host',leave),('leave_host_contrasts',contrast),('overlap',matched)]:
        put('results/factors/'+k+'.csv',v)
    return J,W,sec,ctrl
def assoc(J,W,sec,ctrl):
    allpairs=[];within=[];summary=[];across=[]
    for (t,n,l),df in W[(W.eligible==1)&(W.scale_s==900)].groupby(['business','nodes','start_s']):
        for x,y in itertools.combinations(df.sort_values('run_id').itertuples(),2):
            dc=y.cpu_W-x.cpu_W;dg=y.gpu4_W-x.gpu4_W
            allpairs.append(dict(business=t,nodes=n,start_s=l,left=x.run_id,right=y.run_id,cpu_diff_W=dc,gpu4_diff_W=dg,
                same_relative_quarter=1,matched_status='each native valid support; not simultaneous',within50=int(abs(dg)<=50),
                left_valid_s=x.valid_s,right_valid_s=y.valid_s))
    valid=[z for z in allpairs if z['within50']]
    adverse=sorted(valid,key=lambda z:(-abs(z['cpu_diff_W']),z['left'],z['right'],z['start_s']))[0]
    for z in allpairs:z['selected_opposite']=int(z is adverse)
    put('results/factors/quarter_pairs.csv',allpairs)
    for scale in (1,60,900):
        A=sec if scale==1 else W[(W.scale_s==scale)&(W.eligible==1)]
        parts=[('all',0,None),('first300',0,300),('post300',300,None)] if scale!=900 else [('all',0,None),('post900',900,None)]
        for phase,lo,hi in parts:
            B=A[A.start_s>=lo]
            if hi:B=B[B.start_s<hi]
            buffers={}
            for j,f in B.groupby('run_id'):
                if scale==1:f=f[(f.valid_s>=.95)&(f.start_s+1<=float(J[j]['span_s'])+1.e-8)]
                x=f.cpu_W.to_numpy();y=f.gpu4_W.to_numpy();w=f.valid_s.to_numpy()
                t=J[j]['business'];n=int(J[j]['hosts'])
                r=pearson(x,y,w)
                pair=np.diff(f.start_s.to_numpy())==scale;dx=np.diff(x)[pair];dy=np.diff(y)[pair]
                same=int(sum(dx*dy>0));opp=int(sum(dx*dy<0))
                within.append(dict(run_id=j,business=t,nodes=n,scale_s=scale,phase=phase,windows=len(x),valid_s=w.sum(),r=r,
                    direction=label(r),same_steps=same,opposite_steps=opp,flat_steps=int(len(dx)-same-opp),diff_r=pearson(dx,dy)))
                if len(x):
                    m=float(np.average(x,weights=w));p=float(np.average(y,weights=w))
                    buffers[j]=(x-m,y-p,w,m,p,t,r)
            for t in ('all','LoRA','SD'):
                b=[z for z in buffers.values() if t=='all' or z[5]==t]
                x=np.concatenate([z[0] for z in b]);y=np.concatenate([z[1] for z in b]);w=np.concatenate([z[2] for z in b])
                equal=np.concatenate([z[2]/z[2].sum() for z in b])
                counts=collections.Counter(label(z[-1]) for z in b)
                summary.append(dict(business=t,phase=phase,scale_s=scale,jobs=len(b),windows=len(x),valid_s=w.sum(),
                    within_job_centered_r=pearson(x,y,w),within_job_equal_weight_r=pearson(x,y,equal),between_means_r=pearson([z[3] for z in b],[z[4] for z in b]),
                    median_r=median([z[-1] for z in b if z[-1] is not None]) if any(z[-1] is not None for z in b) else None,
                    positive=counts['positive'],negative=counts['negative'],weak=counts['weak'],not_estimable=counts['insufficient']))
    for k in ['all','LoRA','SD']:
        for n in [0,1,2,4,8,16]:
            x=[j for j,q in J.items() if (k=='all' or q['business']==k) and (not n or int(q['hosts'])==n)]
            if not x:continue
            r=pearson([float(J[j]['cpu_proxy_mean_W']) for j in x],[float(J[j]['gpu4_W']) for j in x])
            across.append(dict(business=k,nodes=n or 'all',jobs=len(x),scope='full job means incl tail; equal job',r=r,direction=label(r)))
    for p,L in [('correlations',within),('association',summary),('between_jobs',across)]:
        put('results/factors/'+p+'.csv',L)
    for nm,k,cond,src in [('GPU_CPU','overall','same job support','association.csv'),('inverse_example','GPU4 delta <=50 W','same business and scale, relative quarter','quarter_pairs.csv')]:
        ctrl.append(dict(factor=nm,matched_conditions=cond,comparison=k,sample_unit='job' if nm=='GPU_CPU' else 'shared relative index',jobs=len(J),hosts=62,
            direction='diagnostic' if nm=='GPU_CPU' else 'right minus left',delta_W=None if nm=='GPU_CPU' else adverse['cpu_diff_W'],
            sensitivity='scale and phase' if nm=='GPU_CPU' else f'{len(valid)} of {len(allpairs)}',
            confounding='common trends, clocks, different workload, not causal',evidence_grade='association',evidence='results/factors/'+src))
    put('results/factors.csv',ctrl)
    print('comparable pairs',len(valid),'/',len(allpairs),'opposite',adverse)
if __name__=='__main__':assoc(*main())
