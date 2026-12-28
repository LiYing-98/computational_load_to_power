"""Reconcile host, job and measured-time support. Only K is observable."""
from study import *
f,o=args();b=f/'step6/exp_2'
chk={(x['run_id'],x['host'],x['i']):x for x in rows(b/'tests/raw_host_check.csv')}
byq=collections.defaultdict(dict);byrun=collections.defaultdict(list)
for r in rows(b/'audit/host_q.csv'):
    j,h,t=r['run_id'],r['host_alias'],r['i'];key=j,t
    z=chk.pop((j,h,t))
    assert z['mask_identical']=='True' and r['GC_proxy_us']==z['valid_us']
    assert max(abs(D(z[a]))for a in ['delta_G_W','delta_Cp_W'])<=D('1e-7')
    assert h not in byq[key]
    byq[key][h]=r
assert not chk
def mean(v):return sum(v)/len(v)
edges=[];part=collections.defaultdict(list);peak={}
for a in rows(b/'audit/quarter.csv'):
    j,t,n=a['run_id'],a['i'],int(a['nodes']);hosts=byq.pop((j,t))
    assert len(hosts)==n and all(r['GC_proxy_us']==a['GC_proxy_us'] and r['status']==a['status'] for r in hosts.values())
    component={h:(D(r['G_W']),D(r['C_proxy_W'])) for h,r in hosts.items()}
    g,c=[mean([r[k]for r in component.values()])for k in range(2)]
    assert max(abs(g-D(a['G_W_per_node'])),abs(c-D(a['C_proxy_W_per_node'])))<D('1e-7')
    if n==8 and a['group_id'].endswith('SD'):part[j].append((int(t),D(a['GC_proxy_us']),g,c,D(a['nominal_us'])))
    if n==1 or a['status']!='candidate':continue
    each={h:sum(v)for h,v in component.items()}
    p=max(each,key=each.get);m=g+c;gap=each[p]-m
    row=dict(run_id=j,group=a['group_id'],state=a['state'],nodes=n,q0=t,valid_us=a['GC_proxy_us'],mean_K_W=m,group_K_W=m*n,
             highest=p,max_host_K_W=each[p],gap_W=gap,dG_W=component[p][0]-g,dCp_W=component[p][1]-c,
             range_W=each[p]-min(each.values()),above_40=gap>40)
    edges.append(row);byrun[j].append(row)
    if j not in peak:peak[j]=each
    else:
        assert peak[j].keys()==each.keys()
        for h in each:peak[j][h]=max(peak[j][h],each[h])
assert not byq and len(edges)==199
comp=[]
for j,v in byrun.items():
    hi=max(v,key=lambda r:r['mean_K_W']);lo=max(v,key=lambda r:r['gap_W'])
    comp.append(dict(run_id=j,quarters=len(v),nodes=hi['nodes'],mean_peak_q=hi['q0'],gap_peak_q=lo['q0'],coincident=hi['q0']==lo['q0'],
           same_time_peak_W=hi['group_K_W'],sum_noncoincident_W=sum(peak[j].values()),excess_W=sum(peak[j].values())-hi['group_K_W'],
           at_mean_peak_gap_W=hi['gap_W'],largest_gap_W=lo['gap_W']))
save(o/'results/host_gap.csv',edges);save(o/'results/host_peak.csv',comp)
sd=[];prev={r['job']:r for r in rows(b/'revision/results/sd08.csv')}
assert set(prev)==set(part),part.keys()
for j,v in sorted(part.items()):
    r=dict(run_id=j,nodes=8)
    for mode,x in [('first45',sorted(v)[:3]),('total',v)]:
        t=sum(p[1]for p in x);G,C=[sum(p[i]*p[1]for p in x)/t for i in [2,3]];K=G+C;E=8*K*t/D('3.6e12')
        h=prev[j];k='first45_' if mode=='first45' else ''
        assert t==D(h[mode+'_valid_us']) and max(abs(K-D(h[k+'K_W'])),abs(E-D(h[k+'known_8_kWh'])))<D('1e-7')
        r.update({mode+'_'+a:d for a,d in dict(span_min=sum(p[4]for p in x)/60000000,valid_min=t/60000000,G_W=G,Cp_W=C,K_W=K,group_kWh=E).items()})
    sd.append(r)
save(o/'results/sd08.csv',sd)
for v in [sd[:2],sd[2:]]:
    print({k:round(float(mean([r[k]for r in v])),5)for k in v[0] if k not in ('run_id','nodes')})
print('multi',len(comp),sum(r['above_40']for r in edges),sum(r['coincident']for r in comp),sum(r['quarters']>1 for r in comp),max(edges,key=lambda r:r['gap_W']),max(comp,key=lambda r:r['excess_W']))
print('global mean peak',max(edges,key=lambda r:r['mean_K_W']))
