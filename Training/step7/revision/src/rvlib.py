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
import subprocess,shutil
ROOT=Path(__file__).resolve().parents[1]
def paths():
    c=argparse.ArgumentParser()
    for k in ('work','kit','out'):c.add_argument('--'+k,required=True,type=Path)
    c.add_argument('--repo',type=Path)
    c.add_argument('--entry',type=Path,default=ROOT/'prototype/run.py')
    a=c.parse_args()
    for k,v in vars(a).items():
        if v is not None:setattr(a,k,v.resolve())
    assert __debug__ and not a.out.is_relative_to(a.work) and not a.out.is_relative_to(a.kit)
    return a
