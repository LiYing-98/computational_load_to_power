"""Second implementation. No call to support.py, jobs.py, saved masks or NPZ arrays.
Raw text -> endpoint primitives -> masked integrals, identity and scheduler controls.
"""
from common import *
from collections import defaultdict,Counter
import zipfile,struct,math
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
def verify():
    group={x['run_id']:x for x in rows(O/'results/runs.csv')}
    job={x['session']:x for x in rows(O/'results/jobs.csv')}
    current={(x['run_id'],int(x['i']),x['host_alias']):x for x in rows(O/'results/host_quarter.csv')}
    info={(x['run_id'],x['host_alias']):x for x in rows(O/'results/host_energy.csv')}
    registry={x['file_hash']:x for x in rows(T/'step1/.runtime/nlr/index.csv')}
    zz=B/'.runtime/302_202509.part'
    if not zz.exists():zz=B/'.runtime/302_by_range.bin'
    if not zz.exists():part=(B/'.runtime/302_202509_first.part').read_bytes()[:9843794]+(B/'.runtime/302_202509_end.part').read_bytes()
    else:part=zz.read_bytes()
    with zipfile.ZipFile(io.BytesIO(part))as z:
        v=z.read(next(m for m in z.namelist()if 'kestrel_jobs_202509_0.parquet'in m))
        assert sha(v)==read(O/'audit/jobs.json')['sha256_member']
    table0=pq.ParquetFile(io.BytesIO(v))
    sch={};gpus=Counter();ng=Counter()
    for b in table0.iter_batches(batch_size=16384,columns=['job_id','partition','state_simple','nodelist','gpus_requested','start_time','end_time','consumed_energy_raw_joules','consumed_energy_raw_watt_hours']):
        frame=b.to_pandas()
        for t in frame[frame.job_id.astype(str).isin(job)].itertuples(index=False):
            j=str(t.job_id);assert j not in sch
            sch[j]=t
        d=frame[frame.partition=='gpu-h100'];gpus['rows']+=len(d);gpus['completed']+=len(d[d.state_simple=='COMPLETED'])
        gpus['positive']+=int((d.consumed_energy_raw_joules>0).sum());gpus['zero']+=int((d.consumed_energy_raw_joules==0).sum())
        gpus['completed_raw']+=int(d.loc[d.state_simple=='COMPLETED','consumed_energy_raw_joules'].notna().sum())
    assert len(sch)==46 and gpus==dict(rows=23090,completed=14530,positive=0,zero=2529,completed_raw=0)
    s01=R/'CPU/step2/01_data/raw/dataset.zip';seen=0;out=[];all_dt=[];dmean=[];denergy=[];clock=[]
    with zipfile.ZipFile(s01)as z:
        members=defaultdict(list)
        for m in z.namelist():
            if m.endswith('.log')and '/training_'in m:members[m.split('_slurmid_')[-1].split('_')[0]].append(m)
        assert set(members)==set(job)
        for j,r in job.items():
            rid=r['run_id'];s=sch[j];nodes=set(s.nodelist)
            assert s.state_simple==r['state'] and len(nodes)*4==int(s.gpus_requested)==int(float(r['gpu_requested']))
            assert pd.isna(s.consumed_energy_raw_joules) and pd.isna(s.consumed_energy_raw_watt_hours)
            data={};raw_nodes=defaultdict(set);raw_alias={}
            for key in members[j]:
                buf=z.read(key);entry=registry.pop(sha(buf));kind=entry['channel'];isg=kind=='nvml'
                name=key.split('_node_')[-1][:-4];raw_nodes[kind].add(name)
                h=entry['host_id'];assert raw_alias.setdefault(name,h)==h
                header=buf.split(b'\n',1)[0].decode('ascii').split()
                assert header[3:7]==(['gpu-'+str(i)+'[mW]'for i in range(4)]if isg else ['cpu-0[uJ]','cpu-0-core[uJ]','cpu-1[uJ]','cpu-1-core[uJ]'])
                vals=pd.read_csv(io.BytesIO(buf),sep=r'\s+',header=None,comment='#',usecols=[0,2,3,4,5],engine='c')
                t=pd.to_datetime(vals[0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy(dtype='datetime64[us]').astype('i8')
                v=vals[[2,3,4,5]].to_numpy(dtype='float64')
                assert len(t)==int(entry['rows']) and np.isfinite(v).all()
                d=np.diff(t);assert (d>0).all()
                good=d<=np.quantile(d,.5)*3
                if isg:
                    a=v.sum(axis=1)*.001
                    good&=np.minimum(v[1:],v[:-1]).min(axis=1)>=0
                    area=(a[1:]+a[:-1])*d/2e6
                    slope=np.diff(a)/d
                    level=a[:-1]
                else:
                    u=np.diff(v[:,0]);w=np.diff(v[:,2]);good&=(u>=0)&(w>=0)
                    level=(u+w)/d
                    slope=np.zeros(len(level));area=(u+w)/1e6
                base=np.r_[0.,np.cumsum(np.where(good,area,0))]
                data[h,kind]=(t,good,base,level,slope)
                seen+=len(t)
            assert raw_nodes['nvml']==raw_nodes['rapl']==nodes
            t0=max(x[0][0]for x in data.values()).item();t1=min(x[0][-1] for x in data.values()).item()
            for st,observed in [('start',t0),('end',t1)]:
                sched=getattr(s,st+'_time').value//1000
                diff=(observed+6*3600*10**6-sched)*1e-6
                clock.append(abs(diff-float(r['Denver_'+st+'_minus_slurm_s'])))
            dead=[]
            for t,v,*other in data.values():dead.extend((max(t0,int(t[k])),min(t1,int(t[k+1])))for k in np.flatnonzero(~v) if t[k+1]>t0 and t[k]<t1)
            avail=[];left=t0
            for a,b in sorted(dead):
                if a>left:avail.append((left,a))
                left=max(b,left)
            if left<t1:avail.append((left,t1))
            end=t1-t0;acc=Counter();valid=0;qual=[];err=[];de=[]
            for i,lo in enumerate(range(t0,t1,900000000)):
                hi=min(lo+900000000,t1);p=[(max(lo,a),min(hi,b))for a,b in avail if b>lo and a<hi]
                us=sum(b-a for a,b in p);valid+=us
                stamp=sha(b''.join(struct.pack('<qq',a-t0,b-t0)for a,b in p))
                qual.append(hi-lo==900000000 and us>=855000000)
                edges=np.array(p).flatten()
                for h,kind in data:
                    a=current.pop((rid,i,h))if kind=='nvml' else None
                    if a is not None:
                        assert int(a['GC_proxy_us'])==us and a['mask_sha256']==stamp and (a['status']=='candidate')==qual[-1]
                    t,ok,base,level,slope=data[h,kind]
                    pos=np.minimum(np.searchsorted(t,edges,side='right')-1,len(ok)-1)
                    du=edges-t[pos]
                    integ=base[pos]+np.where(ok[pos],(level[pos]+.5*du*slope[pos])*du*1e-6,0)
                    joule=math.fsum(integ[1::2]-integ[::2]);acc[h,kind]+=joule
                    if a is not None:
                        prev=a
                        err.append(abs(joule*1e6/us-float(prev['G_W'])))
                    # C is verified below against the saved host mean by direct indexing.
                    if kind=='rapl':
                        err.append(abs(joule*1e6/us-float(check[(rid,i,h)])))
            for (h,kind),value in acc.items():
                u=info[rid,h];de.append(abs(value-float(u['observed_G_J' if kind=='nvml' else 'observed_Cproxy_J'])))
            g=group[rid];hours=sum(all(qual[i:i+4])for i in range(0,len(qual)-3,4))
            assert int(g['job_q'])==sum(qual) and hours==int(g['job_h4q']) and abs(valid/1e6-float(g['valid_all_s']))<1e-6
            out.append(dict(run_id=rid,raw_logs=len(data),hosts_equal=True,job_state=s.state_simple,confirmed_energy=False,common_us=valid,job_q=sum(qual),
                host_q=sum(qual)*len(nodes),aligned_4q=hours,max_W_diff=max(err),max_J_diff=max(de)))
            dmean+=err;denergy+=de
    assert not registry and not current and seen==10302889
    assert max(clock)<1.e-9 and max(dmean)<1.e-5 and max(denergy)<1.e-3
    table('tests/raw_recheck.csv',out)
    stats=dict(result='PASS',streams=598,records=seen,keys=len(out),input_digest=sha(s01),mean_checks=len(dmean),max_W_error=max(dmean),max_J_error=max(denergy),
            scheduling_time_max_abs_s=max(clock),partition_h100=gpus)
    save('tests/raw_recheck.json',stats)
    print(stats)
if __name__=='__main__':
    check={(v['run_id'],int(v['i']),v['host_alias']):v['C_proxy_W'] for v in rows(O/'results/host_quarter.csv')}
    verify()
