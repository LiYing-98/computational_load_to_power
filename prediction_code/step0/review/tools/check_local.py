"""Read-only, local-only SHA-256 verification of linked raw files. No model imports or writes."""
import csv,hashlib,argparse
from pathlib import Path
def run():
 ap=argparse.ArgumentParser(description=__doc__)
 for k in ('run','review','port'):ap.add_argument('--'+k,type=Path,required=True)
 ap.add_argument('--id',action='append',dest='tests',help='test_id in raw_index.csv. Repeat for several.')
 x=ap.parse_args()
 roots={'RUN':x.run.resolve(),'REVIEW':x.review.resolve(),'PORT':x.port.resolve(),'LAB':(x.run/'lab').resolve()}
 with (x.review/'evidence/raw_index.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
 requested=set(x.tests or [])
 found=set();files={};n=0;errors=0
 for i in rows:
  k=i['test_id']
  if requested and k not in requested:continue
  n+=1;found.add(k)
  r=roots[i['root']];p=(r/i['path']).resolve()
  if p not in files:
   if not p.is_relative_to(r) or not p.is_file():files[p]=None
   else:
    with p.open('rb') as f:files[p]=hashlib.file_digest(f,'sha256').hexdigest()
  if files[p]!=i['sha256']:
   errors+=1;print('FAIL',k,i['root'],i['path'])
 print('ids',len(found),'links',n,'files',len(files),'errors',errors,'unknown ids',sorted(requested-found))
 return int(errors>0 or n==0 or bool(requested-found))
if __name__=='__main__':raise SystemExit(run())
