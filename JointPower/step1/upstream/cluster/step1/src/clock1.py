"""Convert time zones before intersecting half-open windows. No gap imputation."""
import datetime as dt,math,re
from decimal import Decimal
UTC=dt.timezone.utc
def instant(s):
    pattern=r'[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-5][0-9](?::[0-5][0-9](?:[.][0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])'
    if not isinstance(s,str) or not re.fullmatch(pattern,s):raise ValueError('ISO timestamp with UTC offset required')
    t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('missing timezone')
    return t.astimezone(UTC)
def stamp(t):
    d=t-dt.datetime(1970,1,1,tzinfo=UTC)
    return Decimal(d.days*86400+d.seconds)+Decimal(d.microseconds)/1000000
def span(r):
    a=stamp(instant(r['start']));n=r['duration_s']
    if type(n) not in (int,float) or not math.isfinite(n) or n<=0:raise ValueError('duration_s')
    return a,a+Decimal(str(n))
def timeline(rows):
    periods=sorted(((span(r),r) for r in rows),key=lambda x:x[0][0])
    if not periods:raise ValueError('empty time series')
    if len({r.get('series') for _,r in periods})!=1:raise ValueError('multiple series')
    slots=[r['slot'] for _,r in periods if 'slot'in r]
    if any(type(s) is not int or s<0 for s in slots) or len(set(slots))!=len(slots):raise ValueError('slot')
    if any(b>c for ((_,b),_),((c,_),_) in zip(periods,periods[1:])):raise ValueError('overlap')
    return periods
def interval(rows,metric='server_kW',begin=None,end=None):
    periods=timeline(rows)
    a=stamp(instant(begin)) if begin else periods[0][0][0]
    b=stamp(instant(end)) if end else periods[-1][0][1]
    if b<=a:raise ValueError('invalid time bounds')
    covered=valid=Decimal(0);en=[];values=[];causes=[]
    for (t,u),r in periods:
        dt_s=min(u,b)-max(t,a)
        if dt_s<=0:continue
        covered+=dt_s
        p=r.get(metric)
        if p is None:
            causes.append(r.get('reason') or 'missing '+metric)
            continue
        if type(p) not in (int,float) or not math.isfinite(p) or p<0:raise ValueError(metric)
        valid+=dt_s;en.append(p*float(dt_s)/3600);values.append((p,r['start']))
    if b-a>covered:causes.append('missing window')
    known=math.fsum(en) if en else None
    full=valid==b-a
    peak=max((p for p,_ in values),default=None)
    return dict(period_s=float(b-a),valid_s=float(valid),unreported_s=float(b-a-covered),coverage=float(valid/(b-a)),
        known_kWh=known,energy_kWh=known if full else None,mean_kW=known*3600/float(valid) if full else None,
        known_peak_kW=peak,peak_kW=peak if full else None,peak_starts=[s for p,s in values if p==peak] if full else [],
        min_kW=min(p for p,_ in values) if full else None,missing=' | '.join(dict.fromkeys(causes)))
