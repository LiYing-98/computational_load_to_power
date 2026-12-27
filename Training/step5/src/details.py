"""Exploratory phase folding, primary counter trace-back and single-host checks."""
from common import *
import numpy as np
from statistics import median,pstdev
from itertools import groupby

def cycles():
    L=bins(read(O/'results/windows.csv'));J=keyed(O/'results/jobs.csv')
    shapes=[];profile=[];episodes=[];ql=[];periods=[]
    for r in read(O/'results/shape/rhythm.csv'):
        if not (r['business']=='SD' and int(r['nodes'])<=2 and r['scale_s']=='60'):continue
        j=r['run_id'];lag=int(r['candidate_s'])//60
        mins=[z for z in L[j] if z['scale_s']=='60' and z['eligible']=='1' and float(z['start_s'])>=300]
        assert all(float(z['start_s'])==300+i*60 for i,z in enumerate(mins))
        def meanid(A):return weighted([float(mins[i]['cpu_W']) for i in A],[float(mins[i]['valid_s']) for i in A])
        keys=[list(range(i,len(mins),lag)) for i in range(lag)]
        good=[i for a in keys if len(a)>=3 for i in a]
        full=meanid(good);base=dict(run_id=j,nodes=r['nodes'],lag_min=lag)
        changes={};plateau={True:[],False:[]};intervals={True:[],False:[]}
        for x,ids in enumerate(keys):
            p=meanid(ids)
            profile.append(dict(**base,phase_min=x,cycles=len(ids),eligible=len(ids)>=3,phase_W=p,center_W=full,
                amplitude_W=p-full,level='high' if p>full else 'low',min_W=min(float(mins[i]['cpu_W']) for i in ids),
                max_W=max(float(mins[i]['cpu_W']) for i in ids),std_W=pstdev(float(mins[i]['cpu_W']) for i in ids)))
            if len(ids)<3:continue
            high=p>full;plateau[high].extend(ids)
            for i in ids:changes[300+i*60]=(full-p,high)
        t=sorted(changes);ss=0
        while ss<len(t):
            b=ss+1;h=changes[t[ss]][1]
            while b<len(t) and changes[t[b]][1]==h and t[b]==t[b-1]+60:b+=1
            dur=t[b-1]+60-t[ss]
            censored=ss==0 or b==len(t) or t[ss]!=t[ss-1]+60 or t[b]!=t[b-1]+60
            intervals[h].append(dur)
            episodes.append(dict(**base,from_s=t[ss],to_s=t[b-1]+60,level='high' if h else 'low',duration_s=dur,censored=censored))
            ss=b
        dq=[];sec=[];net=0.;absolute=0.
        for z in L[j]:
            a=int(float(z['start_s']))
            if z['scale_s']=='60' and a in changes:
                de=changes[a][0]*float(z['valid_s'])
                net+=de;absolute+=abs(de)
            if z['scale_s']=='900' and z['eligible']=='1':
                amount=sum(changes.get(tt,(0,None))[0]*float(mins[(tt-300)//60]['valid_s']) for tt in range(a,a+900,60) if tt in changes)
                sec.append(float(z['valid_s']));dq.append(amount/sec[-1])
                ql.append(dict(**base,start_s=a,change_W=dq[-1],valid_s=sec[-1],node_delta_kWh=amount/KWH))
        duration=lambda idx:sum(float(mins[i]['valid_s']) for i in idx)
        A=dict(**base,r=r['r'],r_left=r['r1'],r_right=r['r2'],eligible_minutes=len(good),body_minutes=len(mins),valid_s=duration(good),
               profile_mean_W=full,quarters=len(dq),q_abs_change_W=weighted(map(abs,dq),sec),q_max_change_W=max(map(abs,dq)),
               q_abs_change_kWh=sum(abs(v)*s for v,s in zip(dq,sec))/KWH,node_signed_change_kWh=net/KWH,
               node_abs_change_at_min_kWh=absolute/KWH,group_abs_change_at_min_kWh=absolute/KWH*int(r['nodes']))
        assert abs(net/KWH)<1e-9
        for h,p in [(True,'high'),(False,'low')]:
            A.update({p+'_mean_W':meanid(plateau[h]),p+'_median_span_s':median(intervals[h]),p+'_longest_s':max(intervals[h]),
                p+'_fraction':duration(plateau[h])/duration(good),p+'_events':len(intervals[h]),p+'_valid_s':duration(plateau[h])})
        shapes.append(A)
        # Cross-round stability of largest and smallest phase, relative to fixed cycles.
        for c in range(len(mins)//lag):
            ids=list(range(c*lag,(c+1)*lag));lo=min(ids,key=lambda i:float(mins[i]['cpu_W']));hi=max(ids,key=lambda i:float(mins[i]['cpu_W']))
            periods.append(dict(**base,cycle=c,begin_s=300+60*ids[0],mean_W=meanid(ids),min_phase=lo%lag,max_phase=hi%lag,
                min_W=mins[lo]['cpu_W'],max_W=mins[hi]['cpu_W']))
    for n,a in [('phase_jobs',shapes),('phase_profile',profile),('phase_episodes',episodes),('phase_quarters',ql),('cycle_extremes',periods)]:put(f'results/shape/{n}.csv',a)
    print('Phase folds',len(shapes),len(ql))
def peaks():
    pk=[];dl=[];th=[];hl=[]
    key={r['host_id']:r['alias'] for r in read(O/'figures/host_key.csv')}
    C=bins(read(O/'results/meter/channels.csv'));ix=keyed(CACHE/'index.csv','cache_id')
    mask=bins([z for z in read(O/'results/meter/masks.csv') if z['mask']=='joint'])
    jlist=keyed(O/'results/shape/job.csv')
    for j,r in jlist.items():
        lo=max(int(ix[z['channel_id']]['t0_us']) for z in C[j])
        a=int(r['max_second_s'])*1000000;b=a+1000000
        parts=[(max(a,int(z['start_us'])),min(b,int(z['end_us']))) for z in mask[j] if int(z['end_us'])>a and int(z['start_us'])<b]
        sec=sum(v-u for u,v in parts)/1e6;assert sec>=.95
        allhosts=[]
        for z in C[j]:
            if z['channel']!='rapl':continue
            with np.load(CACHE/(z['channel_id']+'.npz'),allow_pickle=False) as f:
                t=f['t']-lo;v=f['v']
            total=np.zeros(2)
            base=dict(run_id=j,alias=key[z['host_id']],host_id=z['host_id'],selected_s=a//1000000)
            for u,vv in parts:
                for i in range(int(np.searchsorted(t,u,'right'))-1,int(np.searchsorted(t,vv,'left'))):
                    left=max(t[i],u);right=min(t[i+1],vv);dt=int(t[i+1]-t[i])
                    delta=(v[i+1,[0,2]]-v[i,[0,2]]).astype('int64')
                    assert min(delta)>=0 and dt<=3*float(z['interval_median_s'])*1e6
                    total+=delta*(right-left)/dt
                    dl.append(dict(**base,row0=i,from_us=t[i],to_us=t[i+1],dt_us=dt,used_us=right-left,
                        delta0_uJ=delta[0],delta2_uJ=delta[1],top0_W=delta[0]/dt,top2_W=delta[1]/dt))
            total/=sec*1e6;allhosts.append(total.sum())
            pk.append(dict(**base,valid_s=sec,top0_W=total[0],top2_W=total[1],proxy_W=total.sum(),group_avg_W=r['max_second_W']))
        close(avg(allhosts),r['max_second_W'],1e-5)
    L=[r for r in read(O/'results/meter/host_windows.csv') if r['scale_s']=='60' and r['eligible']=='1']
    for threshold in (300,360,400):
        G=[r for r in L if float(r['cpu_W'])>threshold]
        th.append(dict(threshold_W=threshold,minutes=len(L),above=len(G),jobs_above=len({z['run_id'] for z in G}),
            hosts_above=len({z['host_id'] for z in G}),aliases='|'.join(sorted({key[z['host_id']] for z in G}))))
    for (j,t),g in bins(L,lambda x:(x['run_id'],x['start_s'])).items():
        p=[float(z['cpu_W']) for z in g]
        if max(p)<=360:continue
        for a,v in zip(g,p):
            hl.append(dict(**a,alias=key[a['host_id']],above360=v>360,group_avg_W=avg(p),vs_median_W=v-median(p),
                effect_vs_median_on_avg_W=(v-median(p))/len(p)))
    for n,ls in [('peak_host',pk),('peak_deltas',dl),('thresholds',th),('hot_minutes',hl)]:put('results/shape/'+n+'.csv',ls)
    print('Peak tests',len(pk),len(dl),[(z['threshold_W'],z['above'],z['jobs_above'],z['hosts_above']) for z in th])
if __name__=='__main__':cycles();peaks()
