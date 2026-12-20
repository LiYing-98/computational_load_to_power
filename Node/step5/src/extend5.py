from chunks5 import *
from range5 import batch,pick,D as raw
import pyarrow as pa
ref=pd.Timestamp('2026-03-02T00:00Z')
def span():
 q=pq.ParquetFile(Chunks('turbo'),pre_buffer=False);m=q.metadata
 return [i for i in range(m.num_row_groups)if any((m.row_group(i).column(0).statistics.max-ref).total_seconds()>=s-2 and (m.row_group(i).column(0).statistics.min-ref).total_seconds()<s+902 for s in range(0,86400,10800))]
def blocks():
 f=Chunks('turbo');m=pq.ParquetFile(f,pre_buffer=False).metadata;u=pick(H/'turbo.json')['links']['self']
 for i in span():
  if i<3:continue
  for a,b in [(0,0),(4,4),(7,7),(16,16)]:
   s=m.row_group(i).column(a);t=m.row_group(i).column(b)
   yield (f'turbo/q{i}_{a}',u,s.dictionary_page_offset,t.dictionary_page_offset+t.total_compressed_size-1)
def cpu():
 f=Chunks('turbo')
 for k,u,a,b in blocks():
  p=raw/k;meta=json.loads(Path(str(p)+'.meta').read_bytes())
  assert meta['sha256']==sha(p)and meta['start']==a and meta['end']==b and u==meta['url']
  f.chunks.append((a,p.read_bytes()))
 q=pq.ParquetFile(f,pre_buffer=False);ss=[]
 for i in span():
  t=q.read_row_group(i,columns=['timestamp','host','package','package_power_watt'],use_threads=False)
  t=t.filter(pc.and_(pc.is_in(t['host'],value_set=pa.array(fq)),pc.is_valid(t['package_power_watt'])))
  ss.append(t.to_pandas())
 return pd.concat(ss,ignore_index=True)
if __name__=='__main__':
 jobs=list(blocks());print(len(jobs),sum(b-a+1 for _,_,a,b in jobs),flush=True);batch(jobs)
 print(len(cpu()))
