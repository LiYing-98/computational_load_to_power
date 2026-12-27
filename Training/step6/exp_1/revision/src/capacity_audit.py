"""Independent integer arithmetic by scaling the decimal literals. Replays the published CSV and user API separately."""
from base import *
from concurrent.futures import ThreadPoolExecutor
def integerize(*vs):
    vs=[D(v)for v in vs]
    scale=10**max(2,max(-v.as_tuple().exponent for v in vs))
    return scale,*[int(v*scale)for v in vs]
def capacity(h,n,k,m,trials,back=False):
    request=dict(op='capacity',limit_W=h,planned_hosts=n,hosts_per_job=m,known_per_host_W=k,trial_R_W=trials)
    res,call=cli(request);v=res['values'];assert res['status']=='ok'
    factor,H,K,*rs=integerize(h,k,*trials)
    neutral=H-n*K
    cent=(neutral*100)//(n*factor)
    expected=None if neutral<0 else f'{cent//100}.{cent%100:02d}'
    assert v['executable_R_W']==expected and abs(D(str(v['limit_R_W']))-(D(h)/n-k))<D('.000001')
    assert (v['limit_reason']is not None)==(neutral<0)
    assert Fr(v['limit_R_exact'])*n*factor==neutral
    out=[]
    for j,r in enumerate(rs):
        total=n*(K+r);physical=r>=0
        assert K+r>0
        # Find the largest whole block using monotone integer steps from the current deployment.
        cnt=n//m
        while cnt>0 and m*cnt*(K+r)>H:cnt-=1
        while (cnt+1)*m*(K+r)<=H:cnt+=1
        assert (v['max_jobs'][j],v['max_hosts'][j])==(cnt,cnt*m)
        assert v['possible'][j]is (total<=H) and v['physical_trial'][j]is physical
        assert v['physical_possible'][j]is (physical and total<=H)
        assert Fr(v['room_exact'][j])*factor==H-total
        out.append(dict(trial_W=trials[j],possible=total<=H,physical=physical,within_physical=physical and total<=H,
            room_W=D(H-total)/factor,over_budget_W=D(max(total-H,0))/factor if physical else None,max_jobs=cnt,max_nodes=cnt*m,
            overplanned_hosts=max(n-m*cnt,0)if physical else None,underplanned_hosts=max(m*cnt-n,0)if physical else None))
    return v,call,out
def check(pair):
    idx,r=pair;h=D(r['limit_W']);n=int(r['planned_nodes']);m=int(r['hosts_per_job'])
    k=D(r['known_W'])+D(r['allowance_G_C_W']);tt=D(r['trial_R_W']);v,call,out=capacity(h,n,k,m,[tt])
    x=out[0];offset=D(r['delta_R_W'])
    assert (x['max_jobs'],x['max_nodes'],x['possible'])==(int(r['max_jobs']),int(r['max_hosts']),r['possible']=='True')
    row=dict(i=idx,business=r['business'],n=n,m=m,K_exact_W=k,allowance_W=r['allowance_G_C_W'],offset_W=offset,
      published_limit_W=r['critical_R_W'],theory_fraction=v['limit_R_exact'],display_W=v['display_R_W'],executable_W=v['executable_R_W'],
      published_total_W=r['total_W'],literal_total_W=n*(k+tt),literal_minus_published_W=n*(k+tt)-D(r['total_W']),**x)
    calls=[dict(i=idx,type='original',**call)];backs=[]
    if offset==0:
        w,t,rec=capacity(h,n,k,m,[0]);calls.append(dict(i=idx,type='query',**t))
        e=w['executable_R_W']
        assert e==v['executable_R_W']
        if e is None:
            assert not rec[0]['possible']
            backs.append(dict(i=idx,business=r['business'],n=n,m=m,executable_W=None,test='zero_if_deficit',**rec[0]))
        else:
            a=D(e);trial=[a-D('.01'),e,a+D('.01')]
            _,t,out=capacity(h,n,k,m,trial)
            calls.append(dict(i=idx,type='literal_return',**t))
            assert [a['possible']for a in out]==[True,True,False]
            for tag,obs in zip(['lower','return','higher'],out):
                backs.append(dict(i=idx,business=r['business'],n=n,m=m,executable_W=e,test=tag,**obs))
    return row,calls,backs
def stress(t):
    tag,h,n,k,m,tt=t
    w,p,r=capacity(D(h),n,D(k),m,[D(v)for v in tt])
    return dict(case=tag,**p),[dict(case=tag,n=n,block=m,K_W=k,theoretical=w['limit_R_exact'],display=w['display_R_W'],executable=w['executable_R_W'],**x)for x in r]
def main():
    inputs=get('critical.csv');assert len(inputs)==54
    assert sha(E/'results/critical.csv')==read(B/'audit/begin.json')['kit']['inputs/critical.csv']
    extra=[('roundtrip_9','30000',9,'2711.1915450016313',1,['622.13','622.14','622.15']),
           ('roundtrip_10','30000',10,'2711.1915450016313',1,['288.79','288.80','288.81']),
           ('one_attowatt','30000',10,'2999.99',1,['0.01','0.010000000000000001']),
           ('zero_limit','30000',10,'3000',2,['-0.01','0','0.01']),
           ('zero_K','630',3,'0',1,['209.99','210','210.01']),
           ('arbitrary_3','48103.21835001',15,'2087.33',3,['1119.54','1119.55','1119.56']),
           ('negative','19000',8,'2410',4,['-35','0','0.01']),
           ('exact_cent','10240',4,'2522.10',2,['37.89','37.90','37.91']),
           ('near_multiple','17640.00000000000009',12,'1450',4,['20','20.00000000000001'])]
    with ThreadPoolExecutor(max_workers=4)as pool:
        out=list(pool.map(check,enumerate(inputs)))
        probes=list(pool.map(stress,extra))
    det=[x[0]for x in out];bt=[a for x in out for a in x[2]];assert len(bt)==44
    write('results/critical.csv',det);write('results/returns.csv',bt);write('tests/precision.csv',[y for v in probes for y in v[1]])
    save('tests/accuracy_calls.json',[call for t in out for call in t[1]]+[p[0]for p in probes],True)
    print('exact CSV',len(det),'back',Counter(a['test']for a in bt),len(probes))
    # A distinct unit check plus sensitivity against supplied, non-annual occupied time only.
    qa=[];test=[]
    for pct in [1,3,5]:
        for shift in [-50,50]:
            # The independent absolute-error budget is reserved with |30|+|10|; annual unit test isolates the single signed 50 W shift.
            for scenario,parts in [('signed_single',dict(G=0,C=0,R=shift)),('with_bounds',dict(G=30,C=10,R=shift))]:
                q=dict(op='budget',hosts=1000,duration_h=8760,reference_per_host_W=3000,tolerance_fraction=D(pct)/100,overestimate_per_host_W=parts)
                res,t=cli(q);test.append(t);z=res['values']
                left=3000*pct//100-abs(parts['G'])-abs(parts['C']);assert z['raw_allow_R_W']==left
                delta=sum(parts.values());assert z['delta_kWh']==delta*8760
                qa.append(dict(case=scenario,pct=pct,reference_W=3000,assumed_G_W=parts['G'],assumed_C_W=parts['C'],assumed_R_W=shift,
                 raw_left_W=left,total_shift_W=delta,within_signed=abs(delta)<=30*pct,absolute_bound_ok=left>=abs(shift),annual_MWh=D(delta*8760)/1000))
    save('tests/tolerance_calls.json',test,True);write('results/tolerance.csv',qa)
    exposure=[]
    for item in read(at('tests/before.json')):
        if item['group']!='plan':continue
        q=json.loads(item['stdin']);z=json.loads(item['stdout'])
        if q.get('mode')!='S01':continue
        for t in z['original']['ledger']:
            if t['start_s']is None:continue
            s=D(str(t['end_s']))-D(str(t['start_s']))
            active=t.get('state')=='active' and t['job']is not None
            exposure.append(dict(plan=item['name'],job=t['job'],host=t['host'],state=t['state'],start_s=t['start_s'],end_s=t['end_s'],s=s,
              declared_active=active,matched_known=t['known_kW']is not None,
              scenario_plus50_kWh=50*s/3600000 if active else None,scenario_minus50_kWh=-50*s/3600000 if active else None,
              note='给定活动日程，单台单段计一次，非完工电量' if active else '非运行或未报，不延长'))
    write('results/occupancy.csv',exposure)
    for name in sorted({x['plan']for x in exposure}):
        by_host=defaultdict(list)
        for x in exposure:
            if x['plan']==name:by_host[x['host']].append((D(str(x['start_s'])),D(str(x['end_s']))))
        for spans in by_host.values():
            v=sorted(spans);assert all(x[1]<=y[0]for x,y in zip(v,v[1:]))
if __name__=='__main__':main()
