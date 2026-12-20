from range5 import *
import struct,io,zipfile,zlib
z=pick('.runtime/raw/cotZen');u=z['links']['self'];n=z['size']
class Tail(io.BytesIO):
 def seek(self,p,w=0):
  if w==0:return super().seek(p-self.diff)+self.diff
  return super().seek(p,w)+self.diff
 def tell(self):return super().tell()+self.diff
def central():
 f=D/'cot.cd';assert f.is_file()
 b=Tail(f.read_bytes());b.diff=n-f.stat().st_size
 with zipfile.ZipFile(b)as v:info=v.infolist()
 return [r for r in info if r.filename.endswith(('_pdu.json','_gpu.json'))]
def selected():
 import re
 info=central()
 groups=defaultdict(list)
 for r in info:
  groups[re.sub(r'run_?[0-9]+','run_',r.filename.rsplit('_',1)[0])].append(r)
 print('archives',len(info),'keys',len(groups))
 for k,v in list(groups.items())[:2]:print(k,len(v))
 return info,groups
def fetch(records):
 ranges=[]
 for rec in sorted(records,key=lambda x:x.header_offset):
  s=rec.header_offset;e=s+rec.compress_size+len(rec.filename.encode())+256
  if ranges and s-ranges[-1][3]<900000 and e-ranges[-1][2]<4000000:ranges[-1][3]=e
  else:ranges.append(['cot'+str(s)+'.block',u,s,e])
 print('requested',len(ranges),sum(x[3]-x[2]for x in ranges),flush=True);batch(ranges)
def load(rec):
 a=rec.header_offset
 for f in D.glob('cot*.block'):
  i=a-int(f.stem[3:])
  if i<0 or i+rec.compress_size>=f.stat().st_size:continue
  buffer=f.read_bytes()
  assert buffer[i:i+4]==b'PK\x03\x04'
  v,w=struct.unpack_from('<HH',buffer,i+26);b=i+30+v+w
  assert buffer[i+30:i+30+v].decode()==rec.filename
  data=buffer[b:b+rec.compress_size]
  if rec.compress_type==8:data=zlib.decompress(data,-15)
  assert zlib.crc32(data)==rec.CRC and len(data)==rec.file_size
  return json.loads(data)
 raise ValueError('missing byte range')
if __name__=='__main__':
 if '--fetch'in sys.argv:
  start=struct.unpack_from('<L',(D/'cotZen.end').read_bytes(),1048576-6)[0]
  chunk(('cot.cd',u,start,n-1))
 info,g=selected()
 if "--sample" in sys.argv:fetch(g[sorted(g)[0]])
 if "--metric" in sys.argv:
  b=Tail((D/'cot.cd').read_bytes());b.diff=n-len(b.getvalue())
  m=[q for q in zipfile.ZipFile(b).infolist()if '/boolq/' in q.filename and 'Llama' in q.filename and q.filename.endswith('TokenSkip/0.1/samples/metrics.json')]
  assert len(m)==10;fetch(m)
