"""Cluster_step1 single or batch JSON interface."""
import argparse,sys,contextlib
from pathlib import Path
from src.engine import Grid,solve
from src.io1 import load,lines,indices,encode,write,project,E,COLUMNS

class Provider:
    """Construct only the requested source. No implicit fallback to snapshots."""
    def __init__(self,grid=None):
        self.path=grid or E/'upstream/profile_grid.csv'
        self.grid=self.live=None
    def select(self,q):
        if q.get('mode')=='grid_snapshot':
            if self.grid is None:self.grid=Grid(self.path)
            return self.grid
        if q.get('mode') not in ('artifact','frozen'):return None
        if self.live is None:
            from src.live import Live
            self.live=Live()
        return self.live

def main():
    ap=argparse.ArgumentParser()
    cmds=ap.add_subparsers(dest='cmd',required=True)
    for name in ('single','batch'):
        p=cmds.add_parser(name)
        p.add_argument('--input',type=Path,required=True)
        p.add_argument('--grid',type=Path)
        if name=='batch':
            p.add_argument('--output',type=Path,required=True)
            p.add_argument('--format',choices=('csv','jsonl'),required=True)
    a=ap.parse_args()
    single=a.cmd=='single'
    qs=[load(a.input)] if single else lines(a.input)
    indices(qs)
    with contextlib.redirect_stdout(sys.stderr):
        provider=Provider(a.grid)
        if a.grid and any(q.get('mode')=='grid_snapshot' for q in qs):provider.grid=Grid(a.grid)
        xs=[solve(q,provider.select(q)) for q in qs]
    if single:print(encode(xs[0]));return
    from src.clock1 import timeline
    periods={}
    for q,x in zip(qs,xs):
        if x['status']!='rejected' and 'series' in q:
            periods.setdefault(q['series'],[]).append(q)
    for series in periods.values():timeline(series)
    if a.output.suffix!='.'+a.format:raise ValueError('format/extension mismatch')
    if a.format=='csv':
        if any(not isinstance(q.get('series'),str) or not q['series'].strip()
               or type(q.get('slot')) is not int or q['slot']<0 for q in qs):
            raise ValueError('CSV requires a nonempty series and integer slot; use JSONL for non-time cases')
        extra=sorted(set().union(*(x.keys() for x in xs))-set(COLUMNS)-{'calls','details'})
        write(a.output,[{**x,**project(q,x)} for q,x in zip(qs,xs)],COLUMNS+extra,exclusive=True)
    else:write(a.output,xs,exclusive=True)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(type(e).__name__,str(e),file=sys.stderr);sys.exit(2)
