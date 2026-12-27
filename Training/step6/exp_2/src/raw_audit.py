"""Read only NLR 312 v2 and the local 302 month. Re-integrate without project code.
Usage: python -B src/raw_audit.py --repo REPO --out NEW_FOLDER
The optional raw route uses numpy, pandas and pyarrow. No raw node names are exported.
"""
import argparse,csv,datetime,hashlib,io,json,re,struct,zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,items):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]),lineterminator='\n')
        w.writeheader();w.writerows(items)

def parse(blob,is_gpu):
    header=blob.partition(b'\n')[0].decode('ascii').split()
    assert header[3:7]==(['gpu-%d[mW]'%i for i in range(4)] if is_gpu else
                         ['cpu-0[uJ]','cpu-0-core[uJ]','cpu-1[uJ]','cpu-1-core[uJ]'])
    d=pd.read_csv(io.BytesIO(blob),sep=r'\s+',header=None,comment='#',usecols=[0,2,3,4,5])
    t=pd.to_datetime(d[0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy(dtype='datetime64[us]').astype('int64')
    dt=t[1:]-t[:-1];assert np.all(dt>0)
    v=d[[2,3,4,5]].to_numpy(dtype='float64');assert np.isfinite(v).all()
    med=float(np.median(dt));long=dt>3*med
    if is_gpu:
        valid=(v>=0).all(axis=1);bad=~(valid[1:]&valid[:-1])
        level=v.sum(axis=1)*.001
        y0=level[:-1];slope=(level[1:]-level[:-1])/dt
    else:
        dif=v[1:,[0,2]]-v[:-1,[0,2]]
        bad=(dif<0).any(axis=1);y0=dif.sum(axis=1)/dt;slope=np.zeros_like(y0)
    gaps=list(zip(t[:-1][long|bad].tolist(),t[1:][long|bad].tolist()))
    # Piecewise integral within each native interval, reset the primitive on rejected intervals.
    width=np.where(long|bad,0,dt)
    total=np.r_[0,np.cumsum((y0+slope*width/2)*width,dtype=np.longdouble)]
    def energy(edges):
        j=np.minimum(len(dt)-1,np.searchsorted(t,edges,side='right')-1)
        assert j.min()>=0 and np.all(edges<=t[-1])
        u=np.minimum(width[j],edges-t[j])
        return total[j]+u*(y0[j]+slope[j]*u/2)
    return int(t[0]),int(t[-1]),gaps,energy,dict(rows=len(t),median_us=med,
            max_step_us=int(dt.max()),long_intervals=int(long.sum()),reset_or_negative=int(bad.sum()))

def masks(series):
    lo=max(x[0]for x in series.values());hi=min(x[1]for x in series.values())
    cursor=lo;parts=[]
    for a,b in sorted(g for x in series.values()for g in x[2]):
        if b<=cursor or a>=hi:continue
        if a>cursor:parts.append((cursor,a))
        cursor=max(b,cursor)
    if cursor<hi:parts.append((cursor,hi))
    assert parts
    return lo,hi,parts

def binned(spans,lo,hi,step,series):
    bounds=np.arange(lo,hi,step,dtype='int64')
    end=np.minimum(bounds+step,hi)
    p=np.asarray(spans,dtype='int64')
    left=np.maximum(bounds[:,None],p[None,:,0]);right=np.minimum(end[:,None],p[None,:,1])
    n,sub=np.nonzero(left<right)
    a=left[n,sub];b=right[n,sub]
    idx=np.searchsorted(n,np.arange(len(bounds)+1))
    valid=np.bincount(n,weights=b-a,minlength=len(bounds)).astype('int64')
    values={}
    for key,(_,_,_,integral,_)in series.items():
        values[key]=np.bincount(n,weights=np.array(integral(b)-integral(a),float),minlength=len(bounds))
    for i,(u,v) in enumerate(zip(bounds,end)):
        stamp=hashlib.sha256(b''.join(struct.pack('<qq',a[j]-lo,b[j]-lo)for j in range(idx[i],idx[i+1]))).hexdigest()
        yield i,int(v-u),int(valid[i]),stamp,{k:(float(x[i]/valid[i])if valid[i]else None)for k,x in values.items()}

def main(repo,out):
    e=repo/'Training/step6/exp_1'
    raw=repo/'CPU/step2/01_data/raw/dataset.zip'
    index=repo/'Training/step1/.runtime/nlr/index.csv'
    mo=e/'.runtime/302_202509.part'
    digest={p.name:sha(p) for p in (raw,index,mo)}
    assert digest[raw.name]==json.loads((e/'tests/raw_recheck.json').read_bytes())['input_digest']
    audit=json.loads((e/'audit/jobs.json').read_bytes());assert digest[mo.name]==audit['sha256_range']
    ix={v['file_hash']:v for v in read(index)}
    assert len(ix)==598
    hostref={(v['run_id'],v['host_alias'],int(v['i'])):v for v in read(e/'results/host_quarter.csv')}
    ids={v['job_id'] for v in ix.values()}
    byid={};count=nonblank=zeros=0
    with zipfile.ZipFile(mo)as z: payload=z.read(next(k for k in z.namelist() if k.endswith('kestrel_jobs_202509_0.parquet')))
    assert hashlib.sha256(payload).hexdigest()==audit['sha256_member']
    for batch in pq.ParquetFile(io.BytesIO(payload)).iter_batches(batch_size=24000,columns=[
            'job_id','nodelist','partition','gpus_requested','state_simple','start_time','end_time',
            'consumed_energy_raw_joules','consumed_energy_raw_watt_hours']):
        tab=batch.to_pandas()
        j=tab.loc[tab.partition=='gpu-h100','consumed_energy_raw_joules']
        count+=len(j);nonblank+=int(j.notna().sum());zeros+=int((j==0).sum())
        for t in tab[tab.job_id.astype(str).isin(ids)].itertuples():
            key=str(t.job_id);assert key not in byid;byid[key]=t
    assert set(byid)==ids
    fine=[];details=[];coverage=[];jobs=[];seen=set()
    with zipfile.ZipFile(raw)as z:
        groups=defaultdict(list)
        for path in z.namelist():
            m=re.search(r'/training_.*_slurmid_(\d+)_node_(.*)\.log$',path)
            if m:groups[m[1]].append((m[2],path))
        assert groups.keys()==ids
        for job in sorted(ids):
            s=byid[job];rid='N'+job
            logs={};mapping={};bus=set()
            for machine,path in groups[job]:
                blob=z.read(path);r=ix.pop(hashlib.sha256(blob).hexdigest());h=r['host_id'];ch=r['channel']
                bus.add(r['workload']);assert r['job_id']==job and ch in ('nvml','rapl')
                assert mapping.setdefault(machine,h)==h and (h,ch)not in logs
                parsed=parse(blob,ch=='nvml');logs[h,ch]=parsed
                assert parsed[-1]['rows']==int(r['rows'])
                coverage.append(dict(run_id=rid,host=h,series=ch,**parsed[-1]))
            hosts=sorted(mapping.values());cnt=len(hosts)
            assert len(set(hosts))==cnt and len(bus)==1 and set(s.nodelist)==set(mapping)
            assert cnt*4==s.gpus_requested and len(logs)==cnt*2 and s.partition=='gpu-h100'
            start,stop,support=masks(logs)
            assert pd.isna(s.consumed_energy_raw_joules) and pd.isna(s.consumed_energy_raw_watt_hours)
            jobs.append(dict(run_id=rid,state=s.state_simple,workload=next(iter(bus)),hosts=cnt,
               hosts_match=True,channels=len(logs),raw_J=None,raw_Wh=None,valid_us=sum(b-a for a,b in support),
               span_us=stop-start,holes=len(support)-1,start_minus_sacct_s_if_MDT=(start+21600000000-s.start_time.value//1000)/1e6,
               end_minus_sacct_s_if_MDT=(stop+21600000000-s.end_time.value//1000)/1e6,all_inlets=False))
            if cnt==1:
                for i,nom,valid,stamp,t in binned(support,start,stop,10_000_000,logs):
                    fine.append(dict(run_id=rid,relative_s=i*10,nominal_us=nom,valid_us=valid,
                        G_W=t[hosts[0],'nvml'],Cp_W=t[hosts[0],'rapl']))
            for i,nom,valid,stamp,t in binned(support,start,stop,900_000_000,logs):
                for h in hosts:
                    seen.add(h);x=hostref.pop((rid,h,i));assert x['mask_sha256']==stamp and int(x['GC_proxy_us'])==valid
                    g,c=t[h,'nvml'],t[h,'rapl']
                    details.append(dict(run_id=rid,host=h,i=i,valid_us=valid,mask_identical=True,
                       delta_G_W=g-float(x['G_W']),delta_Cp_W=c-float(x['C_proxy_W'])))
    assert not ix and not hostref
    err=max(abs(r[k])for r in details for k in ('delta_G_W','delta_Cp_W'));assert err<1e-6
    save(out/'figures/raw10.csv',fine)
    save(out/'tests/raw_host_check.csv',details);save(out/'audit/raw_channels.csv',coverage);save(out/'audit/raw_jobs.csv',jobs)
    result=dict(inputs=digest,job_month_member=audit['sha256_member'],gpu_partition=count,
       nonempty_J=nonblank,zero_J=zeros,records=sum(r['rows']for r in coverage),streams=len(coverage),
       host_codes=len(seen),jobs=len(jobs),windows=len(details),max_change_W=err,mask_match=len(details),
       N_available=0,notes='Physical asset validity and exclusivity unproven. MDT used as a hypothesis only.')
    with (out/'tests/raw.json').open('x',encoding='utf8')as f:json.dump(result,f,indent=2)
    print(result)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--repo',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    v=a.parse_args();main(v.repo.resolve(),v.out.resolve())
