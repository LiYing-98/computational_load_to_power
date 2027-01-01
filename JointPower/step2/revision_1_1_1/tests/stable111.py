"""Portable writer for generated evidence; archival readers never transform original bytes."""
import csv,io,os,json,math,gzip,tempfile
from pathlib import Path

def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,indent=1,separators=(',',': ')).encode('utf8')

def atomic(path,data):
    path=Path(path)
    if not isinstance(data,bytes) or path.is_symlink():raise ValueError('atomic write requires bytes and a normal output path')
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name+'.',suffix='.work')
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def unique(pairs):
    if len(pairs)!=len(dict(pairs)):raise ValueError('duplicate key')
    return dict(pairs)
def finite(s):
    num=float(s)
    if not math.isfinite(num):raise ValueError('nonfinite number')
    return num
def loads(data):
    return json.loads(data,object_pairs_hook=unique,parse_constant=finite,parse_float=finite)
def load_json(path):
    path=Path(path)
    data=path.read_bytes()
    return loads(gzip.decompress(data) if path.suffix=='.gz' else data)
def compressed(raw,level=6):
    out=io.BytesIO()
    with gzip.GzipFile(filename='',fileobj=out,compresslevel=level,mode='wb',mtime=0) as f:f.write(raw)
    return out.getvalue()
def table(data):
    out=io.StringIO(newline='')
    w=csv.DictWriter(out,list(data[0]),quoting=csv.QUOTE_MINIMAL,lineterminator='\r\n')
    w.writeheader();w.writerows(data)
    return out.getvalue().encode('utf-8-sig')
def require_bytes(p,data):
    if p.read_bytes()!=data:raise ValueError('noncanonical or stale '+p.name)
def save_text(p,s,*args,**kw):
    enc=kw.get('encoding',args[0] if args else 'utf8')
    if enc.lower().replace('-','') not in ('utf8','utf8sig'):raise ValueError(enc)
    atomic(p,s.encode(enc))
