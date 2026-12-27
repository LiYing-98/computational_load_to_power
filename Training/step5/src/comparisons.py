"""Paired, equal-job summaries. Direction is MAE of simpler minus MAE of richer model."""
from common import *
from statistics import median
from score import PERIODS,macro
from estimate import METHODS
from groups import SCHEMES
PAIRS=[('C0','C1'),('C1','C2N'),('C0','C3P300'),('C1','C3B300'),('C3P300','C3B300'),('C0','C3B300')]
for k,base in [('P','C0'),('B','C1')]:
    PAIRS.extend([(base,f'C3{k}{t}') for t in [60,900]]+[(f'C3{k}300',f'C3{k}'+t) for t in ['60','900','300_m30','300_p30']])
CORE=('C0','C1','C2N','C3P300','C3B300')
EPS=1e-6
def vs(a,b):return a+'-vs-'+b
def get(z,k):return float(z[k])
def values(rows,k):return [float(z[k]) for z in rows if z[k] not in ('',None)]
def total(rows,k):return math.fsum(values(rows,k))
def support(k):return 'native_scored' if k=='native' else 'scored'
def strata(z):
    n=int(z['business_history']);f=float(z['shared_fraction'])
    return [('all','all'),('business',z['business']),('cards',z['cards']),('joint',z['business']+'-'+z['cards']),
     ('share','none' if f==0 else 'full' if f==1 else 'partial'),('business_n','0' if n==0 else '1' if n==1 else '2-4' if n<5 else '5+')]
def summary(A,base,count):
    row=dict(**base,paired_jobs=len(A),denominator=count,coverage=len(A)/count if count else None,windows=sum(int(z['windows']) for z in A),valid_s=total(A,'valid_s'))
    if not A:return row
    z=max(sorted(A,key=lambda r:r['run_id']),key=lambda x:get(x,'MAE_W'))
    v=values(A,'MAE_W');time=values(A,'valid_s');q=sorted(v)[math.ceil(.9*len(v))-1]
    row.update(MAE_W=avg(v),bias_W=avg(values(A,'bias_W')),median_W=median(v),p90_job_W=q,worst_job=z['run_id'],worst_MAE_W=max(v),
               worst_abs_W=max(values(A,'max_abs_W')),duration_MAE_W=macro(v,time)['duration_weighted_W'],
               group_bias_kW=avg(values(A,'group_bias_kW')),group_MAE_kW=avg(values(A,'group_MAE_kW')),
               group_net_kWh=total(A,'group_net_kWh'),group_abs_kWh=total(A,'group_abs_kWh'),node_net_kWh=total(A,'node_net_kWh'),
               node_abs_kWh=total(A,'node_abs_kWh'),observed_group_kWh=total(A,'observed_group_kWh'),
               MAPE_pct=avg(values(A,'MAPE_pct')),mean_rel_net_pct=avg(values(A,'rel_net_pct')),mean_rel_abs_energy_pct=avg(values(A,'rel_abs_energy_pct')),
               known_terms_effect_pct=avg(values(A,'known_terms_effect_pct')),host_MAE_W=avg(values(A,'host_MAE_W')),
               host_max_W=max(values(A,'host_max_W'),default=None),host_abs_kWh=total(A,'host_sum_abs_kWh') if values(A,'host_sum_abs_kWh') else None,
               synchronous_group_kWh=total(A,'synchronous_abs_group_kWh') if values(A,'synchronous_abs_group_kWh') else None,
               direct_jobs=sum(int(z['native']) for z in A),fallback_jobs=sum(1-int(z['native']) for z in A))
    if row['host_abs_kWh']:row['cancellation']=1-row['synchronous_group_kWh']/row['host_abs_kWh']
    if row['observed_group_kWh']>0:row.update(energy_net_pct=100*row['group_net_kWh']/row['observed_group_kWh'],
                         energy_abs_pct=100*row['group_abs_kWh']/row['observed_group_kWh'])
    return row
def main():
    data=read(O/'results/job_scores.csv');J=keyed(O/'results/jobs.csv')
    index=bins(data,lambda r:(r['scheme'],r['period'],r['method']))
    extras=bins(read(O/'results/support.csv'),lambda r:(r['scheme'],r['method']))
    coverage=[];pairs=[];sums=[];strats=[];gains=[];tols=[];reversals=[]
    for sch in SCHEMES:
        for per,k in PERIODS.items():
            M={}
            for method in METHODS:
                L=index[sch,per,method];M[method]={r['run_id']:r for r in L}
                assert len(L)==len(M[method])==len(J)
                D=[r for r in L if int(r['opportunity'])];A=[r for r in D if int(r['scored'])];N=[r for r in A if int(r['native_scored'])]
                F=[r for r in A if not int(r['native_scored'])]
                base=dict(scheme=sch,period=per,scale_s=k,method=method)
                E=extras[sch,method]
                c=dict(**base,requests=len(L),opportunities=len(D),no_window=len(L)-len(D),eligible_windows=sum(int(x['windows']) for x in D),
                    native=len(N),fallback=len(F),service=len(A),no_support=len(D)-len(A),
                    service_over_requests=len(A)/len(L),native_over_requests=len(N)/len(L),native_fraction=len(N)/len(D),service_fraction=len(A)/len(D),
                    windows=sum(int(x['windows']) for x in A),eligible_valid_s=total(D,'valid_s'),scored_valid_s=total(A,'valid_s'),native_valid_s=total(N,'valid_s'),
                    unknown_eligible_node_h=sum(get(z,'valid_s')*get(z,'nodes')/3600 for z in D if not int(z['service'])), 
                    no_support_ids='|'.join(z['run_id'] for z in D if not int(z['service'])),fallback_ids='|'.join(z['run_id'] for z in F),
                    no_window_ids='|'.join(z['run_id'] for z in L if not int(z['opportunity'])))
                if per=='full':
                    for field in ['span_s','gap_s','known_node_h','unknown_parameter_node_h','missing_observation_node_h','unknown_node_h',
                                  'valid_outside_full_quarters_s','full_quarter_valid_s','q_scored_node_h']:
                        c[field]=total(E,field)
                coverage.append(c)
                for view,U in [('native',N),('service',A),('fallback_only',F)]:
                    b=dict(**base,comparison='single',support_set=view,run_id='ALL',branch=view)
                    sums.append(summary(U,b,len(D)))
                    if method in CORE and view!='fallback_only':
                        sets=collections.defaultdict(list)
                        for r in D:
                            for axis,val in strata(r):sets[axis,val].append(r)
                        for (axis,val),Z in sets.items():
                            if axis=='all':continue
                            incl=[z for z in Z if int(z[support(view)])]
                            strats.append(summary(incl,dict(**b,axis=axis,level=val),len(Z)))
                    if method in CORE and U:
                        for tol in (2,5,10,15,20):
                            tols.append(dict(**base,view=view,jobs=len(U),tol_W=tol,
                                job_MAE_at_most=sum(get(z,'MAE_W')<=tol for z in U),all_windows_at_most=sum(get(z,'max_abs_W')<=tol for z in U),
                                job_fraction=avg(get(z,'MAE_W')<=tol for z in U),max_fraction=avg(get(z,'max_abs_W')<=tol for z in U)))
            for ma,mb in PAIRS:
                allpairs=vs(ma,mb)
                opp=[j for j in J if int(M[ma][j]['opportunity'])]
                for view in ('native','service'):
                    f=support(view)
                    common=[j for j in opp if int(M[ma][j][f]) and int(M[mb][j][f])]
                    base=dict(scheme=sch,period=per,scale_s=k,comparison=allpairs,support_set=view)
                    for m in (ma,mb):
                        sums.append(summary([M[m][j] for j in common],dict(**base,run_id='ALL',branch='paired',method=m),len(opp)))
                    G=[];sets=collections.defaultdict(list);counts=collections.defaultdict(list)
                    for j in opp:
                        for axis,v in strata(M[ma][j]):counts[axis,v].append(j)
                    for j in common:
                        a,b=M[ma][j],M[mb][j]
                        assert a['support_key']==b['support_key'] and a['windows']==b['windows'] and a['valid_s']==b['valid_s']
                        g=get(a,'MAE_W')-get(b,'MAE_W')
                        z=dict(**base,run_id=j,valid_s=a['valid_s'],windows=a['windows'],business=a['business'],cards=a['cards'],shared_fraction=a['shared_fraction'],
                          count_A=a['param_jobs'],count_B=b['param_jobs'],actual_A=a['executed_method'],actual_B=b['executed_method'],A_W=a['MAE_W'],B_W=b['MAE_W'],
                          gain_W=g,result='win' if g>EPS else 'loss' if g<-EPS else 'tie',
                          abs_group_gain_kWh=get(a,'group_abs_kWh')-get(b,'group_abs_kWh'),abs_net_group_gain_kWh=abs(get(a,'group_net_kWh'))-abs(get(b,'group_net_kWh')),
                          bias_A_W=a['bias_W'],bias_B_W=b['bias_W'],support_key=a['support_key'])
                        if per=='q15' or (ma,mb) in PAIRS[:6]:pairs.append(z)
                        for axis,v in strata(a):sets[axis,v].append(z)
                    for (axis,level),ids in counts.items():
                        if axis!='all' and (per!='q15' or (ma,mb) not in PAIRS[:6]):continue
                        Z=sets[axis,level];den=len(ids)
                        r=dict(**base,axis=axis,level=level,eligible_jobs=den,coverage_A=sum(int(M[ma][j][f]) for j in ids),coverage_B=sum(int(M[mb][j][f]) for j in ids),
                            paired_jobs=len(Z),windows=sum(int(u['windows']) for u in Z),valid_s=total(Z,'valid_s'))
                        if Z:
                            zmax=sorted(Z,key=lambda z:(-z['gain_W'],z['run_id']))[0]
                            zmin=sorted(Z,key=lambda z:(z['gain_W'],z['run_id']))[0]
                            vals=values(Z,'gain_W')
                            r.update(A_W=avg(values(Z,'A_W')),B_W=avg(values(Z,'B_W')),gain_W=avg(vals),median_gain_W=median(vals),
                              wins=sum(z['result']=='win' for z in Z),ties=sum(z['result']=='tie' for z in Z),losses=sum(z['result']=='loss' for z in Z),
                              best_job=zmax['run_id'],best_gain_W=zmax['gain_W'],worst_job=zmin['run_id'],worst_gain_W=zmin['gain_W'],
                              bias_A_W=avg(values(Z,'bias_A_W')),bias_B_W=avg(values(Z,'bias_B_W')),
                              abs_group_gain_kWh=total(Z,'abs_group_gain_kWh'),abs_net_group_gain_kWh=total(Z,'abs_net_group_gain_kWh'))
                            if len(vals)>1:
                                r.update(drop_one_min_W=(math.fsum(vals)-max(vals))/(len(vals)-1),drop_one_max_W=(math.fsum(vals)-min(vals))/(len(vals)-1))
                            for tol in (2,5,10,15,20):
                                r[f'simpler_pass_{tol}']=sum(float(z['A_W'])<=tol for z in Z)
                                r[f'richer_pass_{tol}']=sum(float(z['B_W'])<=tol for z in Z)
                        gains.append(r)
    put('results/scores.csv',sums);put('results/coverage.csv',coverage);put('results/strata.csv',strats)
    put('results/pairs.csv',pairs);put('results/gains.csv',gains);put('results/tolerance.csv',tols)
    for z in gains:
        if z['axis']=='all' and z['scheme']=='prior' and z['support_set']=='native' and z['period']=='q15' and z['paired_jobs'] and z['comparison'] in [vs(*ab) for ab in PAIRS[:6]]:
            print(z['comparison'],z['paired_jobs'],round(z['gain_W'],3),z['wins'],z['ties'],z['losses'],z['worst_job'],round(z['worst_gain_W'],3))
if __name__=='__main__':main()
