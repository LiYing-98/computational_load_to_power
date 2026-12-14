"""Task C | paired-window demand and power associations. No event or idle imputation."""
from common import A, C, P, R, OUT, csv, np, pd, read, sha
import os
from pathlib import Path

FIG = R / 'figures' / 'association'
FAMILIES = ['rate', 'finite', 'offline']
WINDOW = dict(rate='steady_candidate · 180 s', finite='inference_active · vLLM', offline='inference_active · log')
XUNIT = dict(rate='req/s', finite='req/s', offline='items/batch')
XTEXT = dict(rate='配置请求率 (req/s)', finite='配置请求率 (req/s)', offline='批量 (items/batch)')
LEVEL = ['family','scan_group_id','demand']
CELL = LEVEL + ['seed']
METRICS = ['cpu_W','gpu_W','cpu0_W','cpu1_W','cpu_gpu_ratio','duration_s',
           'Q_completed','Q_tok_in','Q_tok_out','input_tokens','output_tokens',
           'running_mean','waiting_mean','mean_ttft_ms']
SELECTION = 'is_primary & eligible_pair & eligible_C • 同一有效时段覆盖 ≥95%'
NA = np.nan


def manifest(d):
    """Only metadata: safe before power inspection."""
    rows = []
    assert d.run_id.is_unique and not d.duplicated(CELL+['repeat']).any()
    common = 'family session_id host_id job_id origin model num_gpus tensor_parallel precision vllm_version dataset max_output_tokens burstiness match_quality measurement_scope label_status window_type'.split()
    for k, g in d.groupby('scan_group_id'):
        assert g[common].nunique(dropna=False).max()==1
        r = g.iloc[0]
        f = r.family
        online = f!='offline'
        assert np.all(g.demand==g['lambda_config' if online else 'batch_size'])
        if f=='rate':
            assert (g.num_prompts==g.demand*300).all()
        assert f=='offline' or g.seed.nunique()==1
        rows.append(dict(scan_group_id=k,**r[common].to_dict(),
                         source_dataset_version=r.source_dataset_version,
                         hardware='Kestrel reference: 2x EPYC 9554, 4x H100. Device inventory per run unresolved',
                         model_revision='unknown',engine='vLLM' if online else 'unresolved',
                         instance='same job / service-ready log' if online else 'unknown',
                         strategy='paced; max_concurrency=None' if online else 'offline batch',
                         scan_variable='lambda_config' if online else 'batch_size', demand_unit=XUNIT[f],
                         n_attempts=len(g),n_primary_identified=int(g.primary_identified.sum()),
                         n_conditions=g.demand.nunique(),demand_min=g.demand.min(),demand_max=g.demand.max(),
                         levels=';'.join(map(str,sorted(g.demand.unique()))),
                         n_repeat_ids=g.repeat.nunique(), repeat_ids=';'.join(map(str,sorted(g.repeat.dropna().unique()))),
                         n_seeds=g.seed.nunique(),seed_min=g.seed.min(),seed_max=g.seed.max(),
                         seeds_per_level_min=g.groupby('demand').seed.nunique().min(),
                         seeds_per_level_max=g.groupby('demand').seed.nunique().max(),
                         input_tokens_min=g.input_tokens.min(),input_tokens_max=g.input_tokens.max(),
                         input_policy='finite completion log totals' if f=='finite' else 'per-request lengths unobserved',
                         num_prompts_min=g.num_prompts.min(), num_prompts_max=g.num_prompts.max(),
                         time_policy=dict(rate='N=300 x rate; outer ~320 s; [60,240] s',
                                          finite='fixed N=1000; vLLM end - duration through end, includes tail',
                                          offline='log start/end with varying duration')[f],
                         fixed='job, host code, model name, GPU count, '+dict(
                             rate='dataset, seed, default output policy, burstiness, TP, precision',
                             finite='dataset, seed, output cap, burstiness, TP, precision, prompts',
                             offline='output cap')[f],
                         unresolved='topology, co-tenancy, warmup/cache, revision, '+dict(
                             rate='actual pacing, supply duration, completion, output cap; rate coupled to order and N',
                             finite='arrival/admission, supply/drain boundary, per-request lengths; sequential rate sweeps',
                             offline='arrival NA; input distribution, engine, TP, precision, cache; seed composition varies')[f]))
    return pd.DataFrame(rows)


def request_audit(master):
    cols = ('family dataset session_id host_id run_id window_id window_type scan_group_id config_id seed repeat '
            'demand lambda_config lambda_sent lambda_admitted batch_size num_prompts burstiness max_output_tokens '
            'client_status primary_identified eligible_C reason duration_benchmark_s completed input_tokens output_tokens '
            'Q_completed Q_tok_in Q_tok_out max_observed_concurrency mean_ttft_ms server_snapshots running_mean '
            'waiting_mean waiting_max waiting_positive_fraction prompt_tok_s_snapshot generation_tok_s_snapshot').split()
    a = master[cols].copy()
    assert a.run_id.is_unique and a[['lambda_sent','lambda_admitted']].isna().all().all()
    a['demand_unit'] = a.family.map(XUNIT)
    a['queue_observed'] = a.server_snapshots.gt(0)
    a['queue_status'] = np.select([~a.queue_observed,a.waiting_max.gt(0)],
                                   ['unobserved','positive_wait_seen'],'no_positive_wait_in_snapshots')
    a['q_scope'] = np.where(a.Q_completed.notna(),'whole_vLLM_benchmark_only','unavailable')
    a['actual_event_scope'] = np.where(a.family.eq('offline'),'not_applicable','no_event_edges')
    a['n_uncompleted'] = a.num_prompts-a.completed
    a['dropped'] = NA
    a['timed_out'] = NA
    a['balance'] = np.where(a.family.eq('offline'),'not_applicable','unresolved_arrival_drop_and_backlog_edges')
    a['estimate_saturation'] = 'unresolved'
    m = a.Q_completed.notna()
    assert (a.loc[m,'family']=='finite').all()
    for col,tok in [('Q_completed','completed'),('Q_tok_in','input_tokens'),('Q_tok_out','output_tokens')]:
        assert np.allclose(a.loc[m,col],a.loc[m,tok]/a.loc[m,'duration_benchmark_s'])
    return a


def select_points(w, master):
    x = w.loc[w.is_primary & w.eligible_pair].copy()
    assert x.run_id.is_unique and set(x.run_id)==set(master.loc[master.eligible_C,'run_id'])
    assert x.delta_allowed.all() and (x.coverage>=.95-1e-8).all()
    assert (x.family.eq('rate')==x.window_type.eq('steady_candidate')).all()
    assert np.isfinite(x[['cpu_W','gpu_W','cpu0_W','cpu1_W','valid_s']]).all().all()
    assert np.allclose(x.cpu_W,x.cpu0_W+x.cpu1_W)
    assert np.allclose(x.cpu_gpu_ratio, x.cpu_W/x.gpu_W.where(x.gpu_W>0),equal_nan=True)
    x['demand_unit']=x.family.map(XUNIT)
    for k in ['cpu_W','gpu_W']:
        x[k+'_within'] = x[k]-x.groupby('scan_group_id')[k].transform('mean')
        x[k+'_condition'] = (x[k]-x.groupby(CELL)[k].transform('mean')).where(x.groupby(CELL)[k].transform('size')>=2)
    return x.sort_values(CELL+['repeat','run_id']).reset_index(drop=True)


def aggregate(x,keys):
    """Run-equal raw min/median/max: separate scan levels from same-seed replicates."""
    groups=x.groupby(keys,sort=True)
    out=groups.agg(n_runs=('run_id','size'),n_seeds=('seed','nunique'),n_repeat_ids=('repeat','nunique'),
                   n_sessions=('session_id','nunique'),demand_unit=('demand_unit','first'),
                   run_ids=('run_id',lambda a:';'.join(a)))
    measurements=groups[METRICS].agg(['min','median','max'])
    measurements.columns=['_'.join(z) for z in measurements.columns]
    tab=out.join(measurements).reset_index()
    for k in ['cpu_W','gpu_W']:
        tab[k+'_range']=tab[k+'_max']-tab[k+'_min']
        tab[k+'_range_pct']=100*tab[k+'_range']/tab[k+'_median'].where(tab[k+'_median']>0)
    return tab


def repeats(x):
    t=aggregate(x,CELL)
    for n in [0,1,2]:
        tmp=x[x.repeat.eq(n)].set_index(CELL)[['run_id','cpu_W','gpu_W']].add_suffix(f'_r{n}')
        t=t.join(tmp,on=CELL,validate='1:1')
    for v in ['cpu_W','gpu_W']:
        for i,j in [(1,0),(2,0),(2,1)]:
            t[f'{v}_r{i}_minus_r{j}']=t[f'{v}_r{i}']-t[f'{v}_r{j}']
        t.loc[t.n_runs<2,[v+'_range',v+'_range_pct']]=NA
    t['status']=np.where(t.n_runs<2,'not_repeated','same_seed_within_session')
    return t


def adjacent(levels):
    keys=LEVEL[:2]
    src=levels.sort_values(LEVEL).copy()
    group=src.groupby(keys)
    a=src[LEVEL+['demand_unit','n_runs']].copy()
    a['previous_demand']=group.demand.shift(1)
    a['step']=a.demand-a.previous_demand
    for k in ['cpu_W','cpu0_W','cpu1_W','gpu_W','cpu_gpu_ratio','Q_completed','duration_s']:
        v=k+'_median'
        prev=group[v].shift(1)
        a['delta_'+k]=src[v]-prev
        a['relative_'+k+'_pct']=100*a['delta_'+k]/prev.where(prev>0)
        a['slope_'+k]=a['delta_'+k]/a.step
    return a[a.step.notna()]


def threshold(z):
    return max(1.,.01*float(np.median(z)))


def high_levels(z):
    z=np.unique(np.asarray(z,dtype=float))
    low=z[z<=z.max()/2]
    return z[z>=low.max()] if len(low) else z


def fit_line(x,y):
    dx=x-x.mean()
    return float(dx@(y-y.mean())/(dx@dx)) if np.ptp(x)>0 else NA


def response(raw,levels):
    """Label empirical spread only. Slope is descriptive even where r is withheld."""
    rows=[]
    for group,g in levels.groupby('scan_group_id'):
        f=g.family.iat[0]
        tail=high_levels(g.demand)
        a=raw[raw.scan_group_id.eq(group)]
        for part,b in [('full',g),('high',g[g.demand.isin(tail)])]:
            s=a[a.demand.isin(b.demand)]
            z=b.demand.to_numpy(float)
            eligible=len(b)>=3 and z.min()>0 and z.max()>=2*z.min()
            r=dict(family=f,scan_group_id=group,segment=part,n_runs=len(s),n_sessions=s.session_id.nunique(),
                   n_levels=len(b),demand_min=z.min(),demand_max=z.max(),demand_unit=XUNIT[f],
                   spread_status='descriptive' if eligible else 'insufficient_span_or_levels')
            for channel in ['cpu','gpu','cpu0','cpu1']:
                k=channel+'_W'
                y=b[k+'_median'].to_numpy()
                q=s[k].to_numpy()
                spread=100*np.ptp(y)/np.median(y) if np.median(y)>0 else NA
                sraw=100*np.ptp(q)/np.median(q) if np.median(q)>0 else NA
                dy=np.diff(y)
                r.update({channel+'_'+name:v for name,v in dict(
                    first_W=y[0],last_W=y[-1],delta_W=y[-1]-y[0],
                    delta_pct=100*(y[-1]/y[0]-1) if y[0]>0 else NA,
                    min_W=y.min(),max_W=y.max(),median_W=np.median(y),range_W=np.ptp(y),range_pct=spread,
                    raw_range_W=np.ptp(q),raw_range_pct=sraw,
                    slope_W_per_unit=fit_line(z,y) if len(z)>=3 else NA,
                    raw_slope_W_per_unit=fit_line(s.demand.to_numpy(),q) if len(z)>=3 else NA,
                    positive_steps=int((dy>0).sum()),negative_steps=int((dy<0).sum()),
                    near_constant=np.ptp(y)<threshold(y)).items()})
                for t in (3,5,10):
                    r[f'{channel}_within_{t}pct']=bool(spread<=t) if eligible and np.isfinite(spread) else None
                    r[f'{channel}_raw_within_{t}pct']=bool(sraw<=t) if eligible and np.isfinite(sraw) else None
            rows.append(r)
    return pd.DataFrame(rows)


def weighted_rank(values,w):
    _,index=np.unique(values,return_inverse=True)
    mass=np.bincount(index,weights=w)
    return (np.cumsum(mass)-.5*mass)[index]


def association(x,y,n_distinct,w=None,reference=None):
    x,y=map(lambda z:np.asarray(z,float),(x,y))
    tx,ty=(threshold(v) for v in ((x,y) if reference is None else reference))
    w=np.ones(len(x)) if w is None else np.array(w,dtype=float,copy=True)
    assert np.isfinite([x,y,w]).all() and (w>0).all()
    w/=w.sum()
    status='descriptive'
    if n_distinct<3 or len(x)<3: status='only_endpoints_or_less'
    elif np.ptp(x)<tx or np.ptp(y)<ty: status='near_constant'
    elif n_distinct==3: status='exploratory'
    def coef(a,b):
        da,db=a-a@w,b-b@w
        vx,vy,cxy=w@da**2,w@db**2,w@(da*db)
        return cxy/(vx*vy)**.5, cxy/vx
    r=rho=b=NA
    if status in ['exploratory','descriptive']:
        r,b=coef(x,y)
        rho,_=coef(weighted_rank(x,w),weighted_rank(y,w))
    return dict(n_points=len(x),n_distinct=n_distinct,status=status,
                pearson=r,spearman=rho,slope_W_per_W=b,intercept_W=y@w-b*(x@w),
                cpu_per_100W=100*b,cpu_per_1000W=1000*b,
                gpu_threshold_W=tx,cpu_threshold_W=ty,
                gpu_min_W=x.min(),gpu_max_W=x.max(),cpu_min_W=y.min(),cpu_max_W=y.max(),
                gpu_mean_W=x@w,cpu_mean_W=y@w,gpu_range_W=np.ptp(x),cpu_range_W=np.ptp(y))


def meta(a):
    return dict(family=a.family.iat[0],session_id=a.session_id.iat[0],host_id=a.host_id.iat[0],
                n_sessions=a.session_id.nunique(),n_runs=len(a),n_groups=a.scan_group_id.nunique(),
                n_configs=a.config_id.nunique(),demand_unit=a.demand_unit.iat[0],
                demand_min=a.demand.min(),demand_max=a.demand.max())


def grouped(x):
    rows=[]
    for f,a in x.groupby('family'):
        assert a.session_id.nunique()==1 and a.host_id.nunique()==1
        for k,g in [('ALL',a),*a.groupby('scan_group_id')]:
            z=association(g.gpu_W,g.cpu_W,g.demand.nunique())
            stats={}
            for v in METRICS+['num_prompts','max_output_tokens','batch_size','seed','repeat','waiting_max']:
                values=g[v].dropna()
                stats.update({v+'_'+j:t for j,t in {
                    'n':len(values),'min':values.min(),'p10':values.quantile(.1),'median':values.median(),
                    'p90':values.quantile(.9),'max':values.max(),'sd':values.std()}.items()})
            rows.append({**meta(g),'scan_group_id':k,'weighting':'run','n_levels':g.demand.nunique(),
                         'n_repeat_ids':g.repeat.nunique(),'n_seeds':g.seed.nunique(),**z,**stats})
    return pd.DataFrame(rows)


def component(a,scope,weight='run'):
    """Means are recomputed on exactly one family and chosen support."""
    assert a.family.nunique()==1 and a.session_id.nunique()==1
    groups=['scan_group_id']
    if scope=='within_condition':
        groups=CELL
        a=a[a.groupby(CELL).run_id.transform('size').gt(1)]
        if a.empty: return None
    v=a[['gpu_W','cpu_W']].copy()
    w=pd.Series(1.,index=a.index)
    if weight=='duration': w=a.valid_s.astype(float)
    elif weight=='group': w=1/a.groupby('scan_group_id').run_id.transform('size')
    elif weight=='repeat': w=1/a.groupby('repeat',dropna=False).run_id.transform('size')
    elif weight=='session': w=1/a.groupby('session_id').run_id.transform('size')
    elif weight!='run': raise ValueError(weight)
    keys=[a[k] for k in groups]
    mass=w.groupby(keys).sum()
    means=v.mul(w,axis=0).groupby(keys).sum().div(mass,axis=0)
    nd=a.demand.nunique()
    if scope=='between':
        ref=None
        nd=len(means)
        v=means
        w=mass
    elif scope in ['within','within_condition']:
        ref=(v.gpu_W.to_numpy(),v.cpu_W.to_numpy())
        v=v-a[groups].join(means,on=groups)[v.columns]
    elif scope=='pooled': ref=None
    else: raise ValueError(scope)
    z=association(v.gpu_W,v.cpu_W,nd,w,ref)
    return {**meta(a), 'scope':scope, 'weighting':weight,'n_strata':len(means),**z}


def within_between(x):
    rows=[]
    for f,a in x.groupby('family'):
        for scope in ['pooled','between','within','within_condition']:
            r=component(a,scope)
            if r is not None: rows.append(r)
            else: rows.append({**meta(a),'scope':scope,'weighting':'run','status':'no_repeated_cell',
                               'n_runs':0,'n_groups':0,'n_sessions':0,'n_configs':0,'n_points':0,
                               'demand_min':NA,'demand_max':NA})
    return pd.DataFrame(rows)


def variance(x):
    rows=[]
    for f,a in x.groupby('family'):
        for metric in ['cpu_W','gpu_W']:
            grand=a[metric].mean()
            g=a.groupby('scan_group_id')[metric].transform('mean')
            l=a.groupby(LEVEL)[metric].transform('mean')
            c=a.groupby(CELL)[metric].transform('mean')
            total=float(((a[metric]-grand)**2).sum())
            parts=dict(between_groups=g-grand,between_levels_given_group=l-g,
                       between_seeds_given_level=c-l,within_seed=a[metric]-c)
            assert np.isclose(sum((p*p).sum() for p in parts.values()),total)
            for k,p in parts.items():
                ss=float((p*p).sum())
                valid=(k!='between_seeds_given_level' or (a.groupby(LEVEL).seed.nunique()>1).any()) and (
                    k!='within_seed' or (a.groupby(CELL).size()>1).any())
                rows.append({**meta(a),'metric':metric,'component':k,'ss_total_W2':total,'ss_W2':ss,
                             'share_pct':100*ss/total if total else NA, 'variance_W2':ss/(len(a)-1),
                             'support':'observed' if valid else 'structural_zero_not_identified'})
    return pd.DataFrame(rows)


def sensitivity(x):
    rows=[]
    for f,a in x.groupby('family'):
        def add(g,spec,weight='run',held='',n_source=None):
            for scope in ['pooled','within','between']:
                z=component(g,scope,weight)
                z.update(variant=spec,omitted_group=held,n_source_runs=len(g) if n_source is None else n_source)
                if n_source is not None:
                    z['n_runs']=n_source
                rows.append(z)
        for w in ['run','group','duration','session']+(['repeat'] if a.repeat.notna().any() else []):
            add(a,w+'_equal' if w!='duration' else 'duration_weighted',w)
        for keys,title in [(LEVEL,'level_median'),(CELL,'same_seed_median'),(['config_id'],'config_median')]:
            # config_id drops finite seed. Keep that broader comparison separate.
            med=a.groupby(keys)
            b=med[['gpu_W','cpu_W']].median().join(med[['host_id','session_id','run_id','demand_unit']].first())
            b=b.join(med[[k for k in ['config_id','scan_group_id','demand'] if k not in keys]].first()).reset_index()
            b['family']=f
            if keys==['config_id'] and f=='finite': b['scan_group_id']=b.scan_group_id.str.split('_S').str[0]
            add(b,title,n_source=len(a))
        for k in a.scan_group_id.unique():
            add(a[a.scan_group_id!=k],'leave_one_group_out',held=k)
        for i,part in a.groupby('repeat'):
            add(part,f'repeat_{int(i)}_only')
    return pd.DataFrame(rows)


def queue_summary(a):
    z=a.assign(positive=a.waiting_max.gt(0),observed=a.server_snapshots.gt(0),
               positive_demand=a.demand.where(a.waiting_max.gt(0)),
               q_ratio=a.Q_completed/a.lambda_config.where(a.lambda_config>0))
    return z.groupby(['family','dataset']).agg(attempts=('run_id','size'),pairs=('eligible_C','sum'),
        with_snapshots=('observed','sum'),n_positive=('positive','sum'),
        min_positive_demand=('positive_demand','min'),peak_waiting=('waiting_max','max'),
        median_running=('running_mean','median'),n_completed_logs=('Q_completed','count'),
        min_Q=('Q_completed','min'),max_Q=('Q_completed','max'),ttft_med_ms=('mean_ttft_ms','median'),
        min_Q_over_lambda=('q_ratio','min'),max_Q_over_lambda=('q_ratio','max')).reset_index()


def compute():
    C.mkdir(parents=True,exist_ok=True)
    scan=manifest(pd.read_csv(A/'design.csv'))
    m=pd.read_parquet(A/'run_master.parquet')
    w=pd.read_parquet(A/'window_power.parquet')
    x=select_points(w,m)
    assert set(scan.scan_group_id)==set(x.scan_group_id)
    audit=request_audit(m)
    levels=aggregate(x,LEVEL)
    data=dict(scan_group_manifest=scan, request_semantics_audit=audit, level_summary=levels,
              adjacent_differences=adjacent(levels), demand_response_summary=response(x,levels),
              global_and_grouped_association=grouped(x), within_between_association=within_between(x),
              repeat_session_sensitivity=sensitivity(x), variance_decomposition=variance(x),
              repeat_differences=repeats(x), queue_summary=queue_summary(audit))
    return x,data


BLUE,ORANGE,MINT,DARK='#176593','#bc4c19','#01776f','#1a3346'


def charts(x):
    os.environ.setdefault('MPLCONFIGDIR',str(R/'.runtime'/'mpl_assoc'))
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.ticker import MaxNLocator, FuncFormatter
    plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,
        'font.size':9.5,'axes.titleweight':'bold','axes.titlepad':10,'axes.titlecolor':DARK,
        'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#c8d5dc',
        'xtick.color':'#324c5f','ytick.color':'#324c5f','axes.labelcolor':DARK,
        'svg.hashsalt':'C20261214','svg.fonttype':'path'})
    FIG.mkdir(exist_ok=True,parents=True)
    source=C/'scan_points.parquet'
    script=Path(__file__)
    file_sha,script_sha=sha(source),sha(script)
    index=[]

    def heading(fig,a,title,sub):
        f=a.family.iat[0]
        meta_info=(f"NLR 312 v2   /   {a.model.iat[0]}   /   Kestrel 参考配置 2×EPYC 9554、4×H100   /   "
                   f"{a.session_id.iat[0]} · {a.host_id.iat[0]}   /   {WINDOW[f]}   /   N = {len(a)}")
        fig.text(.054,.967,title,va='top',color=DARK,fontsize=16,weight='bold')
        fig.text(.055,.967-.35/fig.get_figheight(),meta_info,va='top',color=BLUE,fontsize=10)
        fig.text(.055,.967-.60/fig.get_figheight(),'RAPL 顶层 0+1 代理与 NVML 四卡合计   /   运行等权   /   '+sub,
                 va='top',color='#426075',fontsize=9.5)
        return title+' | '+meta_info

    def axis(ax,title,xlabel,ylabel):
        ax.set_title(title,loc='left',fontsize=11)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(axis='y',color='#e7ecef')
        ax.set_axisbelow(True)
        ax.tick_params(length=3)
        if ax.get_xscale()=='linear': ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.ticklabel_format(style='plain',axis='y',useOffset=False)

    def savefig(fig,a,key,title,axes,select,case):
        png=FIG/(key+'.png')
        svg=png.with_suffix('.svg')
        fig.savefig(png,dpi=205,facecolor='white',metadata={'Software':'CPU step2 / C'})
        fig.savefig(svg,metadata={'Date':None})
        plt.close(fig)
        index.append(dict(figure_id=key,title=title,png=png.relative_to(R).as_posix(),svg=svg.relative_to(R).as_posix(),
            script=script.relative_to(R).as_posix(),script_sha256=script_sha,source=source.relative_to(R).as_posix(),
            source_sha256=file_sha,run_ids=';'.join(a.run_id),selection=SELECTION+'; '+select,axes=axes,
            weighting='运行等权，各组水平中位数或组内算术均值按图示',n_runs=len(a),n_sessions=a.session_id.nunique(),
            n_bins=0,case_type=case,label_status='proxy_only'))

    def raw(ax,a,xkey,ykey,color=BLUE,label=None):
        ax.scatter(a[xkey],a[ykey],s=13 if len(a)<250 else 8,color=color,
                   alpha=.62 if len(a)<250 else .34,linewidths=0,label=label)
    
    def line(ax,a,k,color,label=None):
        raw(ax,a,'demand',k,color)
        v=a.groupby('demand')[k].agg(['min','median','max'])
        ax.vlines(v.index,v['min'],v['max'],color=color,lw=1,alpha=.52)
        ax.plot(v.index,v['median'],color=color,lw=1.35,label=label,marker='.',ms=4)
        if a.family.iat[0]=='finite':
            ax.set_xscale('log')
            ax.set_xticks([10,20,50,100,200,500,1000],labels=['10','20','50','100','200','500','1000'])

    for k,a in x.groupby('scan_group_id'):
        f=a.family.iat[0]
        rows=3 if f=='finite' else 2
        fig,axs=plt.subplots(rows,3,figsize=(14,1.25+rows*3.25))
        fig.subplots_adjust(top=1-1.49/fig.get_figheight(),bottom=.67/fig.get_figheight(),
                            left=.061,right=.983,wspace=.32,hspace=.57)
        xx=XTEXT[f]
        note='散点为实测均值，折线为需求水平中位数，竖线为全距'
        if f=='finite': note+=' · 需求轴为对数刻度，吞吐量与 token 总量仅作诊断'
        if f=='rate': note+=' · 单次观测，配置速率与请求量、顺序共同变化'
        if f=='offline': note+=' · 批量内包含不同种子'
        title=heading(fig,a,'需求与平均功率   /   '+k,note)
        ax=axs.flat
        line(ax[0],a,'cpu_W',BLUE)
        axis(ax[0],'A   CPU 代理',xx,'CPU 代理 (W)')
        line(ax[1],a,'gpu_W',ORANGE,'GPU')
        line(ax[1],a,'cpu_W',BLUE,'CPU 代理')
        axis(ax[1],'B   两项功率的绝对尺度',xx,'平均功率 (W)')
        ax[1].legend(loc='center right',frameon=False,ncol=2)
        line(ax[2],a,'cpu_gpu_ratio',MINT)
        axis(ax[2],'C   两项功率之比',xx,'CPU 代理 / GPU')
        line(ax[3],a,'cpu0_W',BLUE,'域 0')
        line(ax[3],a,'cpu1_W',ORANGE,'域 1')
        axis(ax[3],'D   顶层通道',xx,'通道功率 (W)')
        ax[3].legend(loc='best',ncol=2,fontsize=8,framealpha=.85)
        raw(ax[4],a,'gpu_W','cpu_W')
        med=a.groupby('demand')[['gpu_W','cpu_W']].median()
        ax[4].scatter(med.gpu_W,med.cpu_W,facecolors='none',edgecolors=ORANGE,s=20,lw=.8)
        axis(ax[4],'E   CPU 与 GPU（橙圈为各水平中位数）','GPU (W)','CPU 代理 (W)')
        if f=='rate':
            line(ax[5],a,'waiting_max',ORANGE)
            axis(ax[5],'F   服务端快照中的最大等待数',xx,'等待请求数')
            last='max waiting (requests)'
        else:
            line(ax[5],a,'duration_s',ORANGE)
            axis(ax[5],'F   执行窗时长',xx,'时长 (s)')
            last='duration (s)'
        if f=='finite':
            for i,v,name,unit in [(6,'Q_completed','G   全程完成吞吐量','完成吞吐量 (req/s)'),
                                   (7,'input_tokens','H   全程输入量（组内固定）','输入量 (token)'),
                                   (8,'output_tokens','I   全程实际输出量','输出量 (token)')]:
                raw(ax[i],a,v,'cpu_W',MINT)
                axis(ax[i],name,unit,'CPU 代理 (W)')
                if v=='input_tokens':
                    val=a[v].iat[0]
                    ax[i].set_xlim(val-500,val+500)
                    ax[i].set_xticks([val])
                ax[i].xaxis.set_major_formatter(FuncFormatter(lambda z,_:f'{z:,.0f}'))
            last+=', completed req/s and input/output tokens vs CPU W'
        axes=f'{xx} vs CPU/GPU W, ratio, domains W; GPU W vs CPU W; '+last
        savefig(fig,a,'C_'+k,title,axes,'scan_group_id='+k,'all_runs_in_group')

    for f,a in x.groupby('family'):
        n=3 if f=='rate' else 4
        fig,axs=plt.subplots(1,n,figsize=(15,5.45))
        fig.subplots_adjust(left=.06,right=.986,wspace=.36,top=.727,bottom=.16)
        colors=[BLUE,ORANGE] if f!='finite' else list(plt.cm.tab20.colors)
        title=heading(fig,a,'平均功率的组间与组内关联   /   '+f,
                      f'同色对应同一组，{a.scan_group_id.nunique()} 组，组间每点为一组均值，组内以本组均值为零点')
        panels=[('A   全部运行','',''),('B   组均值','',''),('C   组内中心化','_within','组内差值 '),
                ('D   同组同需求同种子','_condition','条件内差值 ')]
        for j,(label,suffix,prefix) in enumerate(panels[:n]):
            for i,(k,g) in enumerate(a.groupby('scan_group_id')):
                if j==1:
                    axs[j].scatter(g.gpu_W.mean(),g.cpu_W.mean(),s=52,c=[colors[i]],edgecolors='white',lw=.6)
                else:
                    raw(axs[j],g,'gpu_W'+suffix,'cpu_W'+suffix,colors[i])
            axis(axs[j],label,'GPU '+prefix+'(W)','CPU 代理'+prefix+'(W)')
            if j>1:
                axs[j].axhline(0,color='#8d9bab',lw=.7,zorder=0)
                axs[j].axvline(0,color='#8d9bab',lw=.7,zorder=0)
        savefig(fig,a,'C_overview_'+f,title,
                'GPU W vs CPU W; raw, group means, centered by group'+(', same-condition centered' if n==4 else ''),
                'family='+f,'all_runs_in_family')
    csv(pd.DataFrame(index),FIG/'figure_index.csv')


def influence(x):
    """Post-hoc whole-cell deletion; all other same-cell residuals remain unchanged."""
    rows=[]
    for f,b in x.groupby('family'):
        a=b[b.cpu_W_condition.notna()].copy()
        if a.empty: continue
        g=a.gpu_W_condition
        c=a.cpu_W_condition
        a=a.assign(GG=g*g,CC=c*c,GC=g*c)
        sums=a.groupby(CELL)[['GG','CC','GC']].sum()
        total=sums.sum()
        t=sums.rsub(total)
        t['pearson'] = t.GC/np.sqrt(t.GG*t.CC)
        t['cpu_per_100W']=100*t.GC/t.GG
        t['n_runs']=len(a)-a.groupby(CELL).size()
        t['omitted_runs']=a.groupby(CELL).run_id.agg(';'.join)
        t['scope']='within_condition_leave_one_cell_out_exploratory'
        for k in ['cpu_W','gpu_W']:
            # Conservative lower bound on remaining range after any one deletion.
            mm=a.groupby(CELL)[k+'_condition'].agg(['min','max'])
            guaranteed=mm['max'].nlargest(2).min()-mm['min'].nsmallest(2).max()
            if guaranteed<max(1,.01*a[k].max()):
                for key in mm.index:
                    rem=a.loc[~a.run_id.isin(t.at[key,'omitted_runs'].split(';'))]
                    if np.ptp(rem[k+'_condition'])<threshold(rem[k]):
                        t.loc[key,['pearson','cpu_per_100W']]=NA
        rows.append(t.reset_index())
    return pd.concat(rows,ignore_index=True)


def dictionary(x,data):
    origin='01_data/'
    cols=['table','primary_key','n_rows','source','fields','units','formula','missing_or_status']
    rows=[]
    def entry(name,key,src,fields,units,formula,missing):
        n=len(x) if name=='scan_points.parquet' else len(data[name])
        rows.append([name if name.endswith('parquet') else name+'.csv',key,n,src,fields,units,formula,missing])
    point='scan_points.parquet'
    scan='scan_group_id'
    level=scan+' + demand'
    cell=level+' + seed'
    entry('scan_group_manifest',scan,origin+'design.csv','n_attempts, levels, fixed, unresolved, n_seeds, time_policy',
          'req/s online; items/batch offline; tokens, counts, s','按冻结组列出所有尝试。序列以分号分隔。','unknown 未辨识；组为 partially_matched')
    entry('request_semantics_audit','run_id',origin+'run_master.parquet',
          'lambda_config, lambda_sent, lambda_admitted, Q_completed, Q_tok_in/out, mean_ttft_ms, waiting_max, n_uncompleted',
          'req/s, token/s, ms, requests','Q 为总完成数或对应总 token / vLLM duration。未完成数为计划减完成。queue_status 按窗内快照。',
          '无单次发送、接纳、丢弃、超时事件，不能平衡；NA 区别于零，缺主窗时 window_id 仅为设计键。')
    entry('queue_summary','family + dataset','request_semantics_audit.csv',
          'with_snapshots, n_positive, min_positive_demand, peak_waiting, min/max_Q, ttft_med_ms, min/max_Q_over_lambda',
          'runs, req/s, requests, ms, ratio','n_positive 为至少一次正等待的运行数。Q_over_lambda 为全程 Q 与配置率之比。',
          '无快照或完成记录时相应统计缺失。')
    entry(point,'run_id',origin+'window_power.parquet;'+origin+'run_master.parquet',
          '继承所有窗口原字段；新增 demand_unit, cpu_W/gpu_W + _within 或 _condition',
          'W, seconds, J, ratios; demand_unit 见行','主窗共同覆盖合格且 eligible_C。_within 减组均值，_condition 减同组同需求同种子均值。',
          '条件无重复时残差 NA。功率为 proxy_only。所有上游列口径见 A。')
    entry('level_summary',level,point,'n_runs, run_ids, *_min/median/max, *_range, *_range_pct',
          '原变量单位，百分数','同组同水平所有有效运行各列取最小值、中位数、最大值。极差百分数 = 100 × 极差 / 中位数。','不可观察诊断量为空。')
    entry('repeat_differences',cell,point,'*_r0/1/2, *_ri_minus_rj, *_range, *_range_pct',
          'W, %, 原变量单位','同组同水平同种子原值和有向差 i−j。极差基于有效重复。','单次不报极差，某次缺失不报含该次的差。')
    entry('adjacent_differences',level,'level_summary.csv','previous_demand, step, delta_*, relative_*_pct, slope_*',
          '原变量单位，%，原单位/需求单位','按需求升序对相邻水平中位数后减前，百分数以前值为基，斜率为差/步长。','不列首水平。分母非正或量不可见则缺失。')
    entry('demand_response_summary',scan+' + segment','level_summary.csv;'+point,
          'full/high, *_delta_W, *_range_pct, *_slope_W_per_unit, *_within_3/5/10pct, *_near_constant, *_raw_*',
          'W, %, W/(req/s) 或 W/(items/batch)，bool','以水平中位数计算端点差、100×极差/中位数、OLS 及阈值。raw 保留所有运行。high 含最大需求一半及以上和最近下界。',
          '阈值需至少三点且跨度两倍。near_constant 指极差 < max(1 W, 中位数×1%)。')
    for key,item in [('family + scan_group_id','global_and_grouped_association'),('family + scope','within_between_association'),
                     ('family + scope + variant + omitted_group','repeat_session_sensitivity')]:
        entry(item,key,point,'n_runs, n_points, n_groups, n_sessions, n_distinct, *_min/max/mean_W, *_W_p10/p90/sd, pearson, spearman, slope_W_per_W, intercept_W, cpu_per_100/1000W',
              'counts, W, W/W, 原变量单位','带截距加权最小二乘。权重同样用于相关和秩中点。between 按组权重和，within 先按权重去均值。n_distinct 为需求水平数或组间的组数。n_points 为实际计算点。',
              'ALL 为族内总体。near_constant 任一侧跨度不足，only_endpoints_or_less 不足三点，no_repeated_cell 无重复，exploratory 仅三点。omitted_group 仅留组时非空。')
    entry('variance_decomposition','family + metric + component',point,'ss_W2, ss_total_W2, variance_W2, share_pct',
          'W²，%','平方和按组、组内水平、水平内种子、重复依次嵌套拆分。各项分别除以 N−1 及总平方和。','structural_zero_not_identified 无法独立拆分。')
    entry('condition_influence',cell,point,'omitted_runs, n_runs, GG, CC, GC, pearson, cpu_per_100W',
          'run IDs, counts, W², dimensionless, W','探索性留出一整同种子条件。GG、CC、GC 是余下条件中心化后的平方和与乘积和。','无重复的族不计算。近常量不报系数。')
    return pd.DataFrame(rows,columns=cols)


def report(x,data):
    g=data['global_and_grouped_association']
    r=data['demand_response_summary']
    wb=data['within_between_association']
    s=data['repeat_session_sensitivity']
    d=data['repeat_differences']
    q=data['queue_summary']
    v=data['variance_decomposition']
    rr=q[q.family=='rate'].set_index('dataset')
    ff=q[q.family=='finite']
    finite=x[x.family=='finite']
    influence_table=data['condition_influence']
    full=r[r.segment=='full']
    high=r[r.segment=='high']
    para=[]
    def put(*lines): para.extend(lines)
    def table(header,body):
        put('', '| '+' | '.join(header)+' |','|'+'---|'*len(header))
        for row in body: put('| '+' | '.join(str(z) for z in row)+' |')
        put('')
    def num(t,n=2):return f'{t:.{n}f}' if pd.notna(t) else '—'
    def span(z,n=2):return num(z.min(),n)+' 至 '+num(z.max(),n)
    def cnt(y):return f'{int(y.sum())}/{len(y)}'
    def link(n,t):return '['+t+'](../03_mean_power_association/'+n+'.csv)'
    def figlink(key,caption):return '['+caption+'](../figures/association/C_'+key+'.png)'
    overall=g[g.scan_group_id=='ALL'].set_index('family')
    def row(f,key):return wb[(wb.family==f)&(wb.scope==key)].iloc[0]
    put('# C　同一会话内，需求变化能解释多少 CPU 平均功率变化？','',
        f'以 NLR 312 v2 的 {len(x):,} 个共同覆盖合格主窗为样本，三个作业各有一台主机、一次会话。'
        f'按同组同需求取中位数，全段 {cnt(full.cpu_within_5pct)} 组的 CPU 代理相对极差不超过 5%，'
        f'收紧到 3% 后为 {cnt(full.cpu_within_3pct)} 组。高段分别为 {cnt(high.cpu_within_5pct)} 和 {cnt(high.cpu_within_3pct)} 组。'
        '有限请求和离线任务在整个已测区间就呈窄幅变化。固定时长任务随需求上升更明显，且混有运行顺序效应。','',
        f'有限请求的组内 CPU–GPU 相关为 {row("finite","within").pearson:.3f}，进一步控制需求和种子后为 '
        f'{row("finite","within_condition").pearson:.3f}。这与两项功率共同跟随负荷相容。离线同条件重复仍有少量关联，'
        '单次扫描的固定时长任务无法做同条件检验。是否提高留出预测精度需另看简化模型的同支持域结果。','',
        '## 1　可比性与请求语义','',
        '三族分开统计，均为 Llama-3.1-70B-Instruct。Kestrel 参考硬件为双 EPYC 9554、四卡 H100。'
        '主机名按代号报告。RAPL 顶层 0+1 的物理对应仍待验证，本文 CPU 均指该代理，子域不再相加。'
        'GPU 指同机四卡 NVML 和。两侧在共同有效区间按时间积分再除以该时长，主窗共同覆盖至少 95%。'
        '不具备匹配的待机锚点，无法计算相对 idle 的 ΔC、ΔG。也无同口径的 offload、训练或扩散对照。','',
        '组标识沿用查看功率前的[设计表](../01_data/design.csv)和[协议](../00_protocol/analysis_protocol.json)。'
        '所有组为 partially_matched。模型修订号、缓存、预热、后台占用和逐次物理拓扑仍有缺口。'+
        link('scan_group_manifest','组定义')+'、'+link('request_semantics_audit','全部尝试及缺失原因')+'与'+link('queue_summary','队列诊断')+'可逐项核查。')
    table(['族 / 主机','尝试 → 配对','组数','扫描','CPU 均值 ± 样本 SD (W)','GPU 均值 (W)','图'],[
          [f+' / '+overall.loc[f,'host_id'],f'{int(q[q.family==f].attempts.sum())} → {int(overall.loc[f,"n_runs"])}',
           int(overall.loc[f,'n_groups']),f'{overall.loc[f,"demand_min"]:g}–{overall.loc[f,"demand_max"]:g} {XUNIT[f]}',
           f'{overall.loc[f,"cpu_mean_W"]:.2f} ± {overall.loc[f,"cpu_W_sd"]:.2f}',num(overall.loc[f,'gpu_mean_W']),
           figlink('overview_'+f,'组内外对照')] for f in FAMILIES])
    put('**rate**　同一作业按数据集分组，TP=4、bfloat16、vLLM 0.11.0、burstiness=100000、seed=0，未设客户端最大并发。'
        'N=300×配置请求率，外层调用约 320 s，取起点后第 60–240 s。计划量、扫描顺序与速率同时增加。'
        '无逐请求记录和可信全程完成结果。'+
        '；'.join(f'{k} 有 {int(z.n_positive)}/{int(z.with_snapshots)} 次观察到等待，最小对应配置率 {z.min_positive_demand:g} req/s，最大等待数 {z.peak_waiting:g}' for k,z in rr.iterrows())+'。'
        '队列积压是服务端等待证据，无法单独定位 CPU 或 GPU 瓶颈。','',
        '**finite**　上述在线引擎和并行精度，按数据集、输出设置和种子分组。固定 1,000 请求，三次重复。'
        '取 vLLM 报告时刻向前减执行时长，时刻分辨率 1 s。耗时包含请求尾部，未分离纯供给和排空。'
        f'{int(ff.attempts.sum()-ff.n_completed_logs.sum())} 次无结果，保留在审计表。有效记录的全程完成率 '
        f'{span(finite.Q_completed)} req/s，完成数 {finite.completed.min():g}–{finite.completed.max():g}，平均首 token 延迟 '
        f'{span(finite.mean_ttft_ms)} ms。{int(ff.with_snapshots.sum())} 个有快照窗口中 {int(ff.n_positive.sum())} 个出现正等待。'
        '约 10 s 一次的快照会漏掉短暂排队。Q_completed、输入和输出 token/s 只描述整个客户端执行，均为事后量。','',
        '**offline**　按最大输出 token 数分组，批量与随机种子组合变化。重复沿用相同种子，输入分布和引擎细节待核。'
        '用日志中的执行起止，不从批量倒推外部请求率。','',
        '在线两族均无逐请求发送、接纳、超时、丢弃和窗口边缘积压的完整记录，无法核对到达减完成减丢弃与积压变化。'
        '配置率、客户端全程完成率、服务端快照速率各自保留，不能相互代填。','',
        '## 2　从全段到高段','',
        '每个水平保留所有运行，以功率中位数代表该水平。相邻差为后减前，相对差以前值为基。'
        '高段保留最大需求一半及以上，并纳入不超过该边界的最近一级。至少三水平且最大值达到最小值两倍才检验经验平坦度。'
        '相对极差为各水平中位数极差除以其中位数。表中原值范围同时纳入所有重复。斜率单位为 W/(req/s) 或 W/(items/batch)。')
    rows=[]
    for f in FAMILIES:
        for seg in ['full','high']:
            a=r[(r.family==f)&(r.segment==seg)]
            rows.append([f+' / '+seg,f'{a.demand_min.min():g}–{a.demand_max.max():g}',a.n_levels.min(),
                         span(a.cpu_range_pct),span(a.cpu_raw_range_pct),span(a.cpu_delta_W),span(a.cpu_slope_W_per_unit,4),
                         ' / '.join(str(int(a[f'cpu_within_{t}pct'].sum())) for t in [3,5,10])])
    table(['族 / 段','需求区间','水平数','CPU 相对极差 %','原值相对极差 %','末减首 W','CPU 斜率','≤3 / 5 / 10% 组数'],rows)
    outlier=x.loc[x.cpu_W.idxmax()]
    put(f'所有原始运行直接比较，≤3% 的组全段 {cnt(full.cpu_raw_within_3pct)}，高段 {cnt(high.cpu_raw_within_3pct)}。'
        f'{cnt((full.cpu_positive_steps>0)&(full.cpu_negative_steps>0))} 组同时有正、负相邻差。'
        'rate 两组的高段仍有上升，MLPerf 在 3% 下未达到平坦标准。finite 末级相对首级均为小幅正变化，'
        'offline 则在 GPU 有显著幅度变化时 CPU 端点几乎不变。'
        f'原值最高的 {outlier.run_id} 为 {outlier.cpu_W:.2f} W，已保留。'
        '阈值只描述观测幅度，不能把平坦度解释为 CPU 资源饱和或生产场景等效。','',
        link('level_summary','逐水平分布')+' · '+link('adjacent_differences','全部相邻差和斜率')+' · '+
        link('demand_response_summary','全段与高段阈值')+' · [逐运行主表](../03_mean_power_association/scan_points.parquet)','',
        '## 3　相同样本下的平均功率关联','',
        '组内分别减去本组 CPU 和 GPU 的算术均值。组间以本组有效运行数加权，另报组等权。'
        '同条件分析再固定需求和 seed，仅保留有重复的条件。带截距斜率为加权协方差除以 GPU 加权方差。'
        '原始和中心化后分别检验跨度，小于 max(1 W, 对应未中心化功率中位数的 1%) 时不报系数。'
        '两点仅比较端点，三点仅探索。每族均仅一会话。表中每 1,000 W 为斜率换算，已超出实测变化跨度，不能外推。')
    table(['族 / 口径','运行 / 组','GPU 跨度 W','CPU 跨度 W','Pearson','Spearman','W/W','每 100 W','每 1,000 W','状态'],[
          [a.family+' / '+a.scope,f'{a.n_runs}/{a.n_groups}',num(a.gpu_range_W),num(a.cpu_range_W),num(a.pearson,3),num(a.spearman,3),
           num(a.slope_W_per_W,5),num(a.cpu_per_100W,3),num(a.cpu_per_1000W,3),a.status] for a in wb.itertuples()])

    put('分组散点保留弯折和多值关系。rate 在高 GPU 功率端仍有 CPU 离散，finite 全程完成率还同时受执行时长和输出量影响。'
        '比值的分母直接含 GPU，不能把同比值的变化当作独立的 CPU 机理。组间样本不足或 CPU 跨度过小，均不据此推断跨组斜率。','',
        link('global_and_grouped_association','分布与各组系数')+' · '+link('within_between_association','组间与组内分解')+
        ' · [逐运行图索引](../figures/association/figure_index.csv)','',
        '## 4　重复、波动来源与不确定性','',
        '相同种子和需求视为一个重复条件。每个条件的运行数与配置数分开记录。平方和按组间、组内需求水平间、同水平种子间、同种子重复内依次分解。'
        '只有一个种子或无重复时对应分量不可辨识。rate 的需求项吸收了时间和重复误差。')
    rows=[]
    for f in FAMILIES:
        rep=d[(d.family==f)&(d.n_runs>1)]
        vv=v[(v.family==f)&(v.metric=='cpu_W')]
        vv=vv.share_pct.where(vv.support.eq('observed'))
        z=s[(s.family==f)&(s.scope=='within')]
        rows.append([f,len(rep),num(rep.cpu_W_range.median()),num(rep.cpu_W_range.max()),
                    ' / '.join(num(t,1) for t in vv),span(z[z.variant=='leave_one_group_out'].cpu_per_100W,3),
                    num(z[z.variant=='duration_weighted'].cpu_per_100W.iat[0],3),
                    num(z[z.variant=='level_median'].cpu_per_100W.iat[0],3)])
    table(['族','重复条件','重复极差中位 W','重复极差最大 W','CPU 平方和构成 %（按上述顺序）','留组斜率','时长加权','水平中位数'],rows)
    put('后三列单位均为每 100 W GPU 对应的 CPU 变化 W。会话等权在各族内与运行等权一致。离线水平中位数的功率跨度过小，'
        '不报告相关斜率。追加探索性核查时每次剔除一个完整重复条件，其他条件的中心化保持不变。'+
        '，'.join(f'{f} 的条件内 Pearson 为 {span(a.pearson,3)}' for f,a in influence_table.groupby('family'))+'。'
        '离线关联对个别重复条件敏感。单一会话内运行和扫描组共享主机与后台，均不视为独立会话，无法估计会话间差异。'
        '独立簇不足八个，不做自举区间。','',
        link('repeat_differences','同种子重复差')+' · '+link('variance_decomposition','嵌套平方和')+' · '+
        link('repeat_session_sensitivity','各权重、重复、留组结果')+' · '+link('condition_influence','逐条件影响')+' · '+
        link('field_dictionary','字段与公式')+' · [运行脚本](../scripts/association.py)','',
        '## 5　逐组图册','',
        '散点为真实运行均值，竖线为同水平最小到最大值，连线仅连接观测中位数。在线有限请求额外展示实际吞吐量和输入输出量。'
        '每组输入总量固定，无法估计组内输入总量效应。两通道编号没有逐机 socket 核验。')
    table(['扫描组','运行数','CPU 端点差 W','GPU 端点差 W','高段 CPU 极差 %','高段 GPU 极差 %'],[
          [figlink(a.scan_group_id,a.scan_group_id),a.n_runs,num(a.cpu_delta_W),num(a.gpu_delta_W),num(b.cpu_range_pct),num(b.gpu_range_pct)]
          for a,b in zip(full.sort_values('scan_group_id').itertuples(),high.sort_values('scan_group_id').itertuples(),strict=True)])
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'task_C_mean_power_association.md').write_text('\n'.join(para)+'\n',encoding='utf-8')


def main():
    assert read(P/'analysis_protocol.json')['seed']==20261214
    x,data=compute()
    data['condition_influence']=influence(x)
    data['field_dictionary']=dictionary(x,data)
    x.to_parquet(C/'scan_points.parquet',index=False)
    for k,t in data.items():
        csv(t,C/(k+'.csv'))
        print(k,len(t),flush=True)
    report(x,data)
    charts(x)


if __name__=='__main__':
    main()


