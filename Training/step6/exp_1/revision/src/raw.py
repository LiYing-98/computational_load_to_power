"""Optional local, read-only extended check. Re-split the raw intervals at actual holes & quarter edges, no integral caches."""
from base import *
import numpy as np,pandas as pd,pyarrow.parquet as pq
import io,zipfile,struct
def common_support(series):
    low=max(int(t[0])for t,_,_,_ in series.values());high=min(int(t[-1])for t,_,_,_ in series.values())
    changes=Counter({low:0,high:0})
    for t,good,_,_ in series.values():
        for i in np.flatnonzero(~good):
            x=max(low,int(t[i]));y=min(high,int(t[i+1]))
            if y>x:changes[x]+=1;changes[y]-=1
    count=0;begin=low;keep=[]
    for tick,e in sorted(changes.items()):
        if count==0 and e>0 and tick>begin:keep.append((begin,tick))
        count+=e
        if count==0:begin=tick if tick<high else begin
    if count==0 and begin<high and changes[high]==0:keep.append((begin,high))
    assert count==0 and keep
    cuts=np.arange(low,high,900000000,dtype='int64')
    windows=[]
    for x in cuts.tolist():
        p=[(max(x,u),min(x+900000000,v))for u,v in keep if v>x and u<x+900000000]
        sec=sum(b-a for a,b in p)
        stamp=sha(b''.join(struct.pack('<qq',a-low,b-low)for a,b in p))
        windows.append((sec,stamp))
    return low,high,windows,np.asarray(keep).flatten(),cuts
def integrate(t,good,v,is_gpu,lo,hi,edges,bins):
    # Merge candidate support edges, native sample times and fixed bins. A valid segment lies entirely inside one common interval.
    ts=np.unique(np.concatenate([t[(t>=lo)&(t<hi)],edges,bins,[hi]]))
    x=ts[:-1];w=np.diff(ts);ok=np.searchsorted(edges,x,side='right')%2==1
    x=x[ok];w=w[ok];j=np.searchsorted(t,x,side='right')-1;assert good[j].all()
    # For a linear GPU interpolant the value at the subinterval midpoint gives its exact mean.
    if is_gpu:
        avg=v[j]+(v[j+1]-v[j])*((x-t[j])+w/2)/(t[j+1]-t[j])
    else:avg=v[j]
    idx=((x-lo)//900000000).astype(int)
    return np.bincount(idx,weights=avg*w/1e6,minlength=len(bins)),np.bincount(idx,weights=w,minlength=len(bins))
def check():
    root=Path(os.environ['EXR_PROJECT']).resolve() if 'EXR_PROJECT' in os.environ else B.parent.parent.parent.parent
    base=root/'Training/step6/exp_1';archive=root/'CPU/step2/01_data/raw/dataset.zip'
    idx=root/'Training/step1/.runtime/nlr/index.csv';month=base/'.runtime/302_202509.part'
    old=root/'Training/step5/results/meter/host_windows.csv'
    old_sha=next(r['sha256']for r in rows(B/'audit/protected.csv') if r['path'].endswith('step5/results/meter/host_windows.csv'))
    assert sha(old)==old_sha
    checks={t:sha(p)for t,p in [('raw312',archive),('index',idx),('range302',month),('step5',old)]}
    assert checks['raw312']==read(E/'tests/raw_recheck.json')['input_digest']
    assert checks['range302']==read(E/'audit/jobs.json')['sha256_range']
    jobs=countmap(get('jobs.csv'),'session')
    orig={(r['run_id'],r['host_alias'],int(r['i'])):r for r in get('host_quarter.csv')}
    earlier={(r['run_id'],r['host_id'],int(D(r['start_s'])/900)):r for r in rows(old)if D(r['scale_s'])==900}
    assert orig.keys()==earlier.keys()
    ix=countmap(rows(idx),'file_hash')
    with zipfile.ZipFile(month)as f:buf=f.read(next(p for p in f.namelist()if p.endswith('kestrel_jobs_202509_0.parquet')))
    assert sha(buf)==read(E/'audit/jobs.json')['sha256_member']
    scheduler={};part=Counter()
    for batch in pq.ParquetFile(io.BytesIO(buf)).iter_batches(batch_size=40000,columns=['job_id','partition','nodelist','state_simple','gpus_requested','consumed_energy_raw_joules','consumed_energy_raw_watt_hours','start_time','end_time']):
        t=batch.to_pandas();p=t[t.partition=='gpu-h100'];part['rows']+=len(p)
        part['zero_J']+=int((p.consumed_energy_raw_joules==0).sum());part['nonempty_J']+=int(p.consumed_energy_raw_joules.notna().sum())
        for r in t[t.job_id.astype(str).isin(jobs)].itertuples():
            k=str(r.job_id);assert k not in scheduler and pd.isna(r.consumed_energy_raw_joules)and pd.isna(r.consumed_energy_raw_watt_hours)
            scheduler[k]=r
    assert scheduler.keys()==jobs.keys()
    detail=[];identity=[];seen=0
    with zipfile.ZipFile(archive)as z:
        members=defaultdict(list)
        for key in z.namelist():
            m=re.search(r'/training_.*_slurmid_(\d+)_node_(.*)\.log$',key)
            if m:members[m[1]].append((key,m[2]))
        assert set(members)==set(jobs)
        for j,files in sorted(members.items()):
            t0=jobs[j];rid=t0['run_id'];sch=scheduler[j]
            assert t0['state']==sch.state_simple and t0['partition']==sch.partition and int(t0['hosts'])*4==int(sch.gpus_requested)
            series={};hosts={};phys=defaultdict(set)
            for key,machine in files:
                content=z.read(key);r=ix.pop(sha(content));ch=r['channel'];gpu=ch=='nvml'
                assert r['job_id']==j and ch in ('nvml','rapl')
                assert hosts.setdefault(machine,r['host_id'])==r['host_id']
                phys[ch].add(machine)
                hdr=content.split(b'\n',1)[0].decode('ascii').split()
                assert hdr[3:7]==(['gpu-%d[mW]'%n for n in range(4)] if gpu else ['cpu-0[uJ]','cpu-0-core[uJ]','cpu-1[uJ]','cpu-1-core[uJ]'])
                df=pd.read_csv(io.BytesIO(content),header=None,sep=r'\s+',comment='#',usecols=[0,2,3,4,5])
                t=pd.to_datetime(df[0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy(dtype='datetime64[us]').astype('int64')
                assert int(r['rows'])==len(t)
                seen+=len(t)
                w=np.diff(t);assert min(w)>0
                good=w<=3*np.median(w)
                data=df[[2,3,4,5]].to_numpy('float64');assert np.isfinite(data).all()
                if gpu:
                    valid=(data>=0).all(axis=1);good&=valid[:-1]&valid[1:];v=data.sum(axis=1)/1000
                else:
                    dc=np.diff(data[:,[0,2]],axis=0);good&=(dc>=0).all(axis=1);v=dc.sum(axis=1)/w
                series[r['host_id'],ch]=(t,good,v,gpu)
            assert phys['nvml']==phys['rapl']==set(sch.nodelist)
            assert len(hosts)==len(set(hosts.values()))==int(t0['hosts'])
            low,high,wins,edges,bins=common_support(series)
            assert all(abs((obs+6*3600000000-getattr(sch,k+'_time').value//1000)/1e6-float(t0['Denver_'+k+'_minus_slurm_s']))<1e-8 for obs,k in [(low,'start'),(high,'end')])
            identity.append(dict(run_id=rid,state=sch.state_simple,hosts=len(hosts),nodes_match=True,logs=len(files),raw_J=None,raw_Wh=None,global_time_verified=False,ng_verified=False))
            for h in sorted(hosts.values()):
                tabs=[integrate(*series[h,ch],low,high,edges,bins)for ch in ('nvml','rapl')]
                for i,(us,stamp)in enumerate(wins):
                    x=orig.pop((rid,h,i));prior=earlier[(rid,h,i)]
                    assert stamp==x['mask_sha256']==prior['support_sha256']
                    assert int(x['GC_proxy_us'])==us and close(D(prior['valid_s'])*10**6,us,'0.001') and all(q[1][i]==us for q in tabs)
                    g,c=[float(q[0][i])*1e6/us for q in tabs]
                    rec=dict(run_id=rid,host=h,i=i,valid_us=us,mask_sha256=stamp,mask_agree=True,raw_G_W=g,raw_C_proxy_W=c,
                       raw_minus_exp_G_W=g-float(x['G_W']),raw_minus_exp_C_W=c-float(x['C_proxy_W']),
                       step5_minus_exp_G_W=float(prior['gpu4_W'])-float(x['G_W']),step5_minus_exp_C_W=float(prior['cpu_W'])-float(x['C_proxy_W']))
                    detail.append(rec)
    assert not ix and not orig and len(detail)==len(earlier)
    errors={k:max(abs(r[k])for r in detail)for k in detail[0]if '_minus_' in k}
    assert max(errors.values())<1e-6
    write('tests/raw_windows.csv',detail);write('tests/raw_jobs.csv',identity)
    out=dict(result='PASS',hashes=checks,streams=sum(r['logs']for r in identity),raw_rows=seen,jobs=len(identity),
       masks=len(detail),components=len(detail)*2,max_W=errors,month_h100=part)
    save('tests/raw.json',out);print(out,flush=True)
if __name__=='__main__':check()
