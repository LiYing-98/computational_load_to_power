"""Plain data interchange between the REC process harness and offline verifier."""
from rec_plan import *
import base64,gzip

def fp(p):
    return dict(sha256=sha(p),bytes=p.stat().st_size)
def runid(d):
    return read(d/'binding.json')['lock']['id'] if (d/'binding.json').is_file() else None
def encode(p):
    return base64.b64encode(p.read_bytes()).decode('ascii')
def snap(d,full=False):
    table={p.relative_to(d).as_posix():p for p in sorted(d.rglob('*')) if p.is_file()}
    x=dict(files={k:fp(p) for k,p in table.items()},run_id=runid(d),
           pointer=read(table['committed.json']) if 'committed.json' in table else None)
    if full:
        x.update(data={k:encode(p) for k,p in table.items() if k not in
            ['selection.json.gz','deployments.json.gz','effective.json','binding_ledger.csv']})
    return x
def implementation():
    files=[N/'tests/log111_identity.py',N/'run.py',N/'__init__.py',*sorted((N/'src').glob('*.py')),
           *(N/'configs'/(key+'.json') for key in ('C','hosts_C','site_C','precision')),
           *(N/'tests'/('rec_'+k+'.py') for k in ('plan','data','worker','run'))]
    return {p.relative_to(N).as_posix():sha(p) for p in files}
def writeobs(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    atomic(path,compressed(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()))
def pairs(items):
    z=dict(items)
    if len(items)!=len(z):raise ValueError('duplicate key')
    return z
def finite(k):raise ValueError('non-finite '+str(k))
def parse(raw):
    return json.loads(raw,parse_constant=finite,object_pairs_hook=pairs)
def readobs(path):return parse(gzip.decompress(path.read_bytes()))

