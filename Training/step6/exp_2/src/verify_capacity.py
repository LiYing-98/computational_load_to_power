"""Independent forward interpolation, level-set search and integer-cent tests."""
from verify_base import *
from functools import lru_cache
data={}
for src in A('rail_input'):
    k=('HPE'if src['source']=='H665'else 'Delta',int(src['rail_V']))
    data.setdefault(k,[]).append((D(src['observed_dc_W']or src['declared_dc_W']),D(src['eff_pct'])))
@lru_cache(maxsize=120000)
def ac(f,v,w):
    # Barycentric weights instead of inverting any fitted line. Cap module rating separately.
    if w>3000:return None
    p=data[f,v]
    for j in range(1,len(p)):
        x,l=p[j-1];y,r=p[j]
        if x<=w<=y:return 100*w*(y-x)/((y-w)*l+(w-x)*r)
    return None
def supply(f,g,c,u,k=1):
    a=ac(f,54,g/(2*k));b=ac(f,12,(c+u)/k)
    return k*(2*a+b) if a is not None and b is not None else None
def limits(f,k,g,c,L):
    z=data[f,12]
    a=z[0][0];b=min(D(3000),z[-1][0]);other=ac(f,54,g/(2*k))
    if other is None:return None,None
    room=L/k-2*other;low=a*k-c
    if ac(f,12,a)>room:return low,None
    if ac(f,12,b)<=room:return low,b*k-c
    for _ in range(65):
        x=(a+b)/2
        if ac(f,12,x)>room:b=x
        else:a=x
    return low,a*k-c

def cross(win,combos):
    chk=[]
    for (f,v),pts in data.items():
        test('PSU.dimensions',len(pts)==4)
        for x,y in pts:
            if x<=3000:near('PSU.nodes',ac(f,v,x),100*x/y)
        for (x,l),(y,r)in zip(pts,pts[1:]):
            test('PSU.monotone',x<y and x/l<y/r)
        test('PSU.brackets',ac(f,v,pts[0][0]-D('0.01'))is None and ac(f,v,D('3000.01'))is None)
    allowance=key(T('allowance'),'scale','hosts','reserve_W')
    paths=key(T('intervals'),'scale','hosts','reserve_W','family','count12')
    derived={}
    test('PSU.brackets',len(paths)==144 and len(allowance)==36)
    for scale,n,h in itertools.product(win,(9,10,11),(0,40)):
        vals=win[scale];L=D(30000)/n-h;lim=allowance[scale,str(n),str(h)]
        gmax=max(z[2]for z in vals);kmax=max(z[2]+z[3]for z in vals)
        fields('PSU.quotas',lim,dict(B_fill_W=floor(L-gmax)if gmax<=L else None,Rp_fill_W=floor(L-kmax)if kmax<=L else None,
            B_cap_W=L-gmax,Rp_cap_W=L-kmax,eta94_U_cap_W=L*94/100-kmax,eta96_U_cap_W=L*96/100-kmax))
        for top in (gmax,kmax):
            if top<=L:test('PSU.quotas',top+floor(L-top)<=L<top+floor(L-top)+D('.01'))
        for f,k in itertools.product(('HPE','Delta'),(1,2)):
            row=paths[scale,str(n),str(h),f,str(k)]
            cuts=[limits(f,k,a,b,L)for _,_,a,b,t in vals]
            left=max(z[0]for z in cuts);miss=sum(z[1]is None for z in cuts)
            right=min(z[1]for z in cuts) if not miss else None
            lower=max(0,int(ceil(left)*100))
            def accepted(cents):
                if cents<0:return False
                for _,_,a,b,t in vals:
                    p=supply(f,a,b,D(cents)/100,k)
                    if p is None or p>L:return False
                return True
            lo=hi=None;nearby=['']*4
            if accepted(lower):
                # Search forward for the last supported cent, independently of the real root.
                left_cent=lower;right_cent=300000*k+1
                while left_cent+1<right_cent:
                    trial=(left_cent+right_cent)//2
                    if accepted(trial):left_cent=trial
                    else:right_cent=trial
                lo=D(lower)/100;hi=D(left_cent)/100
                nearby=list(map(accepted,[lower-1,lower,left_cent,left_cent+1]))
                test('PSU.cent_edges',nearby==[False,True,True,False])
                test('PSU.cent_edges',ceil(left)==lo and floor(right)==hi)
            reason='OK' if hi is not None else 'WINDOW_NO_POINT' if miss else 'EMPTY_INTERSECTION'
            fields('PSU.bisection',row,dict(support_start_W=left,all_limits_hi_W=right,U_min_W=lo,U_max_W=hi,
              no_point_windows=miss,continuous_intersection=right is not None and right>=left,verdict=reason),tol='1e-12')
            derived[scale,n,h,f,k]=(lo,hi)
            chk.append(dict(scale=scale,hosts=n,reserve_W=h,family=f,count12=k,windows=len(vals),no_solution_windows=miss,
                continuous_min=left,continuous_max=right,cent_low=lo,cent_high=hi,below_low=nearby[0],at_low=nearby[1],
                at_high=nearby[2],above_high=nearby[3],status=reason))
    out['tests/independent_limits.csv']=chk
    rem=key(T('remaining'),'branch_id','scale','hosts','reserve_W','family','count12')
    test('PSU.rest',len(rem)==len(derived)*len(combos))
    for row in list(rem.values())+T('dimm_limits'):
        u=combos[row['branch_id']]
        a,b=derived[row['scale'],int(row['hosts']),int(row['reserve_W']),row['family'],int(row['count12'])]
        x=a-u if a is not None else None;y=b-u if b is not None else None
        fields('PSU.rest',row,dict(U0_W=u,signed_rest_min_W=x,signed_rest_max_W=y,
           X_min_if_zero_bridge_W=max(x,0) if y is not None and y>=0 else None,X_max_if_zero_bridge_W=y if y is not None and y>=0 else None))
        if 'DIMM_count'in row:
            c=int(row['DIMM_count'])
            fields('PSU.dimm',row,dict(supremum_per_DIMM_W=floor(y/c)if y is not None and y>=0 else None,
                 other_if_4W_W=y-4*c if y is not None else None,other_if_8W_W=y-8*c if y is not None else None))
    return derived

def integrated(w,p):
    return sum(x[4]*v for x,v in zip(w,p))/3600000 if w[0][4]is not None else None
def physics(win):
    g0,c0=win['frozen'][0][2:4];k0=g0+c0
    windows={(n,j,i):(a,b,t)for n,arr in win.items()for j,i,a,b,t in arr}
    for r in T('per_rail'):
        a,b,t=windows[r['scale'],r['run_id'],r['i']];u=D(r['U_W']);f=r['family']
        high=2*ac(f,54,a/2);low=ac(f,12,b+u);p=high+low
        fields('PSU.curve',r,dict(node_W=p,ac54_W=high,ac12_W=low,dc_each12_W=b+u,dc_each54_W=a/2,
              B_cond_W=p-a,Rp_cond_W=p-a-b,loss_W=p-a-b-u,eta_eff=(a+b+u)/p))
        test('PSU.conservation',p>a+b+u)
    for r in T('anchor_windows'):
        a,b,t=windows[r['scale'],r['run_id'],r['i']];p=a+b+240
        fields('PSU.const',r,dict(M0_240_W=p,M3_anchor_W=a+c0+240,over_0=p>3000,over_40=p>2960,
            energy_kWh=p*t/3600000 if t is not None and r['scale']!='rolling' else None))
    for r in T('pathways')+T('anchor'):
        n=int(r['hosts'])if 'hosts'in r else 10;h=int(r['reserve_W']);w=win[r['scale']]
        if 'model'in r:
            p=[a+240+(b if r['model']=='M0'else c0)for _,_,a,b,_ in w]
        else:
            f=r['family'];u=D(r['U_W']);p=[supply(f,a,b,u)for _,_,a,b,_ in w];frozen=supply(f,g0,c0,u)
            fields('PSU.scenario',r,dict(frozen_N_W=frozen,B_equiv_W=frozen-g0,Rp_equiv_W=frozen-k0,eta_star=(k0+u)/frozen,
                losses_W=frozen-k0-u))
        peak=max(p);count=sum(n*(z+h)>30000 for z in p)
        fields('PSU.scenario',r,dict(windows=len(p),over=count,peak_W=peak,peak_batch_kW=n*peak/1000,
               peak_margin_W=30000-n*(peak+h),max_jobs=int(30000//(peak+h)),support_kWh=integrated(w,p)if r['scale']!='rolling'else None,fit_all=not count))
    for r in T('approximation'):
        w=win[r['scale']];h=D(r['reserve_W']);f=r['source'];u=D(r['U_W']);mode=r['approximation']
        eta={'94%':D('.94'),'96%':D('.96'),'own_frozen':(k0+u)/supply(f,g0,c0,u)}[mode]
        exact=[supply(f,a,b,u)for _,_,a,b,_ in w];baseline=[(a+b+u)/eta for _,_,a,b,_ in w];errors=[x-y for x,y in zip(baseline,exact)]
        old={i for i,v in enumerate(exact) if v+h>3000};new={i for i,v in enumerate(baseline)if v+h>3000}
        fields('PSU.approx',r,dict(n=len(w),eta=eta,over_exact=len(old),over_fix=len(new),missed=len(old-new),false_alarm=len(new-old),
             delta_max_jobs=int(30000//(max(baseline)+h)-30000//(max(exact)+h)),mean_abs_W=avg(map(abs,errors)),
             max_abs_W=max(map(abs,errors)),bias_W=avg(errors),delta_energy_kWh=integrated(w,errors) if r['scale']!='rolling' else None))
    probes={'PSU':('Delta',141,141),'NIC':('HPE',141,175),'SSD':('HPE',81,D('88.5')),
             'drive_count':('HPE',141,156),'CPU_GPU':('HPE',141,141)}
    for r in T('perturb'):
        factor=r['factor'];f,u,v=probes[factor];w=win[r['scale']];h=int(r['reserve_W']);shift=int(factor=='CPU_GPU')
        p=[supply(f,a,b,u)for _,_,a,b,_ in w]
        q=[supply('HPE',a+shift*30,b+shift*10,v)for _,_,a,b,_ in w]
        fields('PSU.perturb',r,dict(base_W=max(p),stress_W=max(q),diff_W=max(q)-max(p),
             changed_windows=sum((x+h<=3000)!=(y+h<=3000)for x,y in zip(p,q)),
             old_jobs=int(30000//(max(p)+h)),new_jobs=int(30000//(max(q)+h))))
        if not h and r['scale']==('q15'if factor=='SSD'else 'frozen'):
            a=key(T('priority'),'unknown')[factor]
            fields('PSU.perturb',a,dict(ac_effect_W=max(q)-max(p),
                 changes_jobs=f'{int(30000//max(p))}→{int(30000//max(q))}'))
