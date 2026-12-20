"""Recover named third-party supporting objects using their original public URLs. No executable code is run."""
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlparse
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
import sys,json,hashlib,csv,time,datetime,re
R=Path(__file__).resolve().parents[1]
T=R/'.runtime'/'trace'
def checksum(b):return hashlib.sha256(b).hexdigest()
def fetch(item):
 name,url,byte_range=item[:3];expected=item[3] if len(item)>3 else ''
 if not re.fullmatch(r'[\w.-]+',name)or not name[0].isalpha()or urlparse(url).scheme!='https':raise ValueError(name)
 dst=T/name;meta=T/(name+'.info')
 if dst.is_file()and meta.is_file():
  d=json.loads(meta.read_bytes())
  assert d['url']==url and d['byte_range']==byte_range
  if d['sha256']==checksum(dst.read_bytes()) and (not expected or d['sha256']==expected):return 'cached '+name
 headers={'User-Agent':'NodePowerStudies/1.0 Research','Accept-Encoding':'identity'}
 if byte_range:headers['Range']='bytes='+byte_range
 for i in range(3):
  try:
   with urlopen(Request(url,headers=headers),timeout=42)as res:
    if byte_range and res.status!=206:raise ValueError('Range unsupported')
    cap=96*1024**2
    if int(res.headers.get('Content-Length')or 0)>cap:raise ValueError('Above per-request limit')
    b=res.read(cap+1)
    if len(b)>cap:raise ValueError('Above per-request limit')
    if expected and checksum(b)!=expected:raise ValueError('Fingerprint mismatch')
    info=dict(name=name,url=url,byte_range=byte_range,status=res.status,content_range=res.headers.get('Content-Range',''),published=res.headers.get('Last-Modified',''),bytes=len(b),sha256=checksum(b),obtained_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    dst.write_bytes(b);meta.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    return f'{name} {len(b)} '+info['content_range']
  except Exception as e:
   err=str(e)[:120]
   if isinstance(e,ValueError)or isinstance(e,HTTPError)and e.code in (404,403,401,429):break
   time.sleep(i+1)
 return f'error {name} {err}'
def main():
 T.mkdir(exist_ok=True,parents=True)
 if len(sys.argv)>1 and sys.argv[1] in ('--recover','--core'):
  with (R/'trace'/'inputs.csv').open(encoding='utf-8-sig')as fp:items=[[x[k]for k in ('name','url','byte_range','sha256')]for x in csv.DictReader(fp)]
  if sys.argv[1]=='--core':
   items=[x for x in items if x[0].startswith(('T_','K'))]
  if not (R.parent/'step3/evidence/raw/N04').exists():
   items.append(['KIT.pdf','https://publikationen.bibliothek.kit.edu/1000191383/177131571','','900e2c518c086021fec6851b35619408554c1c74a20911ac028f9e83ebda7645'])
 else:
  items=[(i+'|').split('|')[:3]for i in sys.argv[1:]]
 with ThreadPoolExecutor(max_workers=4)as pool: status=list(pool.map(fetch,items))
 print('\n'.join(status),flush=True)
 if any(x.startswith('error ')for x in status):sys.exit(1)
if __name__=='__main__':main()
