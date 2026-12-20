"""Optional public acquisition. Byte ranges for assessment, no credentials or fetched executables."""
from common4 import *
import urllib.request as url,concurrent.futures as cf
D=R/'.runtime/h100';D.mkdir(parents=True,exist_ok=True)
def get(item):
 key,u,byte_range,limit=item
 f=D/key
 if f.is_file()and f.stat().st_size:return
 try:
  req=url.Request(u,headers={'User-Agent':'Research-Data-Review/1.0','Accept-Encoding':'identity',**({'Range':byte_range}if byte_range else {})})
  with url.urlopen(req,timeout=38)as res:
   if byte_range and res.status!=206:raise ValueError('range ignored '+str(res.status))
   buf=res.read(limit+1);assert len(buf)<=limit
   if byte_range:
    a,b,_=map(int,re.findall(r'\d+',res.headers.get('Content-Range')))
    if len(buf)!=b-a+1:raise ValueError('incomplete range')
   f.write_bytes(buf)
   save(f.with_suffix(f.suffix+'.meta.json'),dict(url=u,status=res.status,requested=byte_range,content_range=res.headers.get('Content-Range'),length=len(buf),sha256=sha(f)))
   print(key,len(buf),res.headers.get('Content-Range'))
 except Exception as e:print(key,str(e)[:95])
def many(items):
 with cf.ThreadPoolExecutor(4)as pool:list(pool.map(get,items))
if __name__=='__main__':
 if '--catalog'in sys.argv:
  many([('infra.pdf','https://arxiv.org/pdf/2611.22160','',30000000),('index.json','https://zenodo.org/records/19468082/files/dataset_index.json','',10000)]+[(n+'.json','https://zenodo.org/api/records/'+str(i),'',200000)for n,i in [('catalog',19468082),('turbo',19458325),('api',19462222),('sensor',19454147),('nv',19455902)]])
 if '--samples'in sys.argv:
  items=[]
  for k in ['turbo','sensor','api','nv']:
   if not (D/(k+'.json')).exists():continue
   for x in sorted(json.loads((D/(k+'.json')).read_bytes())['files'],key=lambda x:x['key']):
    if x['key'].endswith('.md'):items.append((k+'.md',x['links']['self'],'',80000))
   xs=[x for x in json.loads((D/(k+'.json')).read_bytes())['files']if x['key'].endswith('.parquet')]
   if xs:
    first=min(xs,key=lambda x:x['key'])
    items.append((k+'.footer',first['links']['self'],'bytes=-65536',65536))
  many(items)
 if '--additional'in sys.argv:many(json.loads((R/'inputs/orfeo_requests.json').read_bytes()))
