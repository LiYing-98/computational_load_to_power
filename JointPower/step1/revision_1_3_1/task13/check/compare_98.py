"""Post-run regression on the original 98 input cases (no model imports).
Pass --baseline and --actual as paths to results folders.
Permits extra fields and other case folders. Baseline ordering is chronological.
"""
import argparse,json,math
from pathlib import Path
from collections import Counter
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--baseline',type=Path,required=True)
ap.add_argument('--actual',type=Path,required=True)
a=ap.parse_args()
def unique(obj):
    if len(obj)!=len(dict(obj)):raise ValueError("duplicate JSON key")
    return dict(obj)
def invalid(key):raise ValueError("non-finite number "+key)
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=invalid)
delta=Counter()
counts=Counter()
errors=[]
def fail(key,msg):
    counts['differences']+=1
    if len(errors)<20:errors.append([key,msg])
def compare(r,v,key):
    if isinstance(r,dict):
        if not isinstance(v,dict):return fail(key,'not a mapping')
        for k in r:
            if k not in v:fail(key+'/'+k,'missing')
            else:compare(r[k],v[k],key+'/'+k)
    elif isinstance(r,list):
        if not isinstance(v,list) or len(v)!=len(r):return fail(key,'list length or type')
        for j,pair in enumerate(zip(r,v)):compare(*pair,key+'/'+str(j))
    else:
        counts['values']+=1
        if type(r) in (int,float):
            if type(v) not in (int,float) or not math.isfinite(v):return fail(key,'expected finite number')
            name=key.split('/')[-1]
            exact=name in ('duration_s','switches','cap_missed_segments')
            unit='ratio' if name in ('pue','load_factor','coverage') else 'seconds' if name.endswith('_s') else 'energy' if name.endswith('_kWh') else 'other'
            rel,ab=(1e-10,1e-10) if unit=='ratio' else (1e-9,1e-6)
            delta[unit]=max(delta[unit],abs(v-r))
            if not (v==r if exact else math.isclose(v,r,rel_tol=rel,abs_tol=ab)):fail(key,[r,v])
        elif type(r)!=type(v) or r!=v:fail(key,[r,v])
def slim(seq):
    return [{**{k:r[k] for k in ('start','end','duration_s','power_kW')},
             'facility':{k:r['facility'][k] for k in ('complete','thermal_complete','valid_s','center_valid_s','reason','T0_C','T1_C','mode_end','DX_s','FC_s','switches','unmet_s','out_band_s')}} for r in seq]
def run():
    paths=sorted(a.baseline.glob('*/summary.json'))
    if a.actual.resolve()==a.baseline.resolve() or len(paths)!=98:raise ValueError('need independent actuals and exactly 98 baseline cases')
    for p in paths:
        counts['cases']+=1
        case=p.parent.name
        for kind in ('summary','hour','quarter','segments'):
            f=Path(case)/(kind+'.json')
            try:
                if (a.actual/f).samefile(a.baseline/f):raise ValueError('same file')
                r,v=load(a.baseline/f),load(a.actual/f)
                if kind=='summary':counts['complete' if r['center_kWh'] is not None else 'partial']+=1
                else:counts[kind]+=len(r)
                if kind=='segments':r,v=slim(r),slim(v)
                compare(r,v,f.as_posix())
            except (ValueError,KeyError,TypeError,OSError,OverflowError) as e:fail(f.as_posix(),str(e))
    for k,v in dict(hour=407,quarter=1397,segments=1445,complete=88,partial=10).items():
        if counts[k]!=v:fail(k,'baseline count drift')
    return {'pass':not errors,'counts':dict(counts),'max_delta_by_group':dict(delta),'first_errors':errors}
try:out=run()
except (ValueError,OSError)as e:out={'pass':False,'error':str(e)}
print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
raise SystemExit(0 if out['pass'] else 1)

