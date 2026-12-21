"""UTF8 JSON and CSV. Keep file errors distinct from physical conflicts."""
from pathlib import Path
from decimal import Decimal
import csv, json, math, hashlib, os, tempfile

HOME=Path(__file__).resolve().parents[1]
E=HOME/'examples'
COLUMNS=('case_id series slot start duration_s hosts cards run_cards bare_cards resident_cards '
         'inactive_cards run_W idle_W G_W C_W R_W B_W server_kW shared_kW it_kW server_kWh it_kWh '
         'mode formal status reason packages bare_W resident_W inactive_W server_lo_kW server_hi_kW').split()
def bad(token):
    raise ValueError('invalid numeric token '+token)
def numeric(token):
    x=float(token)
    if not math.isfinite(x) or Decimal(str(x))!=Decimal(token):return bad(token)
    return x
def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate field '+k)
        d[k]=v
    return d
def decode(s):
    return json.loads(s,object_pairs_hook=unique,parse_constant=bad,parse_float=numeric)
def load(p):return decode(Path(p).read_text('utf-8-sig'))
def lines(p):return [decode(s) for s in Path(p).read_text('utf-8-sig').splitlines()]
def encode(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(encode(v).encode()).hexdigest()
def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f,strict=True)
        if not r.fieldnames or len(set(r.fieldnames))!=len(r.fieldnames) or not all(r.fieldnames):
            raise ValueError('bad header')
        rr=list(r)
        if any(None in x or None in x.values() for x in rr):raise ValueError('ragged CSV')
        return rr
def cell(x):
    if type(x) in (list,dict,tuple,bool):return encode(x)
    if isinstance(x,float) and not math.isfinite(x):raise ValueError('nonfinite output')
    return x
def target(p):
    p=Path(p).resolve()
    if p.is_relative_to(HOME.parents[1]) and not p.is_relative_to(HOME):
        raise ValueError('writing outside cluster/step1 in research repo prohibited')
    if p.is_relative_to(HOME/'.runtime/kit'):raise ValueError('read-only kit')
    return p
def write(p,rows,fields=None,exclusive=False):
    p=target(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    if exclusive and p.exists():raise FileExistsError(p)
    fd,name=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8',newline='') as f:
            if p.suffix=='.csv':
                if fields is None:fields=list(dict.fromkeys(k for row in rows for k in row))
                w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
                w.writeheader()
                for row in rows:w.writerow({k:cell(row.get(k)) for k in fields})
            elif p.suffix=='.jsonl':
                for row in rows:f.write(encode(row)+'\n')
            elif p.suffix=='.json':f.write(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
            else:raise ValueError('expected .csv .json .jsonl')
        if exclusive:
            if os.name=='nt':os.rename(name,p)  # same volume, fails if destination exists
            else:os.link(name,p)
        else:os.replace(name,p)
    finally:
        Path(name).unlink(missing_ok=True)
def identity(q):
    if not isinstance(q,dict) or not isinstance(q.get('case_id'),str) or not q['case_id'].strip():
        raise ValueError('required case_id')
    return q['case_id']
def project(q,x):
    return {k:(q.get(k) if k in ('series','slot','start','duration_s') else x.get(k)) for k in COLUMNS}
def indices(qs):
    if not qs:raise ValueError('empty input')
    seen=set(); times=set()
    for q in qs:
        k=identity(q)
        if k in seen:raise ValueError('duplicate case_id '+k)
        seen.add(k)
        if 'slot' in q and 'series' in q:
            t=encode([q['series'],q['slot']])
            if t in times:raise ValueError('duplicate series/slot '+t)
            times.add(t)
