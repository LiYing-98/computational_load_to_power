"""Statistics on coincident, half-open power windows. Units: s, kW and kWh."""
import math
from datetime import datetime,timedelta

EPS=1e-8
PARTS='infer_gpu infer_cpu infer_residual infer train_gpu train_cp train_rp idle train server shared it cooling other_aux supply_loss center'.split()
LEAVES='infer_gpu infer_cpu infer_residual train_gpu train_cp train_rp idle shared cooling other_aux supply_loss'.split()

def watts(value,unit):
    if unit not in ('W','kW') or type(value) not in (int,float) or not math.isfinite(value) or value<0:
        raise ValueError('expected finite nonnegative W or kW')
    return value*(.001 if unit=='W' else 1.)

def integrate(events,begin=0,end=900):
    """Verify the supplied order and integrate a contiguous, single-unit trace."""
    pos=begin
    pieces=[]
    unit=None
    for a,b,p,u in events:
        if type(a)!=int or type(b)!=int or a!=pos or b<=a or b>end or unit not in (None,u):
            raise ValueError('gap, overlap, unordered event or mixed units')
        unit=u
        pieces.append((b-a)*watts(p,u))
        pos=b
    if pos!=end or end<=begin: raise ValueError('incomplete interval')
    total=math.fsum(pieces)
    return total/(end-begin),total/3600

def ratio(a,b):
    return a/b if b not in (None,0) and a is not None else None

def summary(rows,key='center_kW',required=86400):
    prev=None
    energies=[]
    valid=0
    for w in rows:
        dt=datetime.fromisoformat(w['start'])
        seconds=w['duration_s']
        if dt.utcoffset()!=timedelta(hours=8) or (prev and dt!=prev) or type(seconds)!=int or seconds<=0:
            raise ValueError('clock gap/overlap/timezone/duration')
        prev=dt+timedelta(seconds=seconds)
        if w[key] is not None:
            valid+=seconds
            energies.append(watts(w[key],'kW')*seconds/3600)
    if sum(w['duration_s'] for w in rows)!=required:raise ValueError('expected horizon')
    known=math.fsum(energies) if valid else None
    full=valid==required
    hi=max(w[key] for w in rows) if full else None
    lo=min(w[key] for w in rows) if full else None
    peaks=[w for w in rows if hi-w[key]<=EPS] if full else []
    mean=known*3600/required if full else None
    return dict(valid_s=valid,missing_s=required-valid,known_kWh=known,kWh=known if full else None,
                mean_kW=mean,peak_kW=hi,peak_start=peaks[0]['start'] if peaks else None,
                min_kW=lo,range_kW=hi-lo if full else None,load_factor=ratio(mean,hi),
                peak_count=len(peaks),peak_starts='|'.join(w['start'] for w in peaks))

def daily(rows):
    # Every component has its own clock. A missing machine state invalidates
    # complete idle but does not erase the other components' known energy.
    if any(('MISSING_INVENTORY_STATE' in w.get('train_reason','') or
            'IDLE_POWER_OR_SOURCE_MISSING' in w.get('train_reason',''))
           and w['idle_kW'] is not None for w in rows):
        raise ValueError('库存状态或空闲参数不完整时不得汇总完整空闲分项')
    d={'case_id':rows[0]['case_id']}
    coverage=[]
    for k in PARTS:
        a=summary(rows,k+'_kW')
        d[k+'_kWh']=a['kWh']
        coverage.append(dict(case_id=d['case_id'],quantity=k,**a))
    d.update({k:v for k,v in a.items() if k!='kWh'})
    d['pue']=ratio(d['center_kWh'],d['it_kWh'])
    d['status']='scenario' if not d['missing_s'] else 'partial'
    d['temperature_in_band_s']=sum(r['duration_s'] for r in rows if r.get('in_band') is True)
    d['temperature_known_s']=sum(r['duration_s'] for r in rows if r['T_end_C'] is not None)
    d['known_active_host_h']=math.fsum(r['active_train_hosts']*r['duration_s']/3600 for r in rows if r['active_train_hosts'] is not None)
    d['active_host_h']=d['known_active_host_h'] if all(r['train_kW'] is not None for r in rows) else None
    return d,coverage

def difference(a,b):
    return a-b if None not in (a,b) else None

def compare(label,base,alt,ref):
    if [(r['start'],r['duration_s']) for r in alt]!=[(r['start'],r['duration_s']) for r in ref]:raise ValueError('unaligned pairs')
    a=summary(alt); b=summary(ref)
    pairs=[]
    for x,y in zip(alt,ref):
        row=dict(comparison=label,baseline=base,slot=x['slot'],start=x['start'],case_kW=x['center_kW'],base_kW=y['center_kW'])
        for k in PARTS:
            row['delta_'+k+'_kW']=difference(x.get(k+'_kW'),y.get(k+'_kW'))
        row['relative_center']=ratio(row['delta_center_kW'],y['center_kW'])
        pairs.append(row)
    delta_E=difference(a['kWh'],b['kWh']);delta_p=difference(a['peak_kW'],b['peak_kW'])
    result=dict(comparison=label,baseline=base,energy_kWh=a['kWh'],base_kWh=b['kWh'],delta_kWh=delta_E,relative_energy=ratio(delta_E,b['kWh']),
                peak_kW=a['peak_kW'],base_peak_kW=b['peak_kW'],delta_peak_kW=delta_p,relative_peak=ratio(delta_p,b['peak_kW']),
                peak_start=a['peak_start'],base_peak_start=b['peak_start'],peak_starts=a['peak_starts'],base_peak_starts=b['peak_starts'])
    if delta_p is not None:
        delta={p['start']:p['delta_center_kW'] for p in pairs}
        top=max(delta,key=lambda t:abs(delta[t]))
        result.update(delta_at_base_peak_kW=delta[b['peak_start']],delta_at_new_peak_kW=delta[a['peak_start']],
            max_abs_kW=abs(delta[top]),signed_at_max_abs_kW=delta[top],max_abs_start=top,
            mean_abs_kW=math.fsum(abs(delta[w['start']])*w['duration_s'] for w in ref)/86400,
            min_change_kW=min(delta.values()),max_change_kW=max(delta.values()),
            shift_min=(datetime.fromisoformat(a['peak_start'])-datetime.fromisoformat(b['peak_start'])).total_seconds()/60)
    for k in PARTS[:-1]:
        if k+'_kW' in alt[0]:
            result['delta_'+k+'_kWh']=difference(summary(alt,k+'_kW')['kWh'],summary(ref,k+'_kW')['kWh'])
    return result,pairs

def analyse(cases,site):
    days=[]; coverage=[]; peaks=[]; pue=[]; comparisons=[]; pairs=[]
    for c,rows in cases.items():
        d,parts=daily(rows)
        days.append(d);coverage.extend(parts)
        for w in rows:
            if d['peak_kW'] is not None and d['peak_kW']-w['center_kW']<=EPS:
                peaks.append({**w,**{'frac_'+k:ratio(w[k+'_kW'],w['center_kW']) for k in LEAVES}})
    def comparison(name,base,alt):
        m,p=compare(name,base,alt,cases[base])
        comparisons.append(m);pairs.extend(p)
    ref=site['e7_reference']
    if ref in cases:
        if ref!='E1' and 'E1' in cases:comparison(ref,'E1',cases[ref])
        for c in ('E4','E5L','E5H','E6'):
            if c in cases and c!=ref:comparison(c,ref,cases[c])
        matched=next(d['pue'] for d in days if d['case_id']==ref)
        for w in cases[ref]:
            it=w['it_kW']
            pue.append(dict(slot=w['slot'],start=w['start'],it_kW=it,center_kW=w['center_kW'],
                            fixed_kW=site['e7_fixed_pue']*it if it is not None else None,
                            matched_kW=matched*it if None not in (matched,it) else None,duration_s=w['duration_s']))
        for k in ('fixed','matched'):
            comparison('E7_'+k,ref,[dict(r,center_kW=r[k+'_kW']) for r in pue])
    return dict(daily=days,coverage=coverage,peaks=peaks,pue=pue,differences=comparisons,deltas=pairs)
