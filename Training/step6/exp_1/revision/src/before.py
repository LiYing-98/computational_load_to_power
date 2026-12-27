"""Old API diagnostic and byte-level old response transcripts, separate from published 54-row table."""
from base import *
from concurrent.futures import ThreadPoolExecutor
def cases():
    seq=[]
    for p in sorted((E/'plans/requests').glob('*.json')):
        seq.append(('plan',p.stem,'run.py',p.read_bytes().decode('utf-8-sig'),read(E/'plans/responses'/p.name)))
    for r in read(E/'tests/changed.json'):
        q=r['request']
        seq.append(('variant',r['test'],r['entry'],q if type(q)is str else json.dumps(q,allow_nan=False),r['actual']))
    assert len(seq)==166 and len(set(k[1]for k in seq[35:]))==94
    return seq
def typed(v,w):
    if type(v)!=type(w):return False
    if type(v)is list:return len(v)==len(w)and all(typed(a,b)for a,b in zip(v,w))
    if type(v)is dict:return v.keys()==w.keys()and all(typed(v[k],w[k])for k in v)
    return v==w
def one(item):
    group,name,entry,q,expected=item
    actual,log=cli(q,E,entry)
    assert typed(actual,expected),(name,entry)
    return dict(group=group,name=name,match=True,**log)
def literal(n,k,m):
    base=dict(op='capacity',limit_W=30000,planned_hosts=n,hosts_per_job=m,known_per_host_W=k,trial_R_W=[0])
    first,call1=cli(base,E);t=first['values']['limit_R_W']
    base['trial_R_W']=[t]
    second,call2=cli(base,E);v=second['values'];f=D(str(float(k)))
    old_exact=Fr(30000,n)-Fr(f)
    return dict(asked_K=str(k),decoded_K=str(f),n=n,m=m,exact_before_output=str(old_exact),returned_limit_W=t,
                reencoded_minus_exact_W=str(Fr(str(t))-old_exact),mathematical_nonnegative=old_exact>=0,
                room_W=v['room_W'][0],max_hosts=v['max_hosts'][0],possible=v['possible'][0],first=call1,returned=call2)
def main():
    verify_inputs()
    a=literal(9,D('2711.1915450016313'),1)
    assert a['max_hosts']==8 and not a['possible']
    save('tests/old_precision.json',a,True)
    print({k:v for k,v in a.items()if k not in ('first','returned')},flush=True)
    with ThreadPoolExecutor(max_workers=4)as pool:
        runs=list(pool.map(one,cases()))
        save('tests/before.json',runs,True)
        def old(r):return literal(int(r['planned_nodes']),D(r['known_W'])+D(r['allowance_G_C_W']),int(r['hosts_per_job']))
        points=list(pool.map(old,[x for x in get('critical.csv')if D(x['delta_R_W'])==0]))
    save('tests/before_return.json',points,True)
    write('results/before_return.csv',[{k:v for k,v in x.items()if k not in ('first','returned')}for x in points])
    print(len(runs),len(points),sum(x['mathematical_nonnegative']and not x['possible']for x in points))
if __name__=='__main__':main()
