"""Compare B and C on the original synthetic drivers. This is not a business or site validation."""
import argparse, csv, json, math
from pathlib import Path
from itertools import zip_longest
def check(a,b,count):
    numeric=0
    error=0.
    peak=None
    changes=0
    first=None
    with a.open(encoding='utf-8-sig',newline='') as f,b.open(encoding='utf-8-sig',newline='') as g:
        old,new=csv.DictReader(f),csv.DictReader(g)
        fields=old.fieldnames or []
        required={'complete','E_cool_kWh','valid_s','switches','protections','T1_C','Q_cool_kWh'}
        if count>12:
            required.update({'start','mode_end','cooling_kW','site_id','T_out_C','it_kW'})
        if not required<=set(fields) or not set(fields)<=set(new.fieldnames or []):
            raise ValueError('required baseline columns missing')
        if len(set(new.fieldnames))!=len(new.fieldnames):raise ValueError('duplicate header')
        n=0
        for n,(x,y) in enumerate(zip_longest(old,new),1):
            if not x or not y:raise ValueError(f'row count differs at {n}')
            for k in fields:
                u,v=x[k],y[k]
                exact=k in ('switches','protections')
                if k in ('site_id','boundary','source','start','month','mode_end','control_mode',
                         'cooling_operating_mode','complete','reason','in_band') or u=='' or v=='':
                    ok=u==v
                else:
                    a0,b0=float(u),float(v)
                    if not (math.isfinite(a0) and math.isfinite(b0)):raise ValueError('nonfinite '+k)
                    ok=(a0==b0 if exact else math.isclose(a0,b0,abs_tol=1e-6,rel_tol=1e-9))
                    numeric+=1
                    if abs(a0-b0)>error:
                        error=abs(a0-b0)
                        peak=[n,k,u,v]
                if not ok:
                    changes+=1
                    if first is None:first=[n,k,u,v]
        if n!=count:raise ValueError('expected '+str(count)+' rows, got '+str(n))
    return dict(ok=changes==0,rows=n,numeric_cells=numeric,differences=changes,first=first,max_absolute_by_cell=peak)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('old_run',type=Path)
    p.add_argument('new_run',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    if a.old_run.resolve()==a.new_run.resolve():p.error('must use different run trees')
    result={}
    for g in ('B','C'):
        for s in ('fixed','capacity'):
            for table,n in [('quarter',35040),('hourly',8760),('monthly',12)]:
                name=f'{g}/{s}/{table}.csv'
                try: result[name]=check(a.old_run/name,a.new_run/name,n)
                except (OSError,TypeError,ValueError,KeyError) as e: result[name]=dict(ok=False,why=str(e))
    matched=sum(int(v['ok']) for v in result.values())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:
        json.dump(dict(matched=matched,results=result),f,ensure_ascii=False,indent=2,allow_nan=False)
    print(matched,'/ 12 tables. New fields, restart state and provenance require separate tests.')
    raise SystemExit(int(matched!=12))
