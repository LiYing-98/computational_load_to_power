"""Extract only the frozen comparison data. No production imports or model evaluations.
Use --record in the project, omit arguments to validate the portable extracts.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import argparse,csv,gzip,hashlib,json
N=Path(__file__).resolve().parents[1]
D=N/'audit/reg11'
K=N/'JointPower_step2_revision_1_1_执行包'
BASE_SHA='8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
FILES=('segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def digest(data):return hashlib.sha256(data).hexdigest()
def tracks():
    with (K/'reference/tracks.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    t={r['case']+'/'+r['track']:r for r in rows}
    need(len(t)==len(rows)==16,'track coverage')
    return t
def verify(manifest,items):
    need(digest(manifest)==BASE_SHA,'BASE SHA-256')
    refs=json.loads(manifest)['files']
    need(len(refs)==1711,'BASE member count')
    tr=tracks()
    need(set(items)==set(tr),'reference track membership')
    for k,v in items.items():
        need(v['files']=={f:refs[f'results/{k}/{f}'] for f in FILES},'BASE physical file metadata '+k)
        for label,path in (('summary',f'results/{k}/summary.json'),('arithmetic','audit/independent_'+k.replace('/','_')+'.json')):
            raw=v[label].encode('utf8')
            need(len(raw)==refs[path]['bytes'] and digest(raw)==refs[path]['sha256'],'BASE '+path)
    return items
def extract():
    base=N.parent/'revision'
    data=(base/'manifest.json').read_bytes()
    need(digest(data)==BASE_SHA,'refuse unexpected BASE')
    allfiles=json.loads(data)['files']
    values={k:dict(files={f:allfiles[f'results/{k}/{f}'] for f in FILES},
                   summary=(base/'results'/k/'summary.json').read_bytes().decode('utf8'),
                   arithmetic=(base/'audit'/('independent_'+k.replace('/','_')+'.json')).read_bytes().decode('utf8'))
            for k in tracks()}
    verify(data,values)
    D.mkdir(exist_ok=True,parents=True)
    for key,raw in [('manifest',data),('references',json.dumps(values,ensure_ascii=False).encode('utf8'))]:
        p=D/('baseline_'+key+'.json.gz')
        if p.exists():need(gzip.decompress(p.read_bytes())==raw,'refuse changed '+key)
        else:stable111.atomic(p,gzip.compress(raw,mtime=0))
def load():
    return verify(gzip.decompress((D/'baseline_manifest.json.gz').read_bytes()),
                  json.loads(gzip.decompress((D/'baseline_references.json.gz').read_bytes())))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--record',action='store_true');args=ap.parse_args()
    if args.record:extract()
    print('PASS',BASE_SHA,len(load()),'tracks, hashes only for raw events and four window levels')

