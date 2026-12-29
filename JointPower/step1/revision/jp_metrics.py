"""Energy and duration ledgers. Unknown durations never disappear from the denominator."""
from math import fsum
from collections import defaultdict
from datetime import timedelta
from jp_io import date,require,span
METHODS='direct reference low_proxy zero_proxy gap_interpolation high_interpolation missing'.split()
PARTS='infer_gpu infer_cpu infer_residual train_gpu train_cp train_rp nonrun_gpu idle server shared it cooling other_aux supply_loss center'.split()
def complete(values):
    nums=list(values)
    return None if None in nums else fsum(nums)
def coverage(traces):
    rows=[]
    for g in sorted({r['group_id'] for r in traces})+['__all__']:
        hits=[r for r in traces if g=='__all__' or r['group_id']==g]
        full=sum(r['duration_s']*r['instances'] for r in hits)
        energy=fsum(r['group_gpu_kWh'] for r in hits if r['group_gpu_kWh'] is not None)
        for mode in METHODS:
            sub=[r for r in hits if r['planning_method']==mode]
            sec=sum(r['duration_s'] for r in sub)
            run=sum(r['duration_s']*r['instances'] for r in sub)
            e=complete(r['group_gpu_kWh'] for r in sub)
            rows.append(dict(group_id=g,planning_method=mode,rows=len(sub),seconds=sec,instance_s=run,gpu_kWh=e,
                        time_share=run/full if full else None,gpu_energy_share=e/energy if energy and e is not None else None,
                        time_basis='instance_s' if g=='__all__' else 'deployed_s',known_gpu_kWh_denominator=energy))
    return rows
def ledger(rows):
    out={}
    total=sum(r['duration_s'] for r in rows)
    for k in PARTS:
        valid=0;terms=[]
        for r in rows:
            t=r['duration_s'];v=r[k+'_kW']
            if v is not None:
                valid+=t;terms.append(v*t/3600)
            elif k in ('cooling','supply_loss','center') and r.get(k+'_valid_s',0):
                n=r[k+'_valid_s']
                require(0<n<=t and r['known_'+k+'_kWh'] is not None,'invalid prefix',k)
                valid+=n;terms.append(r['known_'+k+'_kWh'])
        known=fsum(terms) if valid else None
        e=known if valid==total and all(r[k+'_kW'] is not None for r in rows) else None
        out[k]=dict(valid_s=valid,missing_s=total-valid,known_kWh=known,kWh=e,kW=e*3600/total if e is not None else None)
    return out
def aggregate(m,segments,step):
    buckets=defaultdict(list)
    for r in segments:
        t=date(r['start']);b=t.replace(minute=(t.minute//15*15 if step==900 else 0),second=0)
        buckets[b].append(r)
    rows=[]
    for b,sub in sorted(buckets.items()):
        dt=sum(r['duration_s'] for r in sub)
        require(dt<=step and (step!=900 or dt==900),'natural window mismatch',b)
        stats=ledger(sub)
        rec=dict(scenario_id=m['scenario_id'],site_id=m['site_id'],start=sub[0]['start'],duration_s=dt,
                 bucket_start=b.isoformat(),full_bucket=step==dt,active_train_host_s=sum(r['active_train_host_s'] for r in sub),
                 active_train_gpu_s=sum(r['active_train_gpu_s'] for r in sub))
        for k,p in stats.items():
            for unit in ('kW','kWh','valid_s','missing_s'):rec[k+'_'+unit]=p[unit]
            rec['known_'+k+'_kWh']=p['known_kWh']
        for k in ('T_start_C','Q_prev_start_kWth'):rec[k]=sub[0][k]
        for k in ('T_end_C','Q_prev_end_kWth'):rec[k]=sub[-1][k]
        bands=[r['temperature_in_band'] for r in sub]
        rec.update(valid_s=rec['center_valid_s'],missing_s=rec['center_missing_s'],temperature_in_band=False if False in bands else None if None in bands else True,
                   thermal_status='|'.join(dict.fromkeys(r['thermal_status'] for r in sub)),
                   status='scenario' if rec['center_kW'] is not None else 'partial',source_resolution=m['resolution_note'],formal=False)
        rows.append(rec)
    return rows
def peaks(windows):
    rows=[r for r in windows if r['full_bucket'] and r['center_kW'] is not None]
    peak=max((r['center_kW'] for r in rows),default=None)
    ties=[r['start'] for r in rows if abs(r['center_kW']-peak)<=1e-8]
    return peak,ties
def summary(m,seg,q,h,cov,state):
    parts=ledger(seg);c=parts['center'];it=parts['it']
    a,b=span(m);sec=int((b-a).total_seconds())
    require(sec==len(q)*900==sum(x['duration_s'] for x in h)==c['valid_s']+c['missing_s'],'time conservation')
    for k,p in parts.items():
        for rows in (q,h):
            require(sum(r[k+'_valid_s'] for r in rows)==p['valid_s'],'valid duration',k)
            if p['valid_s']:require(abs(fsum(r['known_'+k+'_kWh'] or 0 for r in rows)-p['known_kWh'])<=1e-8,'energy',k)
    pk,pt=peaks(q);ph,ht=peaks(h)
    done=c['kWh'] is not None
    fullhour=done and all(r['full_bucket'] for r in h)
    all_methods={r['planning_method']:r for r in cov if r['group_id']=='__all__'}
    est=fsum(all_methods[k]['gpu_kWh'] for k in METHODS[2:6])
    denom=all_methods['direct']['known_gpu_kWh_denominator']
    return dict(scenario_id=m['scenario_id'],site_id=m['site_id'],start=m['start'],end=m['end'],duration_s=sec,
        valid_s=c['valid_s'],missing_s=c['missing_s'],known_center_kWh=c['known_kWh'],window_count=len(q),hour_count=len(h),
        thermal_segments=len(seg),active_train_host_h=sum(r['active_train_host_s'] for r in q)/3600,
        active_train_gpu_h=sum(r['active_train_gpu_s'] for r in q)/3600,
        **{k+'_kWh':v['kWh'] for k,v in parts.items()},pue=c['kWh']/it['kWh'] if done and it['kWh'] else None,
        max_15min_kW=pk if done else None,peak_starts=pt if done else [],known_max_15min_kW=pk,known_peak_starts=pt,
        max_hour_kW=ph if fullhour else None,hour_peak_starts=ht if fullhour else [],known_max_hour_kW=ph,known_hour_peak_starts=ht,
        load_factor=c['kWh']*3600/sec/pk if done and pk else None,coverage=parts,next_state=state,
        low_proxy_kWh=all_methods['low_proxy']['gpu_kWh'],zero_proxy_kWh=all_methods['zero_proxy']['gpu_kWh'],
        estimated_run_gpu_kWh=est,estimated_share_known_run_gpu=est/denom if denom else None,
        status='scenario' if done else 'partial',formal=False,source=m['source'],source_resolution=m['resolution_note'])
