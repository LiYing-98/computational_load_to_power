"""CLI with command-specific options. Progress on stdout, JSON diagnostics on stderr."""
from pathlib import Path
import sys,os,argparse,json
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
from JointPower.step2.revision_1_1_1.src.engine import *
from JointPower.step2.revision_1_1_1.src.trace import query_window
def main():
    a=argparse.ArgumentParser(allow_abbrev=False)
    actions=a.add_subparsers(dest='command',required=True)
    for name in ('inspect','resolve','simulate','resume','query'):
        p=actions.add_parser(name,allow_abbrev=False)
        p.add_argument('--config',required=name!='inspect');p.add_argument('--source',required=name=='inspect');p.add_argument('--cache')
        if name in ('inspect','resolve'):continue
        p.add_argument('--out',required=True);p.add_argument('--run',default=None if name=='query' else 'base')
        p.add_argument('--stress',choices=['low','high']);p.add_argument('--design')
        if name=='query':
            for k in ('host','job','instance','version'):p.add_argument('--'+k)
            p.add_argument('--start',required=True);p.add_argument('--seconds',type=int,default=900);p.add_argument('--slot',type=int)
            p.add_argument('--diagnostic',action='store_true')
        else:
            p.add_argument('--hours',type=int);p.add_argument('--cuts',type=int,nargs='+',default=[])
            p.add_argument('--stop',type=int);p.add_argument('--emit-host-power',action='store_true')
            if name=='resume':p.add_argument('--checkpoint',required=True)
    flags=[i.partition('=')[0] for i in sys.argv if i.startswith('--')]
    if len(set(flags))!=len(flags):a.error('duplicate flag')
    q=vars(a.parse_args());op=q.pop('command')
    if op=='inspect':
        if q.pop('config') is not None:a.error('inspect: only --source and --cache')
        return inspect_inputs(**q)
    return dict(simulate=simulate_annual,resume=resume_annual,query=query_window,resolve=resolve_bindings)[op](**q)
if __name__=='__main__':
    try:print(dump(main()))
    except (ValueError,KeyError,OSError,TypeError) as ex:
        print(dump(dict(status='FAIL',command=sys.argv[1],error=type(ex).__name__,reason=str(ex),config=sys.argv[sys.argv.index('--config')+1] if '--config' in sys.argv else None)),file=sys.stderr)
        sys.exit(1)
