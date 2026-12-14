"""Independent numeric checks against protocol definitions and A data, no D/E producer imports."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import linprog

ROOT=Path(__file__).resolve().parents[1]
A=ROOT/'01_data'
D=ROOT/'04_temporal_analysis'
E=ROOT/'05_simplification'
OUT=ROOT/'reproducibility'/'independent_de.json'
checks={}
bounds={}
sources={}


def read(path,**kw):
    if path not in sources:
        with path.open('rb') as io:
            sources[path]=hashlib.file_digest(io,'sha256').hexdigest()
    if path.suffix=='.parquet': return pd.read_parquet(path,**kw)
    if path.suffix=='.csv':return pd.read_csv(path,**kw)
    return json.loads(path.read_bytes())


def verify(name,x,y,atol=1e-7,rtol=1e-9):
    x,y=map(lambda z:np.asarray(z,dtype=float),(x,y))
    np.testing.assert_allclose(x,y,atol=atol,rtol=rtol,err_msg=name,equal_nan=True)
    m=np.abs(x-y)
    checks[name]=checks.get(name,0)+int(np.isfinite(m).sum())
    bounds[name]=max(bounds.get(name,0.),float(np.nanmax(m)) if np.isfinite(m).any() else 0.)


def split_check(a,primary):
    """Derive all memberships from demand ranks, chronological cuts and final scan."""
    roles={}
    for f,g in primary.groupby('family'):
        assert g.session_id.nunique()==1 and g.host_id.nunique()==1
        levels=sorted(g.demand.unique())[2::5]
        held=g.demand.isin(levels)
        dev=g[~held].sort_values(['start_s','run_id'])
        roles['condition',f]=(set(dev.run_id),set(g[held].run_id))
        j=len(dev)*4//5
        head,tail=dev.iloc[:j],dev.iloc[j:]
        assert head.end_s.max()<tail.start_s.min()
        roles['forward',f]=(set(head.run_id),set(tail.run_id))
        end=dev.iloc[-1]
        same=(dev.dataset==end.dataset)&(dev.max_output_tokens.fillna(-1)==(-1 if pd.isna(end.max_output_tokens) else end.max_output_tokens))
        roles['scan',f]=(set(dev[~same].run_id),set(dev[same].run_id))
    for (e,f),(train,test) in roles.items():
        rows=a[(a.family==f)&(a.evaluation==e)]
        assert set(rows.loc[rows.role=='holdout','run_id'])==test
        assert set(rows.loc[rows.role=='development','run_id'])==train
        assert not train&test
    return roles


def dual_lad(tag,train,terms,beta):
    """Uniform weights verified per session. Dual max y'u, X'u=0, |u|<=1."""
    y=train.cpu_W.to_numpy()
    if not terms:
        verify('lower_median_W',beta[0],np.sort(y)[(len(y)-1)//2])
        return dict(fit_id=tag,method='lower_median',n_train=len(y))
    x=train[terms].to_numpy()
    center=x.mean(axis=0)
    span=np.ptp(x,axis=0)
    mat=np.column_stack([np.ones(len(y)),(x-center)/span])
    y0=y-y.mean()
    opt=linprog(-y0,A_eq=mat.T,b_eq=np.zeros(mat.shape[1]),bounds=(-1.,1.),method='highs-ds')
    assert opt.success,tag
    u=opt.x
    verify('LAD_dual_orthogonality',mat.T@u,np.zeros(len(terms)+1),atol=2e-6)
    assert np.max(abs(u))<=1.000001
    expected=y0@u
    saved_prediction=beta[0]+x@beta[1:]
    primal=np.abs(y-saved_prediction).sum()
    verify('LAD_primal_dual_MAE_W',primal/len(y),expected/len(y),atol=2e-7)
    independent=-opt.eqlin.marginals
    prediction=y.mean()+mat@independent
    verify('LAD_dual_recovered_MAE_W',np.abs(y-prediction).mean(),primal/len(y),atol=2e-7)
    worst=float(np.max(abs(saved_prediction-prediction)))
    return dict(fit_id=tag,method='dual_LAD',n_train=len(y),duality_gap_per_run_W=float((primal-expected)/len(y)),
                max_training_prediction_difference_W=worst,
                same_fitted_values_within_1e_5_W=worst<=1e-5)


def quant(v,p):
    return np.sort(v)[int(np.ceil(p*len(v)))-1]


def review_e(w):
    primary=w[w.is_primary&w.eligible_pair].copy()
    roles=split_check(read(E/'splits/assignment.csv'),primary)
    tr=read(E/'splits/training_membership.csv')
    fits=read(E/'parameters/training_parameters.json')['models']
    z=read(E/'predictions.parquet')
    frozen=read(E/'holdout_predictions_frozen.parquet')
    assert not set(['cpu_W','error_W','delta'])&set(frozen)
    pd.testing.assert_frame_equal(frozen,z[frozen.columns],check_dtype=False)
    assert not z.duplicated(['evaluation','candidate','run_id']).any()
    verify('truth_cpu_W',z.cpu_W,primary.set_index('run_id').loc[z.run_id,'cpu_W'])
    verify('truth_gpu_W',z.gpu_W,primary.set_index('run_id').loc[z.run_id,'gpu_W'])
    use=dict(M0=[],B_group=[],M2=['lambda_config'],M3=['gpu_W'],M3_group=['gpu_W'],M3_adjusted=['lambda_config','gpu_W'])
    assert set(z.fit_id)=={t['fit_id'] for t in fits}
    details=[]
    for t in fits:
        key=t['fit_id']
        candidate=t['candidate']
        terms=use[candidate]
        assert t['terms']==terms
        train,test=roles[t['evaluation'],t['family']]
        rows=z[z.fit_id==key]
        if candidate not in ['M0','M3']:
            group=set(primary.loc[primary.scan_group_id==t['context_key'],'run_id'])
            train,test=train&group,test&group
        assert train==set(tr.loc[tr.fit_id==key,'run_id']),key
        assert test==set(rows.run_id) and len(test)==t['n_eval'] and len(train)==t['n_train']
        fit=primary[primary.run_id.isin(train)]
        if t['fit_status']!='fit':
            assert rows.prediction_W.isna().all() and rows.support_status.eq(t['fit_status']).all()
            if len(fit):
                assert np.ptp(fit.cpu_W)<max(1.,.01*fit.cpu_W.median())
            else: assert t['fit_status']=='unsupported_unseen_scan'
            continue
        beta=np.array([t['intercept_W']]+[t['slopes'][term] for term in terms])
        details.append(dual_lad(key,fit,terms,beta))
        predicted=beta[0]+rows[terms].to_numpy(dtype=float)@beta[1:]
        verify('replayed_prediction_W',predicted,rows.prediction_W)
        support=np.ones(len(rows),bool)
        for term in terms:
            support&=rows[term].between(fit[term].min(),fit[term].max()).to_numpy()
        assert np.array_equal(support,rows.support_status.eq('in_range'))
    err=z.prediction_W-z.cpu_W
    for key,value in dict(error_W=err,abs_error_W=abs(err),ape=abs(err)/z.cpu_W,delta=abs(err)/(z.cpu_W+z.gpu_W)).items():
        verify('run_'+key,z[key],value)
    by={(e,f,k):g for (e,f,k),g in z.groupby(['evaluation','family','candidate'])}
    metrics=read(E/'evaluation_metrics.csv')
    for t in metrics.itertuples():
        g=by[t.evaluation,t.family,t.candidate]
        if t.support!='full':g=g[g.support_status==t.support]
        assert len(g)==t.n_eval
        a=g[g.prediction_W.notna()]
        assert len(a)==t.n_scored
        if not len(a):
            assert t.status=='unsupported'
            continue
        e=(a.prediction_W-a.cpu_W).to_numpy()
        r=abs(e)/a.cpu_W.to_numpy()
        delta=abs(e)/(a.cpu_W+a.gpu_W).to_numpy()
        stats=dict(mae_W=abs(e).mean(),rmse_W=np.mean(e**2)**.5,bias_W=e.mean(),mape=r.mean(),
                   mdape=quant(r,.5),abs_p90_W=quant(abs(e),.9),abs_p95_W=quant(abs(e),.95),
                   max_abs_W=max(abs(e)),delta_mean=delta.mean(),delta_p95=quant(delta,.95))
        for k,val in stats.items(): verify('metrics_'+k,getattr(t,k),val)
    contrasts=read(E/'paired_contrasts.csv')
    for t in contrasts.itertuples():
        g,b=[by[t.evaluation,t.family,k].set_index('run_id') for k in [t.candidate,t.baseline]]
        assert set(g.index)==set(b.index)
        loss=(g.abs_error_W-b.abs_error_W).dropna()
        inside=g.support_status.eq('in_range')&b.support_status.eq('in_range')
        if t.support!='full':
            use_mask=inside if t.support=='common_in_range' else ~inside
            loss=loss[use_mask.loc[loss.index]]
        assert len(loss)==t.n_paired
        if len(loss):
            verify('paired_delta_mae_W',loss.mean(),t.delta_mae_W)
            verify('paired_delta_by_group_W',loss.groupby(g.scan_group_id).mean().agg(['min','max']),[t.min_scan_change_W,t.max_scan_change_W])
    failures=read(E/'failure_cases.csv')
    worst=[]
    for t in failures.itertuples():
        g=by[t.evaluation,t.family,t.candidate]
        maximum=g[t.criterion].max()
        assert t.run_id in set(g.loc[g[t.criterion]==maximum,'run_id'])
        verify('failure_'+t.criterion,getattr(t,t.criterion),maximum)
        if t.evaluation=='condition' and t.criterion=='abs_error_W':
            worst.append(dict(family=t.family,candidate=t.candidate,run_id=t.run_id,abs_error_W=float(maximum)))
    return dict(assignment_blocks=len(roles),fit_records=len(fits),verified_fits=len(details),
                by_candidate=pd.DataFrame(fits).query("fit_status=='fit'").candidate.value_counts().to_dict(),
                non_unique_or_other_equivalent_solutions=[j for j in details if not j.get('same_fitted_values_within_1e_5_W',True)],
                replayed_predictions=int(z.prediction_W.notna().sum()),unsupported_rows=int(z.prediction_W.isna().sum()),
                metric_rows=len(metrics),paired_contrast_rows=len(contrasts),
                reviewed_failure_rows=len(failures),primary_worst_runs=worst,
                method='Independent role derivation. One session per family. Verify lower median or LAD optimality by dual certificate, then replay archived coefficients, errors and score tables. Distinct optimal solutions allowed.')


def clips(source,row):
    # Recover interval power from native microjoules or milliwatts before clipping.
    left=source.t1_s.searchsorted(row.start_s,side='right')
    right=source.t0_s.searchsorted(row.end_s,side='left')
    sub=source.iloc[left:right]
    a=np.maximum(sub.t0_s.to_numpy(),row.start_s)-row.start_s
    b=np.minimum(sub.t1_s.to_numpy(),row.end_s)-row.start_s
    if 'cpu0_uJ' in source:
        raw=source.iloc[left:right+1]
        total=np.diff(raw.cpu0_uJ.to_numpy()+raw.cpu1_uJ.to_numpy())*1e-6
        p=total/(sub.t1_s.to_numpy()-sub.t0_s.to_numpy())
    else:
        p=sum(sub[f'gpu{i}_mW'].to_numpy() for i in range(4))*.001
    keep=sub.valid.to_numpy()&(b>a)
    return a[keep],b[keep],p[keep]


def intersect(c,g):
    i=j=0
    data=[]
    while i<len(c[0]) and j<len(g[0]):
        start=max(c[0][i],g[0][j])
        ce,ge=c[1][i],g[1][j]
        end=min(ce,ge)
        if end>start:data.append((start,end,c[2][i],g[2][j]))
        if ce<=ge:i+=1
        if ge<=ce:j+=1
    return np.asarray(data).T


def bins(a,b,p,total,period):
    # Independent binning via continuous integral evaluated at successive edges.
    edges=np.r_[np.arange(0,total-1e-9,period),total]
    i=np.searchsorted(b,edges,side='right')
    partial=np.maximum(0,edges-np.r_[a,total][i])
    def integral(v):
        sums=np.r_[0,np.cumsum(v*(b-a))]
        return np.diff(sums[i]+partial*np.r_[v,0][i])
    times=integral(np.ones_like(p))
    joules=integral(p)
    good=(times>=.95*period-1e-9)&(np.diff(edges)>=period-1e-9)
    watts=np.divide(joules,times,out=np.zeros_like(joules),where=times>0)
    return good,times,joules,watts,integral(p*p)


def wmean(x,wt):
    return np.sum(x*wt)/wt.sum()


def rank(x,wt):
    w=pd.Series(wt).groupby(x).sum()
    return (w.cumsum()-.5*w).loc[x].to_numpy()


def corr(c,g,wt):
    return np.cov(c,g,aweights=wt,ddof=0)


def energy_check(name,stored,times,joules,good):
    verify(name+'_durations_s',[stored.observed_s,stored.used_s],[times.sum(),times[good].sum()])
    verify(name+'_all_J',[stored.raw_all_J,stored.binned_all_J],[joules.sum()]*2,atol=1e-6,rtol=1e-8)
    verify(name+'_used_J',[stored.raw_used_J,stored.binned_used_J],[joules[good].sum()]*2,atol=1e-6,rtol=1e-8)


def time_stats(name,z,y,wt):
    assert len(y)==z.n_bins
    verify(name+'_used_s',wt.sum(),z.used_s)
    if not len(y):
        assert pd.isna(z.mean_W)
        return
    center=wmean(y,wt)
    verify(name+'_mean_W',center,z.mean_W)
    if len(y)<5:
        assert pd.isna(z.cv) and pd.isna(z.std_W)
        return
    sd=wmean((y-center)**2,wt)**.5
    verify(name+'_sd_W',sd,z.std_W)
    verify(name+'_cv',sd/center,z.cv)
    verify(name+'_oracle_mae_W',wmean(abs(y-center),wt),z.oracle_mean_mae_W)
    verify(name+'_oracle_rmse_W',sd,z.oracle_mean_rmse_W)
    verify(name+'_range_W',np.ptp(y),z.range_W)


def review_d(w):
    cases=read(D/'representative_case_registry.csv').drop_duplicates('window_id')
    wins=w[w.window_id.isin(cases.window_id)]
    assert wins.window_id.nunique()==len(cases)
    def rows(path,keys):
        t=read(path)
        return t[t.window_id.isin(cases.window_id)].set_index(['window_id','scale']+keys)
    energy=rows(D/'energy_consistency.csv',['stream','channel'])
    temporal=rows(D/'temporal_metrics.parquet',['stream'])
    assoc=rows(D/'temporal_cpu_gpu_association.csv',[])
    matched=rows(D/'matched_windows.parquet',['stream'])
    rp=read(D/'multiscale_profiles/paired.parquet')
    pair={(key,scale):z.sort_values('bin_id') for (key,scale),z in rp[rp.window_id.isin(cases.window_id)].groupby(['window_id','scale'])}
    reviewed=[]
    for sid,part in wins.groupby('session_id'):
        data={ch:read(A/'timeseries'/f'{sid}_{ch}.parquet',columns=['t0_s','t1_s','valid']+cols)
              for ch,cols in [('cpu',['cpu0_uJ','cpu1_uJ']),('gpu',[f'gpu{j}_mW' for j in range(4)])]}
        for row in part.itertuples():
            key=row.window_id
            seg={name:clips(raw,row) for name,raw in data.items()}
            a,b,c,g=intersect(seg['cpu'],seg['gpu'])
            verify('D_paired_window_W',[wmean(c,b-a),wmean(g,b-a)],[row.cpu_W,row.gpu_W])
            for ch,(start,end,p) in seg.items():
                duration=end-start
                z=temporal.loc[key,'native',ch]
                time_stats('D_native',z,p,duration)
                energy_check('D_native',energy.loc[key,'native',ch,ch],duration,p*duration,np.ones(len(p),bool))
            count=0
            for width in [1,5,10,30,60]:
                scale=f'{width}s'
                for ch,(start,end,p) in seg.items():
                    valid,dt,j,y,sq=bins(start,end,p,row.duration_s,width)
                    z=temporal.loc[key,scale,ch]
                    time_stats('D_target',z,y[valid],dt[valid])
                    energy_check('D_target',energy.loc[key,scale,ch,ch],dt,j,valid)
                    if valid.sum()>=5:
                        mm=matched.loc[key,scale,ch]
                        mean=j[valid].sum()/dt[valid].sum()
                        verify('D_matched_mean_W',[mean,mean],[mm.native_mean_W,mm.target_mean_W])
                        sd=np.sqrt(max(0.,sq[valid].sum()/dt[valid].sum()-mean**2))
                        verify('D_matched_native_sd_W',sd,mm.native_std_W,atol=2e-6)
                        verify('D_matched_target_sd_W',z.std_W,mm.target_std_W)
                stored=pair[key,scale]
                for ch,p in [('cpu',c),('gpu',g)]:
                    valid,dt,j,y,sq=bins(a,b,p,row.duration_s,width)
                    energy_check('D_common_'+ch,energy.loc[key,scale,'paired',ch],dt,j,valid)
                    verify('D_pair_covered_s',dt,stored.covered_s)
                    verify('D_pair_valid',valid,stored.valid)
                    verify('D_pair_bin_W',y[valid],stored.loc[valid,ch+'_W'],atol=2e-6)
                    if ch=='cpu':cpu=y[valid]
                    else:gpu=y[valid]
                z=assoc.loc[key,scale]
                wt=dt[valid]
                assert z.n_pairs==len(wt),(key,scale,z.n_pairs,len(wt))
                if len(wt)>=5:
                    center=wmean(cpu,wt)
                    verify('D_shape_delta',wmean(abs(cpu-center)/(cpu+gpu),wt),z.delta_mean)
                if z.reason!='ok':
                    assert pd.isna(z.pearson)
                    continue
                assert len(wt)>=5
                count+=1
                mat=corr(cpu,gpu,wt)
                verify('D_corr',mat[0,1]/np.sqrt(np.prod(mat.diagonal())),z.pearson,atol=5e-7)
                verify('D_slope_W_per_W',mat[0,1]/mat[1,1],z.slope_W_per_W,atol=5e-7)
                # Use source bin W after independently checking each value so finite precision
                # in another summation order does not break exact equal-power ranks.
                cv,gv=[rank(stored.loc[valid,ch+'_W'].to_numpy(),wt) for ch in ['cpu','gpu']]
                cov=corr(cv,gv,wt)
                verify('D_rank_corr',cov[0,1]/np.sqrt(np.prod(cov.diagonal())),z.spearman,atol=5e-7)
            reviewed.append(dict(window_id=key,valid_s=row.valid_s,associations=count))
    return dict(windows=reviewed,all_registry_windows=len(reviewed),scales=['native','1s','5s','10s','30s','60s'],
                method='Independent clipped CPU energy deltas and GPU mW, using A validity flags. Two-pointer common intersections, cumulative integral at bin edges. Native and matched support means, SD, scale energies, valid bins and zero-lag association. Rank ties use checked source bin values.',
                limits='Does not independently verify device identity, timestamps, lag searches, case selection or every non-registry window.')


def review_scales():
    predictions=read(E/'predictions.parquet')
    key=['window_id','scale','candidate']
    cols=['window_id','candidate','prediction_W']
    pred=predictions.loc[(predictions.evaluation=='condition')&predictions.prediction_W.notna(),cols]
    bins=read(D/'multiscale_profiles/paired.parquet',columns=['window_id','scale','valid','covered_s','cpu_W','gpu_W'])
    joined=bins[bins.valid].merge(pred,on='window_id',how='inner')
    joined=joined[joined.groupby(key).covered_s.transform('size')>=5].copy()
    held=read(E/'heldout_scale_errors.parquet').set_index(key).sort_index()
    dt=joined.covered_s
    err=joined.prediction_W-joined.cpu_W
    calc=joined.assign(abs_sum=dt*abs(err),squares=dt*err**2,bias=dt*err,mape=dt*abs(err)/joined.cpu_W,
                       delta=dt*abs(err)/(joined.cpu_W+joined.gpu_W),cpu_J=dt*joined.cpu_W)
    sums=calc.groupby(key).agg(n=('covered_s','size'),duration=('covered_s','sum'),prediction=('prediction_W','first'),
                               mae=('abs_sum','sum'),ms=('squares','sum'),bias=('bias','sum'),mape=('mape','sum'),
                               delta=('delta','sum'),cpu_J=('cpu_J','sum'))
    sums=sums.sort_index()
    assert sums.index.equals(held.index)
    duration=sums.duration
    for k,values in dict(n_bins=sums.n,prediction_W=sums.prediction,covered_s=duration,mae_W=sums.mae/duration,
                         bias_W=sums.bias/duration,rmse_W=np.sqrt(sums.ms/duration),delta_mean=sums.delta/duration,
                         mape=sums.mape/duration,oracle_mean_on_bins_W=sums.cpu_J/duration).items():
        verify('E_grid_'+k,held[k],values)
    summary=read(E/'scale_evaluation.csv')
    grouped=held.reset_index().groupby(['family','candidate','scale'])
    for t in summary.itertuples():
        g=grouped.get_group((t.family,t.candidate,t.scale))
        assert len(g)==t.n_runs and t.n_bins==g.n_bins.sum() and g.session_id.nunique()==1
        for k,v in dict(mean_run_mae_W=g.mae_W.mean(),max_run_mae_W=g.mae_W.max(),mean_run_delta=g.delta_mean.mean(),
                        mean_run_mape=g.mape.mean(),p95_run_mae_W=quant(g.mae_W,.95)).items():
            verify('E_scale_'+k,getattr(t,k),v)
    return dict(prediction_window_scale_rows=len(held),candidate_bin_observations=len(joined),
                aggregated_rows=len(summary),method='Join condition holdout predictions to valid D bins, require >=5, duration-weight errors within each window then average over runs.')


def main():
    for f in ['temporal_protocol.json','model_protocol.json']:
        read(ROOT/'00_protocol'/f)
    w=read(A/'window_power.parquet')
    e=review_e(w)
    d=review_d(w)
    e['scale_checks']=review_scales()
    with Path(__file__).open('rb') as io:script_hash=hashlib.file_digest(io,'sha256').hexdigest()
    result=dict(status='passed',review='independent arithmetic on shared source inputs, not an external replication',
                script='scripts/review_de.py',script_sha256=script_hash, D=d,E=e,
                tolerances='np.testing.assert_allclose uses rtol 1e-9 and atol 1e-7 unless overridden per metric. Energy rtol 1e-8 and atol 1e-6 J. Max other absolute tolerance 2e-6.',
                finite_values_checked=checks,max_absolute_discrepancy=bounds,
                inputs_sha256={path.relative_to(ROOT).as_posix():digest for path,digest in sources.items()})
    OUT.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
    print(result['status'],d['all_registry_windows'],e['verified_fits'],e['scale_checks']['prediction_window_scale_rows'])


if __name__=='__main__':
    main()


