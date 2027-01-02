"""Read-only handoff inspection. Report text correspondence and full structured-material checks, without distributing attachments."""
from base import *
from xml.etree import ElementTree as ET
from collections import Counter
import re,zipfile,io,gzip,unicodedata
def recv(k,e):
 h=k/'handover';pkg=[]
 for f in sorted(k.rglob('*')):
  if not f.is_file():continue
  data=f.read_bytes();z=dict(path=f.relative_to(k).as_posix(),size=len(data),sha256=hashlib.sha256(data).hexdigest())
  if f.suffix=='.gz':data=gzip.decompress(data);z['decompressed']=len(data)
  z['type']=f.name.removesuffix('.gz').split('.')[-1]
  if z['type']=='json':
   obj=json.loads(data);z['units']=len(obj)
  elif z['type']=='docx':
   with zipfile.ZipFile(io.BytesIO(data)) as doc:
    assert doc.testzip()==None
    tree=ET.fromstring(doc.read('word/document.xml'))
    paras=[''.join(t.text or '' for t in p.findall('.//{*}t')) for p in tree.findall('.//{*}p')]
    z['units']=len(paras);word='\n'.join(paras)
  elif z['type']=='csv':
   a=list(csv.reader(io.StringIO(data.decode('utf-8-sig'),newline='')));z['units']=len(a)-1;z['columns']=len(a[0])
   assert all(len(x)==z['columns'] for x in a)
  else:z['units']=len(data.decode('utf-8-sig').splitlines())
  pkg.append(z)
 assert len(pkg)==95
 md=next(h.glob('JointPower*.md')).read_text('utf-8-sig')
 def norm(x):return ''.join(re.findall('[一-龥A-Za-z0-9]',unicodedata.normalize('NFKC',x)))
 a=norm(re.sub(r'\]\([^)]+\)',']',md));b=norm(word)
 common=['JP2R-state-4','S8R2.1','raw_ratio_v2','JP-annual-1.0','inspect_inputs','resolve_bindings','simulate_annual','resume_annual','query_window','104476','15.005264379','1083.3021','1240.007962','formal=false','1.263089']
 check={s:[norm(s) in a,norm(s) in b] for s in common}
 shared={a[i:i+10] for i in range(len(a)-9)}
 wset={b[i:i+10] for i in range(len(b)-9)}
 facts=dict(files=len(pkg),type_counts=dict(Counter(x['type'] for x in pkg)),md_chars=len(a),docx_chars=len(b),md_10gram_containment=len(shared&wset)/len(shared),word_10gram_containment=len(shared&wset)/len(wset),tokens_md_docx=check,decision=js(h/'FREEZE.json')['decision'],frozen_commit=js(h/'FREEZE.json')['commit'])
 write(e/'received.csv',pkg);dump(e/'handoff.json',facts);print(facts)
if __name__=='__main__':recv(*map(Path,sys.argv[1:]))
