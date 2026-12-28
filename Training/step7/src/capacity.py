"""Reconstruct Step6 stresses in historical component space, no fitted remainder."""
from study import *
from decimal import ROUND_FLOOR
f,o=args();b=f/'step6/exp_2/revision'
curves=collections.defaultdict(list)
for r in rows(b/'results/rails.csv'):
    curves['HPE' if r['source']=='H665' else 'Delta',int(r['rail_V'])].append((D(r['observed_dc_W']or r['declared_dc_W']),D(r['eff_pct'])/100))
def ac(f,v,x):
    z=curves[f,v]
    if x<=3000:
        for (a,u),(b,w) in zip(z,z[1:]):
            if a<=x<=b:return x/(u+(w-u)*(x-a)/(b-a))
def node(f,u,g,c):
    a=ac(f,12,c+u);b=ac(f,54,g/2)
    return None if a is None or b is None else a+2*b
def down(x):return x.quantize(D('.01'),rounding=ROUND_FLOOR)if x>=0 else None
def count(v):return sum(z<D(0) for z in v)
windows=collections.defaultdict(list);negative=[]
for r in rows(b/'results/scale_windows.csv'):
    g=D(r['G_W']);c=D(r['Cp_W']);w=D(r['valid_s'])if r['valid_s'] else None
    windows[r['scale']].append((g,c,w,r['run_id'],r['start_q']))
    negative.append(dict(scale=r['scale'],run_id=r['run_id'],q=r['start_q'],G_W=g,Cp_W=c,B_W=245,
       N_cond_W=g+245,Rp_cond_W=245-c,negative=c>245,scope='M3 given inclusive B, not observation'))
assert {s:len(v) for s,v in windows.items()}=={'frozen':1,'full':5,'hour':30,'rolling':105,'q15':120,'all_q':135}
assert sum(r['negative'] for r in negative if r['scale']=='all_q')==27
save(o/'results/signed_B.csv',negative)
orig={(r['scale'],int(r['hosts']),int(r['reserve_W'])):r for r in rows(b/'tests/grid.csv')}
budget={(r['scale'],int(r['reserve_W'])):r for r in rows(b/'tests/budget.csv')}
grid=[];output=[];diag=[];nonlin=[]
for s,x in windows.items():
    G=max(t[0] for t in x);K=max(t[0]+t[1]for t in x)
    q=max(x,key=lambda t:t[0]+t[1]);gmax=max(x,key=lambda t:t[0])
    diag.append(dict(scale=s,count=len(x),negative=count([245-c for g,c,*_ in x]),min_Rp_W=min(245-c for g,c,*_ in x),
                  max_Rp_W=max(245-c for g,c,*_ in x),K_peak_W=K,G_peak_W=G,K_job=q[3],K_q=q[4],G_job=gmax[3],G_q=gmax[4]))
    inputs=[('unknown','不设差额，仅反求上限',[None]*len(x)),('M0','假设 Rp=240 W 含损耗',[g+c+240 for g,c,*_ in x]),
            ('M1','假设 a=120 W b=0.05 含损耗',[g+c+120+D('.05')*g for g,c,*_ in x]),
            ('M3','假设 B=245 W 含 CPU 及损耗',[g+245 for g,c,*_ in x])]
    for fam in ['HPE','Delta']:
        for u in map(D,'81 88.5 100 141 148.5 150 170 181 210'.split()):
            values=[node(fam,u,g,c)for g,c,*_ in x]
            inputs.append(('M2',f'{fam} 1+2, 230 V, U={u} W, bridge=0, other_ac=0',values))
            if s not in ('rolling','frozen')and all(v is not None for v in values):
                sec=sum(w for g,c,w,*_ in x)
                gf,cf=[sum(z[i]*z[2]for z in x)/sec for i in (0,1)]
                direct=sum(z[2]*p for z,p in zip(x,values))/sec;after=node(fam,u,gf,cf)
                nonlin.append(dict(scale=s,family=fam,U_W=u,seconds=sec,fold_then_average_W=direct,average_then_fold_W=after,
                  difference_W=direct-after,difference_kWh=(direct-after)*sec/3600000,scope='有效秒加权，一份单台观测支持内，尺度之间不累加'))
    for n in (9,10,11):
        for h in (0,40):
            lim=D(30000)/n-h;B=down(lim-G);Rp=down(lim-K)
            if n==10:
                t=budget[s,h];assert B==D(t['B_W']) and Rp==D(t['Rp_W'])
            for maxp,limit in ((K,Rp),(G,B)):
                assert (limit is None and maxp>lim) or (maxp+limit<=lim<maxp+limit+D('.01'))
            options=[]
            for model,basis,v in inputs:
                valid=[y for y in v if y is not None];ok=len(valid)==len(v)
                peak=max(valid) if ok else None;gross=peak*n if ok else None
                margin=D(30000)-gross-n*h if ok else None
                # A separate 3000 W/host cap does not change with n.
                single=peak+h<=3000 if ok else None
                fit=margin>=0 if ok else None
                cid=f'{s}_{n}_{h}_{len(output)+1}'
                output.append(dict(case_id=cid,scope='同幅在运复制，假设同时',model=model,basis=basis,nodes=n,reserve_W=h,scale=s,windows=len(x),
                  covered=len(valid),budget_W=30000,B_limit_W=B,Rp_limit_W=Rp,peak_W=gross,margin_W=margin,fit=fit,
                  reason='无整机假设' if model=='unknown' else ('C级条件' if ok else '支路无支持'),per_host_peak_W=peak,
                  single_cap_W=3000,single_fit=single,equal_net_W=lim,B_bound_W=lim-G,Rp_bound_W=lim-K,known_peak_W=K*n,
                  over_windows=sum(n*(y+h)>30000 for y in valid) if ok else None,approved=False))
                if model=='M2':options.append((margin,basis,cid))
            assert all(v[0] is not None for v in options)
            best=max(options);worst=min(options)
            count_fit=sum(y[0]>=0 for y in options)
            prior=orig[s,n,h]
            assert count_fit==int(prior['permitted']) and abs(best[0]-D(prior['max_margin_W']))<D('1e-18') and abs(worst[0]-D(prior['min_margin_W']))<D('1e-18')
            grid.append(dict(scale=s,hosts=n,reserve_W=h,points=len(options),fit=count_fit,best_margin_W=best[0],best_case=best[2],
                 worst_margin_W=worst[0],worst_case=worst[2],best_basis=best[1],B_W=B,Rp_W=Rp,old_grid_equal=True))
save(o/'results/capacity.csv',output);save(o/'results/critical.csv',grid)
save(o/'results/negative_summary.csv',diag);save(o/'results/conversion.csv',nonlin)
print('capacity',len(output),'grid',len(grid),'conversion',len(nonlin),'negatives',[(r['scale'],r['negative']) for r in diag])
