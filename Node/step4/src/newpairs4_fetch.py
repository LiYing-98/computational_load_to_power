"""Fetch only missing pinned evidence. Does not execute third-party scripts."""
from common4 import *
import urllib.request as ur
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
root=(R/'.runtime/newpairs').resolve()
def fetch(row):
 u=row['url'];p=(root/row['local']).resolve()
 assert p.is_relative_to(root) and p!=root and '.git'not in p.parts
 assert urlparse(u).scheme=='https'and urlparse(u).netloc in {'raw.githubusercontent.com','zenodo.org'}
 m=int(row['size']);assert 0<m<3_000_000
 if not p.exists():
  with ur.urlopen(ur.Request(u,headers={'User-Agent':'researcher-power-study'}),timeout=60)as s:
   blob=s.read(m+1)
  if len(blob)!=m or hashlib.sha256(blob).hexdigest()!=row['sha256']:raise ValueError(row['local'])
  p.parent.mkdir(exist_ok=True,parents=True)
  with p.open('xb')as f:f.write(blob)
 if sha(p)!=row['sha256']:raise ValueError(row['local'])
 return m
if __name__=='__main__':
 rows=read('newpairs/input_manifest.csv')
 assert len(rows)==len({x['local']for x in rows})==140
 with ThreadPoolExecutor(max_workers=4) as pool:
  print('Checked artifacts',len(rows),'bytes',sum(pool.map(fetch,rows)))
