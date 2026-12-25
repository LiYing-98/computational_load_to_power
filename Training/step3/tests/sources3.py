"""独立补充输入指纹复核，不提取缓存。"""
from pathlib import Path
import csv,hashlib,zipfile,argparse
from collections import Counter
def verify(R,O):
 info={}
 for name in ['cost','events','events_review','mech']:
  with (O/'audit'/('up_'+name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
   for r in csv.DictReader(f):
    s=r['path'] if not r['path'].startswith('http') else r['locator']
    if s in info:assert info[s]==r['sha256']
    info[s]=r['sha256']
 with (O/'audit/raw_archive.csv').open(encoding='utf-8-sig') as f:info['CPU/step2/01_data/raw/dataset.zip']=next(csv.DictReader(f))['archive_sha256']
 bad=[]
 for s,h in info.items():
  name,_,mem=s.partition('#')
  p=R.parent/name[2:] if name.startswith('W/') else R/name
  if mem:
   with zipfile.ZipFile(p) as z:x=hashlib.sha256(z.read(mem)).hexdigest()
  else:
   with p.open('rb') as f:x=hashlib.file_digest(f,'sha256').hexdigest()
  if x!=h:bad.append(s)
 print('additional inputs',len(info),'different',len(bad))
 assert not bad,bad[:2]
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--repo',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
 a=ap.parse_args();verify(a.repo.resolve(),a.out.resolve())
