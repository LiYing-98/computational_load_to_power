"""Build local sign-off manifests and deterministic logical row-block index."""
import csv,sys,io,hashlib,json,re,os
from pathlib import Path
from urllib.parse import unquote
from itertools import islice
S=Path(__file__).resolve().parents[1]
D=S/'reproducibility'
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def r(p):return p.relative_to(S).as_posix()
def save(name,v):
 with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,v[0].keys());w.writeheader();w.writerows(v)
def cache():
 for branch in ['node','boards','survey']:
  for p in sorted((S/'.runtime'/branch).rglob('*')):
   if p.is_file() and not any(a in ['scratch','recheck','rebuild'] or a.startswith('git_') for a in p.relative_to(S).parts):
    yield dict(path=r(p),bytes=p.stat().st_size,sha256=digest(p))
def deliver():
 for p in sorted(S.rglob('*')):
  if any(a in ('.runtime','Training_step2_kit','__pycache__') for a in p.relative_to(S).parts):continue
  if p.is_file() and r(p) not in ('reproducibility/outputs.csv','reproducibility/verify.log','reproducibility/final.json'):yield p
def index():
 blocks=[];counts=[]
 for p in deliver():
  if p.suffix!='.csv' or p.parent==D and p.name in ('table_blocks.csv','counts.csv'):continue
  n=0
  with p.open(encoding='utf-8-sig',newline='') as f:
   rd=csv.reader(f,strict=True);hdr=next(rd)
   assert len(hdr)==len(set(hdr)),p
   while rows:=list(islice(rd,1000)):
    assert all(len(a)==len(hdr) for a in rows),p
    if p.stat().st_size>=450000:
     stream=io.StringIO(newline='');cw=csv.writer(stream,lineterminator='\n')
     cw.writerows([hdr]+rows)
     field=next((k for k in ('run_id','window_id','contrast_id','source_id','source_row','hardware_id','path') if k in hdr),hdr[0]);i=hdr.index(field)
     blocks.append(dict(table=r(p),first=n+1,last=n+len(rows),field=field,first_key=rows[0][i],last_key=rows[-1][i],normalized_sha256=hashlib.sha256(stream.getvalue().encode()).hexdigest(),scope='本地索引，受限原件勿发布'))
    n+=len(rows)
  counts.append(dict(table=r(p),rows=n,fields=len(hdr),bytes=p.stat().st_size,sha256=digest(p)))
 save('counts.csv',counts);save('table_blocks.csv',blocks)
 print('indexed',len(counts),'tables;',len(blocks),'blocks')
def check():
 for p in deliver():
  if p.suffix=='.md':
   for link in re.findall(r'\]\(([^)\n]+)\)',p.read_text(encoding='utf-8-sig')):
    if link.startswith(('http','#')):continue
    dest=(p.parent/unquote(link.split('#')[0])).resolve()
    assert dest.is_relative_to(S) and dest.is_file(),(r(p),link)
 with (D/'table_blocks.csv').open(encoding='utf-8-sig') as f:
  groups={}
  for a in csv.DictReader(f):groups.setdefault(a['table'],[]).append(a)
 for file,parts in groups.items():
  with (S/file).open(encoding='utf-8-sig',newline='') as f:
   rd=csv.reader(f);h=next(rd);n=0
   for a in parts:
    assert int(a['first'])==n+1;buf=io.StringIO(newline='');w=csv.writer(buf,lineterminator='\n');w.writerow(h)
    while n<int(a['last']):w.writerow(next(rd));n+=1
    assert hashlib.sha256(buf.getvalue().encode()).hexdigest()==a['normalized_sha256']
   assert next(rd,None) is None
 print('verified all Markdown targets and row blocks',len(groups))
if __name__=='__main__':
 if sys.argv[1]=='index':
  save('cache.csv',list(cache()));index();check()
 elif sys.argv[1]=='seal':
  check();items=[dict(path=r(p),bytes=p.stat().st_size,sha256=digest(p)) for p in deliver()];save('outputs.csv',items)
  print('sealed',len(items))
 elif sys.argv[1]=='check':check()
