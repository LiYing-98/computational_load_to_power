"""Fetch only the NLR version-2 public archive. Resume disjoint byte ranges, never log redirected URLs."""
from pathlib import Path,PurePosixPath
import csv,hashlib,json,sys,struct,time,threading,concurrent.futures as ft
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from zipfile import ZipFile
import shutil
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'01_data'
RAW=DATA/'raw'
ZIP=RAW/'dataset.zip'
TEMP=ROOT/'.runtime'/'parts'
TEMP.mkdir(parents=True,exist_ok=True)
URL='https://data.nlr.gov/system/files/312/1775845072-dataset.zip'
log=TEMP/'requests.jsonl'
lock=threading.Lock()
def record(item):
    with lock,log.open('a',encoding='utf8') as f:f.write(json.dumps(item)+'\n')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def get(name,start,end,etag=None):
    p=TEMP/name
    for attempt in range(6):
        old=p.stat().st_size if p.exists() else 0
        if old==end-start+1 and etag:return p
        if not etag and old and (TEMP/'tail.json').is_file():return json.loads((TEMP/'tail.json').read_text())
        r=f'bytes={start+old}-{end}' if etag else 'bytes=-65536'
        event=dict(utc=datetime.now(timezone.utc).isoformat(),range=r,body_bytes=0)
        try:
            with urlopen(Request(URL,headers={'Range':r,'Accept-Encoding':'identity'}),timeout=55) as response:
                h=response.headers
                tag=h.get('ETag')
                cr=h.get('Content-Range','')
                event.update(status=response.status,etag=tag,content_range=cr)
                if response.status!=206 or not cr:raise ValueError('No range support')
                total=int(cr.split('/')[-1])
                if not 990_000_000<total<=1_300_000_000:raise ValueError('Unexpected version or size')
                if not etag:start,end=total-65536,total-1
                if (etag and tag!=etag) or cr!=f'bytes {start+old}-{end}/{total}':raise ValueError('source changed')
                if not etag:old=0
                with p.open('ab' if old else 'wb') as f:
                    while True:
                        b=response.read(1024**2)
                        if not b:break
                        f.write(b)
                        event['body_bytes']+=len(b)
                if p.stat().st_size!=end-start+1:raise IOError('incomplete')
                if not etag:
                    meta=dict(total=total,etag=tag,last_modified=h.get('Last-Modified'),host=response.url.split('/')[2])
                    (TEMP/'tail.json').write_text(json.dumps(meta))
                    return meta
                return p
        except ValueError:raise
        except Exception as e:
            event['error']=type(e).__name__
            if isinstance(e,HTTPError):
                event['status']=e.code
                event['body_bytes']+=len(e.read(65536))
            print(name,attempt,event.get('status'),type(e).__name__,flush=True)
            if attempt==5:raise RuntimeError('Range fetch failed for '+name) from None
            time.sleep(2+2*attempt)
        finally:record(event)
def inventory(f):
    with ZipFile(f) as z,(DATA/'archive_inventory.csv').open('w',encoding='utf-8-sig',newline='') as o:
        w=csv.writer(o);w.writerow('member bytes compressed_bytes mtime_zip_local crc32 method directory treatment'.split())
        total=0
        for i in z.infolist():
            p=PurePosixPath(i.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in i.filename or ':' in i.filename:raise ValueError('unsafe member')
            total+=i.file_size
            w.writerow([i.filename,i.file_size,i.compress_size,'%04d-%02d-%02dT%02d:%02d:%02d'%i.date_time,'%08x'%i.CRC,i.compress_type,int(i.is_dir()),'stream on demand' if 'inference_' in i.filename or 'README' in i.filename else 'inventory only unless cited as boundary evidence'])
        print('central directory',len(z.infolist()),'uncompressed',total,flush=True)
        return len(z.infolist()),total
def main():
    if ZIP.is_file():
        print('Already local',sha(ZIP));return
    if shutil.disk_usage(ROOT).free<5*10**9:raise OSError('space')
    m=get('tail',0,65535);print(m,flush=True)
    n=m['total'];tag=m['etag']
    tail=(TEMP/'tail').read_bytes();i=tail.rfind(b'PK\x05\x06')
    if i<0:raise ValueError('end directory')
    cd=struct.unpack_from('<I',tail,i+16)[0]
    if cd==4294967295:
        j=tail.rfind(b'PK\x06\x06')
        cd=struct.unpack_from('<Q',tail,j+48)[0]
    end=min(cd,n-len(tail))
    assert 0< n-end < 100_000_000
    tmp=RAW/'dataset.part'
    with tmp.open('wb') as o:
        o.seek(end)
        if end<n-len(tail):o.write(get('cd',end,n-len(tail)-1,tag).read_bytes())
        o.write(tail)
    counts=inventory(tmp)
    if '--inventory-only' in sys.argv:return
    step=12*1024**2
    def part(s):
        e=min(s+step,end)-1
        return s,get(str(s),s,e,tag)
    with tmp.open('r+b') as f,ft.ThreadPoolExecutor(6) as pool:
        futures=[pool.submit(part,s) for s in range(0,end,step)]
        for k,future in enumerate(ft.as_completed(futures)):
            s,p=future.result()
            f.seek(s);f.write(p.read_bytes())
            if k%10==0:print('ranges',k+1,'of',len(futures),flush=True)
    assert tmp.stat().st_size==n and inventory(tmp)==counts
    print('Verifying ZIP CRC',flush=True)
    with ZipFile(tmp) as z:
        bad=z.testzip()
        if bad is not None:raise ValueError(bad)
    tmp.rename(ZIP)
    m.update(url=URL,sha256=sha(ZIP),members=counts[0],unpacked_bytes=counts[1],crc='passed',utc=datetime.now(timezone.utc).isoformat(),resource_version=2,received_bytes=sum(json.loads(l)['body_bytes'] for l in log.read_text().splitlines()))
    (DATA/'archive_receipt.json').write_text(json.dumps(m,indent=2))
    print(m,flush=True)
if __name__=='__main__':main()
