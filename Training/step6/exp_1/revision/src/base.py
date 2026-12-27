"""Paths are rooted at this source, never at process CWD. No writes to earlier stages."""
import sys,os,json,hashlib,csv,subprocess,datetime,math,collections,itertools,statistics,re
from pathlib import Path
from decimal import Decimal as D, getcontext, ROUND_FLOOR
from fractions import Fraction as Fr
from collections import Counter,defaultdict
getcontext().prec=62
if not __debug__:raise SystemExit('Assertions must stay enabled.')
B=Path(__file__).resolve().parents[1]
E=Path(os.environ.get('EXR_BASE',B.parent)).resolve()
F=Path(os.environ['EX1_FIXED']).resolve() if 'EX1_FIXED' in os.environ else B.parent.parent.parent.parent
O=Path(os.environ.get('EXR_OUT',B)).resolve()
if O==E or O==F:raise ValueError('invalid output root')
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(f):
    if isinstance(f,bytes):return hashlib.sha256(f).hexdigest()
    with Path(f).open('rb') as v:return hashlib.file_digest(v,'sha256').hexdigest()
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='')as f:
        r=csv.DictReader(f,strict=True); data=list(r)
        assert len(r.fieldnames)==len(set(r.fieldnames))and all(None not in v and None not in v.values() for v in data)
        return data
def get(n):return rows(E/'results'/n)
def at(n):
    p=(O/n).resolve()
    assert p.is_relative_to(O)
    p.parent.mkdir(parents=True,exist_ok=True)
    return p
def write(n,vals):
    vals=list(vals);assert vals,n
    keys=list(dict.fromkeys(k for v in vals for k in v))
    with at(n).open('w',encoding='utf-8-sig',newline='') as w:
        c=csv.DictWriter(w,keys,lineterminator='\n');c.writeheader()
        for v in vals:c.writerow({k:format(x,'f') if isinstance(x,D) else x for k,x in v.items()})
def read(n):return json.loads(Path(n).read_bytes())
def save(n,obj,unique=False):
    with at(n).open('x' if unique else 'w',encoding='utf-8',newline='\n')as f:
        json.dump(obj,f,ensure_ascii=False,allow_nan=False,default=str,indent=2);f.write('\n')
def text(n,s):at(n).write_bytes((s.rstrip()+'\n').encode('utf8'))
def encode(v):
    if type(v)is D:return format(v,'f')
    if type(v)is dict:return '{'+','.join(json.dumps(k)+':'+encode(x)for k,x in v.items())+'}'
    if type(v)in (list,tuple):return '['+','.join(map(encode,v))+']'
    return json.dumps(v,allow_nan=False,ensure_ascii=True)
def cli(q,root=B,entry='run.py',fixed=F,where=None,path=None,code=0):
    raw=q if type(q)==str else encode(q)
    env={k:v for k,v in os.environ.items() if not k.startswith(('REVR_','EX1_'))}
    env.update(EX1_FIXED=str(fixed),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    p=subprocess.run([sys.executable,'-B',str(root/'prototype'/entry)]+([str(path or '-')]if entry=='run.py'else []),
        cwd=where or O,env=env,input=raw.encode('utf8') if path is None else b'',capture_output=True,timeout=100)
    out=p.stdout.decode('utf8');err=p.stderr.decode('utf8')
    assert p.returncode==code,(entry,raw[:180],err[:400],out[:240])
    result=json.loads(out);assert type(result)is dict
    return result,dict(entry=entry,stdin=raw if path is None else None,file=path.name if path else None,stdout=out,stderr=err,exit=p.returncode)
def countmap(data,key):
    xs={r[key]:r for r in data};assert len(xs)==len(data)
    return xs
def close(x,y,t='1e-7'):return abs(D(str(x))-D(str(y)))<=D(t)
def kit():
    p=Path(os.environ['EXR_KIT']).resolve()
    assert all(sha(p/n)==h for n,h in read(B/'audit/begin.json')['kit'].items())
    return p
def verify_inputs():
    for r in rows(B/'audit/inputs.csv'):
        p=(E if r['stage']=='exp'else F)/r['path']
        assert sha(p)==r['expected'],p
    print('260 + 72 pinned inputs OK')
if __name__=='__main__':verify_inputs()
