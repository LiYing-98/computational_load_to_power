from pathlib import Path
import sys,os,json,gzip,csv,time,shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from JointPower.step2 import revision_1_1_1 as model
from JointPower.step2.revision_1_1_1.src.bridge import N,read,save,sha,W,jp
A=N/'audit';cache=N/'local/index'
def probes(root,keys='CABD'):
    result={}
    for c in keys:
        p=root/'results'/c/'compat750'
        groups=read(p/'deployments.json.gz')
        first=next(iter(groups.values()))
        i=next(iter(first['instances']))
        h,k=first['instances'][i][0]
        s=read(p/'summary.json')
        left=s['start'] if c=='C' else s['peak_15m_at']
        src=W/s['scenario_id'];cfg=root/'configs'/(c+'.json')
        sample=model.query_window(src,cfg,p,left,host=h,slot=k,instance=i,version=s['business_version'],cache=cache,run='compat750')
        assert sum(r['overlap_s'] for r in sample['segments'])==900
        assert all(r['host']['slots'][k]['owner']==i for r in sample['segments'])
        data0=sample['segments'][0]
        j=next(iter(data0['active_jobs']),None)
        if j is None:
            with gzip.open(p/'training.csv.gz','rt') as f:
                x=next(csv.DictReader(f));j=x['job_id'];left=max(s['start'],x['start'])
        job=model.query_window(src,cfg,p,left,job=j,cache=cache)
        assert job['segments'] and job['segments'][0]['training']['row']['job_id']==j
        result[c]=dict(inference=sample,training=job)
        print(c,i,j,len(sample['segments']),flush=True)
    return result
def boundaries():
    s=read(N/'results/C/compat750/summary.json')
    sample=model.query_window(None,'C',N/'results/C/compat750',104476,3,host='H01',cache=cache)
    assert [(r['training']['row']['job_id'],r['training']['age_s'],r['overlap_s']) for r in sample['segments']]==[('C1',108076,1),('C2',0,2)]
    save(A/'core/change3.json',sample)
    Q=[i+v for i in (86400,104477,172800,212572) for v in (-1,0,1)]
    details=[]
    for offset in Q:
        expected='C1' if offset<104477 else 'C2' if offset<212572 else 'C3'
        x=model.query_window(None,'C',N/'results/C/compat750',offset,1,host='H01',cache=cache)
        assert len(x['segments'])==1
        seg=x['segments'][0]
        assert seg['overlap_s']==1 and seg['active_jobs']==[expected]
        tr=seg['training'];assert tr['row']['job_id']==expected
        assert tr['age_s']==jp.stamp(x['start'])-jp.stamp(tr['row']['start'])
        details.append(dict(offset=offset,iso=x['start'],actual_job=expected,age_s=tr['age_s'],record_start=seg['record']['start'],thermal=seg['record']['thermal_before'],seconds=seg['overlap_s']))
    save(A/'core/seconds.json',details)
    p=N/'local'/('ordered_'+str(time.time_ns()))
    p.mkdir(parents=True);user=read(N/'configs/C.json')
    user['groups']=dict(reversed(user['groups'].items()))
    for k in ('hardware','site'):shutil.copy2(N/'configs'/user[k],p/user[k])
    cfg=p/'ordered.json'
    save(cfg,user);dest=p/'annual';model.simulate_annual(None,cfg,dest,run='reversed',emit_host_power=True)
    with gzip.open(dest/'segments.csv.gz','rt') as a,gzip.open(N/'results/C/compat750/segments.csv.gz','rt') as b:
        n=0
        for x,y in zip(csv.DictReader(a),csv.DictReader(b),strict=True):
            hosts=json.loads(x.pop('host_W'));assert abs(sum(hosts.values())-float(y['server_kW'])*1000)<1e-6
            assert x==y,(n,[k for k in x if x[k]!=y[k]])
            n+=1
    assert n==290
    for k in ['quarter','hour','day','month']:assert sha(dest/(k+'.csv'))==sha(N/'results/C/compat750'/(k+'.csv'))
    save(A/'core/order.json',dict(status='PASS',events=n,maximum=0,equal=['quarter','hour','day','month'],hosts=hosts,groups=list(user['groups']),detail=True,cache_hit=read(dest/'input.json')['cache_hit'],quarter=sha(dest/'quarter.csv')))
def replay(root,dst):
    # A real in-flight checkpoint saved independently before packaging.
    pause=root/'audit/state/portable'
    shutil.copytree(pause,dst)
    cp=dst/'checkpoints/450.json'
    result=model.resume_annual(cp,None,root/'configs/C.json',dst,hours=1,cuts=[450],run='portable')
    assert sha(dst/'quarter.csv')==sha(root/'audit/state/portable_ref/quarter.csv')
    assert sha(dst/'segments.csv.gz')==sha(root/'audit/state/portable_ref/segments.csv.gz')
    return dict(status='PASS',from_s=450,to_s=result['duration_s'],quarter=sha(dst/'quarter.csv'),run_id=result['run_id'],center=result['center_kWh'])
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='small':
        boundaries()
        model.simulate_annual(None,'C',A/'state/portable',hours=1,cuts=[450],stop=450,run='portable')
        model.simulate_annual(None,'C',A/'state/portable_ref',hours=1,cuts=[450],run='portable')
        print(replay(N,N/'local'/str(time.time_ns())))
    if mode=='all':save(A/'traces.json.gz',probes(N))
    if mode=='extract':
        root=Path(sys.argv[2]);stage=Path(sys.argv[3]);record=probes(root)
        assert record==read(root/'audit/traces.json.gz')
        print(json.dumps(dict(queried=list(record),resume=replay(root,stage)),ensure_ascii=False))
