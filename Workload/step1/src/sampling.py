"""Seren resampling study. Read only the source jobs, experiment design and site inputs."""
from __future__ import annotations

from pathlib import Path
import json
import math
import os
import numpy as np
import pandas as pd


def _save(folder, name, df):
    folder.mkdir(parents=True, exist_ok=True)
    if not isinstance(df, pd.DataFrame):
        df = pd.DataFrame(df)
    df.to_csv(folder/(name+'.csv'), index=False, encoding='utf-8-sig', lineterminator='\n')


def _law(weights):
    w = np.asarray(weights, dtype=float)
    total = math.fsum(w)
    if w.ndim != 1 or (w < 0).any() or not np.isfinite(w).all() or not math.isfinite(total) or total <= 0:
        raise ValueError("hourly weights must be nonnegative, finite, and not all zero")
    p = w / total
    cdf = np.cumsum(p)
    return p, cdf/cdf[-1]


def _draw(keys, weights, slots, groups, nodesecs, *, n=None, target=None):
    """Equivalent to scalar choice with p, then two scalar integers per draw.
    Cache only the CDF, never advance a later draw ahead of the current one.
    """
    if (n is None) == (target is None) or np.any(nodesecs <= 0):
        raise ValueError('provide either a count or a positive node-second target')
    _, cdf = _law(weights)
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(keys)))
    data, cumulative = [], 0
    while (len(data)<n if n is not None else cumulative<target):
        h = int(cdf.searchsorted(rng.random(), side='right'))
        group = groups[slots[h]]
        i = group[rng.integers(0, len(group))]
        m = rng.integers(0, 60)
        data.append((h, i, m))
        cumulative += int(nodesecs[i])
    return np.asarray(data, dtype='int64').T


def _keep(previous, full, target):
    if not previous < target <= full:
        raise ValueError('prefix does not bracket target')
    return full-target < target-previous


def _corr(a,b):
    if np.ptp(a)==0 or np.ptp(b)==0:
        return np.nan
    return float(np.corrcoef(a,b)[0,1])


def _stats(hours, gpu, runtime):
    work = gpu*runtime
    bins = hours//168
    count = np.bincount(bins, minlength=23)
    card_s = np.zeros_like(count, dtype='int64')
    np.add.at(card_s, bins, work)
    tail = runtime >= 86400
    result = dict(total_gpu_h=work.sum()/3600, total_node_h=work.sum()/28800,
                  long_count_share=tail.mean(), long_gpu_h_share=work[tail].sum()/work.sum(),
                  gpu_runtime_corr=_corr(gpu,runtime), mean_cards=gpu.mean(),
                  large_gpu_h_share=work[gpu>=256].sum()/work.sum(),
                  p99_job_gpu_h=np.quantile(work,.99,method='linear')/3600,
                  max_job_gpu_h=work.max()/3600,
                  top1pct_share=np.sort(work)[-math.ceil(.01*len(work)):].sum()/work.sum(),
                  peak_hour_count=np.bincount(hours).max())
    for label,a in [('jobs',count),('gpu_h',card_s/3600)]:
        result.update({f'week_{label}_mean':a.mean(), f'week_{label}_sd':a.std(ddof=0),
                       f'week_{label}_cv':a.std(ddof=0)/a.mean(),f'week_{label}_peak':a.max(),
                       f'week_{label}_min':a.min(),f'week_{label}_lag1':_corr(a[:-1],a[1:])})
    return result,count,card_s



def _sample_path(out):
    return Path(out)/'results/training/sampling'


def _settings(bundle):
    b = Path(bundle)
    design = json.loads((b/'experiment.json').read_text(encoding='utf-8-sig'))
    site = json.loads((b/design['generator_inputs']['site_case']).read_text(encoding='utf-8-sig'))
    jobs = pd.read_csv(b/design['generator_inputs']['seren']).sort_values('library_index').reset_index(drop=True)
    return design, site, jobs


def generate(bundle: Path, out: Path):
    root = _sample_path(out)
    cfg, site, jobs = _settings(bundle)
    spec = cfg['training']
    equal = spec['equal_window_bootstrap']
    ts = pd.to_datetime(jobs.submit_time)
    job_slot = (24*ts.dt.weekday + ts.dt.hour).to_numpy(dtype='int64')
    count = np.bincount(job_slot,minlength=168)
    groups = [np.flatnonzero(job_slot==x) for x in range(168)]
    gpu = jobs.gpu_num.to_numpy(dtype='int64')
    host = jobs.node_num.to_numpy(dtype='int64')
    duration = (pd.to_datetime(jobs.end_time)-pd.to_datetime(jobs.start_time)).dt.total_seconds().to_numpy(dtype='int64')
    if not np.array_equal(duration,jobs.duration) or not np.array_equal(gpu,8*host):
        raise ValueError("source duration or scale changed")
    node_s = host*duration
    seed = site['training_seed']
    start = pd.Timestamp(spec['source_start'])
    n_weeks = (pd.Timestamp(spec['source_end_exclusive'])-start).days//7
    history = ((ts-start).dt.total_seconds()//3600).to_numpy(dtype='int64')
    slots = np.arange(168*n_weeks)%168
    repetitions, n = equal['repetitions'], equal['records_per_trial']
    ref, wc, ws = _stats(history,gpu,duration)
    data, weeks, spans, traces = [], [], [], []
    def weekly(i,typ,c,s):
        for w,(nc,sc) in enumerate(zip(c,s)):
            weeks.append(dict(trial=i,mode=typ,week=w+1,week_start=(start+pd.Timedelta(weeks=w)).date(),
                              jobs=nc,gpu_s=sc,gpu_h=sc/3600))
    weekly(-1,'history',wc,ws)
    libkey=jobs.library_index.to_numpy()
    for i in range(repetitions):
        h,j,m = _draw([seed,201,i],count[slots],slots,groups,node_s,n=n)
        bucket = slots[h]
        donor = np.arange(n)
        rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed,202,i])))
        for v in range(168):
            ids = np.flatnonzero(bucket==v)
            donor[ids] = rng.permutation(ids)
        orig = duration[j]
        shuffled = orig[donor]
        a,c,s = _stats(h,gpu[j],orig)
        b,d,z = _stats(h,gpu[j],shuffled)
        weekly(i,'whole',c,s)
        weekly(i,'shuffle',d,z)
        diff = {key:b[key]-a[key] for key in a}
        data.append(dict(trial=i,changed_count=int((orig!=shuffled).sum()),changed_share=(orig!=shuffled).mean(),
                         donor_changed_share=(donor!=np.arange(n)).mean(),
                         **{'whole_'+k:v for k,v in a.items()},**{'shuffle_'+k:v for k,v in b.items()},
                         **{'delta_'+k:v for k,v in diff.items()}))
        spans.append(np.bincount(bucket,minlength=168))
        idx = np.argsort(h*60+m,kind='stable')
        traces.append(pd.DataFrame(dict(trial=i,draw_no=idx+1,submit_h=h[idx],minute=m[idx],
                        library_index=libkey[j[idx]],gpu_num=gpu[j[idx]],runtime_s=orig[idx],
                        donor_draw_no=donor[idx]+1,shuffled_runtime_s=shuffled[idx])))
    trials=pd.DataFrame(data)
    _save(root,'bootstrap_trials',trials)
    _save(root,'bootstrap_weeks',weeks)
    # Keep this ledger deterministic and directly readable by pandas, with no archive timestamp.
    _save(root,'bootstrap_trace',pd.concat(traces,ignore_index=True))
    summaries=[]
    for key,val in ref.items():
        row={'metric':key,'history':val}
        for mode in ['whole','shuffle','delta']:
            x=trials[mode+'_'+key].to_numpy()
            row.update({mode+'_'+q:v for q,v in zip(['p05','p50','p95'],np.quantile(x,[.05,.5,.95],method='linear'))})
        summaries.append(row)
    _save(root,'bootstrap_comparison',summaries)
    spans=np.asarray(spans)
    _save(root,'bootstrap_slots',pd.DataFrame(dict(slot=np.arange(168),weekday=np.arange(168)//24,hour=np.arange(168)%24,
               history=count,mean=spans.mean(axis=0),p05=np.quantile(spans,.05,axis=0),p50=np.median(spans,axis=0),p95=np.quantile(spans,.95,axis=0))))
    anchor=pd.Timestamp(f"{site['year']}-01-01T00:00:00+08:00")
    n_hours=cfg['calendar']['hours']
    hh=pd.date_range(anchor,periods=n_hours,freq='h')
    slots=(hh.weekday*24+hh.hour).to_numpy(dtype='int64')
    factor=np.asarray(site['training_month_factors'])
    sensitivity=factor.copy().astype(float)
    sensitivity[0]=spec['calendar_sensitivity_january_multiplier']
    freq=count[slots]
    w=freq*factor[hh.month-1]
    sw=freq*sensitivity[hh.month-1]
    prob,_=_law(w)
    sp,_=_law(sw)
    hours=pd.DataFrame(dict(h=np.arange(n_hours),target_hour=hh,month=hh.month,slot=slots,history_count=freq,
                            weight=w,probability=prob,jan_weight=sw,jan_probability=sp))
    _save(root,'calendar_months',hours.groupby('month',as_index=False).agg(hours=('h','size'),weight=('weight','sum'),
          probability=('probability','sum'),jan_weight=('jan_weight','sum'),jan_probability=('jan_probability','sum')))
    unit=json.loads((Path(bundle)/'inputs/reference_case.json').read_text(encoding='utf-8-sig'))['nodes_per_SU']
    su=math.floor(site['it_capacity_mw']*1000/(unit*site['node_capacity_kw']+site['public_it_run_kva']*site['public_it_power_factor']))
    hosts=round(su*unit*site['training_share'])
    target=round(hosts*n_hours*3600*site['training_demand_fraction'])
    decisions=[]
    for key,offset in zip(spec['period_keys'],spec['period_offsets_h'],strict=True):
        h,j,m=_draw([seed,key],w,slots,groups,node_s,target=target)
        full=int(node_s[j].sum())
        previous=full-int(node_s[j[-1]])
        keep_last=_keep(previous,full,target)
        kept=len(h)-int(not keep_last)
        source=jobs.iloc[j].reset_index(drop=True)
        trace=pd.DataFrame(dict(period_key=key,offset_h=offset,draw_no=np.arange(1,len(h)+1),
            generated_id=[f'T{key}-{k+1:06d}' for k in range(len(h))],
            h=h,minute=m,slot=slots[h],relative_hour=h+offset,
            submit_time=anchor+pd.to_timedelta((h+offset)*60+m,unit='min'),
            library_index=source.library_index,source_csv_line=source.original_csv_line,
            source_job_id=source.job_id,state=source.state,node_num=host[j],gpu_num=gpu[j],
            runtime_s=duration[j],node_s=node_s[j],gpu_s=gpu[j]*duration[j],
            retained=np.arange(len(h))<kept))
        final=trace.loc[trace.retained].sort_values(['submit_time','draw_no'],kind='stable')
        _save(root,f'submissions_{key}',final)
        if not keep_last:
            _save(root,f'rejected_{key}',trace.tail(1))
        else:
            _save(root,f'rejected_{key}',trace.iloc[:0])
        hours[f'jobs_{key}']=np.bincount(h[:kept],minlength=n_hours)
        total=int(final.node_s.sum())
        decisions.append(dict(period_key=key,offset_h=offset,hosts=hosts,target_node_s=target,target_node_h=target/3600,
                     draws=len(h),retained=kept,last_library_index=libkey[j[-1]],last_node_s=node_s[j[-1]],
                     keep_last=keep_last,before_node_s=previous,after_node_s=full,
                     before_error_h=(previous-target)/3600,after_error_h=(full-target)/3600,
                     total_node_s=total,total_node_h=total/3600,total_gpu_s=int(final.gpu_s.sum()),
                     total_gpu_h=final.gpu_s.sum()/3600,deviation_h=(total-target)/3600,
                     submitted_share=total/(3600*hosts*n_hours),first_submit=final.submit_time.iloc[0],
                     last_submit=final.submit_time.iloc[-1],unique_library_rows=final.library_index.nunique()))
    _save(root,'calendar_hours',hours)
    _save(root,'period_decisions',decisions)


def validate(bundle: Path, out: Path):
    """Read saved ledgers independently. Do not use the generation routine to compute expected values."""
    root=_sample_path(out)
    cfg,site,source=_settings(bundle)
    spec=cfg['training']
    checks=[]
    def check(name,condition,unit='row',where=None):
        ok=np.asarray(condition,dtype=bool).reshape(-1)
        bad=np.flatnonzero(~ok)
        checks.append(dict(check=name,expected=0,actual=len(bad),unit=unit,abs_error=len(bad),
                           tolerance=0,status='PASS' if not len(bad) else 'FAIL',
                           first_difference='' if not len(bad) else (where if where is not None else int(bad[0])+1),
                           examined=len(ok)))
    def read(name):
        return pd.read_csv(root/(name+'.csv'),float_precision='round_trip')
    hours=read('calendar_hours')
    probs=read('calendar_months')
    lookup=source.set_index('library_index')
    cnt=source.groupby([source.source_weekday*24+source.source_hour]).size().reindex(range(168),fill_value=0)
    ts=pd.to_datetime(hours.target_hour)
    start=pd.Timestamp(str(cfg['calendar']['year'])+'-01-01T00:00:00+08:00')
    check('calendar_sequence', np.array_equal(ts,pd.date_range(start,periods=cfg['calendar']['hours'],freq='h')))
    check('target_slot', hours.slot==ts.dt.dayofweek*24+ts.dt.hour)
    check('history_counts', hours.history_count==cnt.to_numpy()[hours.slot])
    for prefix in ['', 'jan_']:
        f=list(site['training_month_factors'])
        if prefix: f[0]=spec['calendar_sensitivity_january_multiplier']
        ww=hours.history_count.to_numpy()*np.asarray(f)[ts.dt.month-1]
        check(prefix+'weights', ww==hours[prefix+'weight'])
        check(prefix+'probability', np.abs(hours[prefix+'probability']-ww/ww.sum())<1e-14)
        check(prefix+'sum_months', abs(math.fsum(probs[prefix+'probability'])-1)<1e-12)
        check(prefix+'within_month_slot',hours.groupby(['month','slot'])[prefix+'probability'].nunique()==1)
        check(prefix+'group_monthly',np.abs(probs[prefix+'probability'].to_numpy()-np.bincount(ts.dt.month,weights=ww)[1:]/ww.sum())<1e-12)
    for invalid,tag in [([0,0],'zero'),([1,-1],'negative'),([np.inf,1],'infinite'),([1,np.nan],'nan')]:
        try:
            _law(invalid)
            rejected=False
        except ValueError:
            rejected=True
        check('reject_'+tag,rejected,'case')
    check('choose_prefix', (not _keep(9,11,10)) and _keep(7,12,10) and not _keep(9,14,10) and _keep(8,10,10),'case')
    demo_weights=np.asarray([2,0,5,7,0,2])
    demo_slots=np.asarray([0,1,2,3,1,0])
    pools=[np.asarray(x,dtype='int64') for x in [[0,1],[],[2,3],[4]]]
    def demo(k):
        return _draw([2026,201,k],demo_weights,demo_slots,pools,np.arange(1,6),n=200)
    x,y,z=demo(0),demo(0),demo(1)
    check('same_seed_draws',x.T==y.T,'field')
    check('changed_seed_valid_draws', not np.array_equal(x,z) and all(
        demo_weights[h]>0 and j in pools[demo_slots[h]] and 0<=m<60 for h,j,m in z.T),'case')
    g=np.random.default_rng([2026,201,0])
    sample=[]
    for _ in range(200):
        h=g.choice(len(demo_weights),p=demo_weights/demo_weights.sum())
        sample.append((h,g.choice(pools[demo_slots[h]]),g.integers(0,60)))
    check('scalar_choice_order',x.T==np.asarray(sample),'field')
    def links(trace, name):
        src=lookup.loc[trace.library_index].reset_index()
        check(name+'_cards',trace.gpu_num==src.gpu_num)
        check(name+'_duration',trace.runtime_s==src.duration)
        check(name+'_source_slot',trace.slot==src.source_weekday*24+src.source_hour)
        check(name+'_minute',trace.minute.between(0,59))
        return src
    def verify_order(d,h):
        # Within a trial, equal timestamps are broken by the one-based draw number.
        serial=(d[h]*60+d.minute).to_numpy()
        return (np.diff(serial)>0)|((np.diff(serial)==0)&(np.diff(d.draw_no)>0))
    periods=read('period_decisions').set_index('period_key')
    for k,off in zip(spec['period_keys'],spec['period_offsets_h'],strict=True):
        item=periods.loc[k]
        name='annual_'+str(k)
        d=read('submissions_'+str(k))
        r=read('rejected_'+str(k))
        check(name+'_order',verify_order(d,'h'))
        check(name+'_count',len(d)==item.retained and len(r)<=1 and len(d)+len(r)==item.draws and (len(r)==0)==bool(item.keep_last))
        check(name+'_calendar_hour_counts',np.bincount(d.h,minlength=len(hours))==hours['jobs_'+str(k)])
        if len(r):
            check(name+'_last_removed',r.draw_no.iloc[0]==item.draws and not r.retained.iloc[0])
            d=pd.concat([d,r],ignore_index=True)
        d=d.sort_values('draw_no').reset_index(drop=True)
        src=links(d,name)
        check(name+'_ids',d.generated_id.is_unique and np.array_equal(d.draw_no,np.arange(1,len(d)+1)))
        check(name+'_source_id',(d.source_job_id==src.job_id)&(d.source_csv_line==src.original_csv_line)&(d.state==src.state))
        check(name+'_card_s',(d.node_num==src.node_num)&(d.node_s==src.duration*src.node_num)&(d.gpu_s==src.gpu_time))
        check(name+'_target_slot',d.slot==hours.slot.to_numpy()[d.h])
        check(name+'_eligible',hours.weight.to_numpy()[d.h]>0)
        check(name+'_offset',(d.offset_h==off)&(d.relative_hour==off+d.h))
        check(name+'_timestamp',pd.to_datetime(d.submit_time)==start+pd.to_timedelta((off+d.h)*60+d.minute,unit='min'))
        budget=round(item.hosts*len(hours)*site['training_demand_fraction']*3600)
        before,total=int(d.node_s.iloc[:-1].sum()),int(d.node_s.sum())
        expected=before if budget-before<=total-budget else total
        check(name+'_nearest_prefix',before<budget<=total and before==item.before_node_s and total==item.after_node_s
              and expected==item.total_node_s==d.loc[d.retained,'node_s'].sum() and budget==item.target_node_s
              and item.total_gpu_s==d.loc[d.retained,'gpu_s'].sum())
    b=read('bootstrap_trace')
    trials=read('bootstrap_trials')
    num=spec['equal_window_bootstrap']['records_per_trial']
    check('trials_count',len(trials)==spec['equal_window_bootstrap']['repetitions'] and len(b)==len(trials)*num)
    check('trial_shape',np.array_equal(b.trial,np.repeat(np.arange(len(trials)),num)))
    check('history_bounds', b.submit_h.between(0, (pd.Timestamp(spec['source_end_exclusive'])-pd.Timestamp(spec['source_start'])).days*24-1))
    b['slot']=b.submit_h%168
    links(b,'bootstrap')
    check('bootstrap_weight',cnt.to_numpy()[b.slot]>0)
    check('bootstrap_time_order',verify_order(b,'submit_h')|(np.diff(b.trial)>0))
    ordered=b.sort_values(['trial','draw_no']).reset_index(drop=True)
    check('bootstrap_id',ordered.draw_no==np.tile(np.arange(1,num+1),len(trials)))
    donor=(ordered.trial*num+ordered.donor_draw_no-1).to_numpy()
    check('donor_bijection',np.sort(donor)==np.arange(len(b)))
    check('donor_slot',(ordered.slot.to_numpy()[donor]==ordered.slot)&(ordered.trial.to_numpy()[donor]==ordered.trial))
    check('donor_duration',ordered.runtime_s.to_numpy()[donor]==ordered.shuffled_runtime_s)
    check('changed_count',trials.changed_count==(b.runtime_s!=b.shuffled_runtime_s).groupby(b.trial).sum())
    weeks=read('bootstrap_weeks')
    for mode,field in [('whole','runtime_s'),('shuffle','shuffled_runtime_s')]:
        work=b.gpu_num*b[field]
        check(mode+'_total',np.abs(work.groupby(b.trial).sum()/3600-trials[mode+'_total_gpu_h'])<1e-8)
        ser=work.groupby([b.trial,b.submit_h//168+1]).sum()
        tab=weeks.loc[weeks['mode']==mode].set_index(['trial','week'])
        check(mode+'_weekly',tab.gpu_s==ser.reindex(tab.index,fill_value=0))
        check(mode+'_weekly_counts',tab.jobs==b.groupby([b.trial,b.submit_h//168+1]).size().reindex(tab.index,fill_value=0))
    # Reproduce PCG64 draws using integer cumulative weights and Python binary search.
    import bisect
    stacks=[[] for _ in range(168)]
    for row in source.itertuples():
        stacks[24*row.source_weekday+row.source_hour].append(row.library_index)
    def replay(tag,d,keys,slot_vec,weights,h):
        g=np.random.default_rng(np.random.SeedSequence(keys))
        boundaries=np.cumsum(weights).tolist()
        ok=np.empty(len(d),dtype=bool)
        for pos,(hour,idx,minute) in enumerate(zip(d[h],d.library_index,d.minute)):
            draw=bisect.bisect_right(boundaries,g.random()*boundaries[-1])
            available=stacks[slot_vec[draw]]
            picked=available[g.integers(len(available))]
            mm=g.integers(60)
            ok[pos]=(hour==draw and idx==picked and minute==mm)
        check(tag+'_random_replay',ok,'draw')
    for key in spec['period_keys']:
        a=read('submissions_'+str(key))
        r=read('rejected_'+str(key))
        if len(r): a=pd.concat([a,r],ignore_index=True)
        replay('annual_'+str(key),a.sort_values('draw_no'),[site['training_seed'],key],hours.slot.tolist(),hours.weight,'h')
    for trial in [0,len(trials)-1]:
        slot_vec=(np.arange(len(weeks[weeks['mode']=='history'])*168)%168).tolist()
        replay('equal_'+str(trial),ordered.loc[ordered.trial==trial],[site['training_seed'],201,trial],
               slot_vec,cnt.to_numpy()[slot_vec],'submit_h')
    _save(Path(out)/'audit','sampling_checks',checks)
    failed=[r['check'] for r in checks if r['status']=='FAIL']
    if failed:
        raise AssertionError('sampling checks failed: '+str(failed))


def render(bundle: Path, out: Path):
    from PIL import Image, ImageDraw, ImageFont
    root=_sample_path(out)
    figs=Path(out)/'figures/sampling'
    figs.mkdir(parents=True,exist_ok=True)
    reports=Path(out)/'reports'
    reports.mkdir(parents=True,exist_ok=True)
    read=lambda name:pd.read_csv(root/(name+'.csv'),float_precision='round_trip')
    table=read('bootstrap_comparison').set_index('metric')
    week=read('bootstrap_weeks')
    trials=read('bootstrap_trials')
    runs=read('period_decisions')
    slots=read('bootstrap_slots')
    jan=read('calendar_months').iloc[0]
    calendar=read('calendar_hours')
    wed=calendar[(calendar.month==1)&(calendar.slot==48)].head(2)
    first=wed.iloc[0]
    hist=week[week['mode']=='history'].reset_index(drop=True)
    sim=week[week['mode']=='whole']
    ink='#142f42'
    blue='#006e79'
    rust='#b64b26'
    grey='#5a707e'
    fpath=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    def font(sz,bold=False):
        for p in [fpath/('msyhbd.ttc' if bold else 'msyh.ttc'),Path('/System/Library/Fonts/PingFang.ttc'),
                  Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')]:
            if p.is_file():
                return ImageFont.truetype(str(p),sz)
        raise OSError('A Chinese font is required for rendering')
    image=Image.new('RGB',(1740,1120),'white')
    pen=ImageDraw.Draw(image)
    def label(x,y,s,size=24,color=ink,bold=False,anchor='lm'):
        pen.text((x,y),str(s),font=font(size,bold),fill=color,anchor=anchor)
    label(62,62,'按时段独立抽取作业后，周际波动明显收窄',42,ink,True)
    label(64,120,'Seren  |  2023 年 3 月 6 日至 8 月 13 日  |  每次等长回抽 3,775 条，共 100 次',25,grey)
    label(64,182,'历史实值',25,rust,True)
    label(265,182,'回抽中位数',25,blue,True)
    pen.rectangle((488,167,547,196),fill='#c5e8e7')
    label(564,182,'按周统计的回抽 P5 至 P95',25,grey)
    plot=hist[['week','week_start']].copy()
    for field,unit,title,top in [('jobs',1,'每周提交作业数（条）',247),('gpu_h',10000,'每周提交卡时（万卡时）',663)]:
        qs=sim.groupby('week')[field].quantile([.05,.5,.95]).unstack().to_numpy()/unit
        obs=hist[field].to_numpy()/unit
        plot[field+'_history']=obs*unit
        for j,k in enumerate(['p05','p50','p95']): plot[field+'_'+k]=qs[:,j]*unit
        cap=max(max(obs),qs.max())*1.02
        step=10**math.floor(math.log10(cap/4))
        scale=math.ceil(cap/(4*step))*step
        ceiling=scale*4
        label(66,top,title,27,ink,True)
        X=lambda i:161+int(i*1506/(len(obs)-1))
        Y=lambda v:int(top+329-273*v/ceiling)
        for t in range(5):
            y=Y(t*scale)
            pen.line((X(0),y,X(len(obs)-1),y),fill='#dbe5e9',width=2)
            label(137,y,f'{t*scale:g}',21,grey,anchor='rm')
        indices=list(range(len(obs)))
        pen.polygon([(X(i),Y(qs[i,2])) for i in indices]+[(X(i),Y(qs[i,0])) for i in reversed(indices)],fill='#c5e8e7')
        for vals,color in [(qs[:,1],blue),(obs,rust)]:
            pen.line([(X(i),Y(vals[i])) for i in indices],fill=color,width=4,joint='curve')
            for i in indices:
                x,y=X(i),Y(vals[i])
                pen.ellipse((x-5,y-5,x+5,y+5),fill=color)
        for i in indices[::2]:
            label(X(i),top+360,hist.week_start.iat[i][5:].replace('-','/'),20,grey,anchor='mm')
    label(65,1081,'横轴为周一起始日。按提交周归入整项运行卡时，跨周不拆分。阴影描述同源模拟分布，不表示预测区间。',23,grey)
    image.save(figs/'weekly.png')
    _save(figs,'weekly',plot)
    def interval(key,mode,fmt=',.3f',scale=1):
        return ' / '.join(format(table.loc[key,mode+'_'+x]*scale,fmt) for x in ('p05','p50','p95'))
    a=table.loc['week_jobs_cv']
    c=table.loc['week_gpu_h_cv']
    changed=trials.changed_share.quantile([.05,.5,.95])
    f=runs[runs.offset_h==0].iloc[0]
    job=read(f'submissions_{int(f.period_key)}').iloc[0]
    chk=' / '.join(f'{v:.2%}' for v in changed)
    perc=' / '.join(f'{int(v)}' for v in wed['jobs_'+str(int(f.period_key))])
    rows=[]
    for key,title,fmt,scale in [
        ('week_jobs_sd','周提交数标准差（条）',',.2f',1),('week_jobs_cv','周提交数变异系数','.3f',1),
        ('week_jobs_peak','单周最高提交数（条）',',.2f',1),('peak_hour_count','单小时最高提交数（条）',',.2f',1),
        ('week_jobs_lag1','相邻周提交数相关系数','.3f',1),('week_gpu_h_cv','周卡时变异系数','.3f',1),
        ('week_gpu_h_peak','单周最高卡时（万）',',.2f',.0001),('week_gpu_h_lag1','相邻周卡时相关系数','.3f',1),
        ('total_gpu_h','总卡时（万）',',.2f',.0001),('mean_cards','平均卡数（张）',',.2f',1),
        ('gpu_runtime_corr','卡数与运行秒数相关系数','.4f',1),('long_count_share','至少 24 小时作业数占比','.2%',1),
        ('long_gpu_h_share','至少 24 小时作业的卡时占比','.2%',1),
        ('large_gpu_h_share','至少 256 卡作业的卡时占比','.2%',1),('p99_job_gpu_h','单项卡时 P99',',.0f',1),
        ('max_job_gpu_h','单项最大卡时',',.0f',1),('top1pct_share','卡时前 1% 作业的卡时占比','.2%',1)]:
        rows.append('|'+title+'|'+format(table.loc[key,'history']*scale,fmt)+'|'+interval(key,'whole',fmt,scale)+'|'+interval(key,'shuffle',fmt,scale)+'|')
    budgetrows=[]
    for v in runs.itertuples():
        budgetrows.append(f"|{v.period_key}|{v.offset_h:,}|{v.draws:,}|{v.before_error_h:+,.4f}|{v.after_error_h:+,.4f}|{'保留' if v.keep_last else '移除'}|{v.retained:,}|{v.total_node_h:,.4f}|{v.submitted_share:.6%}|")
    report=f"""# 训练业务的抽样保真度与年度提交量

**整条抽样保留了每项作业的规模、时长与终止状态，独立抽取提交小时却削弱了集中到达。** 历史 23 周的周提交数变异系数为 {a.history:.3f}，100 批回抽的中位数仅 {a.whole_p50:.3f}。历史周卡时变异系数为 {c.history:.3f}，也高于回抽的 P95（{c.whole_p95:.3f}）。建议用本方法构建年度工作量基线，另按完整源周分块抽样，比较峰值和后续排队风险。现有 23 周不足以识别全年季节规律。

![历史与回抽周际差异](../figures/sampling/weekly.png)

## 一　从目标小时抽到一条原始作业

按源提交时间重建周一至周日共 168 格。目标小时权重为对应格历史条数乘当月系数。对每次抽取，用 PCG64 的一个均匀随机数在累计概率中定位目标小时，再从相应格按 library_index 升序等概率有放回选一行，最后在 0～59 中等概率抽分钟，秒置零。保留抽取次序，再按提交时间与抽取序号排序。历史等待不进入新时间线。没有提交的源格在本方案下不会产生新提交，已经运行的作业仍可能跨过这些时段。

例如 2025 年 1 月 1 日与 8 日均为星期三。两个零时权重都为 {first.weight:g}，年度权重和为 {calendar.weight.sum():,.0f}，每次抽中概率同为 {first.probability:.12f}，本次实际提交数依次为 {perc} 条。相等的单次机会并不保证重复抽取的次数相等，且停止点还受累计台时影响。将 1 月系数改为 0.5 后，两小时权重均为 {first.jan_weight:g}，各自概率为 {first.jan_probability:.12f}。1 月概率从 {jan.probability:.6%} 降到 {jan.jan_probability:.6%}。分母也随之下降，其他月份相对份额上升，两种方案各月概率和分别为 {math.fsum(calendar.probability):.12f}、{math.fsum(calendar.jan_probability):.12f}。详见 [按月权重](../results/training/sampling/calendar_months.csv) 与 [逐时明细](../results/training/sampling/calendar_hours.csv)。

目标年排序后首条 {job.generated_id} 在 {job.submit_time} 提交，源库索引 {job.library_index}、原行号 {job.source_csv_line}、源作业号 {job.source_job_id}，{job.node_num} 台、{job.gpu_num} 卡、{job.runtime_s:,} 秒、{job.state}。对应 {job.gpu_s:,} 卡秒，来源状态仅用于追溯。实际执行的开始、结束、模板及卡位均留待排程。

## 二　等长度回抽和同一时段内打乱

历史取北京时间 2023 年 3 月 6 日零时至 8 月 14 日零时，左闭右开。每批 3,775 条，按整条记录抽回原 23 周日历。回抽种子为 SeedSequence([2026,201,i])，打乱为 [2026,202,i]，i 取 0～99。每批在星期、小时均相同的全部抽中行之间置换时长，保留卡数、时刻与时段内时长分布。对照中的新组合仅用于诊断。

|指标|历史|整条抽样 P5 / P50 / P95|时长打乱 P5 / P50 / P95|
|---|---:|---:|---:|
{chr(10).join(rows)}

周标准差按 23 周总体计算，变异系数取总体标准差除以均值。相关系数用 Pearson，相邻周为前 22 周和后 22 周逐对计算。总卡时为各作业卡数乘原运行秒数求和后除以 3,600，按提交周计入整项。前 1% 的作业数向上取整。分位数采用线性插值，次数分位可以含小数。表中区间描述同源模拟分布，不能据此评价未来预测精度。

- 对 168 个时段，历史频次与 100 批平均频次的平均绝对差为 {(slots['mean']-slots.history).abs().mean():.3f} 条，最大绝对差为 {(slots['mean']-slots.history).abs().max():.3f} 条。相同时段的概率可重现，具体周内连续到达和跨周相关仍会丢失。
- 以时长秒数实际改变为准，打乱比例的 P5、P50、P95 为 {chk}。单批打乱后减打乱前的总卡时差依次为 {interval('total_gpu_h','delta',',.0f')}。前 1% 作业的卡时份额差依次为 {interval('top1pct_share','delta','+.2f',100)} 个百分点。跨批的总量差可正可负，没有稳定单向增益。
- 时长边际分布完全相同，卡数与时长的简单线性相关也较弱，但将长作业分配到不同卡数会改变尾部。模拟单项最大卡时的中位数从 {table.loc['max_job_gpu_h','whole_p50']:,.0f} 变为 {table.loc['max_job_gpu_h','shuffle_p50']:,.0f}。因此保留同一记录的资源和时长组合，不据此推断扩卡加速比。

数据见 [汇总分位数](../results/training/sampling/bootstrap_comparison.csv)、[逐批对照](../results/training/sampling/bootstrap_trials.csv)、[逐周表](../results/training/sampling/bootstrap_weeks.csv)、[168 格](../results/training/sampling/bootstrap_slots.csv) 和 [图源](../figures/sampling/weekly.csv)。[抽样明细](../results/training/sampling/bootstrap_trace.csv) 的 trial 与 draw_no 联合作唯一编号，submit_h 从历史窗口起点按小时计，library_index 追溯原行，donor_draw_no 为该批置换时长的来源抽取序号。

## 三　完整作业取舍与两段前史

目标为 {f.hosts} 台 × {len(calendar):,} 小时 × 80% ＝ {f.target_node_h:,.0f} 台时。各段沿用 2025 年的权重，以 SeedSequence([2026,k]) 独立抽取。按抽取顺序累加整项台秒，首次达到目标后只比较保留或去掉末项的绝对误差，等距取较短前缀。表内两侧偏差均为候选提交量减目标量。

|k|平移小时|抽取条数|去末项偏差（台时）|含末项偏差（台时）|末项|提交条数|提交台时|占容量|
|---|---:|---:|---:|---:|---|---:|---:|---:|
{chr(10).join(budgetrows)}

平移严格按连续 8,760 小时周期进行，最早一段从 2023 年 1 月 2 日零时开始，第二段从 2024 年 1 月 2 日零时开始。跨过闰年后平移日期的星期可能改变，追溯源格时要看平移前的 2025 年目标小时。长作业不截短。目标年提交 {f.total_gpu_h:,.2f} 卡时，保留完整作业使提交量偏离目标 {f.deviation_h:+,.4f} 台时。未对这些作业分配物理资源，也未以提交量代替当年执行量。网站原始随机数使用顺序、逐作业清单和年初队列均缺失，本组为独立模拟，不主张逐项重现网站。

[三段取舍](../results/training/sampling/period_decisions.csv) 中 before_node_s、after_node_s 记录两侧整秒预算。相邻目录 submissions_98、99、100 三表按时间排序，rejected_同编号 表只记录因取舍剔除的末项。每个 generated_id 含独立周期编号和抽取序号，h 为平移前日历小时，relative_hour 为相对目标年起点的小时。全量来源和独立随机流复核见 [抽样验收](../audit/sampling_checks.csv)。
"""
    (reports/'sampling.md').write_text(report,encoding='utf-8')



