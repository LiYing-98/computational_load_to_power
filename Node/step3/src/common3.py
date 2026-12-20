from pathlib import Path
import sys,os,hashlib,csv,json,statistics as st,re,math
from collections import defaultdict,Counter
R=Path(__file__).resolve().parents[1]
def read(f):
 with (R/f).open(encoding='utf-8-sig',newline='')as h:return list(csv.DictReader(h))
def out(f,rows):
 rows=list(rows)
 p=R/f;p.parent.mkdir(exist_ok=True,parents=True)
 assert rows and p.resolve().is_relative_to(R),f
 with p.open('w',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,fieldnames=list(dict.fromkeys(k for x in rows for k in x)),lineterminator='\n');w.writeheader();w.writerows(rows)
def save(f,v):
 p=R/f;p.parent.mkdir(exist_ok=True,parents=True);assert p.resolve().is_relative_to(R)
 p.write_text(v if isinstance(v,str) else json.dumps(v,indent=2,ensure_ascii=False),encoding='utf8',newline='\n')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def groups(rows,*keys):
 d=defaultdict(list)
 for r in rows:d[tuple(r[k] for k in keys)].append(r)
 return d
