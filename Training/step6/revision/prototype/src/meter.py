"""Per-server intersection integrator. Inputs are audited constant spans, never forecasts.

Times are seconds on one common axis since observation origin. The inventory of
installed slots is mandatory even when one of the traces is entirely missing.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal
from hashlib import sha256
import json
import math

M_FIELDS = ('status','NG_s','NGC_s','B_NG_W','B_NGC_W','R_W','R_proxy_W')
ZERO = Decimal(0)
J = Decimal(3_600_000)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(x):
    require(type(x) in (int,float) and math.isfinite(x), "finite number required")
    return Decimal(str(x))


def inventory(slots, active):
    for ids in (slots,active):
        require(type(ids) is list and all(type(i) is int and i>=0 for i in ids)
                and len(ids)==len(set(ids)), "invalid or duplicated card")
    require(slots and set(active)<=set(slots), "missing installed slots or foreign active card")


def _traces(data, names):
    """Expand joint segments or accept separate, potentially asynchronous spans."""
    require(('segments' in data) != ('channels' in data), 'select one interval encoding')
    if 'segments' in data:
        built = {name:[] for name in names}
        t = ZERO
        for duration, node, gpus, cpu in data['segments']:
            dt = number(duration)
            require(dt>0 and type(gpus) is list and len(gpus)==len(names)-2, 'duration or card count')
            for name, val in zip(names,[node,*gpus,cpu],strict=True):
                built[name].append((t,t+dt,val))
            t += dt
        return t,built
    streams = data['channels']
    require(isinstance(streams, Mapping), 'channels must be a mapping')
    require(set(streams)<=set(names), 'unknown or nested measurement channel')
    traces = {k:[(number(a),number(b),p) for a,b,p in streams.get(k,[])] for k in names}
    return number(data['duration_s']),traces


def _summary(spans, lo, hi, width, cpu, names):
    """Only already co-valid intervals enter the respective integrals."""
    out = dict.fromkeys(M_FIELDS)
    out.update(start_s=float(lo), end_s=float(hi), kind='full' if hi-lo==width else
               ('short' if not lo else 'tail'), reasons=[], masks={})
    missing = defaultdict(Decimal)
    for a,b,v in spans:
        for name in names:
            if v.get(name) is None:
                missing[name] += b-a
            elif v[name]<0:
                out['reasons'].append(f'negative {name} at [{a},{b})')
    out['missing_s'] = {k:float(v) for k,v in sorted(missing.items())}
    for scope in ('NG','NGC'):
        valid = []
        integral = defaultdict(Decimal)
        need = names[:-1] if scope=='NG' else names
        for a,b,v in spans:
            if any(v.get(name) is None for name in need):
                continue
            n = v['N']
            g = sum((v[k] for k in names[1:-1]),ZERO)
            values = dict(N=n,G=g,B=n-g)
            if scope=='NGC':
                values['C'] = v['C']
                values['R' if cpu=='package' else 'R_proxy'] = n-g-v['C']
            for k,p in values.items():
                integral[k] += p*(b-a)
                if p<0:
                    out['reasons'].append(f'negative {k} at [{a},{b})')
            if valid and valid[-1][1]==a:
                valid[-1][1]=b
            else:
                valid.append([a,b])
        seconds = sum((b-a for a,b in valid),ZERO)
        out[scope+'_s'] = float(seconds)
        eligible = hi-lo==width and seconds*100>=width*95
        cuts = [[float(a),float(b)] for a,b in valid]
        mask_id = sha256(json.dumps(cuts,separators=(',',':')).encode()).hexdigest()
        means = {k:float(e/seconds) for k,e in integral.items()} if seconds else {}
        out['masks'][scope] = dict(intervals_s=cuts, time_mask_sha256=mask_id,
            meets_coverage=eligible, observed_kWh={k:float(e/J) for k,e in integral.items()},
            observed_mean_W=means)
        if eligible:
            out['B_'+scope+'_W'] = means['B']
            if scope=='NGC':
                key = 'R' if cpu=='package' else 'R_proxy'
                out[key+'_W'] = means[key]
        else:
            out['reasons'].append(f'{scope} no full window or <95% common time')
    assert out['NGC_s']<=out['NG_s']
    out['status'] = next((k for k,field in [('R','R_W'),('R_proxy','R_proxy_W'),('B','B_NG_W')]
                          if out[field] is not None),'unknown')
    if any(x.startswith('negative ') for x in out['reasons']):
        out['status']='review'
        out['reasons']=list(dict.fromkeys(out['reasons']))
    return out


def _measure(data, grid):
    width = number(grid)
    require(width>0, 'invalid grid')
    require(set(data)<=set('port cpu slots active segments channels duration_s identity'.split()),
            'unexpected field or mixed run')
    require(data['port'] in ('ac','dc','bmc_uncalibrated'), 'shared, inferred or unknown N boundary')
    cpu = data['cpu']
    require(cpu in ('absent','package','RAPL_top0+2_proxy'), 'unverified CPU domain')
    inventory(data['slots'],data['active'])
    names=['N',*['G'+str(i) for i in data['slots']],'C']
    duration,traces = _traces(data,names)
    require(duration>0 and ('duration_s' not in data or number(data['duration_s'])==duration),
            'empty or inconsistent horizon')
    # Identity is required for a measured record and never inferred from a host nickname.
    ident = data.get('identity')
    if ident is not None:
        fields = {'family','run','host','port_map','time_basis','evidence'}
        require(type(ident) is dict and set(ident)==fields and
                all(type(x) is str and x.strip() for x in ident.values()),'incomplete trace key')
    events=defaultdict(dict)
    for name in names:
        end=ZERO
        for a,b,value in sorted(traces[name],key=lambda x:x[:2]):
            require(end<=a<b<=duration, 'overlap or out-of-range interval for '+name)
            require(name!='C' or cpu!='absent' or value is None,'CPU marked absent but reported')
            end=b
            events[a][name]=None if value is None else number(value)
            events[b][name]=None
    edge = ZERO
    while edge < duration:
        events[edge]
        edge += width
    events[duration]
    state={}
    windows=[]
    pieces=[]
    lo=ZERO
    times=sorted(events)
    for a,b in zip(times,times[1:]):
        state.update(events[a])
        pieces.append((a,b,state.copy()))
        if b==lo+width or b==duration:
            windows.append(_summary(pieces,lo,b,width,cpu,names))
            pieces=[]
            lo=b
    return dict(port=data['port'],cpu_domain=cpu,identity=ident,
                evidence='input_declared' if ident else 'synthetic_only',
                slots=data['slots'],active=data['active'],grid_s=grid,windows=windows)


def measure(data, grid_s=900):
    """Return per-window diagnostics, with no eligible numeric output on invalid input."""
    try:
        return _measure(data,grid_s)
    except (TypeError,ValueError,KeyError,OverflowError) as exc:
        row=dict.fromkeys(M_FIELDS)
        row.update(status='reject',reasons=[str(exc)])
        return dict(windows=[row])
