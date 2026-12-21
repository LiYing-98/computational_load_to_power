"""Step6 secondary reconstruction. Standard library, no imports of research code.

Use only published Step6 tables. This tests cross-table consistency, not raw
instrument accuracy or the existence of an independent physical deployment.
"""
import csv
import json
import math
from itertools import product
from pathlib import Path
from statistics import fmean, median, linear_regression

ALPHAS = (0,.03,.05,.10)
GROUPS = ('BWQ','BWG','pooled')
METHODS = ('B_mean','CR_mean','B_median','CR_median','B_linear','CR_linear',
           'B_log','CR_log','Clog_Rmean','Cmean_Rlog')


def expect(row, column, value):
    got=row[column]
    if value is None or type(value) in (str,bool):
        ok=got==('' if value is None else str(value))
    else:
        ok=got!='' and math.isclose(float(got),value,abs_tol=1e-7,rel_tol=1e-11)
    if not ok:
        raise ValueError((column,got,value,list(row.values())[:4]))


def record(row, **checks):
    for k,v in checks.items():
        expect(row,k,v)


def load(root,name,keys,size):
    with (root/(name+'.csv')).open(encoding='utf-8-sig',newline='') as fp:
        data=list(csv.DictReader(fp))
    keys=keys.split()
    if len(data)!=size or len({tuple(r[k] for k in keys) for r in data})!=size:
        raise ValueError('行数或唯一性 '+name)
    for r in data:
        for key in ('formal','observed_event','measured_power_input','measured_W_input'):
            if key in r:
                expect(r,key,False)
        for key in ('guaranteed_cut_W','delay_s','transition_Wh'):
            if key in r:
                expect(r,key,None)
    return data


def endpoints(root):
    points,pairs={},{}
    data=load(root,'endpoints','pair_id direction',16)
    for row in data:
        record(row,info_mode='X',source_id='S02',boundary='BMC_IPMI')
        for end in ('from','to'):
            key=row[end+'_window']
            point={c:float(row[end+'_'+c+'_W']) for c in 'NGBCR'}
            point.update(group=row['deployment'],rate=int(row[end+'_rate']))
            assert point['N']==point['G']+point['B'] and point['B']==point['C']+point['R']
            assert points.setdefault(key,point)==point
        a,b=row['from_window'],row['to_window']
        for c in 'NGBCR':
            difference=points[b][c]-points[a][c]
            expect(row,'delta'+c+'_W',difference)
            expect(row,'cut'+c+'_W',-difference)
        cut=points[a]['N']-points[b]['N']
        record(row,cut_W=cut,delta_W=-cut,cut_lo_W=cut-1,cut_hi_W=cut+1)
        if row['direction']=='reverse':
            a,b=b,a
        else:
            expect(row,'direction','forward')
        assert points[a]['rate']*2==points[b]['rate']
        assert pairs.setdefault(row['pair_id'],(a,b))==(a,b)
    assert len(points)==10 and len(pairs)==8
    assert {(v['group'],v['rate'])for v in points.values()}==set(product(GROUPS[:2],(1,2,4,8,16)))
    for group,rate,observed in [('BWG',8,(76,45,31)),('BWQ',16,(-21,-3,-18))]:
        r,=[x for x in data if x['deployment']==group and int(x['from_rate'])==rate and x['direction']=='reverse']
        assert tuple(int(r[k])for k in ('cut_W','cutG_W','cutB_W'))==observed
    return points,pairs


def fixed(root,points):
    table=load(root,'fixed_B','group alpha tau',36)
    assert {(r['group'],float(r['alpha']),float(r['tau']))for r in table}==set(product(GROUPS,ALPHAS,ALPHAS[1:]))
    for r in table:
        pts={k:v for k,v in points.items() if r['group'] in ('pooled',v['group'])}
        alpha,tau=float(r['alpha']),float(r['tau'])
        record(r,info_mode='X',n_points=len(pts))
        for prefix,errors in [('',(0,)),('robust_',(-.5,.5))]:
            # Enumerate the joint rounding rectangle. B changes together with N,G.
            nodes=[(k,p['N']+e,p['G']+f) for k,p in pts.items() for e,f in product(errors,repeat=2)]
            def bounds(a,t):
                lower=max(0,max((1-t)*n-(1-a)*g for _,n,g in nodes))
                upper=min((1+t)*n-(1+a)*g for _,n,g in nodes)
                return lower,upper
            def intersects(a,t):
                low,high=bounds(a,t)
                return low<=high
            lower,upper=bounds(alpha,tau)
            for k,v in [('L_W',lower),('U_W',upper),('gap_W',max(0,lower-upper)),('feasible',lower<=upper)]:
                expect(r,prefix+k,v)
            for side,limit,sgn in [('L',lower,-1),('U',upper,1)]:
                keys={key for key,n,g in nodes if abs(n-g+sgn*(tau*n-alpha*g)-limit)<1e-8}
                assert set(r[prefix+side+'_keys'].split('|'))==keys
            left,right=0,1
            for _ in range(50):
                mid=(left+right)/2
                if intersects(alpha,mid):
                    right=mid
                else:
                    left=mid
            expect(r,prefix+'min_tau',right)
            expect(r,prefix+'minimax_B_W',fmean(bounds(alpha,right)))
            ok=intersects(0,tau)
            expect(r,prefix+'feasible_at_alpha_zero',ok)
            left,right=0,1
            if ok:
                for _ in range(50):
                    mid=(left+right)/2
                    if intersects(mid,tau):
                        left=mid
                    else:
                        right=mid
            expect(r,prefix+'alpha_cap',left if ok else None)
    for group,a,left,right in [('BWQ',.03,573.19,633),('BWG',.03,551.24,560.85),('pooled',0,550.90,572.10)]:
        row,=[r for r in table if r['group']==group and float(r['alpha'])==a and float(r['tau'])==.05]
        record(row,L_W=left,U_W=right)
    return len(table)


def holdouts(root,points,pairs):
    # Recreate each model using only the training complement of one or two held windows.
    data=load(root,'bw_holdouts','model test',180)
    assert {(r['model'],r['test']) for r in data}==set(product(METHODS,set(points)|set(pairs)))
    out={}
    for r in data:
        key,m=r['test'],r['model']
        a,b=pairs.get(key,(None,key))
        dep=points[b]['group']
        train=[p for p in points if points[p]['group']==dep and p not in (a,b)]
        assert len(train)==len(r['train'].split()) and set(r['train'].split())==set(train)
        rates=[points[p]['rate']for p in train]
        time=lambda p:points[p]['rate']
        inside=all(min(rates)<time(p)<max(rates) for p in (a,b)if p)
        record(r,from_window=a,to_window=b,deployment=dep,n_train_means=len(train),n_train_segments=len(train)*3,
               nominal_s=900*len(train),holdout='adjacent' if a else 'level',info_mode='X',
               region='interpolate' if inside else 'extrapolate')
        def truth(c):
            return points[b][c]-(points[a][c] if a else 0)
        def predicted(c,method):
            obs=[points[p][c] for p in train]
            if method in ('mean','median'):
                return 0 if a else (median(obs) if method=='median' else fmean(obs))
            transform=math.log2 if method=='log' else float
            slope,offset=linear_regression([transform(t) for t in rates],obs)
            if a:
                return slope*(transform(time(b))-transform(time(a)))
            return slope*transform(time(b))+offset
        if m.startswith('B_'):
            pred=predicted('B',m.split('_')[1])
            record(r,route='direct',channels='N G',pred_C_W=None,pred_R_W=None)
        else:
            if m.startswith('CR_'):
                cm=rm=m.split('_')[1]
            else:
                cm,rm=[term[1:]for term in m.split('_')]
            c,res=predicted('C',cm),predicted('R',rm)
            ec,er=c-truth('C'),res-truth('R')
            record(r,route='split',channels='N G C',pred_C_W=c,pred_R_W=res,eC_W=ec,eR_W=er,
                   eC_sq_W2=ec**2,eR_sq_W2=er**2,cross_W2=2*ec*er)
            pred=c+res
        e=pred-truth('B')
        record(r,observed_B_W=truth('B'),predicted_B_W=pred,eB_W=e,observed_N_W=truth('N'),
               g_given_W=truth('G'),center_W=truth('G')+pred,eN_at_given_G_W=e,
               cut_error_at_given_G_W=-e if a else None,abs_error_W=abs(e),eB_sq_W2=e*e)
        out[m,key]=r
    return out


def stress(root,points,pairs,folds):
    data=load(root,'bw_stress','model test alpha',720)
    idx={}
    for r in data:
        name=r['model'],r['test']
        f=folds[name]
        alpha=float(r['alpha'])
        assert alpha in ALPHAS and (*name,alpha) not in idx
        idx[(*name,alpha)]=r
        for k in ('deployment','holdout','region','channels','n_train_means','g_given_W','center_W','eB_W','observed_N_W'):
            expect(r,k,f[k])
        record(r,tau=.05,info_mode='X')
        truth,estimate=float(f['observed_N_W']),float(f['center_W'])
        if r['holdout']=='level':
            g=points[r['test']]['G']
            worst=max(abs(estimate+sign*alpha*g-truth)for sign in (-1,1))
            record(r,worst_abs_W=worst,worst_share=worst/truth,within_5pct=worst<=.05*truth,
                   free_sign_ok=None,common_sign_ok=None)
        else:
            record(r,worst_abs_W=None,within_5pct=None)
            ga,gb=[points[w]['G'] for w in pairs[r['test']]]
            for tag,signs in [('free_',product((-1,1),repeat=2)),('common_',((-1,-1),(1,1)))]:
                vals=[estimate+alpha*(sb*gb-sa*ga)for sa,sb in signs]
                sign='zero_truth' if not truth else ('hit' if min(x*truth for x in vals)>0 else
                                                    'opposite' if max(x*truth for x in vals)<0 else 'uncertain')
                for k,v in [('lo_W',min(vals)),('hi_W',max(vals)),('sign_ok',sign=='hit'),
                            ('class',sign),('worst_abs_W',max(abs(x-truth) for x in vals))]:
                    expect(r,tag+k,v)
    return idx


def summaries(root,idx):
    totals=load(root,'bw_summary','group region model alpha',360)
    contrasts=load(root,'bw_contrasts','group baseline alternative alpha',540)
    index={}
    for r in totals:
        group,region,m,a=r['group'],r['region'],r['model'],float(r['alpha'])
        cases={key:x for (model,key,alpha),x in idx.items()
               if model==m and alpha==a and group in ('pooled',x['deployment']) and region in ('all',x['region'])}
        run={k:v for k,v in cases.items()if v['holdout']=='level'}
        change={k:v for k,v in cases.items()if v['holdout']=='adjacent'}
        for label,chosen in [('run_',run),('change_',change)]:
            err=[float(x['eB_W'])for x in chosen.values()]
            sorted_e=sorted(map(abs,err))
            mse=fmean(e**2 for e in err)
            for key,val in [('mae_W',fmean(sorted_e)),('bias_W',fmean(err)),
                            ('P90_W',sorted_e[math.ceil(.9*len(err))-1]),('max_W',max(sorted_e)),
                            ('mse_W2',mse),('rmse_W',math.sqrt(mse))]:
                expect(r,label+key,val)
        record(r,n_level=len(run),n_adj=len(change),
               run_pass_count=sum(x['within_5pct']=='True' for x in run.values()),
               run_worst_mean_W=fmean(float(x['worst_abs_W'])for x in run.values()),
               run_worst_max_share=max(float(x['worst_share'])for x in run.values()))
        for tag in ('free_','common_'):
            expect(r,tag+'worst_mean_W',fmean(float(x[tag+'worst_abs_W'])for x in change.values()))
            for term,field in [('hit','sign_hits'),('opposite','opposite'),('uncertain','uncertain'),('zero_truth','zero_truth')]:
                expect(r,tag+field,sum(x[tag+'class']==term for x in change.values()))
        if region=='all':
            index[group,m,a]=(r,run,change)
    record(index['pooled','B_mean',.03][0],run_pass_count=9,free_sign_hits=4,common_sign_hits=8)
    for r in contrasts:
        pair=[index[r['group'],r[k],float(r['alpha'])] for k in ('baseline','alternative')]
        x,y=pair[0][0],pair[1][0]
        for k,tag in enumerate(('run_','change_'),1):
            before,after=pair[0][k],pair[1][k]
            assert before.keys()==after.keys()
            diff=[abs(float(after[t]['eB_W']))-abs(float(before[t]['eB_W'])) for t in before]
            expect(r,tag+'n',len(diff))
            expect(r,tag+'mae_diff_W',fmean(diff))
            for field,condition in [('better',lambda e:e<-1e-8),('worse',lambda e:e>1e-8),('tie',lambda e:abs(e)<=1e-8)]:
                expect(r,tag+field,sum(map(condition,diff)))
        for metric,field in [('run_pass_count','within_5pct_gain'),('free_sign_hits','free_sign_ok_gain'),
                             ('common_sign_hits','common_sign_ok_gain')]:
            expect(r,field,int(y[metric])-int(x[metric]))
    return len(totals),len(contrasts)


def orfeo(root):
    points=load(root,'orfeo_points','window_id',8)
    pairs=load(root,'orfeo_cost','pair_id',5)
    lookup={p['window_id']:p for p in points}
    for r in points:
        record(r,info_mode='X',source_id='O5P',kind='conditional_inversion')
        assert int(r['active'])+int(r['inactive'])==8
        rate=float(r['output_tok_s'])
        # Recover each rounded intensity from the published inverted estimate.
        raw={k:round(float(r[k+'_W'])/(3.6*rate),2)for k in ('N','Gactive','Ginact','C','Other')}
        corners=[]
        for signs in product((-1,1),repeat=6):
            e={k:v+.005*sign for (k,v),sign in zip(raw.items(),signs)}
            if not int(r['inactive']):
                e['Ginact']=0
            e.update(G=e['Gactive']+e['Ginact'],CplusOther=e['C']+e['Other'])
            e['B']=e['N']-e['G']
            e['R']=e['B']-e['C']
            corners.append({k:3.6*(rate+.005*signs[-1])*v for k,v in e.items()})
        for k in corners[0]:
            values=[z[k]for z in corners]
            expect(r,k+'_lo_W',min(values))
            expect(r,k+'_hi_W',max(values))
            expect(r,k+'_W',fmean(values))
        idle=float(r['Ginact_W'])
        record(r,omitted_idle_W=idle,omission_error_W=-idle,
               omission_share=idle/float(r['N_W']),omission_share_G=idle/float(r['G_W']),
               omission_error_lo_W=-float(r['Ginact_hi_W']),omission_error_hi_W=-float(r['Ginact_lo_W']),
               omission_share_lo=min(z['Ginact']/z['N'] for z in corners),
               omission_share_hi=max(z['Ginact']/z['N'] for z in corners))
    for r in pairs:
        a,b=[lookup[r[k+'_window']]for k in ('from','to')]
        record(r,source_id='O5P',model=a['model'],from_cards=a['active'],to_cards=b['active'],info_mode='X')
        assert a['model']==b['model'] and a['host_id']==b['host_id']
        for key in ('Gactive','Ginact','C','N','G','B','R','Other','CplusOther'):
            tag='d'+{'Gactive':'Active','Ginact':'Idle'}.get(key,key)
            expect(r,tag+'_W',float(b[key+'_W'])-float(a[key+'_W']))
            expect(r,tag+'_lo_W',float(b[key+'_lo_W'])-float(a[key+'_hi_W']))
            expect(r,tag+'_hi_W',float(b[key+'_hi_W'])-float(a[key+'_lo_W']))
        active,idle,other,n=[float(r[k])for k in ('dActive_W','dIdle_W','dB_W','dN_W')]
        record(r,dN_W=active+idle+other,active_only_error_W=active-n,missing_idle_error_W=-idle)
    first,=[x for x in pairs if x['from_window']=='O5OR01' and x['to_window']=='O5OR02']
    record(first,dN_W=319.14432,dActive_W=447.64632,dIdle_W=-155.44728,dB_W=26.94528,active_only_error_W=128.502)
    return len(points),len(pairs)


def grid(root):
    with (root/'gpu_pairs.csv').open(encoding='utf-8-sig',newline='') as h:
        sel={r['pair_id']:r for r in csv.DictReader(h)
             if r['level']=='L1' and r['api_support_status']=='observed_neighbourhood' and r['g_comb_supported_W']}
    assert len(sel)==330
    data=load(root,'scenario_grid','pair_id B_W',990)
    assert {(r['pair_id'],float(r['B_W'])) for r in data}==set(product(sel,[250,500,1000]))
    for r in data:
        p=sel[r['pair_id']]
        g=float(p['g_ref_hat_W'])*float(p['k_hat'])
        n=g+float(r['B_W'])
        record(r,GPU_group_W=g,N_scenario_W=n,gpu_share=g/n,kind='scenario',info_mode='X',
               gpu_count=p['gpu_count'],rho=float(p['rho_request']),model=p['model_id'])
    return len(data)


def planning(root):
    profiles=load(root,'profile_grid','ref_id rho',12)
    cases=load(root,'planning_scenarios','ref_id rho layout band',108)
    power={}
    expected={}
    profiles_by_id={}
    for r in profiles:
        key=r['ref_id'],float(r['rho'])
        record(r,level='L1',info_mode='P',method='artifact',transfer_validation_status='not_yet_validated')
        if r['k']:
            assert r['support_status'] in ('observed_neighbourhood','defined_reference_anchor')
            g=float(r['reference_W'])*float(r['k'])
            expect(r,'G_group_W',g)
            if key[1]==1:
                expect(r,'k',1)
            power[key]=g
        else:
            assert not r['G_group_W'] and r['reason']
        profiles_by_id[key]=r
    assert set(profiles_by_id)==set(product(('P0010','P0123'),(.1,.25,.5,.75,.9,1)))
    for r in cases:
        layout,band=r['layout'],r['band']
        key=r['ref_id'],float(r['rho'])
        p=profiles_by_id[key]
        b={'low':250,'mid':500,'high':1000}[band]
        idle={'all':0,'extra1':180,'unknown1':None}[layout]
        record(r,B_W=b,active=p['gpu_count'],installed=int(p['gpu_count'])+(layout!='all'),reference_W=p['reference_W'],
               inactive_W=idle,group_W=power.get(key),k=p['k'],info_mode='P',support=p['support_status'])
        expect(r,'B_W',float(r['C_assumed_W'])+float(r['R_assumed_W']))
        if idle is None or key not in power:
            record(r,G_W=None,N_W=None,split_N_W=None,power_kW=None,energy_MWh=None,kind='partial')
            assert r['reason']
        else:
            n=power[key]+idle+b
            kw=n*int(r['count'])/1000
            record(r,G_W=power[key]+idle,N_W=n,split_N_W=n,power_kW=kw,
                   energy_MWh=kw*float(r['hours'])/1000,kind='scenario')
            expected[(*key,layout,band)]=r
    assert len(power)==10 and len(expected)==60
    def capkey(row):
        return row['ref_id'],float(row['rho']),row['layout'],row['band'],int(row['budget_kW'])
    lookup={}
    for r in load(root,'capacity','ref_id rho layout band budget_kW',120):
        k=capkey(r)
        p=expected[k[:-1]]
        assert k[-1] in (10,30) and k not in lookup
        for key in p:
            expect(r,key,p[key])
        n=float(p['N_W'])
        slots=math.floor(1000*k[-1]/n)
        record(r,slots=slots,unused_W=1000*k[-1]-slots*n)
        lookup[k]=r
    boundaries=load(root,'capacity_thresholds','ref_id rho layout band budget_kW m',357)
    decisions=set()
    for r in boundaries:
        key=capkey(r)
        parent=lookup[key]
        m=int(r['m'])
        assert m>=1 and (key,m) not in decisions
        decisions.add((key,m))
        for col in ('G_W','B_W','k','N_W','slots'):
            expect(r,col,parent[col])
        budget=1000*key[-1]/m
        g,b,idle,ref,n=[float(parent[c])for c in ('G_W','B_W','inactive_W','reference_W','N_W')]
        record(r,threshold_W=budget,B_max_W=budget-g,idle_max_W=budget-b-(g-idle),
               k_max=(budget-b-idle)/ref,feasible=n<=budget,G_alone_exceeds=g>budget)
    assert all((key,int(r['slots'])+increment) in decisions for key,r in lookup.items()for increment in (0,1))
    bounds=load(root,'planning_bounds','ref_id rho alpha',40)
    for r in bounds:
        g=power[r['ref_id'],float(r['rho'])]
        a=float(r['alpha'])
        assert a in ALPHAS
        record(r,G_W=g,G_lo_W=g*(1-a),G_hi_W=g*(1+a),B_min_W=250,B_max_W=1000,
               fixedG_lo_W=g+250,fixedG_hi_W=g+1000,box_lo_W=g*(1-a)+250,box_hi_W=g*(1+a)+1000)
    changes=load(root,'planning_changes','ref_id from_rho to_rho dB_lo_W dB_hi_W',24)
    for r in changes:
        dep=r['ref_id']
        diff=power[dep,float(r['to_rho'])]-power[dep,float(r['from_rho'])]
        radius=float(r['dB_hi_W'])
        assert radius in (0,50,150)
        lo,hi=diff-radius,diff+radius
        record(r,from_rho=1,deltaG_W=diff,dB_lo_W=-radius,delta_lo_W=lo,delta_hi_W=hi,
               cut_lo_W=-hi,cut_hi_W=-lo,direction='increase' if lo>0 else 'decrease' if hi<0 else 'uncertain')
    fleet=load(root,'fleet_sensitivity','relation count',12)
    for r in fleet:
        m=int(r['count'])
        assert m in (1,10,100,1000) and r['relation'] in ('persistent','shared_anchor','independent_zero_mean')
        random=r['relation']=='independent_zero_mean'
        record(r,power_error_kW=.05*(math.sqrt(m) if random else m),
               energy_error_MWh=None if random else .05*m*float(r['hours'])/1000)
    return dict(profiles=len(profiles),planning=len(cases),capacity=len(lookup),thresholds=len(decisions),
                bounds=len(bounds),changes=len(changes),fleet=len(fleet))


def check(out):
    if not __debug__:
        raise RuntimeError('请启用 Python 断言')
    base=Path(out)/'results'
    points,pairs=endpoints(base)
    intervals=fixed(base,points)
    folds=holdouts(base,points,pairs)
    stressed=stress(base,points,pairs,folds)
    groups,checks=summaries(base,stressed)
    op,od=orfeo(base)
    return dict(status='PASS',S02=len(points),adjacent=len(pairs),fixed_B=intervals,holdouts=len(folds),
                pressure=len(stressed),summaries=groups,contrasts=checks,O5P=op,O5P_pairs=od,
                grid=grid(base),**planning(base))


if __name__=='__main__':
    print(json.dumps(check(Path(__file__).resolve().parents[1])))
