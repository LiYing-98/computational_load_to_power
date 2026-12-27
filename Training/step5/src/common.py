"""Small file helpers for the offline S01 study. No historian write access."""
from __future__ import annotations
import os,sys,math,csv,json,hashlib,itertools,collections
from pathlib import Path
from datetime import datetime
S=Path(__file__).resolve().parents[1]
T=S.parent; R=T.parent; W=R.parent; PREV=T/'step4/revision_2'
K=Path(os.environ.get('STEP5_KIT',W/'.runtime/Training_step5_kit_0b228f71/Training_step5')).resolve()
O=Path(os.environ.get('STEP5_OUT',S)).resolve()
if O!=S and (S/'.runtime').resolve() not in O.parents:raise ValueError("new outputs must be below step5/.runtime")
if not __debug__:raise RuntimeError('Use Python with assertions on')
ARCHIVE=R/'CPU/step2/01_data/raw/dataset.zip'
N=T/'step2/nlr'; CACHE=T/'step1/.runtime/nlr'; SURVEY=T/'step2/.runtime/survey'
PLATFORM='Kestrel_EPYC9554x2_H100x4'
DOMAIN='RAPL_top0+2_proxy'
BASE='109def48e2e59bc60dfc8ef0436b5484fecfddc2'
REFERENCE=PREV/'.runtime/publish2/readback'
PIN=O/'.runtime/pinned'
F5='S01'
KWH=3600000
def now():return datetime.now().astimezone().isoformat()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(file):
    with Path(file).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def stamp(z):return sha(json.dumps(z,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def load(file):return json.loads(Path(file).read_bytes())
def read(file):
    with Path(file).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def keyed(file,key='run_id'):
    L=read(file);d={r[key]:r for r in L}
    assert len(L)==len(d),file
    return d
def bins(L,key='run_id'):
    d=collections.defaultdict(list)
    for r in L:d[key(r) if callable(key) else r[key]].append(r)
    return d
def root(file):
    f=(O/file).resolve()
    if not f.is_relative_to(O):raise ValueError(file)
    f.parent.mkdir(parents=True,exist_ok=True)
    return f
def save(file,obj):root(file).write_bytes((json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
def text(file,s):root(file).write_bytes((s.rstrip()+'\n').encode('utf-8'))
def put(file,L,fields=None):
    if not isinstance(L,(tuple,list)):L=list(L)
    assert L or fields,file
    if fields is None:fields=list(dict.fromkeys(k for z in L for k in z))
    tpl=K/'templates'/file
    if tpl.exists():
        with tpl.open(encoding='utf-8-sig',newline='') as f:req=next(csv.reader(f))
        assert set(req)<=set(fields),(file,set(req)-set(fields))
        fields=req+[k for k in fields if k not in req]
    with root(file).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fields,lineterminator='\n')
        writer.writeheader()
        for z in L:
            if any(isinstance(x,float) and not math.isfinite(x) for x in z.values()):raise ValueError((file,z))
            writer.writerow(z)
def avg(xs):
    xs=list(xs)
    return math.fsum(xs)/len(xs) if xs else None
def weighted(x,w):
    a=list(x);b=list(w)
    assert len(a)==len(b)
    return math.fsum(i*j for i,j in zip(a,b))/math.fsum(b) if math.fsum(b)>0 else None
def close(a,b,eps=1.e-6):assert abs(float(a)-float(b))<=eps,(a,b,eps)
def pathref(p):return Path(p).relative_to(R).as_posix()
