"""Numeric and model-choice comparison only. Run after candidate outputs are sealed.
python -I -S -B -X utf8 compare_resolution.py resolution_actual.json
JSON list of {case_id,available_pairs:["L0+B0",...],values:{canonical_name:value,...}}.
Report all resolved predictor keys, including explicit nulls. More canonical values
may be reported than the checkpoint fields. Verify source and missing lists separately.
"""
import json,math,sys
from pathlib import Path

def unique(pairs):
    if len(pairs)!=len(dict(pairs)):raise ValueError('duplicate key')
    return dict(pairs)
def reject(x):raise ValueError('invalid JSON constant '+str(x))
def read(p):
    a=json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=reject)
    if not isinstance(a,list):raise ValueError('not an array')
    z={}
    for r in a:
        k=r['case_id']
        if not isinstance(k,str) or not k or k in z:raise ValueError('duplicate / invalid case_id')
        pairs=r['available_pairs']
        if not isinstance(pairs,list) or len(pairs)!=len(set(pairs)):raise ValueError('bad pair list in '+k)
        if not isinstance(r['values'],dict):raise ValueError('bad values in '+k)
        for x in r['values'].values():
            if x is not None and type(x)!=str and (type(x) not in (int,float) or not math.isfinite(x)):
                raise ValueError('bad value in '+k)
        z[k]=(set(pairs),r['values'])
    return z
def compare(path):
    ref=read(Path(__file__).with_name('resolution_expected.json'))
    got=read(path)
    if len(ref)!=23 or set(got)!=set(ref):raise ValueError('expected 23 fixed case IDs, difference '+str(sorted(set(ref)^set(got))))
    checked=0;errors=[]
    for k,(pairs,values) in sorted(ref.items()):
        options,v=got[k]
        if pairs!=options:errors.append([k,'pair_difference',sorted(pairs^options)])
        for key,x in values.items():
            checked+=1
            y=v.get(key)
            ok=(key in v and ((x==y and (x is None or type(x)==str)) or
                (type(x) in (int,float) and type(y) in (int,float) and math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-12))))
            if not ok:errors.append([k,key,x,v.get(key,'<absent>')])
    return {'pass':not errors,'cases':len(got),'pair_positions':36*len(got),'value_checks':checked,
            'differences':len(errors),'first_errors':errors[:12]}
if __name__=='__main__':
    try:
        if len(sys.argv)!=2:raise ValueError('provide resolution_actual.json')
        result=compare(Path(sys.argv[1]))
    except (OSError,ArithmeticError,ValueError,TypeError,KeyError) as e:result={'pass':False,'error':str(e)}
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    sys.exit(0 if result['pass'] else 1)

