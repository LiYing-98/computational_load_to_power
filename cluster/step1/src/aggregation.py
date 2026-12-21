"""C1. Expand each server and card, without reusing engine subtotals."""
from copy import deepcopy
from math import fsum
from .io1 import digest,load,E,write
from .engine import solve

TOTAL='G_W C_W R_W B_W server_kW server_kWh'.split()
QTY='hosts packages cards instances run_cards bare_cards resident_cards inactive_cards'.split()
def independent(q,grid):
    seen=set();cpu=[];others=[];w=[];n=dict.fromkeys(QTY,0)
    for g in q['groups']:
        for h in g['host_ids']:
            assert h not in seen
            seen.add(h)
            n['hosts']+=1;n['packages']+=g['sockets']
            cpu.append(g['ng']['C_W']);others.append(g['ng']['R_W'])
            cards={}
            for row in g['gpu']:
                for i in row['ids']:
                    assert i not in cards
                    cards[i]=row['kind'];n['cards']+=1;n[row['kind']+'_cards']+=1
                    if row['kind']!='run':w.append(row['per_card_W'])
                if row['kind']=='run':
                    u=grid.rows[row['ref_id'],'L1',row['rho']]
                    assert len(row['ids'])==u['gpu_count'] and g['gpu_model']==u['gpu_model']
                    w.append(u['k']*u['reference_W']);n['instances']+=1
            assert sorted(cards)==list(range(g['slots']))
    G=fsum(w);C=fsum(cpu);R=fsum(others);p=(G+C+R)/1000
    return dict(**n,G_W=G,C_W=C,R_W=R,B_W=C+R,server_kW=p,server_kWh=p*q['duration_s']/3600)

def convert(q,route):
    a=deepcopy(q);cpu=[];res=[];direct=[]
    for i,g in enumerate(a['groups']):
        n=g['n'];label=g['id'];cost=g['ng'];c=cost['C_W'];r=cost['R_W']
        if route=='ids':
            g['host_ids']=[f'{label}-{j+1:02d}' for j in range(n)];del g['n']
        elif route.startswith('pool'):
            del g['ng']
            cpu.append(dict(label=label,n=n,W=c));res.append(dict(label=label,n=n,W=r))
            direct.append(dict(label=label,n=n,W=c+r))
        elif route=='direct' or (route=='mixed' and i%2==0):g['ng']=dict(route='direct',B_W=c+r)
    if route=='pool_host':a['pool']=dict(unit='host',cpu=cpu,residual=res)
    if route=='pool_B':a['pool']=dict(unit='host',direct=direct)
    return a

def check(rows,q,route,b,x):
    visible=route not in ('direct','mixed','pool_B')
    rec=dict(case_id=q['case_id'],series=q['series'],slot=q['slot'],start=q['start'],path=route,
        input_sha256=digest(q),C_covered_hosts=x.get('C_covered_hosts',x['hosts']),
        R_covered_hosts=x.get('R_covered_hosts',x['hosts']),spatial_available=not route.startswith('pool'))
    assert x.get('status','scenario')=='scenario',x.get('reason')
    for name in TOTAL+QTY:
        v=x[name];rec[name]=v
        if not visible and name in ('C_W','R_W'):
            assert v is None
            continue
        delta=v-b[name];rec['diff_'+name]=delta
        assert abs(delta)<=(0 if name in QTY else 1e-6),(route,name,delta)
    if route.startswith('pool'):assert all(d['server_kW'] is None for d in x['details'])
    rows.append(rec)

def first(grid,out):
    b=solve(load(E/'day_first.json'),grid)
    a=[]
    for suffix,route in [('', 'template'),('_ids','ids'),('_pool','pool_host'),('_direct','direct')]:
        q=load(E/f'day_first{suffix}.json')
        check(a,q,route,b,solve(q,grid))
    write(out/'first_window.csv',a)

def aggregate(q,b,grid,a):
    for route in ['template','ids','pool_host','direct','mixed','pool_B']:
        v=convert(q,route)
        x=b if route=='template' else solve(v,grid)
        check(a,v,route,b,x)
        if route=='ids':check(a,v,'physical_card_loop',b,independent(v,grid))

def grid_audit(grid,out):
    points=[]
    for (key,level,rho),r in grid.rows.items():
        assert not r['measured_W_input'] and not r['formal']
        ref=grid.rows[key,level,1]
        assert all(ref[k]==r[k]for k in ['reference_W','gpu_count','gpu_model','model','feature_key'])
        v=r['G_group_W'];k=r['k']
        assert ref['k']==1 and ref['support_status']=='defined_reference_anchor'
        err=v-r['reference_W']*k if v is not None else None
        if err is None:assert k is None and r['support_status']=='outside_observed_rho_range'
        else:assert abs(err)<1e-6 and (rho==1 or r['support_status']=='observed_neighbourhood')
        points.append(dict(**r,identity_delta_W=err,above_reference=None if k is None else k>1))
    write(out/'grid_audit.csv',points)
