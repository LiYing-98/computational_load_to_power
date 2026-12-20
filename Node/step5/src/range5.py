from common5 import *
from concurrent.futures import ThreadPoolExecutor
import urllib.request as url, time
D=R/'.runtime/raw'
def pick(f):
 x=json.loads((R/f).read_bytes())['files']
 return min((a for a in x if a['key'].endswith(('.parquet','.zip'))),key=lambda a:a['key'])
def chunk(item):
 key,u,start,end=item;file=D/key
 if file.exists()and file.stat().st_size==end-start+1:return
 file.parent.mkdir(exist_ok=True,parents=True)
 for i in range(3):
  try:
   with url.urlopen(url.Request(u,headers={'User-Agent':'Research-Data-Review/1.0','Accept-Encoding':'identity','Range':f'bytes={start}-{end}'}),timeout=70)as h:
    assert h.status==206 and h.headers['Content-Range'].startswith(f'bytes {start}-{end}/'),(h.status,h.headers.get('Content-Range'))
    b=h.read(end-start+2);assert len(b)==end-start+1
    file.write_bytes(b);save(str(file)+'.meta',dict(sha256=sha(file),start=start,end=end,url=u,status=h.status,checked=now()))
    print(key,len(b),flush=True);return
  except Exception as e:err=str(e)[:100];time.sleep(.7*(i+1))
 print('fail',key,err,flush=True)
def batch(items):
 with ThreadPoolExecutor(5)as pool:list(pool.map(chunk,items))
def download(keys):
 items=[];allfiles=[]
 for k in keys:
  obj=pick('.runtime/raw/'+k if k in ('cotZen','ipmi')else '../step4/.runtime/h100/'+k+'.json')
  u=obj['links']['self'];n=obj['size'];sig=obj['checksum'].split(':')[-1]
  if k=='cotZen':
   items.append((k+'.end',u,n-1048576,n-1));continue
  target=D/(k+'.parquet')
  if target.exists()and hashlib.md5(target.read_bytes()).hexdigest()==sig:continue
  queue=[('parts/'+k+str(i),u,i,min(i+7999999,n-1))for i in range(0,n,8000000)]
  items.extend(queue);allfiles.append((target,queue,sig,u))
 batch(items)
 for target,queue,sig,u in allfiles:
  if not all((D/k).exists()for k,*_ in queue):continue
  b=b''.join((D/k).read_bytes()for k,*_ in queue)
  assert hashlib.md5(b).hexdigest()==sig
  target.write_bytes(b);save(str(target)+'.meta',dict(url=u,sha256=sha(target),md5=sig,size=len(b),checked=now()))
if __name__=='__main__':download(sys.argv[1:]or ['ipmi','nv','cotZen','sensor'])
