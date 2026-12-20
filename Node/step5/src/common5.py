"""UTF-8 study tables. No writes outside Node/step5."""
from pathlib import Path
import sys,os,csv,json,re,hashlib,math,statistics as st,datetime as dt,subprocess
from collections import defaultdict,Counter
R=Path(__file__).resolve().parents[1]
REPO=R.parents[1]
sys.path.append(str(REPO.parent/'.deps'))
def read(k):
 with (R/k).open('r',encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def header(name):
 with (R/'templates'/(name+'.csv')).open(encoding='utf-8-sig')as f:return next(csv.reader(f))
def sha(f):
 with (R/f).open('rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def save(f,s):
 p=(R/f).resolve();assert p.is_relative_to(R)
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(s if isinstance(s,str)else json.dumps(s,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8',newline='\n')
def out(f,rows,cols=()):
 rows=list(rows);p=(R/f).resolve();assert p.is_relative_to(R) and (rows or cols),f
 p.parent.mkdir(parents=True,exist_ok=True);keys=list(dict.fromkeys([*cols,*(k for r in rows for k in r)]))
 with p.open('w',encoding='utf-8-sig',newline='')as h:
  w=csv.DictWriter(h,fieldnames=keys,lineterminator='\n');w.writeheader();w.writerows(rows)
def groups(rows,*keys):
 g=defaultdict(list)
 for r in rows:g[tuple(r[k]for k in keys)].append(r)
 return g
def yes(v):return str(v).lower()in('true','yes','1')
def num(v):return float(v)if v not in (None,'')else None
def pct(a,q=.9):
 a=sorted(a);p=(len(a)-1)*q;i=int(p);return a[i]+(p-i)*(a[math.ceil(p)]-a[i])
def now():return dt.datetime.now().astimezone().isoformat(timespec='seconds')
