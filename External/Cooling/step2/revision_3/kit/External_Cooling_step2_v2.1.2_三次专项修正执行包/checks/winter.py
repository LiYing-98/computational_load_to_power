"""Independent hourly oracle ONLY for the stated C synthetic year. Never a controller or a general solver."""
from datetime import datetime,timedelta
from itertools import zip_longest
from math import fsum,isclose
from pathlib import Path
import csv,json,sys
from annual import must,read

def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as inp:yield from csv.DictReader(inp)
def match(a,b,where):
    must(isclose(float(a),float(b),abs_tol=1e-6,rel_tol=1e-9),f'{where} observed {a}, expected {b}')
def evaluate(drivers,policy,actual=None):
    last=None;prev=None;power=[];changes=0;fc=0;dx_cold=0;hit=0;first=None
    records=((z,None) for z in rows(drivers)) if actual is None else zip_longest(rows(drivers),rows(actual/'hourly.csv'))
    t0=datetime.fromisoformat('2026-01-01T00:00:00+08:00')
    for j,(x,y) in enumerate(records):
        key=(t0+timedelta(hours=j)).isoformat()
        must(x is not None and x['start']==key and float(x['duration_s'])==3600,'driver time '+key)
        t=float(x['T_out_C']);q=float(x['it_kW'])+4+1.185*(t-24)+.02*float(x['solar_W_m2'])
        must(-10<=t<=45 and 0<q<800 and (prev is None or abs(q-prev)<150),'fixture assumptions fail '+key)
        prev=q
        # No ramp binding and no independent hardware clipping at this demand. T stays 24 deg C.
        can=(-10<=t<=25 and 67.6566*(24-t)>=q)
        entry=(67.6566*(24-t-2)>=q and (policy=='capacity' or t<=12))
        keep=(policy=='capacity' or t<14)
        m='FC' if can and (keep if last=='FC' else entry) else 'DX'
        flip=int(last is not None and m!=last);changes+=flip;last=m
        if m=='FC':
            cop=.55*1.2*1005*.65/700*(24-t);fc+=1
        else:
            cop=132/(max(t,10)-2);dx_cold+=int(t<15);hit+=int(t<10)
        power.append(q/cop)
        if first is None and (x['mode_end']!=m or abs(float(x['P_cool_kW'])-q/cop)>1e-6):first=key
        if actual is not None:
            must(y is not None and y['start']==key and y['mode_end']==m and y['complete']=='True',key+' clock/mode/coverage')
            for field in ['it_kW','T_out_C','solar_W_m2']:match(y[field],x[field],key+' '+field)
            for k,v in dict(T0_C=24,T1_C=24,valid_s=3600,duration_s=3600,Q_cool_kW=q,P_cool_kW=q/cop,
                 E_cool_kWh=q/cop,FC_s=3600 if m=='FC' else 0,DX_s=0 if m=='FC' else 3600,unmet_s=0,out_band_s=0).items():
                match(y[k],v,key+' '+k)
            must(float(y['switches'])==flip,key+' switch')
    must(len(power)==8760,'hours')
    if actual is not None:
        summary=read(actual/'summary.json')
        must(summary['version']=='cooling21/2.1.2' and not summary['formal'] and summary['strategy']==policy,'version or policy')
        must(summary['switches']==changes and summary['complete'] and summary['hours']==8760,'annual status')
        match(summary['E_cool_kWh'],fsum(power),'annual electricity')
    return dict(hours=len(power),FC_h=fc,switches=changes,DX_below15_h=dx_cold,DX_below10_h=hit,
                kWh=fsum(power),first_change=first)
def audit(year,winter=None):
    return {s:evaluate(Path(year)/'C'/s/'hourly.csv',s,None if winter is None else Path(winter)/s) for s in ('fixed','capacity')}
if __name__=='__main__':print(json.dumps(audit(*sys.argv[1:]),indent=2))
