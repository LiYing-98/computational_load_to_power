"""Optional retrieval of published S15b seeds. Never needed for a warm rebuild."""
from pathlib import Path
import urllib.request, hashlib, json, re, time, concurrent.futures
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'.runtime/boards'
SRC=ROOT.parents[1]/'Node/step2/evidence/raw'
base='https://raw.githubusercontent.com/harvard-edge/cs249r_book/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper/data/gpu-energy-seeds/'

def get(seed,run,file,expected):
    if not re.fullmatch(r"[ah][0-9]+-[0-9]+T[0-9]+Z-[0-9]+",run):
        raise ValueError('unexpected run id')
    path=DEST/('seed-'+str(seed))/run/file
    if path.is_file():
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected:
            raise ValueError('cached hash mismatch')
        return data
    url=f"{base}seed-{seed}/{run}/{file}".replace(f"/{run}/",f"/runs/{run}/")
    for retry in range(3):
        try:
            with urllib.request.urlopen(url,timeout=15) as remote:
                data=remote.read(1500000)
            if hashlib.sha256(data).hexdigest()!=expected:
                raise ValueError('archive hash differs from published file')
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open('xb') as f:
                f.write(data)
            return data
        except (TimeoutError,urllib.error.URLError) as exc:
            if retry==2: raise
            time.sleep(retry+1)

def recover(req):
    seed,e=req
    manifest=json.loads(get(seed,e['run'],'manifest.json',e['manifest_sha256']))
    get(seed,e['run'],'trials.jsonl',manifest['trials_sha256'])
    print('verified',seed,e['run'],flush=True)
if __name__=='__main__':
    tasks=[]
    for seed in (2193,2198):
        source=json.loads((SRC/f'A4seed{seed}_summary.provenance.json').read_bytes())
        tasks.extend((seed,e) for e in source['runs_used'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(recover,tasks))
