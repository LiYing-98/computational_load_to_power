"""Fresh 98-case default runs. No diagnostic exports read."""
from pathlib import Path
import argparse,json,gzip,hashlib
from .guard import protect
from ..cli import load_case
from ..src.backend import simulate_period
from ..src.schema import N,save

def run(out):
    protect()
    e=out/'evidence/nohost'
    e.mkdir(parents=True,exist_ok=False)
    idx={}
    for p in sorted((N.with_name('revision_1_3_1')/'cases').glob('*.json'),key=lambda p:p.stem):
        x=load_case(p)
        assert 'emit_host_power' not in x['config']
        z=simulate_period(**x)
        data=json.dumps(z,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        (e/(p.stem+'.json.gz')).write_bytes(gzip.compress(data,compresslevel=5,mtime=0))
        idx[p.stem]=dict(input=hashlib.sha256(p.read_bytes()).hexdigest(),output=hashlib.sha256(data).hexdigest(),
                         segments=len(z['segments']),center_kWh=z['summary']['center_kWh'])
    save(e/'index.json',idx)
    print(len(idx),'default-mode cases')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args().out.resolve())
