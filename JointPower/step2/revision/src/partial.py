"""JP132 receipts -> simultaneous valid intervals. Arithmetic is additive per event,
never inferred by taking the minimum of aggregated child coverages."""
from datetime import datetime,timedelta
import math,json

METER=('server','shared','it','cooling','aux','loss','center')
def encode(d):
    return json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')) if d else ''

def annotate(r,y):
    """In-place event projection, including independently known components and prefixes."""
    n=r['duration_s']; ext=y['external']
    sv=r['server_kW']; sh=y['shared_kW']; aux=y['aux_kW']
    if sv is None:raise ValueError('annual path requires a resolved server')
    if not 0<=y['center_valid_s']<=y['valid_s']<=n:raise ValueError('invalid prefix')
    if (sh is None)!=(y['it_kW'] is None):raise ValueError('IT completeness')
    expected=y['valid_s'] if aux is not None and sh is not None else 0
    if y['center_valid_s']!=expected:raise ValueError('invalid simultaneous coverage')
    reasons={}
    for k in METER:
        v=r[k+'_kW']
        sec=n if v is not None else y['valid_s'] if k=='cooling' else y['center_valid_s'] if k in ('loss','center') else 0
        known=(v*n/3600 if v is not None else
            (ext['known_shared_kW'] or 0.)*n/3600 if k=='shared' else
            r['known_server_kWh']+r['known_shared_kWh'] if k=='it' else
            y.get('known_'+k+'_kWh'))
        if known is None and sec:raise ValueError('missing valid interval energy '+k)
        r[k+'_valid_s']=sec
        r[k+'_kWh']=known if sec==n else None
        r['known_'+k+'_kWh']=known
        if sec<n:
            reason=ext['reason'] if k in ('shared','it') else 'aux_missing' if k=='aux' else y['reason']
            if k in ('loss','center') and aux is None:reason='aux_missing'
            stamp=(datetime.fromisoformat(r['start'])+timedelta(seconds=sec)).isoformat()
            reasons[k]=[stamp,reason or 'unresolved',r['start'],sec]
    r['missing']=encode(reasons)
    return r

def add_gaps(a,x):
    if x['missing']:
        # The Counter in each checkpoint holds numeric entries only. Keep event start
        # and original unrounded prefix alongside the printable ISO timestamp.
        for name,value in json.loads(x['missing']).items():
            a['gap:'+encode([name,*value])]=1

def first(a):
    gaps={}
    for key in a:
        if key.startswith('gap:'):
            name,*v=json.loads(key[4:])
            if name not in gaps or (v[2],v[3])<(gaps[name][2],gaps[name][3]):gaps[name]=v
    return gaps

def describe(z,gaps):
    z['missing']=encode(gaps)
    z['reason']='；'.join(k+' '+v[1] for k,v in gaps.items())
    for k in METER:
        if (z[k+'_valid_s']<z['duration_s'])!=(k in gaps):raise ValueError('gap record '+k)
    return z
