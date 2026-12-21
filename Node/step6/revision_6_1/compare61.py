"""Verify all calculation outputs across two distinct roots, fail at the first differing key."""
import sys, argparse, json
from pathlib import Path
V=Path(__file__).resolve().parent;R=V.parent
sys.path.insert(0,str(R/'src'))
from base6 import digest,rows,write
KEYS=dict(same_set='slice',direction='truth',direction_detail='pair_id',maverick='pair_id',
        b_detail='model test',b_budget='model group',b_fixed='group alpha tau',b_pressure='model test alpha',
        capacity='budget_W B_W',capacity_detail='pair_id budget_W B_W',half_load='ref_id',endpoint_slots='ref_id rho',
        gpu_same_metrics='slice level weighting route',gpu_terms='slice level weighting',gpu_thresholds='route limit_pct',
        gpu_error_detail='level pair_id',gpu_directions='slice route',gpu_maverick_runs='paper_row_id',
        gpu_input_lengths='paper_row_id',gpu_models='model_id',gpu_target='point_paper_row_id')
def compare(a,b):
    if not __debug__ or a.resolve()==b.resolve():raise ValueError('需两个独立目录，禁用 -O')
    def keyed(tbl,k):
        original=rows(tbl)
        d={tuple(r[x]for x in k.split()):r for r in original}
        assert len(d)==len(original)>0,(tbl,k)
        return d
    ret=[]
    for name,key in sorted(KEYS.items()):
        f=name+'.csv'
        if name=='gpu_input_lengths'and not (a/f).exists()and not (b/f).exists():continue
        l=keyed(a/f,key);r=keyed(b/f,key)
        assert l.keys()==r.keys(),(f,sorted(l.keys()^r.keys())[0])
        for ident in sorted(l):
            if l[ident]!=r[ident]:
                x,y=l[ident],r[ident]
                raise ValueError((name,ident,[(c,x.get(c),y.get(c))for c in x.keys()|y.keys()if x.get(c)!=y.get(c)]))
        n=len(l);fields=len(next(iter(l.values())))
        ret.append(dict(path=f,key=key,rows=n,fields=fields,cells=n*fields))
    for g in ['gpu','budget','capacity']:ret.append(dict(path='figures/'+g+'.png',key='file'))
    for x in ret:
        f=x['path'];x.update(first_sha256=digest(a/f),repeat_sha256=digest(b/f),status='identical')
        assert x['first_sha256']==x['repeat_sha256'],('byte difference',f)
    print(json.dumps(dict(status='PASS',files=len(ret),rows=sum(x.get('rows',0)for x in ret),
          cells=sum(x.get('cells',0) for x in ret),first_difference=None)))
    return ret
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('first',type=Path);cli.add_argument('repeat',type=Path);cli.add_argument('--receipt',type=Path)
    o=cli.parse_args();result=compare(o.first,o.repeat)
    if o.receipt:
        if o.receipt.exists():raise FileExistsError(o.receipt)
        write(o.receipt,result)
