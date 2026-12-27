"""Join metrics only on the intersection of all streams. No meter substitution."""
from common import *
from jobs import get_groups,group
import struct,numpy as np
from collections import defaultdict,Counter
from datetime import datetime as dt,timedelta
US=10**6
WIDTH=900*US
cache=T/'step1/.runtime/nlr'
def micros(x):return (dt.fromisoformat(x)-dt(1970,1,1))//timedelta(microseconds=1)
def unpack(src,other,proof):
    base=cache/(src['channel_id']+'.npz');gpu=src['channel']=='nvml'
    assert base.parent==cache and sha(base)==src['cache_sha']==other['array_sha256']==proof['array_sha256']
    assert other['file_hash']==proof['orig_sha256'] and proof['exact_t_us']==proof['exact_four_raw_columns']=='1'
    with np.load(base,allow_pickle=False)as arr:
        t=arr['t'];v=arr['v'][:,:4].astype(float)
    assert len(t)==len(v)==int(src['rows']) and t.dtype.kind=='i' and np.isfinite(v).all()
    delta=np.diff(t);assert delta.min()>0
    if gpu:
        assert src['unit']=='mW' and proof['used_columns']=='0,1,2,3'
        bad=v.min(axis=1)<0;flag=bad[1:]|bad[:-1];f=v/1000
    else:
        assert src['unit']=='uJ' and proof['used_columns']=='0,2'
        f=v[:,[0,2]];flag=(np.diff(f,axis=0)<0).any(axis=1)
    gap=delta>3*np.median(delta);assert gap.sum()==int(src['gaps_gt3']) and flag.sum()==int(src['invalid_deltas'])
    ix=np.flatnonzero(flag|gap)
    return t,f,[(int(t[i]),int(t[i+1])) for i in ix]
def spans(seq):
    # sweep line: retain intervals where zero input streams are blocked
    low=max(int(t[0])for t,f,g in seq);hi=min(int(t[-1])for t,f,g in seq)
    assert hi>low
    jumps=Counter({low:0,hi:0})
    for _,_,g in seq:
        for a,b in g:
            if a<hi and b>low:jumps[max(a,low)]+=1;jumps[min(b,hi)]-=1
    active=0;cur=low;out=[]
    for t in sorted(jumps):
        if cur<t and not active:out.append((cur-low,t-low))
        cur=t;active+=jumps[t]
    assert active==0
    return low,hi,out
def integrate(v,gpu,a,joint):
    # Divide each native interval at joint mask AND quarter edges, use exact endpoint
    # interpolation for NVML and differences of linearly interpolated cumulative µJ.
    t,f,_=v;t=t-a
    edges=np.array([x for b in joint for p in b for x in p],dtype=np.int64)
    assert edges.min()>=t[0] and edges.max()<=t[-1]
    seq=np.unique(np.concatenate((t,edges)))
    starts=seq[:-1];valid=(np.searchsorted(edges,starts,'right')%2)==1
    k=starts[valid]//WIDTH
    out=[]
    for y in f.T:
        z=np.interp(seq,t,y)
        diff=(z[:-1]+z[1:])*np.diff(seq)/2e6 if gpu else np.diff(z)/1e6
        assert np.all(diff[valid]>=-1.e-10)
        out.append(np.bincount(k,weights=diff[valid],minlength=len(joint)))
    return np.array(out).T
def main():
    groups=get_groups()
    src={x['cache_id']:x for x in rows(cache/'index.csv')}
    proofs={(x['run_id'],x['host_id'],x['channel']):x for x in rows(S/'audit/raw_match.csv')}
    channels=rows(S/'results/meter/channels.csv')
    assert len(src)==len(proofs)==len(channels)==598
    prev={(x['run_id'],x['host_id'],int(float(x['start_s']))):x for x in rows(S/'results/meter/host_windows.csv')if x['scale_s']=='900'}
    windows={(x['run_id'],int(x['index'])):x for x in rows(Q/'results/measurement/windows.csv')}
    masks=defaultdict(list)
    for x in rows(S/'results/meter/masks.csv'):
        if x['mask']=='joint':masks[x['run_id']].append((int(x['start_us']),int(x['end_us'])))
    jobs={x['run_id']:x for x in rows(O/'results/jobs.csv')}
    hints={x['run_id']:x for x in rows(K/'inputs/targets.csv')}
    byrun=[];q=[];hostq=[];slots=[];hours=[];energy=[];dev=[];profiles=[]
    devmax=0
    for g in groups:
        rid=g['run_id'];hosts=g['host_set'].split('|');n=len(hosts)
        ch=[x for x in channels if x['run_id']==rid];obs={}
        for x in ch:
            k=rid,x['host_id'],x['channel']
            obs[k[1:]]=unpack(x,src[x['channel_id']],proofs[k])
        assert len(obs)==2*n
        a,b,joint=spans(list(obs.values()));dur=b-a
        assert a==micros(g['start_local']) and b==micros(g['end_local']) and joint==masks[rid]
        assert not g['readable_at'] and g['tz']=='unknown'
        cuts=[[(max(l,i),min(r,i+WIDTH))for l,r in joint if l<i+WIDTH and r>i]for i in range(0,dur,WIDTH)]
        st=[int(t[0])for t,_,_ in obs.values()]
        x=jobs[rid];common=dict(run_id=rid,group_id=group(g),priority=x['priority'],nodes=n,state=x['state'])
        local=[];cache_e=[]
        for hi,h in enumerate(hosts):
            start,end,mask=spans([obs[h,'nvml'],obs[h,'rapl']])
            d=dict(**common,host_alias=h,slot_count_recorded=4,channel_span_s=(end-start)/US,own_valid_s=sum(y-z for z,y in mask)/US,job_common_s=sum(y-z for z,y in joint)/US)
            for j in range(4):
                slots.append(dict(**d,slot_in_log=j,installed='4 expected/4 channels',request_scope='4 per node implied from allocation',occupied_state='working/idle/resident/other unresolved',serial_mapping='unknown',refresh='unknown',G_includes_idle=True))
            cp=integrate(obs[h,'rapl'],False,a,cuts);gc=integrate(obs[h,'nvml'],True,a,cuts)
            cache_e.append(np.column_stack((cp,gc)))
            dev.append(dict(**d,observed_Cproxy_J=cp.sum(),observed_G_J=gc.sum(),**{f'GPU{k}_J':gc[:,k].sum()for k in range(4)},top0_J=cp[:,0].sum(),top2_J=cp[:,1].sum(),N_J=None,NG_confirmed_s=None,N_matched=False))
        el=np.array(cache_e)
        for i,pts in enumerate(cuts):
            lo=WIDTH*i;length=min(dur-lo,WIDTH)
            us=sum(r-l for l,r in pts);s=us/US
            stamp=sha(b''.join(struct.pack('<qq',l,r) for l,r in pts))
            good=length==WIDTH and us>=855*US
            state='candidate' if good else 'short_tail' if length<WIDTH else 'insufficient'
            old=windows.pop((rid,i))
            assert (length,us,stamp,state)==(int(old['nominal_us']),int(old['GC_proxy_us']),old['mask_sha256'],old['status'])
            head=dict(**common,i=i,start_us=lo,nominal_us=length,GC_proxy_us=us,gap_us=length-us,status=state,mask_sha256=stamp)
            cw=el[:,i,:2].sum(axis=1)/s;gw=el[:,i,2:].sum(axis=1)/s
            for j,h in enumerate(hosts):
                prev_w=prev.pop((rid,h,900*i));assert prev_w['support_sha256']==stamp and int(prev_w['eligible'])==int(good)
                assert abs(float(prev_w['valid_s'])-s)<1e-7
                devmax=max(devmax,abs(float(prev_w['cpu_W'])-cw[j]),abs(float(prev_w['gpu4_W'])-gw[j]))
                hostq.append(dict(**head,host_alias=h,G_W=gw[j],C_proxy_W=cw[j],NG_us=None,NGC_proxy_us=None,NGC_us=None,N_W=None,R_proxy_W=None,all_inlets_verified=False))
            rec=dict(**head,G_W_per_node=gw.mean(),C_proxy_W_per_node=cw.mean(),measured_parts_W_per_node=(gw+cw).mean(),
                 components_only_group_kWh=(gw+cw).sum()*s/3.6e6,remaining_gap_us=us-855*US if good else None,
                 matched_meter_nodes=0,NG_us=None,NGC_proxy_us=None,NGC_us=None,N_W=None,B_W=None,R_proxy_W=None,R_W=None)
            local.append(rec);q.append(rec)
        ok=[v for v in local if v['status']=='candidate'];nh=0
        for h4 in range(len(local)//4):
            z=local[h4*4:h4*4+4]
            if all(v['status']=='candidate'for v in z):
                nh+=1
                w=np.array([v['GC_proxy_us']for v in z])
                hours.append(dict(**common,i=h4,start_s=h4*3600,valid_s=w.sum()/1e6,parts_W_per_node=np.average([v['measured_parts_W_per_node']for v in z],weights=w),group_kWh=sum(v['components_only_group_kWh']for v in z),N_W=None,R_W=None,R_proxy_W=None))
        tot=sum(r-l for l,r in joint)
        meta=dict(**common,attempt=g['attempt'],metadata_312=g['metadata'],archive_group=g['group_id'],configuration=g['config_id'],readable_at=None,
              start_spread_s=(max(st)-min(st))/US,span_s=dur/US,valid_all_s=tot/US,gap_s=(dur-tot)/US,stream_count=len(ch),host_attempts=n,
              windows=len(local),job_q=len(ok),host_q=n*len(ok),job_h4q=nh,host_h4q=n*nh,seconds_q=sum(v['GC_proxy_us']for v in ok)/US,
              tail_s=local[-1]['nominal_us']/US if local[-1]['status']=='short_tail' else None,losses=len(joint)-1,
              matched_N_job_q=0,matched_N_host_q=0,NG_only=0,raw_J=None,observed_group_J=None,synchronized=False,independent_asset=False)
        if rid in hints:assert all(str(meta[k])==hints[rid][k]for k in ('job_q','host_q','job_h4q','matched_N_job_q','matched_N_host_q'))
        byrun.append(meta)
        c=el[:,:,:2].sum();u=el[:,:,2:].sum()
        energy.append(dict(**common,valid_s=tot/US,covered_fraction=tot/dur,G_J_group=u,C_proxy_J_group=c,GC_proxy_W_per_node=(u+c)*US/n/tot,
                     GC_proxy_kWh_group=(u+c)/3.6e6,raw_J_group=None,raw_Wh_group=None,NG_energy_J=None,all_inlets='unknown',resets='meter absent',interval_match=False,eligible=False,why='no counter; scheduler offsets; coverage gaps; proxy only'))
    assert not prev and not windows and devmax<1.e-6
    for file,data in [('runs',byrun),('quarter',q),('host_quarter',hostq),('slots',slots),('host_energy',dev),('hours',hours),('energy',energy)]:table('results/'+file+'.csv',data)
    for label in ['all','first16','remaining']+sorted({x['group_id'] for x in byrun}):
        rr=[r for r in byrun if label=='all' or label=='first16' and int(r['priority'])<3 or label=='remaining' and int(r['priority'])==3 or label==r['group_id']]
        profiles.append(dict(scope=label,runs=len(rr),completed=sum(r['state']=='COMPLETED' for r in rr),**{k:sum(t[k]for t in rr)for k in 'stream_count host_attempts windows job_q host_q job_h4q host_h4q span_s valid_all_s gap_s seconds_q'.split()},node_q_s=sum(t['seconds_q']*t['nodes']for t in rr),start_spread_lt_100ms=sum(t['start_spread_s']<.1 for t in rr),tail_ge855=sum(t['tail_s']>=855 for t in rr)))
    assert [profiles[0][x]for x in ('runs','windows','job_q','host_q','job_h4q')]==[46,380,334,1013,62]
    table('results/support.csv',profiles)
    save('audit/intersection.json',dict(max_delta_vs_step5_W=float(devmax),channels=len(channels),host_windows=len(hostq),job_windows=len(q),masks_match=True,
         mask_intervals=sum(len(u) for u in masks.values()),sample_records=sum(int(u['rows']) for u in channels),negative_or_decreasing=sum(int(u['invalid_deltas']) for u in channels),overlong=sum(int(u['gaps_gt3']) for u in channels)))
    print(len(hostq),devmax)
if __name__=='__main__':main()
