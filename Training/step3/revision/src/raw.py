"""Recreate the original common linear time mesh without classification."""
import sys,argparse,os,csv,json,numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
def cli():
 a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=Path('.'));a.add_argument('--repo',type=Path,default=Path('../../..'));args=a.parse_args();return args.repo.resolve(),args.out.resolve()
def setup(R):
 sys.path.insert(0,str(R/'Training/step3/src'))
 import traces
 return traces
def load(O,key,R):
 M=setup(R)
 x=M.Trace.__new__(M.Trace)
 with np.load(O/'.runtime/mesh'/(key+'.npz')) as z:x.e=z['e'];x.p=z['p'];x.ok=z['ok'];x.slope=z['slope'];x.dt=float(z['dt']);x.n=int(z['n'])
 x.end=x.e[-1];x.key=key;x.s=key.startswith('N');x.isB=False;x.w=np.diff(x.e);x.mid=x.e[:-1]+.5*x.w;x.v=x.w*x.ok
 x.V=M.prefix(x.v);x.J=M.prefix(x.p*x.v);x.sec=x.V[-1];x.mu=x.J[-1]/x.sec
 x.g0,x.g1=M.segments(~x.ok)
 return x
def process(v):
 r,R,O=v;M=setup(R)
 key=r['run_id'];streams=M.rawdata(r,R)
 # Trace(cut=...) skips the unrelated per-card variation diagnostics.
 x=M.Trace(r,streams,max(s[0][-1] for s in streams))
 assert abs(x.end-r['span'])<1e-3
 np.savez(O/'.runtime/mesh'/(key+'.npz'),e=x.e,p=x.p,ok=x.ok,slope=x.slope,dt=x.dt,n=x.n)
 return key
if __name__=='__main__':
 R,O=cli();M=setup(R)
 (O/'.runtime/mesh').mkdir(parents=True,exist_ok=True)
 files=list(M.catalogue(R))
 runs=sorted([i for i in files if i['quality']!='PASS_LIMITED'],key=lambda r:(r['source']!='X04',r['task'],r['n'],r['run_id']))
 assert len(runs)==168 and len(files)==297
 with ProcessPoolExecutor(3) as executor:
  for j,key in enumerate(executor.map(process,[(r,R,O) for r in runs])):
   if j%20==0: print(j,key,flush=True)
 print('mesh complete')
