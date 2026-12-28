"""Bind exogenous service demand to a fixed layout, or select explicit state templates by key."""
from copy import deepcopy
import argparse
from .io1 import load,csvrows,numeric,write,indices
from .clock1 import timeline

def bind(layout,demand,states=False,series='day',reference=False):
    rows=[]
    for rec in demand:
        base=layout[rec['state']] if states else layout
        q=deepcopy(base)
        if set(q)-{'groups','shared_W','mode','source','boundary','pool','site'}:raise ValueError('layout keys')
        slot=int(rec['slot'])
        seconds=numeric(rec['duration_s'])
        if slot<0:raise ValueError('slot')
        q.update(series=series,start=rec['start'],slot=slot,case_id=f'{series}_{slot:02d}',
                 duration_s=int(seconds) if seconds.is_integer() else seconds)
        for g in q['groups']:
            for unit in g.get('gpu',[]):
                if unit['kind']!='run':continue
                s=rec[unit['service']]
                unit['rho']=1 if reference else (numeric(s) if s else None)
        rows.append(q)
    indices(rows);timeline(rows)
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--layout',required=True)
    p.add_argument('--demand',required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--states',action='store_true')
    p.add_argument('--series',default='day')
    p.add_argument('--reference',action='store_true')
    a=p.parse_args()
    write(a.out,bind(load(a.layout),csvrows(a.demand),a.states,a.series,a.reference),exclusive=True)
