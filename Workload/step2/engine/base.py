"""Shared file, numeric and calendar utilities. Source inputs are always read-only."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import csv, json, hashlib, re
ROOT=Path(__file__).resolve().parents[1]
S1=ROOT.parent/'step1'
BUNDLE=S1/'source/Workload_step1_执行包'
JP=ROOT.parents[1]/'JointPower/step1/revision'
TZ=timezone(timedelta(hours=8))
def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def pairs(x):
    d={}
    for k,v in x:
        require(k not in d, 'duplicate key '+k)
        d[k]=v
    return d
def load(p):
    return json.loads(Path(p).read_text('utf-8-sig'),object_pairs_hook=pairs,parse_float=D,parse_constant=D)
def encode(v,depth=0):
    """Lossless decimal numbers in the effective configuration."""
    if isinstance(v,D):
        require(v.is_finite(),'nonfinite')
        return str(v)
    if isinstance(v,dict):
        lines=[json.dumps(str(k),ensure_ascii=False)+': '+encode(val,depth+1) for k,val in sorted(v.items(),key=lambda it:str(it[0]))]
        if not lines:return '{}'
        space='  '*depth
        return '{\n'+space+'  '+(',\n'+space+'  ').join(lines)+'\n'+space+'}'
    if isinstance(v,(tuple,list)):
        return '['+', '.join(encode(i,depth+1) for i in v)+']'
    if hasattr(v,'item'):return encode(v.item(),depth)
    return json.dumps(v,ensure_ascii=False,allow_nan=False,default=str)
def save(p,v):
    p=Path(p);p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(encode(v)+'\n',encoding='utf-8',newline='\n')
def read_csv(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f,strict=True)
def table(p,rows,header=None):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    seq=iter(rows);first=next(seq,None)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,header or list(first),lineterminator='\n')
        w.writeheader()
        if first is not None:
            w.writerow(first);w.writerows(seq)
def output_path(relative):
    p=Path(relative)
    p=(ROOT/p).resolve()
    require(any(p.is_relative_to(ROOT/k) and p!=ROOT/k for k in ('results','scratch')), 'output: choose a subdirectory of step2/results or step2/scratch')
    return p
def stamp(origin,seconds):
    return (origin+timedelta(seconds=int(seconds))).isoformat(timespec='seconds')
def label(x,key):
    require(isinstance(x,str) and re.fullmatch(r'[\w.-]+',x) and not x.endswith('.') and x.split('.')[0].upper() not in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]},key+': invalid ID')
    return x
def num(x,key,lo=0,hi=None,strict=False):
    require(type(x) in (int,float,D),key+': expected finite number')
    v=D(str(x))
    require(v.is_finite() and (v>lo if strict else v>=lo) and (hi is None or v<=hi),key+': out of range')
    return v
def integer(x,key,minimum=0):
    require(type(x) is int and x>=minimum,key+': expected integer >= '+str(minimum))
    return x
def fields(d,keys,path):
    require(isinstance(d,dict),path+': expected object')
    for k in keys.split():
        require(k in d and d[k] is not None,path+'.'+k+': required')
def allowed(d,keys,path):
    diff=set(d)-set(keys.split())
    require(not diff,path+': unknown/conflicting fields '+','.join(sorted(diff)))
def months(d,key):
    arr=d['month_factors']
    require(isinstance(arr,list) and len(arr)==12,key+'.month_factors: require 12 numbers')
    for i,x in enumerate(arr):num(x,f'{key}.month_factors[{i}]')
