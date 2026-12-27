"""Re-integrate raw CPU counters and GPU point values over the same exact physical times.
An interval primitive is evaluated only on the union of requested bins and valid edges.
No source power processing code is run.
"""
from common import *
import numpy as np
import gzip,io
from collections import Counter
def mask(streams,lo,hi):
    gaps=[]
    for s in streams:
        for i in np.flatnonzero(~s['ok']):
            a=max(lo,int(s['t'][i]));b=min(hi,int(s['t'][i+1]))
            if a<b:gaps.append((a,b))
    result=[];last=lo
    for a,b in sorted(gaps):
        if a>last:result.append((last,a))
        last=max(last,b)
    if last<hi:result.append((last,hi))
    return np.array(result,dtype='int64')
def primitive(s,t):
    # antiderivative in joules. Negative jumps stay outside all evaluated support.
    du=s['du'];i=np.clip(np.searchsorted(s['t'],t,side='right')-1,0,len(du)-1)
    rest=t-s['t'][i]
    return s['base'][i]+(s['level'][i]+s['slope'][i]*rest*.5)*rest/1e6
def calc(streams,intervals,edges):
    boundaries=np.unique(np.r_[intervals.ravel(),edges])
    pos=np.searchsorted(intervals.ravel(),boundaries[:-1],side='right')%2==1
    idx=np.searchsorted(boundaries,edges)
    def segments(d):
        c=np.r_[0.,np.cumsum(np.where(pos,d,0.))]
        return np.diff(c[idx])
    support=segments(np.diff(boundaries))/1e6
    energies=np.array([segments(np.diff(primitive(s,boundaries))) for s in streams])
    return support,energies
def edges(lo,hi,scale):return np.r_[np.arange(lo,hi,scale*1000000,dtype=np.int64),hi]
def inputs(j,info,dev,channels,n,lo,hi):
    streams=[]
    for r in sorted(info,key=lambda z:(z['node_id'],z['channel'])):
        is_cpu=r['channel']=='rapl'
        p=CACHE/(r['channel_id']+'.npz')
        assert digest(p)==r['cache_sha256']
        with np.load(p,allow_pickle=False) as a:
            t=a['t'];v=a['v'][:,:4]
        du=np.diff(t);med=np.median(du)
        assert (du>0).all() and np.isfinite(v).all() and t[0]<=lo and t[-1]>=hi
        names=['top0','top2'] if is_cpu else ['GPU'+str(k) for k in range(4)]
        if is_cpu:
            assert (v==np.round(v)).all() and r['raw_unit']=='uJ'
            diff=np.diff(v[:,[0,2]].astype('int64'),axis=0)
            flag=(diff<0).any(axis=1)
            q=diff/du[:,None]
            y=q.sum(axis=1);slope=np.zeros_like(y)
            neg0,neg2=(diff<0).sum(axis=0)
        else:
            assert r['raw_unit']=='mW'
            flag=((v[:-1]<0)|(v[1:]<0)).any(axis=1)
            q=(v[:-1]+v[1:])*.0005
            y=v[:-1].sum(axis=1)*.001
            slope=np.diff(v.sum(axis=1)*.001)/du
            neg0=neg2=0
        long=du>med*3
        ok=(~flag)&(~long)
        assert int(flag.sum())==int(r['invalid_count']) and int(long.sum())==int(r['excess_intervals'])
        close(med/1e6,r['interval_s']);close(du.max()/1e6,r['max_gap_s'])
        base=np.r_[0.,np.cumsum(np.where(ok,q.sum(axis=1)*du/1e6,0.))]
        s=dict(host=r['node_id'],cpu=is_cpu,t=t,du=du,ok=ok,level=y,slope=slope,base=base)
        streams.append(s)
        a=np.maximum(lo,t[:-1]);b=np.minimum(hi,t[1:])
        w=np.maximum(b-a,0)/1e6*ok
        if not is_cpu:q=.001*(v[:-1]+np.diff(v,axis=0)*((a+b-2*t[:-1])*.5/du)[:,None])
        errors=[]
        for k,name in enumerate(names):
            d=dev[r['channel_id'],name]
            e=float(w@q[:,k]);m=e/w.sum()
            close(d['valid_s'],sum(w));close(e/KWH,d['native_kWh'],1.e-9);close(m,d['native_W'],1e-5)
            errors.append(abs(m-float(d['native_W'])))
        channels.append(dict(run_id=j,host_id=s['host'],channel=r['channel'],unit=r['raw_unit'],rows=len(t),
             interval_median_s=med/1e6,max_gap_s=du.max()/1e6,gaps_gt3=int(long.sum()),invalid_deltas=int(flag.sum()),
             counter0_decrease=int(neg0) if is_cpu else '',counter2_decrease=int(neg2) if is_cpu else '',
             invalid_both=int(((diff<0).all(axis=1)).sum()) if is_cpu else '',nonpositive_time=int((du<=0).sum()),
             source_valid_s=w.sum(),source_W=float(np.dot(w,q.sum(axis=1))/w.sum()),max_device_diff_W=max(errors),
             excluded='1+3 core; reported W' if is_cpu else 'temperature',scope='top0+2 cumulative' if is_cpu else 'GPU0-3 linear',
             source_clock='local_us_TZ_unknown',topology='not_verified',exclusive='unknown',refresh='unknown',
             sensor_read_ns=r['sensor_read_ns'],channel_id=r['channel_id'],cache_sha=r['cache_sha256']))
    cp=[z for z in streams if z['cpu']];gp=[z for z in streams if not z['cpu']]
    assert [z['host'] for z in cp]==[z['host'] for z in gp] and len(cp)==len(gp)==n
    return cp,gp
def hours(data):
    out=[]
    for q in range(0,len(data)-3,4):
        a=data[q:q+4]
        if not all(z['eligible'] for z in a) or a[0]['start_s']%3600:continue
        assert all(z['start_s']==a[0]['start_s']+i*900 for i,z in enumerate(a))
        s=sum(v['valid_s'] for v in a)
        w=dict(a[0],scale_s=3600,end_s=a[-1]['end_s'],valid_s=s,common='',source_rows='|'.join(str(v['source_rows']) for v in a),
            cpu_W=sum(z['cpu_W']*z['valid_s'] for z in a)/s,gpu4_W=sum(z['gpu4_W']*z['valid_s'] for z in a)/s,
            support_sha256=stamp([v['support_sha256'] for v in a]),origin_s=0,excluded_s=3600-s)
        w['group_cpu_kWh']=w['cpu_W']*w['nodes']*s/KWH
        w['raw_cpu_W']=sum(z['raw_cpu_W']*z['valid_s'] for z in a)/s
        w['raw_gpu_W']=sum(z['raw_gpu_W']*z['valid_s'] for z in a)/s
        out.append(w)
    return out
def main():
    jobs={z['run_id']:z for z in read(N/'jobs.csv') if z['window_kind']=='full' and z['eligible']=='True'}
    G=keyed(O/'audit/groups.csv');index=keyed(CACHE/'index.csv','cache_id');nodes=bins(read(N/'nodes.csv'))
    audit=keyed(N/'audit.csv');old=keyed(R/'Training/step1/nlr/runs.csv');ch=bins(read(N/'channels.csv'))
    devices={(z['channel_id'],z['device']):z for z in read(N/'devices.csv')}
    masks=bins([r for r in read(N/'mask.csv') if r['valid']=='True'])
    native=collections.defaultdict(list)
    for i,v in enumerate(read(N/'bins.csv'),2):
        if v['representation']=='whole' and v['rule_id']=='observed' and float(v['origin_s'])==0:
            native[v['run_id'],int(v['scale_s'])].append(dict(v,row=i))
    aliases=Counter(z['host_id'] for x in nodes.values() for z in x if z['position']=='full')
    assert len(aliases)==62
    result=[];channels=[];hosts=[];hw=[];windows=[];compare=[];cpumasks=[];phase=[]
    packed=[];double=[]
    for j,r in sorted(jobs.items()):
        n=int(r['n']);c=G[j];info=ch[j];T=float(r['span_s']);a=audit[j]
        lo=max(int(index[z['channel_id']]['t0_us']) for z in info)
        hi=min(int(index[z['channel_id']]['t1_us']) for z in info)
        assert (datetime.fromisoformat(a['origin_local'])-datetime(1970,1,1)).total_seconds()==lo/1e6
        close((hi-lo)*1e-6,T)
        cp,gp=inputs(j,info,devices,channels,n,lo,hi)
        u=mask(cp+gp,lo,hi);cu=mask(cp,lo,hi)
        start=max(int(s['t'][0]) for s in cp);end=min(int(s['t'][-1]) for s in cp)
        au=mask(cp,start,end)
        arch=np.array([[round(float(z[k])*1e6)+lo for k in ['start_s','end_s']] for z in masks[j]],dtype='int64')
        assert np.array_equal(arch,u)
        for label,mi in [('joint',u),('cpu_clipped',cu),('cpu_own',au)]:
            for i,(l,b) in enumerate(mi):cpumasks.append(dict(run_id=j,mask=label,block=i,start_us=l-lo,end_us=b-lo,valid_s=(b-l)/1e6))
        sec=(u[:,1]-u[:,0]).sum()/1e6
        close(sec,r['valid_s']);close(sec,a['valid_s']);close(T-sec,r['missing_s'])
        # The 10% boundaries may fall between microseconds. Interpolate only at the two positions when needed.
        M={(z['host_id'],z['position']):z for z in nodes[j]}
        # Translation removes the loss of floating precision at absolute epoch microseconds.
        rel=[dict(s,t=s['t']-lo) for s in cp+gp]
        ps,pe=calc(rel,u-lo,np.array([0,(hi-lo)*.1,(hi-lo)*.9,hi-lo]))
        for i,p in enumerate(cp):
            h=p['host']
            for k,name in enumerate(('early','middle','late','full')):
                z=M[h,name];d=(ps[k] if k<3 else ps.sum());e=pe[i,k] if k<3 else pe[i].sum()
                g=pe[n+i,k] if k<3 else pe[n+i].sum()
                close(d,z['valid_s']);close(e/d,z['proxy_W'],1e-5);close(g/d,z['G4_W'],1e-5);close(e/KWH,z['proxy_kWh'],1e-9)
                center=pe[:n,k].mean()/d if k<3 else pe[:n].sum()/n/d
                hosts.append(dict(source_id='S01',run_id=j,host_id=h,position=name,valid_s=d,cpu_scope=DOMAIN,
                        measured_W=float(z['proxy_W']),node_avg_W=center,difference_W=float(z['proxy_W'])-center,
                        reuse_count=aliases[h],role_evidence='rank, affinity, exclusivity unknown',raw_W=e/d,gpu4_W=g/d,energy_kWh=e/KWH,
                        active_nodes=n,business=r['task'],mask=r['mask_id']))
        mean=pe[:n].sum()/sec/n
        close(mean,r['proxy_W'],1e-5);close(mean,a['proxy_W'],1e-5)
        active=old[j]
        result.append(dict(source_id='S01',run_id=j,group_id=c['group_id'],business=r['task'],platform=PLATFORM,cpu_scope=DOMAIN,
            hosts=n,active_gpu_total=n*4,planned_gpu_per_host=4,offload=active['offload'],origin=a['origin_local'],unit='W/node',
            valid_s=sec,missing_s=float(r['missing_s']),host_identity='stable source code only',cpu_proxy_mean_W=float(r['proxy_W']),
            evidence='audit/groups.csv',span_s=T,metadata=c['metadata'],model=c['model'],gpu4_W=r['mean_W'],installed_total=active['gpus_installed'],
            planned_config=r['config_id'],global_batch=active['global_batch'],data=active['dataset_id'],loader=active['data_pipeline'],
            group_W=float(r['proxy_W'])*n,node_kWh=float(r['proxy_W'])*sec/KWH,group_kWh=float(r['proxy_W'])*sec*n/KWH,
            raw_rebuilt_W=mean,anchor='latest stream, offset unknown',clock_spread_s=a['spread_left_s'],
            application_start='unknown',completion='unknown',readable='unknown',role='unknown',topology='reference only',
            usage='4 streams/host; allocation and occupancy not independently verified'))
        for tag,U,L,H in [('cpu_clipped',cu,lo,hi),('cpu_own',au,start,end)]:
            secs,E=calc(cp,U,np.array([L,H]))
            p=E.mean()/secs[0]
            compare.append(dict(run_id=j,mode=tag,valid_s=secs[0],delta_s=secs[0]-sec,extra_left_s=(lo-L)/1e6,extra_right_s=(H-hi)/1e6,
                cpu_W=p,joint_W=mean,delta_W=p-mean,delta_kWh_node=(E.mean()-mean*sec)/KWH,host_count=n))
        for t in [60,300,900]:
            seconds,energy=calc(cp,u,lo+np.array([0,t*1000000,hi-lo],dtype='int64'))
            for pos,d in enumerate(seconds):
                phase.append(dict(run_id=j,split_s=t,position=['start','body'][pos],valid_s=d,cpu_W=energy[:,pos].mean()/d,
                                  energy_kWh_node=energy[:,pos].mean()/KWH,coverage=d/(t if pos==0 else T-t)))
        one=edges(lo,hi,1)
        ss,E=calc(cp+gp,u,one)
        v=np.column_stack((ss,np.divide(E[:n].mean(axis=0),ss,out=np.zeros_like(ss),where=ss>0),
                np.divide(E[n:].mean(axis=0),ss,out=np.zeros_like(ss),where=ss>0)))
        # Zero-valid seconds have no power, not zero power.
        v[ss==0,1:]=np.nan
        packed.append((j,v))
        for scale in [60,900]:
            ep=edges(lo,hi,scale);ds,energy=calc(cp+gp,u,ep);cs,ce=calc(cp,cu,ep)
            raw=native[j,scale]
            assert len(raw)==len(ds)
            series=[]
            for m,(q,d) in enumerate(zip(raw,ds)):
                l=(ep[m]-lo)/1e6;b=(ep[m+1]-lo)/1e6
                x=energy[:n,m].mean()/d;y=energy[n:,m].mean()/d
                close(q['bin_start_s'],l);close(q['bin_end_s'],b);close(d,q['valid_s'])
                assert q['mask_id']==r['mask_id'] and int(q['n'])==n
                close(x,q['CPU_proxy_W'],1e-5);close(y,q['actual_W'],1e-5)
                tail=(b-l<scale-1e-8);keep=not tail and d>=.95*scale-1e-7
                assert keep==(q['kept']=='True') and tail==(q['is_tail']=='True')
                seg=u[(u[:,1]>ep[m])&(u[:,0]<ep[m+1])]-lo
                seg[:,0]=np.maximum(seg[:,0],ep[m]-lo);seg[:,1]=np.minimum(seg[:,1],ep[m+1]-lo)
                assert (seg[:,1]-seg[:,0]).sum()==round(d*1e6)
                hh=sha(seg.astype('<i8').tobytes())
                cpu=float(q['CPU_proxy_W'])
                series.append(dict(run_id=j,business=r['task'],nodes=n,scale_s=scale,origin_s=0,start_s=l,end_s=b,valid_s=d,eligible=int(keep),
                    is_tail=int(tail),common=int(q['common']=='True'),cpu_W=cpu,gpu4_W=float(q['actual_W']),group_cpu_kWh=cpu*d*n/KWH,
                    source_rows=q['row'],support_sha256=hh,excluded_s=b-l-d,raw_cpu_W=x,raw_gpu_W=y))
                double.append(dict(run_id=j,scale_s=scale,start_s=l,end_s=b,joint_valid_s=d,cpu_valid_s=cs[m],joint_W=x,cpu_only_W=ce[:,m].mean()/cs[m],
                    delta_W=ce[:,m].mean()/cs[m]-x,eligible_joint=int(keep),eligible_cpu=int(not tail and cs[m]>=scale*.95-1e-7)))
                for i,z in enumerate(cp):
                    hw.append(dict(run_id=j,host_id=z['host'],scale_s=scale,start_s=l,end_s=b,valid_s=d,eligible=int(keep),
                              cpu_W=energy[i,m]/d,gpu4_W=energy[n+i,m]/d,cpu_kWh=energy[i,m]/KWH,support_sha256=hh))
            windows.extend(series)
            if scale==900:windows.extend(hours(series))
    for f,L in [('jobs',result),('hosts',hosts),('windows',windows),('meter/channels',channels),('meter/host_windows',hw),('meter/masks',cpumasks),
                ('meter/cpu_support',compare),('meter/cpu_windows',double),('meter/stages',phase)]:put('results/'+f+'.csv',L)
    # Gzip without local timestamp for deterministic replay. The stream has no private filenames.
    with root('results/meter/seconds.csv.gz').open('wb') as raw:
        with gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='',compresslevel=5) as gz:
            with io.TextIOWrapper(gz,encoding='utf8',newline='') as f:
                w=csv.writer(f,lineterminator='\n');w.writerow(['run_id','start_s','valid_s','cpu_W','gpu4_W'])
                for j,x in packed:
                    w.writerows((j,i,f'{d:.6f}',f'{p:.10f}' if d else '',f'{g:.10f}' if d else '') for i,(d,p,g) in enumerate(x))
    print('windows',Counter(z['scale_s'] for z in windows if z['eligible']),'raw series',len(channels),'seconds',sum(len(x) for j,x in packed),'hosts by windows',len(hw))
if __name__=='__main__':main()
