from pathlib import Path
import sys,os,hashlib,csv,json,statistics as st,re,math,datetime
from collections import defaultdict,Counter
R=Path(__file__).resolve().parents[1]
REPO=R.parents[1]
sys.path.append(str(REPO.parent/'.deps'))
def read(f):
 with (R/f).open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def header(k):
 with (R/'templates'/(k+'.csv')).open(encoding='utf-8-sig') as h:return next(csv.reader(h))
def out(f,rows,cols=()):
 rows=list(rows);p=R/f
 assert p.resolve().is_relative_to(R) and (rows or cols),f
 p.parent.mkdir(exist_ok=True,parents=True)
 fields=list(dict.fromkeys([*cols,*(k for x in rows for k in x)]))
 with p.open('w',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
def save(f,v):
 p=R/f;p.parent.mkdir(exist_ok=True,parents=True);assert p.resolve().is_relative_to(R)
 p.write_text(v if isinstance(v,str)else json.dumps(v,indent=2,ensure_ascii=False),encoding='utf8',newline='\n')
def sha(p):
 with (R/p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def groups(rows,*keys):
 d=defaultdict(list)
 for r in rows:d[tuple(r[k]for k in keys)].append(r)
 return d
def yes(x):return str(x).strip().lower()in('1','yes','true')
def num(x):return float(x)if x not in (None,'')else None
def pct(a,q):
 a=sorted(a);h=(len(a)-1)*q;i=int(h)
 return a[i]+(h-i)*(a[min(i+1,len(a)-1)]-a[i])
