"""Local research file formats, no access to any execution kit."""
from pathlib import Path
import csv,sys,json,hashlib,statistics,math
from collections import Counter,defaultdict
from decimal import Decimal as D
from fractions import Fraction as Q
from itertools import groupby,product,combinations
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'prototype'))
def rows(file):
    with (ROOT/file).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def read(file):return json.loads((ROOT/file).read_bytes())
def sha(file):
    with (ROOT/file).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def scalar(x):
    if type(x)is Q:
        if x.denominator==1:return str(x.numerator)
        return str(D(x.numerator)/D(x.denominator))
    if type(x)is bool:return str(x).lower()
    return x
def save(name,data):
    data=list(data)
    if not data:raise ValueError('empty '+str(name))
    target=ROOT/name;target.parent.mkdir(exist_ok=True,parents=True)
    with target.open('x',encoding='utf-8-sig',newline='')as o:
        w=csv.DictWriter(o,list(dict.fromkeys(k for a in data for k in a)),lineterminator='\n')
        w.writeheader()
        for r in data:w.writerow({k:scalar(v) for k,v in r.items()})
def dump(name,data):
    p=ROOT/name;p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf8')as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False,default=scalar)
def groups(data,key):
    d=defaultdict(list)
    for x in data:d[x[key]].append(x)
    return d
def avg(x):
    x=list(x);return sum(x,Q(0))/len(x)
def wavg(x,w):
    x=list(x);w=list(w);assert len(x)==len(w) and sum(w)>0
    return sum(i*j for i,j in zip(x,w))/sum(w)
def quant(x,a):
    x=sorted(x);k=(len(x)-1)*Q(str(a));i=int(k);j=math.ceil(k)
    return x[i]+(k-i)*(x[j]-x[i])
def dist(x):
    x=list(x)
    return dict(n=len(x),mean_W=avg(x),min_W=min(x),p10_W=quant(x,.1),median_W=quant(x,.5),
                p90_W=quant(x,.9),max_W=max(x),span_W=max(x)-min(x),sd_pop_W=statistics.pstdev(x))
def val(parts):return {k:Q(v)if v else None for k,v in parts.items()}
