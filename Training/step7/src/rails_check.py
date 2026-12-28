"""Independent verification via rational arithmetic, rebuilding from quarter rather than scale_windows."""
from study import *
from fractions import Fraction as Q
f,o=args();s=f/'step6/exp_2'
u=collections.defaultdict(list)
for x in rows(s/'audit/quarter.csv'):
    if x['group_id']=='single_SD':
        u[x['run_id']].append((int(x['i']),Q(x['G_W_per_node']),Q(x['C_proxy_W_per_node']),int(x['GC_proxy_us']),x['status']))
for x in u.values():
    x.sort()
    assert len(x)==28 and all(i==r[0] and (r[4]=='candidate')==(i<27) for i,r in enumerate(x))
assert len(u)==5
def avg(v):
    t=sum(i[3] for i in v);return tuple(sum(i[j]*i[3]for i in v)/t for j in (1,2))+(t,)
fixed=next(x for x in rows(s/'revision/results/frozen.csv')if x['configuration']=='SD-01')
pool={'frozen':[(Q(fixed['G_W']),Q(fixed['Cp_W']),0)],'full':[avg(x)for x in u.values()]}
for scale,idx,n in [('hour',range(0,24,4),4),('rolling',range(21),4),('q15',range(24),1),('all_q',range(27),1)]:
    pool[scale]=[avg(x[i:i+n])for x in u.values()for i in idx]
rails=collections.defaultdict(dict)
for r in rows(s/'revision/results/rails.csv'):
    axis={'observed':'observed_dc_W','nominal':'declared_dc_W'}[r['axis']]
    rails[r['source'],r['rail_V']][Q(r[axis])]=Q(r['eff_pct'])
def path(g,c,b,kind):
    total=0
    for w,k,V in [(g,2,'54'),(c+b,1,'12')]:
        d=rails['H665' if kind=='HPE' else 'D'+V,V];x=w/k
        assert min(d)<=x<=min(3000,max(d))
        l=max(t for t in d if t<=x);r=min(t for t in d if t>=x)
        total+=100*w/d[l] if r==l else 100*w*(r-l)/(d[l]*(r-x)+d[r]*(x-l))
    return total
def decimal(q):return D(q.numerator)/q.denominator
def limit(x):return D(x*100//1)/100 if x>=0 else None
options=[(a,Q(b))for a in ['Delta','HPE']for b in [81,88.5,100,141,148.5,150,170,181,210]]
main={(r['scale'],int(r['hosts']),int(r['reserve_W'])):r for r in rows(o/'results/critical.csv')}
checks=[];effect=[]
for sc,z in pool.items():
    worst=[max(path(g,c,b,a) for g,c,_ in z)for a,b in options]
    for h in (0,40):
        for n in (9,10,11):
            m=main.pop((sc,n,h));cap=Q(30000,n)-h
            B,R=limit(cap-max(g for g,c,_ in z)),limit(cap-max(g+c for g,c,_ in z))
            best=decimal(n*(cap-min(worst)));bad=decimal(n*(cap-max(worst)))
            delta=max(abs(best-D(m['best_margin_W'])),abs(bad-D(m['worst_margin_W'])))
            count=sum(v<=cap for v in worst)
            assert delta<D('1e-7') and (B,R,count)==tuple(D(m[k]) if m[k] else None for k in ('B_W','Rp_W','fit')),(sc,n,h,delta,B,R,count)
            checks.append(dict(scale=sc,nodes=n,reserve_W=h,support=len(z),B_W=B,Rp_W=R,fit=count,margin_W=best,minimum_W=bad,max_diff_W=delta,ok=True))
assert not main
for j,x in u.items():
    for i in range(0,24,4):
        v=x[i:i+4];g,c,t=avg(v)
        for a,b in options:
            fine=sum(path(p,q,b,a)*w for _,p,q,w,_ in v)/t
            coarse=path(g,c,b,a)
            effect.append(dict(run_id=j,q0=i,family=a,U_W=float(b),valid_us=t,per_quarter_W=decimal(fine),per_hour_W=decimal(coarse),
                    delta_W=decimal(fine-coarse),delta_kWh=decimal((fine-coarse)*t/3600000000000)))
save(o/'audit/rails_check.csv',checks);save(o/'results/conversion_hours.csv',effect)
print(len(checks),max(x['max_diff_W']for x in checks),len(effect),min(x['delta_W']for x in effect),max(x['delta_W']for x in effect))
