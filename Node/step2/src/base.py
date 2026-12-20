from pathlib import Path
import csv,json,math,hashlib,statistics as st,os,re
from collections import defaultdict,Counter
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'evidence/raw'
OUT=Path(os.environ.get('NODE2_OUT',ROOT)).resolve()
if not OUT.is_relative_to(ROOT): raise RuntimeError('write outside Node/step2 blocked')
DAY='2026-12-20'
def read(path):
    with (ROOT/path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def source(n):return read('inputs/'+n+'.csv')
def dump(n,rows,cols=None):
    rows=list(rows);p=OUT/n
    if cols is None:
        cols=list(dict.fromkeys(k for row in rows for k in row))
    if not cols:raise ValueError('empty output '+n)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(rows)
def save(n,x):
    p=OUT/n;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(x if isinstance(x,str) else json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def groups(items,*keys):
    d=defaultdict(list)
    for row in items:d[tuple(row[k] for k in keys)].append(row)
    return d
def vec(data,col):return [float(t[col]) for t in data]
def near(a,b,tol=1e-6):return math.isclose(float(a),float(b),rel_tol=0,abs_tol=tol)
def check(v,msg='validation failed'):
    if not v:raise ValueError(msg)
def summary(v):
    return dict(n=len(v),mean_W=st.mean(v),median_W=st.median(v),min_W=min(v),max_W=max(v),sample_sd_W=st.stdev(v) if len(v)>1 else '')
def published(x):return '' if x is None else x
def get(n):
    return read(OUT/n)
def csvindex(items,k):
    t={r[k]:r for r in items}
    check(len(t)==len(items),'duplicate '+k)
    return t
CORE=['S0','S1','M-post','M-engine']
AUX=['C-ctx','M-load','GAP','Sleep']
STATES=dict(zip(CORE+AUX+['N0','Nb'],['裸空闲或未分配','在线服务清醒且无请求','任务后容器持模','离线推理引擎静置','仅上下文或合成占用','权重加载后静置','在途任务的执行空洞','显式低功耗或服务睡眠','实装且全部裸空闲','实装且仅确认原始空闲状态']))
def sid(tag):return 'P'+str(tag).zfill(2)
def number(k):return int(k[1:])
