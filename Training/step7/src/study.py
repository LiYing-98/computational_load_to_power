from pathlib import Path
import csv,sys,json,hashlib,collections,argparse,os
from decimal import Decimal as D,getcontext
getcontext().prec=55
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
def dump(p,v):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(v,f,ensure_ascii=False,indent=2,default=str);f.write('\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def args():
    q=argparse.ArgumentParser();q.add_argument('--training',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    a=q.parse_args()
    if not __debug__ or a.out.resolve().is_relative_to(a.training.resolve()):raise ValueError('use external output and enable assertions')
    return a.training,a.out
