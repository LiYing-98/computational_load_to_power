"""Read only the preverified blocks of Step4. Original sparse reader from src/orfeo4.py."""
from meters5 import *
D=H
class Chunks(io.RawIOBase):
 def __init__(self,k):
  self.pos=0;self.chunks=[(0,b'PAR1')]
  for f in [D/(k+('.meta'if k=='turbo'else'.footer')),*D.glob(k+'*.data')]:
   rec=json.loads(f.with_suffix(f.suffix+'.meta.json').read_bytes())
   a,b,self.n=map(int,re.findall(r'\d+',rec['content_range']))
   assert b-a+1==f.stat().st_size and rec['sha256']==sha(f)
   if f.suffix=='.data':assert rec['requested']==f'bytes={a}-{b}'
   self.chunks.append((a,f.read_bytes()))
 def tell(self):return self.pos
 def readable(self):return True
 def seekable(self):return True
 def seek(self,n,whence=0):
  self.pos=[n,self.pos+n,self.n+n][whence]
  return self.pos
 def read(self,n=-1):
  if n<0:n=self.n-self.pos
  for a,b in self.chunks:
   if a<=self.pos and a+len(b)>=self.pos+n:
    start=self.pos-a;self.pos+=n;return b[start:start+n]
  raise ValueError((self.pos,n))
