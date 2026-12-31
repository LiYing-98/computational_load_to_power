"""Run a new experiment or continue a signed Step2 checkpoint from disk."""
from pathlib import Path
import sys,os,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from JointPower.step2.src.engine import *
def main():
    a=argparse.ArgumentParser()
    a.add_argument('command',choices=['inspect','resolve','simulate','resume','query'])
    for name in ('source','config','out','checkpoint','start','host','job','instance','cache','version'):
        a.add_argument('--'+name,required=name=='config')
    for name in ('hours','stop','slot','seconds'):a.add_argument('--'+name,type=int)
    a.add_argument('--cuts',nargs='*',type=int,default=[])
    a.add_argument('--run',default='base')
    x=a.parse_args()
    src=Path(x.source) if x.source else W/opt(x.config)[1]['scenario_id']
    if x.command=='inspect':return inspect_inputs(src,x.cache)
    if x.command=='resolve':return resolve_bindings(src,x.config,x.cache)
    if not x.out:a.error('provide --out')
    if x.command=='query':
        from JointPower.step2.src.trace import query_window
        return query_window(src,x.config,x.out,x.start,x.seconds or 900,host=x.host,slot=x.slot,job=x.job,instance=x.instance,cache=x.cache,version=x.version)
    if bool(x.checkpoint)!=(x.command=='resume'):a.error('resume requires --checkpoint')
    return simulate_annual(src,x.config,x.out,hours=x.hours,run=x.run,stop=x.stop,cuts=x.cuts,resume=x.checkpoint,cache=x.cache)
if __name__=='__main__':print(dump(main()))

