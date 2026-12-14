"""Parse log clocks and readings once per device stream. Never promote index names to verified package IDs."""
from common import *
import io,re,sys
CHANNELS=['cpu0','core0','cpu1','core1']
def differences(energy,t0):
    dt=np.diff(t0,append=np.nan)
    with np.errstate(invalid='ignore',divide='ignore'):
        p=np.diff(energy,axis=0,append=np.full((1,energy.shape[1]),np.nan))*1e-6/dt[:,None]
    return p,dt
def mask(dt):
    median=np.median(dt[np.isfinite(dt)&(dt>0)])
    return (dt>0)&(dt<=3*median),median
def top_only(w):
    return w[:,0]+w[:,2]
def parse(z,f,device):
    id=identity(z,f)
    name=id['rapl_member' if device=='cpu' else 'nvml_member']
    fields=head(z,name)[2].lstrip('# ').split()
    wanted=['timestamp','reading-time[ns]']+([f'cpu-{i}{k}[{unit}]' for unit in ['uJ','W'] for i in range(2) for k in ('','-core')] if device=='cpu' else [f'gpu-{i}[{unit}]' for unit in ['mW','C'] for i in range(4)])
    assert fields==wanted
    with z.open(name) as stream:
        df=pd.read_csv(stream,skiprows=3,names=fields,comment='#',sep=r'\s+',header=None)
    t=pd.to_datetime(df.timestamp,format='%Y-%m-%d_%H:%M:%S.%f')
    sec=(t-pd.Timestamp(id['origin'])).dt.total_seconds().to_numpy()
    dt=np.diff(sec,append=np.nan)
    clock_ok,median=mask(dt)
    raw=pd.DataFrame(dict(sample_index=np.arange(len(df)),timestamp=df.timestamp,local_time=t,t0_s=sec,t1_s=np.r_[sec[1:],np.nan],reading_ns=df.iloc[:,1],dt_s=dt))
    assert np.isfinite(sec).all() and not (dt[:-1]<0).any(), 'clock conflict; inspect before proceeding'
    errors=np.zeros((len(df),4))*np.nan
    if device=='cpu':
        energy=df.iloc[:,2:6].to_numpy(float)
        wlog=df.iloc[:,6:10].to_numpy(float)
        w,_=differences(energy,sec)
        names=CHANNELS
        for j,k in enumerate(names):
            raw[k+'_uJ']=energy[:,j];raw[k+'_logged_W']=wlog[:,j];raw[k+'_W']=w[:,j]
        errors=np.abs(w-wlog)
        raw['cpu_W']=top_only(w)
        raw['cpu_logged_W']=top_only(wlog)
        raw['upstream_sum_diagnostic']=wlog.sum(axis=1)
        raw['core_invalid']=~((w[:,1]>=0)&(w[:,3]>=0)&np.isfinite(w[:,[1,3]]).all(axis=1))
        use=w[:,[0,2]]
    else:
        w=df.iloc[:,2:6].to_numpy(float)/1000
        names=[f'gpu{i}' for i in range(4)]
        for j,k in enumerate(names):
            raw[k+'_mW']=df.iloc[:,2+j];raw[k+'_C']=df.iloc[:,6+j];raw[k+'_W']=w[:,j]
        raw['gpu_W']=w.sum(axis=1)
        use=w
    raw['gap']=dt>3*median
    raw['invalid_dt']=~(dt>0)
    raw['negative']=(use<0).any(axis=1)
    raw['nonfinite']=~np.isfinite(use).all(axis=1)
    raw['zero']=(use==0).any(axis=1)
    raw['over_800_diagnostic']=(use>800).any(axis=1)
    raw['valid']=clock_ok&~raw.negative&~raw.nonfinite
    raw['quality_flags']=sum(raw[k].astype('int16')*(1<<i) for i,k in enumerate(['gap','invalid_dt','negative','nonfinite','zero','over_800_diagnostic']))
    path=A/'timeseries'/f"{id['session_id']}_{device}.parquet"
    raw.to_parquet(path,index=False,compression='zstd')
    q=[]
    for j,key in enumerate(names):
        val=w[:,j]; ok=clock_ok&np.isfinite(val)&(val>=0)
        dif=errors[:,j]
        pair=ok&np.isfinite(dif)
        q.append(dict(session_id=id['session_id'],job_id=id['job_id'],host_id=id['host_id'],family=f,stream=device,channel_id=key,
                   field=fields[2+j],power_field=fields[6+j] if device=='cpu' else fields[2+j],source=name,rows=len(raw),valid_intervals=int(ok.sum()),start_s=sec[0],end_s=sec[-1],
                   **{f'dt_p{p}_s':np.nanpercentile(dt,p) for p in [10,50,90,99]},dt_max_s=np.nanmax(dt),
                   dt_duplicates=int(np.sum(dt==0)),reverse=int(np.sum(dt<0)),gaps=int(raw.gap.sum()),gap_s=np.nansum(dt[dt>3*median]),
                   negative_or_wrap=int((val<0).sum()),zero_count=int((val==0).sum()),nonfinite_excl_tail=int((~np.isfinite(val[:-1])).sum()),
                   upstream_over800=int((val>800).sum()),repeated_fraction=float(np.mean(val[1:]==val[:-1])),
                   reading_median_ns=float(raw.reading_ns.median()),valid_s=float(np.sum(dt[ok])),coverage=float(dt[ok].sum()/(sec[-1]-sec[0])),
                   aligned_abs_diff_p50_W=float(np.median(dif[pair])) if pair.any() else np.nan,
                   aligned_abs_diff_p99_W=float(np.percentile(dif[pair],99)) if pair.any() else np.nan,
                   logged_null_W=int(np.isnan(wlog[:,j]).sum()) if device=='cpu' else None,
                   reverse_lag_abs_diff_p50_W=np.nanmedian(abs(val[:-1]-wlog[1:,j])) if device=='cpu' else np.nan,
                   paired_forward_check=int(pair.sum())))
    print(f,device,len(raw),median,int(raw.gap.sum()),int(raw.negative.sum()),int(raw.nonfinite.sum()),flush=True)
    return q
def service(z,f):
    meta=identity(z,f)
    n=raw(f)+'vllm_server.log'
    year=meta['origin'][:4]
    prefix=re.compile(rb'INFO (\d\d-\d\d \d\d:\d\d:\d\d).*?Avg prompt throughput: ([0-9.]+) tokens/s, Avg generation throughput: ([0-9.]+) tokens/s, Running: (\d+) reqs, Waiting: (\d+) reqs')
    posts=0;bad=0;rows=[];sources={}
    with z.open(n) as stream:
        for i,line in enumerate(stream,1):
            if b'POST /v1/' in line:
                posts+=1
                if b'200 OK' not in line:bad+=1
            if b'Avg prompt throughput' in line:
                r=prefix.search(line)
                if r:
                    stamp=year+'-'+r[1].decode()
                    rows.append((meta['session_id'],i,stamp,clock(stamp,meta['origin']),float(r[2]),float(r[3]),int(r[4]),int(r[5]),posts))
            if b'vLLM API server version 0.11.0' in line:sources['version']=i
            if b"'tensor_parallel_size': 4" in line:sources['TP4']=i
            if b'dtype=torch.bfloat16' in line:sources['BF16']=i
    assert set(sources)=={'version','TP4','BF16'}
    return pd.DataFrame(rows,columns=['session_id','line','local_ts','t_s','prompt_tok_s','generation_tok_s','running','waiting','cumulative_http_records']),dict(source=n,evidence_lines=sources,n_logged_records=len(rows),http_records=posts,http_non_200=bad)
def main():
    check_archive()
    q=[];stats=[];receipts={}
    with archive() as z:
        for f in FAMS:
            for device in ('cpu','gpu'):q.extend(parse(z,f,device))
            if f!='offline':
                df,rc=service(z,f);stats.append(df);receipts[f]=rc
    csv(pd.DataFrame(q),A/'channel_quality.csv')
    pd.concat(stats).to_parquet(A/'server_observations.parquet',index=False)
    save(A/'server_log_receipt.json',receipts)
if __name__=='__main__':main()
