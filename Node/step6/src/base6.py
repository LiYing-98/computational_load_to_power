from pathlib import Path
import csv, json, os, hashlib, sys, math
R=Path(__file__).resolve().parents[1]
ROOT=R.parents[1]
S=ROOT/'step8'
E=ROOT/'step8_exp_1_2'
N=ROOT/'Node'
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def doc(p):return Path(p).read_text('utf-8-sig')
def js(p):return json.loads(Path(p).read_bytes())
def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def clean(x):
    if hasattr(x,'item'):x=x.item()
    if isinstance(x,float) and not math.isfinite(x):raise ValueError('non-finite output')
    return x
def write(p,data):
    data=list(data);assert data,p
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    keys=list(dict.fromkeys(k for r in data for k in r))
    tmp=p.with_suffix('.writing')
    with tmp.open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=keys,lineterminator='\n');w.writeheader()
        for row in data:w.writerow({k:clean(v) for k,v in row.items()})
    tmp.replace(p)
def save(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False,default=clean)+'\n',encoding='utf8',newline='\n')
def rel(p):return Path(p).relative_to(ROOT).as_posix()
def source(p,key,usage,predict=False):return dict(path=rel(p),key=key,use=usage,enters_prediction=predict)
def yes(x):return x is True or x=='True'
