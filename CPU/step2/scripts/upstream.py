"""Independent comparison with archive combined power. Only diagnostics; these labels never enter the decision gate."""
from common import *
import io
def training(z):
    spec=pd.read_csv(io.BytesIO(z.read('01_aggregated_datasets/training/metadata.csv')))
    jobs=spec.groupby('model').slurmid.min().astype(int).to_dict()
    rows=[]
    for task,job in jobs.items():
        for name in z.namelist():
            if f'/rapl_wattameter_emissions_parsed_slurmid_{job}_node_' not in name:continue
            with z.open(name) as stream:
                hdr=stream.readline().decode().split()[1:]
                assert hdr[2:6]==['cpu-0[uJ]','cpu-0-core[uJ]','cpu-1[uJ]','cpu-1-core[uJ]']
                tab=pd.read_csv(stream,sep=r'\s+',names=hdr,comment='#')
            dt=np.diff(pd.to_datetime(tab.timestamp,format='%Y-%m-%d_%H:%M:%S.%f').to_numpy('datetime64[us]').astype('int64'))/1e6
            e=np.diff(tab.iloc[:,[2,4]].to_numpy(float),axis=0)*1e-6
            keep=(dt>0)&(dt<=3*np.median(dt))&(e>=0).all(1)&np.isfinite(e).all(1)
            rows.append(dict(task=task,job_id=job,host_id=host_code(name.split('_node_')[-1][:-4]),member=name,selection='lowest job_id per training task',rows=len(tab),dt_median_s=np.median(dt),valid_s=dt[keep].sum(),coverage=dt[keep].sum()/dt.sum(),
                 cpu_W=e[keep].sum()/dt[keep].sum(),scope='whole observed single-node trace, phase unknown; no cross-node sum; excluded from inference',label_status='proxy_only'))
    assert len(rows)==spec[spec.slurmid.isin(jobs.values())].nodes.sum()
    csv(pd.DataFrame(rows),B/'training_boundary.csv')
def reproduce(z,f,d):
    # Use the recorded W columns for this check only. Polynomial interpolation of order one
    # uses raw epoch ns abscissae. Compare to the stored output including its published truncation.
    h=1000 if f=='rate' else 100000
    data=[]
    for stream,cols in [('gpu',[f'gpu{i}_W' for i in range(4)]),('cpu',[x+'_logged_W' for x in ['cpu0','core0','cpu1','core1']])]:
        df=pd.read_parquet(A/f'timeseries/S_{f}_{stream}.parquet',columns=['local_time',*cols])
        t=df.local_time.to_numpy('datetime64[us]').astype('int64')
        data.append((t,df[cols].to_numpy(float)))
    rows=[]
    for r in d.itertuples():
        org=pd.Timestamp(r.origin).value//1000
        sl=[]
        for t,p in data:
            i=t.searchsorted(org+round(r.official_start_s*1e6))
            j=t.searchsorted(org+round(r.official_end_s*1e6),'right')
            sl.append((t[i:j],p[i:j]))
        x=max(t[0] for t,p in sl); y=min(t[-1] for t,p in sl)
        n=int(((y-x)/1e6)/(h/1e6))+1
        grid=(x+np.arange(n)*h)*1000
        values=[]
        for t,p in sl:
            for v in p.T:
                valid=np.isfinite(v)
                values.append(np.interp(grid,t[valid]*1000,v[valid],left=np.nan,right=np.nan))
        pv=np.stack(values,axis=1)
        pv[pv>800]=np.nan
        if np.isnan(pv).any():pv=pd.DataFrame(pv).bfill().to_numpy()
        total=np.nansum(pv,axis=1)
        k=0
        if f=='finite':
            roll=pd.Series(total).rolling(10).mean()
            hit=np.flatnonzero(roll>1850.)
            if len(hit):
                ix=np.flatnonzero(roll.diff().iloc[:hit[0]+1]<11.5)
                if len(ix):k=ix[-1]
        saved=pd.read_parquet(io.BytesIO(z.read(r.official_file)))['power[W]'].to_numpy()
        same=len(saved)==n-k
        err=abs(total[k:]-saved) if same else np.array([np.nan])
        rows.append(dict(run_id=r.run_id,family=f,member=r.official_file,step_s=h/1e6,n_official=len(saved),n_rebuilt=n-k,discarded_grid_points=k,
            equal_length=same,official_mean_W=saved.mean(),rebuilt_mean_W=total[k:].mean(),mae_W=err.mean(),max_abs_W=err.max(),
            rebuilt_top_logged_W=np.nansum(pv[k:,[4,6]],axis=1).mean(),rebuilt_core_W=np.nansum(pv[k:,[5,7]],axis=1).mean(),rebuilt_gpu_W=np.nansum(pv[k:,:4],axis=1).mean(),
            label_use='diagnostic only'))
    return rows
if __name__=='__main__':
    d=pd.read_csv(A/'design.csv')
    with archive() as z:
        training(z)
        out=pd.DataFrame([r for f in FAMS for r in reproduce(z,f,d[d.family==f])])
    csv(out,A/'upstream_reproduction.csv')
    print(out.groupby('family').agg({'equal_length':['sum','size'],'mae_W':'median','max_abs_W':'max','rebuilt_core_W':'median'}))
