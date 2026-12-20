from common5 import *
import io,pyarrow.parquet as pq, pyarrow.compute as pc,pandas as pd,numpy as np
D=R/'.runtime/raw';H=R/'../step4/.runtime/h100'
hosts=['dgx003','dgx004','dgx005','gpu001','gpu002','gpu003','gpu004']
fq=[h+'.hpc.rd.areasciencepark.it'for h in hosts]
def generate(force=False):
 for name in ['sensor','ipmi','nv']:
  f=D/(name+'.parquet');f2=D/(name+'_quick.parquet')
  sig=sha(f);assert sig==json.loads(Path(str(f)+'.meta').read_bytes())['sha256']
  if f2.exists()and not force and Path(str(f2)+'.sha').read_text()==sig+sha(__file__)+sha(f2):continue
  ss=[];p=pq.ParquetFile(f)
  for batch in p.iter_batches(batch_size=500000):
   t=batch
   import pyarrow as pa
   t=t.filter(pc.is_in(t['host'],value_set=pa.array(fq)))
   if name=='sensor':
    t=t.filter(pc.or_(pc.is_in(t['unit'],value_set=pa.array(['RPM','W'])),pc.is_in(t['name'],value_set=pa.array(['System_Board_Inlet_Temp','System_Board_Exhaust_Temp']))))
    z=t.to_pandas();z.loc[z.unit=='RPM','name']='fan'
    z=z.groupby(['host','name','timestamp'],as_index=False,sort=False).value.agg(['mean','count'])
   elif name=='ipmi':z=t.filter(pc.equal(t['unit'],'W')).to_pandas()
   else:z=t.select(['host','timestamp','index','name','memory_used','utilization_gpu','temperature_gpu','power_draw']).to_pandas()
   ss.append(z)
  v=pd.concat(ss,ignore_index=True)
  if name=='sensor':
   v['v']=v['mean']*v['count'];v=v.groupby(['host','name','timestamp'],as_index=False)[['v','count']].sum();v['value']=v.v/v['count']
  print(name,len(v),v.groupby(['host',{'sensor':'name','ipmi':'psu_id','nv':'name'}[name]]).size().to_dict() if name!='sensor'else v.name.unique(),flush=True)
  v.to_parquet(f2,index=False);save(str(f2)+'.sha',sig+sha(__file__)+sha(f2))
if __name__=='__main__':generate(True)
