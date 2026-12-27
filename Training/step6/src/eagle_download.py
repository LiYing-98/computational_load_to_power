"""Optional public archive fetch, confined to five machine names in the training index."""
from pathlib import Path
import urllib.request as u,datetime,hashlib,json,sys,zipfile,concurrent.futures,time
root=Path(__file__).resolve().parents[1]/'.runtime/eagle'
nodes=['r103u17','r103u21','r104u29','r105u09','r105u15']
def task(key):
 h,s=key;name=f'1757117950-esif.hpc.eagle.{s}.gpu.sixnodes_{h}.csv.zip'
 assert name in (root.parent/'sources/EGL_catalog').read_text(errors='ignore')
 url='https://data.nlr.gov/system/files/301/'+name
 f=root/(s+'_'+h+'.zip')
 meta=dict(url=url,host=h,source=s,started=datetime.datetime.now(datetime.timezone.utc).isoformat(),errors=[])
 if f.is_file() and zipfile.is_zipfile(f):return
 for i in range(3):
  try:
   with u.urlopen(u.Request(url,headers={'User-Agent':'Mozilla/5.0 research-metadata'}),timeout=90) as r, f.with_suffix('.part').open('wb') as out:
    total=0;digest=hashlib.sha256()
    while b:=r.read(512*1024):
     total+=len(b);digest.update(b);out.write(b)
   assert zipfile.is_zipfile(f.with_suffix('.part'))
   f.with_suffix('.part').replace(f)
   meta.update(size=total,sha256=digest.hexdigest(),finished=datetime.datetime.now(datetime.timezone.utc).isoformat())
   print(s,h,total,flush=True);break
  except Exception as e:
   meta['errors'].append(repr(e));print(h,s,i,repr(e)[:100],flush=True);time.sleep(2+i)
 f.with_suffix('.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
if __name__=='__main__':
 root.mkdir(parents=True,exist_ok=True)
 with concurrent.futures.ThreadPoolExecutor(5) as pool:list(pool.map(task,[(h,s) for h in nodes for s in ['ilo-power','ganglia']]))
 assert len(list(root.glob('*.zip')))==10
