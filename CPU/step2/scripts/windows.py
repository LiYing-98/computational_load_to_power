"""Same-time interval arithmetic for the predeclared windows. No clock shifts. Raw timestamps are naive."""
from common import *
import sys
def slices(r):
    key='outer_start_s'
    a,e=r[key],r['outer_end_s']; x,y=r['start_s'],r['end_s']
    if r['primary_identified']:
        yield r['window_type'],x,y,True,'inner 180 s from rate protocol' if r['family']=='rate' else 'vLLM post-completion stamp minus elapsed, approximate' if r['family']=='finite' else 'execution log'
        yield 'interior_80pct',x+.1*(y-x),y-.1*(y-x),False,'sensitivity only'
        if r['family']=='finite':yield 'finite_plus_1s',x+1,y+1,False,'second truncation sensitivity; reporting latency unresolved'
    if r['family']!='offline':yield 'entire_observed',a,e,False,'client invocation including initial test and overhead'
    if r['family']!='offline' and r['source_index']==0:
        yield 'startup',r['server_wait_s'],r['ready_s'],False,'first waiting log to ready; session only'
def pieces(t,u,p,v,x,y):
    if y<=x: raise ValueError('non-positive window')
    i=max(0,t.searchsorted(x,'right')-1);j=t.searchsorted(y,'left')
    k=np.arange(i,j)
    dt=np.minimum(u[k],y)-np.maximum(t[k],x)
    keep=(dt>0)&v[k]
    return p[k[keep]],dt[keep]
def common_segments(c,g):
    t=c.t0_s.to_numpy();s=g.t0_s.to_numpy()
    if np.any(np.diff(t)<0) or np.any(np.diff(s)<0):raise ValueError('nonmonotone')
    bounds=np.union1d(t,s)
    a,b=bounds[:-1],bounds[1:]
    i=t.searchsorted(a,'right')-1;j=s.searchsorted(a,'right')-1
    mask=(i>=0)&(j>=0)&c.valid.to_numpy()[i]&g.valid.to_numpy()[j]&(a>=max(t[0],s[0]))&(b<=min(t[-1],s[-1]))
    return a,b,i,j,mask
def summary(vals,wt):
    x=vals[:,0];total=wt.sum()
    ix=x.argsort()
    quant=x[ix][np.minimum(len(ix)-1,np.searchsorted(np.cumsum(wt[ix]),np.array([.05,.10,.25,.50,.75,.90,.95])*total))]
    avg=np.sum(x*wt)/total;sd=np.sqrt(np.sum((x-avg)**2*wt)/total)
    return dict(cpu_sd_W=sd,cpu_cv=sd/avg if avg>0 else np.nan,cpu_min_W=x.min(),cpu_max_W=x.max(),cpu_iqr_W=quant[4]-quant[2],
         **{f'cpu_p{n}_W':v for n,v in zip([5,10,25,50,75,90,95],quant)})
def profile(c,g):
    a,b,i,j,v=common_segments(c,g)
    cpu=c[['cpu_W','cpu0_W','cpu1_W','core0_W','core1_W','cpu_logged_W','upstream_sum_diagnostic']].to_numpy()
    gpu=g.gpu_W.to_numpy()
    diff=np.diff(gpu,append=np.nan)
    factor=((a+b)*.5-g.t0_s.to_numpy()[j])/np.where(g.valid.to_numpy()[j],g.dt_s.to_numpy()[j],1)
    linear=gpu[j]+factor*diff[j]
    vals=np.column_stack((cpu[i],gpu[j],linear,cpu[i,0]+gpu[j]))
    return (a,b,vals,v),(c.t0_s.to_numpy(),c.t1_s.to_numpy(),cpu[:,0],c.valid.to_numpy()),(g.t0_s.to_numpy(),g.t1_s.to_numpy(),gpu,g.valid.to_numpy())
def avg(p,t):
    return np.dot(p,t)/t.sum() if t.sum()>0 else np.nan
def evaluate(streams,x,y):
    pair,cs,gs=streams
    p,t=pieces(*pair,x,y);q,u=pieces(*cs,x,y);r,v=pieces(*gs,x,y)
    sec=t.sum();dt=y-x
    if sec>dt+1e-6 or sec>min(u.sum(),v.sum())+1e-6:raise ValueError('bad intersection')
    result=dict(duration_s=dt,valid_s=sec,coverage=sec/dt,missing_s=max(0,dt-sec),cpu_valid_s=u.sum(),gpu_valid_s=v.sum(),
       cpu_coverage=u.sum()/dt,gpu_coverage=v.sum()/dt,cpu_own_W=avg(q,u),gpu_own_W=avg(r,v),
       cpu_own_J=np.dot(q,u) if len(q) else np.nan,gpu_own_J=np.dot(r,v) if len(r) else np.nan,
       eligible_cpu=bool(u.sum()>=dt*.95-1e-8),eligible_pair=bool(sec>=dt*.95-1e-8),delta_allowed=bool(sec>=dt*.95-1e-8),
       coverage_90=bool(sec>=dt*.90-1e-8),coverage_100=bool(sec>=dt-1e-7),energy_scope='full' if sec>=dt-1e-7 else 'observed_time_only')
    if not len(t):return result
    names=['cpu_W','cpu0_W','cpu1_W','core0_W','core1_W','cpu_logged_W','upstream_sum_diagnostic','gpu_W','gpu_linear_W','two_component_W']
    for j,k in enumerate(names):
        mask=np.isfinite(p[:,j])&(p[:,j]>=0)
        if k in ['core0_W','core1_W','upstream_sum_diagnostic','cpu_logged_W']:
            result[k+'_valid_s']=float(t[mask].sum())
        result[k]=avg(p[mask,j],t[mask])
    cp,gp=result['cpu_W'],result['gpu_W']
    result.update(cpu_J=cp*sec,gpu_J=gp*sec,cpu_gpu_ratio=cp/gp if gp>0 else np.nan,
        cpu_share=cp/(cp+gp) if cp+gp>0 else np.nan,cpu0_share=result['cpu0_W']/cp if cp>0 else np.nan,
        socket_diff_W=result['cpu0_W']-result['cpu1_W'],overlap_increment_W=result['upstream_sum_diagnostic']-result['cpu_logged_W'],
        **summary(p,t))
    return result
def run():
    d=pd.read_csv(A/'design.csv',dtype={'job_id':str,'original_id':str})
    assert d.run_id.is_unique
    server=pd.read_parquet(A/'server_observations.parquet')
    all_rows=[];runs=[];quality=[]
    for sid,part in d.groupby('session_id',sort=False):
        c,g=[pd.read_parquet(A/'timeseries'/f'{sid}_{k}.parquet') for k in ['cpu','gpu']]
        sv=server[server.session_id==sid]; st=sv.t_s.to_numpy()
        assert sv.t_s.is_monotonic_increasing
        streams=profile(c,g)
        for r in part.to_dict('records'):
            item=dict(r,lambda_sent=np.nan,lambda_admitted=np.nan,telemetry='snapshot≈10s, no individual client event times')
            if r['primary_identified'] and len(sv):
                ss=sv.iloc[st.searchsorted(r['start_s']):st.searchsorted(r['end_s'])]
                item.update(server_snapshots=len(ss),running_mean=ss.running.mean(),waiting_mean=ss.waiting.mean(),
                            waiting_max=ss.waiting.max(),waiting_positive_fraction=(ss.waiting>0).mean(),generation_tok_s_snapshot=ss.generation_tok_s.mean(),
                            prompt_tok_s_snapshot=ss.prompt_tok_s.mean())
            runs.append(item)
            for typ,x,y,primary,evidence in slices(r):
                wid=r['run_id']+'__'+typ
                obs=dict(item,window_type=typ,state=typ,window_id=wid,start_s=x,end_s=y,is_primary=primary,event_basis=evidence,
                         role='primary' if primary else 'nested_or_session',lag_eligible=False)
                if typ=='startup':
                    for k in ['lambda_config','num_prompts','seed','demand','repeat','Q_completed','Q_tok_in','Q_tok_out','completed','waiting_max','running_mean','waiting_mean','generation_tok_s_snapshot','prompt_tok_s_snapshot','batch_size','max_output_tokens','server_snapshots','input_tokens','output_tokens','waiting_positive_fraction','duration_benchmark_s','client_stamp','max_observed_concurrency','mean_ttft_ms','official_vllm_overflows']:
                        obs[k]=np.nan
                    obs.update(run_id='startup_'+r['family'],window_id='startup_'+r['family']+'__startup',scan_group_id='startup_'+sid,config_id='startup_'+sid,dataset='none',original_id=None,outer_start_s=x,outer_end_s=y,
                               outer_start_local=None,outer_end_local=None,official_start_s=np.nan,official_end_s=np.nan,official_file=None,client_status='service_wait',source_index=-1)
                obs.update(evaluate(streams,x,y))
                obs['exclusion_reason']='' if obs['eligible_pair'] else 'joint_coverage_under_95pct'
                all_rows.append(obs)
        print(sid,len(all_rows),flush=True)
        del c,g,streams
    w=pd.DataFrame(all_rows);m=pd.DataFrame(runs)
    assert w.window_id.is_unique and (not w[w.is_primary].run_id.duplicated().any())
    w.to_parquet(A/'window_power.parquet',index=False)
    primary=w[w.is_primary]
    cols=['run_id','eligible_cpu','eligible_pair','coverage','delta_allowed']
    m=m.merge(primary[cols],on='run_id',how='left',validate='1:1')
    for k in ['eligible_cpu','eligible_pair','delta_allowed']:m[k]=m[k].eq(True)
    m['reason']=np.where(~m.primary_identified,'no_vllm_result_for_interval',np.where(m.eligible_pair,'','coverage_under_95pct'))
    m['eligible_B']=m.eligible_pair;m['eligible_C']=m.eligible_pair;m['eligible_D']=m.eligible_cpu;m['eligible_E']=m.eligible_pair
    m.to_parquet(A/'run_master.parquet',index=False)
    ids='session_id host_id job_id family run_id window_id window_type label_status is_primary start_s end_s duration_s eligible_cpu eligible_pair'.split()
    csv(w[ids+['origin','event_basis','role','source_index','rapl_member','nvml_member','exclusion_reason']],A/'run_window_manifest.csv')
    csv(w[ids+['cpu_valid_s','gpu_valid_s','valid_s','coverage','missing_s','coverage_90','coverage_100','energy_scope','exclusion_reason']],A/'window_quality.csv')
    no=m.loc[~m.eligible_pair,['session_id','family','run_id','window_id','reason']]
    csv(pd.concat([no,w[~w.eligible_pair&~w.is_primary][['session_id','family','run_id','window_id','exclusion_reason']].rename(columns={'exclusion_reason':'reason'})]),A/'exclusions.csv')
    print(w.groupby(['family','window_type']).eligible_pair.agg(['size','sum']))
if __name__=='__main__':run()
