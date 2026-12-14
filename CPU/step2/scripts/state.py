"""State and between-run summaries. One series/host per workload, no synthetic idle anchor."""
from common import *
import io,re
def stats(x,weights=None):
    x=np.asarray(x,float)
    ok=np.isfinite(x)
    x=x[ok]
    if not len(x):return dict(n=0)
    w=np.ones(len(x)) if weights is None else np.array(weights,float)[ok]
    w=w/w.sum();mu=np.dot(w,x)
    sd=np.sqrt(np.dot(w,(x-mu)**2)/(1-w@w)) if len(x)>1 else np.nan
    ix=np.argsort(x)
    levels=[5,10,25,50,75,90,95]
    if np.ptp(w)<1e-12:p=np.percentile(x,levels)
    else:p=np.interp(np.array(levels)/100,np.cumsum(w[ix])-.5*w[ix],x[ix])
    return dict(n=len(x),mean=mu,sd=sd,cv=sd/abs(mu) if mu else np.nan,min=x.min(),max=x.max(),iqr=p[4]-p[2],**{'p'+str(k):v for k,v in zip(levels,p)})
def history():
    prev=R.parent/'step1'
    df=pd.read_parquet(prev/'01_data/paired_run_master.parquet')
    ds=df[df.eligible_proxy]
    pub=prev/'.runtime/github_cpu_release_50717fe/files'
    if (pub/'analysis_runs.csv').exists():
        slim=pd.read_csv(pub/'analysis_runs.csv')
        assert set(slim.run_id)==set(ds.run_id)
        np.testing.assert_allclose(slim.P_proxy_W,ds.set_index('run_id').loc[slim.run_id].P_proxy_W)
        paired=pd.read_csv(pub/'01_data/paired_run_master.csv')
        assert set(paired.run_id)==set(df.run_id)
    v=read(prev/'05_evaluation/scientific_verdict.json')
    assert len(df)==694 and len(ds)==274 and not df.eligible_verified.any()
    table=pd.read_csv(prev/'02_cpu_contribution/scan_group_variation.csv')
    return dict(family='ML.ENERGY V3 historical',label_status='proxy_only Intel integer 0+2, hardware unknown',window_type='official stable; 31 primary comparisons',n_runs=len(ds),n_sessions=None,mean_W=ds.P_proxy_W.mean(),median_W=ds.P_proxy_W.median(),sd_W=ds.P_proxy_W.std(),run_cv=ds.P_proxy_W.std()/ds.P_proxy_W.mean(),source='CPU/step1/01_data/paired_run_master.parquet',verdict=v['status'])
def main():
    gate=read(A/'measurement_gate.json')
    assert gate['sha256']['01_data/window_power.parquet']==sha(A/'window_power.parquet')
    w=pd.read_parquet(A/'window_power.parquet')
    x=w[w.eligible_pair].copy()
    x['abs_diff_W']=x.socket_diff_W.abs()
    x['relative_imbalance']=x.abs_diff_W/x.cpu_W
    cols='run_id window_id family session_id host_id state is_primary label_status start_s end_s duration_s valid_s coverage cpu_own_W cpu_W cpu_sd_W cpu_cv cpu_min_W cpu_max_W cpu_p5_W cpu_p10_W cpu_p25_W cpu_p50_W cpu_p75_W cpu_p90_W cpu_p95_W cpu_iqr_W cpu_J gpu_W gpu_J cpu_gpu_ratio cpu_share cpu0_W cpu1_W cpu0_share socket_diff_W abs_diff_W relative_imbalance cpu_logged_W upstream_sum_diagnostic overlap_increment_W energy_scope'.split()
    x[cols].to_parquet(B/'window_statistics.parquet',index=False)
    cov=[];summ=[];vs=[];cnt=[];sens=[];historical=[history()]
    states='system_idle loaded_idle startup supply_active drain inference_active steady_candidate entire_observed cpu_stress unknown interior_80pct finite_plus_1s'.split()
    for f,g in x.groupby('family'):
        for s in states:
            h=g[g.window_type==s]
            cov.append(dict(family=f,state=s,status='proxy_only' if len(h) else 'not_observed' if s not in ['drain','supply_active','unknown'] else 'unresolved',
                    n_runs=h.run_id.nunique() if s!='startup' else 0,n_windows=len(h),n_sessions=h.session_id.nunique(),n_hosts=h.host_id.nunique(),
                    valid_s=h.valid_s.sum() if len(h) else None,hardware='Kestrel GPU node reference',n_scan_groups=h.scan_group_id.nunique() if s!='startup' else 0,
                    sessions='|'.join(h.session_id.unique()),n_config=h.config_id.nunique() if s!='startup' else 0,
                    role='session event' if s=='startup' else 'primary' if h.is_primary.any() else 'alternative, never additive'))
            if h.empty:continue
            for weighting,wt in [('run',None),('session',1/h.groupby('session_id').valid_s.transform('size')),('duration',h.valid_s)]:
                for metric in 'cpu_W cpu0_W cpu1_W socket_diff_W abs_diff_W relative_imbalance cpu0_share gpu_W cpu_share cpu_gpu_ratio cpu_cv cpu_sd_W cpu_J gpu_J upstream_sum_diagnostic overlap_increment_W'.split():
                    summ.append(dict(family=f,state=s,primary=bool(h.is_primary.any()),metric=metric,weighting=weighting,n_sessions=h.session_id.nunique(),label_status='proxy_only',**stats(h[metric],wt)))
        p=g[g.is_primary]
        vs.append(dict(family=f,host_id=p.host_id.iloc[0],session_id=p.session_id.iloc[0],n=len(p),
                    cpu_median_W=p.cpu_W.median(),cpu_mean_W=p.cpu_W.mean(),cpu_sd_W=p.cpu_W.std(),cpu_p10_W=p.cpu_W.quantile(.1),cpu_p90_W=p.cpu_W.quantile(.9),
                    cpu0_mean_W=p.cpu0_W.mean(),cpu1_mean_W=p.cpu1_W.mean(),median_abs_diff_W=p.abs_diff_W.median(),median_cpu0_share=p.cpu0_share.median(),
                    median_gpu_W=p.gpu_W.median(),median_cpu_share=p.cpu_share.median(),median_cpu_gpu_ratio=p.cpu_gpu_ratio.median(),
                    joint_s=p.valid_s.sum(),full=int(p.coverage_100.sum()),median_core_increment_W=p.overlap_increment_W.median(),max_increment_W=p.overlap_increment_W.max()))
        historical.append(dict(family=f,label_status='proxy_only AMD top-level RAPL 0+1, reference 2×9554',window_type=p.window_type.iloc[0],n_runs=len(p),n_sessions=1,mean_W=p.cpu_W.mean(),median_W=p.cpu_W.median(),sd_W=p.cpu_W.std(),run_cv=p.cpu_W.std()/p.cpu_W.mean(),source='01_data/window_power.parquet',verdict='within this session only'))
        idle=g[g.window_type=='startup']
        for ref in ['system_idle','loaded_idle','cpu_stress','startup']:
            r=dict(family=f,contrast='primary - '+ref,n=len(p),n_sessions=1,ci_status='one session per family; no independent replication')
            if ref=='startup' and len(idle):
                baseline=idle.cpu_W.iloc[0];diff=p.cpu_W-baseline
                r.update(status='single session contrast only',ref_W=baseline,active_mean_W=p.cpu_W.mean(),difference_W=diff.mean(),relative=diff.mean()/baseline,spread_p10_W=diff.quantile(.1),spread_p90_W=diff.quantile(.9))
            else:r['status']='not_applicable; no matched state'
            cnt.append(r)
        for alt in ['interior_80pct','entire_observed','finite_plus_1s']:
            res=g[g.window_type==alt].set_index('run_id').cpu_W-p.set_index('run_id').cpu_W
            if res.notna().any():sens.append(dict(family=f,alternative=alt,**stats(res)))
        for alt,col,base in [('own_cpu_support','cpu_own_W','cpu_W'),('linear_gpu','gpu_linear_W','gpu_W'),('logged_W','cpu_logged_W','cpu_W')]:
            sens.append(dict(family=f,alternative=alt,**stats(p[col]-p[base])))
    for name,items in [('state_coverage',cov),('state_contrasts',cnt),('contribution_summary',summ),('hardware_session_summary',vs),('historical_comparison',historical),('window_sensitivity',sens)]:csv(pd.DataFrame(items),B/(name+'.csv'))
    anchors=[dict(anchor=k,status='not_observed',usable=False,reason='no independent state trace tied to inference host') for k in ['system_idle','loaded_idle','cpu_stress','drain','supply_active']]
    for k,v,sd in [('cpu_idle_per_socket',64.1,4.8),('cpu_stress_per_socket',338.6,1.),('gpu_idle_per_device',72.5,.1)]:
        anchors.append(dict(anchor=k,mean_W=v,reported_spread_W=sd,status='literature_reference',usable=False,reason='Vercellino et al. 2026 Appendix A, Figs A.17–18. Domain, job and host correspondence not documented.'))
    csv(pd.DataFrame(anchors),B/'state_anchor_registry.csv')
    print(pd.DataFrame(vs).round(4).to_string(index=False))
if __name__=='__main__':main()
