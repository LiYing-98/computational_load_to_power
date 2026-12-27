"""Independent arithmetic on saved results. No imports from production or prototype functions."""
from common import *
from fractions import Fraction as Fr
from collections import Counter,defaultdict
import statistics as st
import numpy as np
def R0(k):return rows(O/f'results/{k}.csv')
ok=[]
def eq(x,y,tol=1.e-7):
    if y is None:assert x is None or x=='',x
    else:assert x is not None and x!=''and abs(float(x)-float(y))<tol,(x,y)
def item(name,n,note):
    assert n>0;ok.append(dict(test=name,instances=n,status='PASS',method=note))
def budgets():
    base=Fr('2469.6296436525395')+Fr('241.561901349092')
    lo=Fr('5254.2707476900805')/2
    assert Fr(3000)*3/100-30-10==50
    for r in R0('budget'):
        a=Fr(r['G_allowance_W']or 0)+Fr(r['C_allowance_W']or 0)
        if r['scope']=='capacity':
            p=base if r['case_id'].startswith('SD')else lo
            eq(r['per_node_R_limit_W'],Fr(30000,int(r['planned_nodes']))-p-a)
        else:
            z=Fr(r['tolerance_pct'])*30-a
            eq(r['remaining_W'],z)
            if r['scope'].startswith('total'):
                eq(r['deficit_W'],max(0,-z));eq(r['usable_W'],max(0,z))
    item('budget',len(R0('budget')),'rational arithmetic from original per-node and per-job constants')
    hand=[]
    for x in R0('critical'):
        n=int(x['planned_nodes']);m=int(x['hosts_per_job']);u=Fr(x['allowance_G_C_W']);shift=int(x['delta_R_W'])
        v=Fr(30000,n);z=v-u-(base if m==1 else lo)
        eq(x['critical_R_W'],z)
        fit=[k for k in range(0,31,m)if (v+shift)*k<=30000]
        eq(x['max_hosts'],max(fit));eq(x['total_W'],(v+shift)*n);assert (n in fit)==(x['possible']=='True')
        assert (n in fit and z+shift>=0)==(x['physical_scenario_possible']=='True')
        if u==0 and m==1:hand.append(dict(n=n,boundary_fraction_W=str(z),trial_shift_W=shift,trial_power_W=float((v+shift)*n),max_hosts=max(fit)))
    table('tests/hand.csv',hand)
    for r in R0('stair'):
        n=int(r['max_hosts']);k=base+Fr(r['R_W'])
        assert n*k<=30000<(n+1)*k
    item('discrete',len(R0('critical'))+len(R0('stair')),'integer enumeration and bounding inequalities including exact equalities')
    for v in R0('effects'):
        z=Fr(v['per_host_bias_W'])*Fr(v['hosts'])
        eq(v['delta_kWh'],z*Fr(v['duration_s'])/3600000);eq(v['system_bias_kW'],z/1000)
    p=read(O/'results/peak_check.json')
    assert p['true_peak_bias_W']==-200 and p['own_peak_bias_W']==0 and p['energy_bias_kWh']==0 and p['common_peak'] is False
    item('energy_peak',len(R0('effects'))+1,'J divided by 3.6 million; displaced peaks recomputed manually')
def branches():
    pts=rows(B/'audit/psu_points.csv')
    def ac(voltage,n,load):
        t=[v for v in pts if int(v['rail_V'])==voltage]
        e=np.interp(load/n,[float(v['out_W'])for v in t],[float(v['eff_pct'])for v in t],left=np.nan,right=np.nan)/100
        return load/e
    main={v['case']:v for v in R0('psu')}
    for key,v in main.items():
        n=int(v['count_12']);g=float(v['G_dc_W']);o=float(v['total12_dc_W'])
        u=ac(12,n,o)+ac(54,2*n,g)
        if math.isnan(u):eq(v['input_W'],None);continue
        eq(v['input_W'],u);eq(v['conversion_loss_W'],u-g-o);eq(v['R_proxy_trial_W'],u-g-float(v['C_proxy_dc_W']))
    for v in R0('coupling'):
        t=main[v['case']];n=int(t['count_12']);i=float(v['delta_G_W']);j=float(v['delta_C_W'])
        u=ac(12,n,float(t['total12_dc_W'])+j)+ac(54,2*n,float(t['G_dc_W'])+i)
        eq(v['new_input_W'],None if math.isnan(u)else u)
        eq(v['conversion_effect_W'],None if math.isnan(u)else u-i-j-float(t['input_W']))
    for v in R0('rail_cutoffs'):
        m=int(v['PSU_count'])//3;g=float(t['G_dc_W']);c=float(t['C_proxy_dc_W'])
        def total(z):return ac(12,m,z+c)+ac(54,m*2,g)
        if v['other_DC_cut_W']:eq(total(float(v['other_DC_cut_W']))*int(v['hosts']),30000)
        else:assert total(301.89*m-c)*int(v['hosts'])>30000
    for u in R0('feasibility'):
        n=int(u['hosts'])
        if u['grade']=='scenario':
            loads=[float(v['input_W'])+float(u['extra_bound_W'])for v in main.values()if v['input_W']]
        else:
            loads=[float(x['source_N_W'])for x in rows(P/'audit/paper_columns.csv')if x['host']==u['reference'][:3]and x['group']=='LLM_QLoRA']
        rooms=[float(u['budget_W'])-v*n for v in loads]
        eq(u['pass_count'],sum(val>=0 for val in rooms));eq(u['min_room_W'],min(rooms));eq(u['max_room_W'],max(rooms))
    item('PSU_and_bounds',sum(len(R0(k))for k in ['psu','rail_cutoffs','coupling','feasibility']),'numpy measured output interpolation including out-of-support cases; actual published N for eight cards')
def papers():
    f=rows(P/'audit/paper_columns.csv');lookup={}
    for t in f:
        n=Fr(t['source_N_W']);g=sum(map(Fr,t['gpu_values_or_total'].split('|')));c=t['source_C_W']
        lookup[t['host']+'@'+t['condition']]=dict(B=n-g,R=n-g-Fr(c) if c else None,t=Fr(t['nominal_s']or 0),row=t)
    stats=defaultdict(list)
    for v in R0('paper_deletions'):
        qty=v['quantity'];a=lookup[v['host']+'@'+v['key']];val=a[qty];z=[]
        for k,y in lookup.items():
            r=y['row']
            if r['family']!=v['source_id']or r['group']=='idle':continue
            if v['split']=='hold_card_pair'and int(r['active_cards'])==int(v['active']):continue
            if v['split']!='hold_card_pair'and r['condition']==v['key']:continue
            if 'machine'in v['information']and r['host']!=v['host']:continue
            if 'business'in v['information']and r['group']!=v['business']:continue
            if v['information']=='cards'and int(r['active_cards'])!=int(v['active']):continue
            z.append(k)
        assert sorted(z)==sorted(v['donors'].split('|'))
        levels=[lookup[j][qty]for j in z]
        method=v['estimator']
        p=st.mean(levels)if method=='mean'else st.median(levels)if method=='median'else sum(lookup[j]['t']*lookup[j][qty]for j in z)/sum(lookup[j]['t']for j in z)
        eq(v['held_value_W'],val);eq(v['A_W'],p);eq(v['nominal_error_kWh'],(p-val)*a['t']/3600000)
        stats[tuple(v[k]for k in ['source_id','quantity','split','information','estimator'])].append(p-val)
    for v in R0('paper_summary'):
        z=stats[tuple(v[k]for k in ['source_id','quantity','split','information','estimator'])]
        eq(v['cell_abs_mean_W'],st.mean(list(map(abs,z))));eq(v['cell_mean_error_W'],st.mean(z));eq(v['worst_cell_W'],max(map(abs,z)))
    item('paper_table',sum(map(len,stats.values())),'independent donor construction and exact fractions; no score promotion')
def eagle():
    q=defaultdict(dict)
    for r in rows(Q/'results/eagle/paired900.csv'):q[r['row_id']][int(r['i'])]=tuple(float(r[k])for k in ('N_W','L','Z'))
    obs=R0('eagle_segments')
    for u in obs:
        row=q[u['row_id']];col=1 if u['clock']=='L'else 2
        if u['scale_s']=='900':y=[row[t]for t in sorted(row)]
        else:
            y=[list(map(st.fmean,zip(*(row[j]for j in range(i,i+4))))) for i in range(0,max(row)+1,4)if set(range(i,i+4))<=set(row)]
        n=[r[0]for r in y];diff=[r[col]for r in y];v=st.fmean(diff);k=n.index(max(n));n2=[w-r+v for w,r in zip(n,diff)]
        eq(u['mean_Bstar_W'],v);eq(u['Bstar_peak_miss_W'],max(diff)-v);eq(u['peak_difference_W'],max(n2)-max(n))
        eq(u['at_first_Nstar_peak_miss_W'],max(n[k]-n2[k],0))
    a=R0('eagle_span');long=[u for u in a if float(u['span_h'])>=24]
    assert len(long)==10 and sum(int(u['author_final'])for u in long)==0 and sum(float(u['max_continuous_h'])>=24 for u in long)==8
    assert sum(int(u['common_q'])for u in a)==34599
    item('Eagle',len(obs),'Python tuple regrouping; first maximum and separate peaks under L and Z')
def plans():
    for u in R0('plans'):
        k=u['plan_id'];r=read(O/u['response']);t=read(O/u['request'])
        assert r.get('approved')is False and not any(u[v]for v in ['validated_kW','validated_kWh','full_kW','full_kWh'])
        if 'original' in r and 'rows'in t:
            s=r['original'];parts=s['ledger'];d=Fr(str(t['duration_s']));origin=Fr(str(t.get('origin_s',0)))
            period=defaultdict(list);seen=set();synthetic=t['mode']=='synthetic'
            for v in parts:
                a=Fr(str(v['start_s']));b=Fr(str(v['end_s']))
                period[v['host']].append((a,b));seen.add(v['host'])
            assert len(seen)==int(u['hosts'])
            for seq in period.values():
                seq.sort()
                assert seq[0][0]==origin and seq[-1][1]==origin+d and all(a[1]==b[0]for a,b in zip(seq,seq[1:]))
            for grid in [s]+s['grid']:
                lo=Fr(str(grid['start_s']));hi=Fr(str(grid['end_s']));elapsed=hi-lo;unknown=Fr();power=Fr();whole=Fr();has=False
                for v in parts:
                    seconds=min(hi,Fr(str(v['end_s'])))-max(lo,Fr(str(v['start_s'])))
                    if seconds<=0:continue
                    valid=[Fr(str(x))for x in v['parts_W'].values()if x is not None]
                    if valid:has=True
                    power+=sum(valid)*seconds
                    if v['missing']:unknown+=seconds
                    else:whole+=sum(valid)*seconds
                prefix='scenario_' if synthetic else ''
                eq(grid[prefix+'known_kW'],power/elapsed/1000 if has else None)
                eq(grid[prefix+'known_kWh'],power/3600000 if has else None)
                eq(grid[prefix+'subtotal_kWh'],whole/3600000)
                eq(grid['unknown_node_h'],unknown/3600)
                eq(grid['scenario_kWh'if synthetic else 'full_kWh'],whole/3600000 if not unknown else None)
            eq(u['unit_kW_per_W'],Fr(str(s['unknown_node_h']))*3600/d/1000)
        elif 'trial_cases'in r:
            for x in r['trial_cases']:
                if x['id']=='redundant_outside':assert x['scenario_kW']is None
                else:
                    w=float(next(v['input_W']for v in R0('psu')if v['case']==x['id']))
                    eq(x['scenario_kW'],w*r['hosts']/1000);eq(x['scenario_kWh'],w*r['hosts']*.00025)
        if k in ('work','sd10','count10','no_deployment_size','type_unknown'):assert r.get('known_kWh')is None and r.get('unknown_node_h')is None
        if k=='work_rate':
            eq(r['workload_trial']['duration_s'],1250);eq(r['workload_trial']['scenario_known_kWh'],2711.1915450016313*1250/3.6e6);eq(r['known_kWh'],None)
        if k=='one_sided':eq(r['upper_kW'],30.6);eq(r['upper_kWh'],7.65);assert r['within_stated_max_budget'] is False
        if k=='mixed_budget':eq(r['room_W'],9000-2711.1915450016313-5254.2707476900805-990)
        if k=='board_missing':eq(r['covered_dc_W_per_host'],915);eq(r['scenario_kW'],None)
        if k=='board_complete':
            p=661/(.90+.04*(330.5-100)/400)+278/(.89+.06*(278-50)/400)
            eq(r['scenario_kW'],3*p/1000);eq(r['scenario_kWh'],3*p*1250/3600000)
        if k=='transition':
            z=(2711.1915450016313*(455.5+300)+5254.2707476900805*1374.75)/3600000
            eq(r['known_kWh'],z);eq(r['unknown_node_h'],4260.5/3600)
        if k=='midnight_real':eq(r['known_kWh'],2711.1915450016313/4000)
    item('plan_accounting',len(R0('plans')),'explicit intersection seconds, complete versus partial inventory, threshold and no-time checks')
def audit():
    root=O/'tests'
    first=read(root/'first_receipt.json')
    assert sha(root/'answers.json')==first['answers_sha256'] and sha(root/'qa_raw.jsonl')==first['raw_trace_sha256']
    for name in ('accounting.py','qa_adapter.py'):assert sha(B/'prototype'/name)==first['program'][name]
    x=read(root/'answers.json')
    assert set(x)==set(read(K/'qa/expected.json'))
    assert all(y['scope']=='synthetic_only' for y in x.values())
    for i in (1,2,4):eq(x['Q%02d'%i]['values']['N_W'],1800)
    for i in (3,5,9,11,12):assert x['Q%02d'%i]['status']=='reject'
    eq(x['Q08']['values']['loss_W'],1710/9)
    eq(x['Q10']['values']['mean_R_W'],(450-330-60)*4)
    eq(x['Q13']['values']['mean_R_W'],(900-660-120)*4);eq(x['Q13']['values']['host_R_W'],None)
    assert x['Q14']['values']['max_hosts']==[18000//(1560+i)for i in (239,240,241)]
    eq(x['Q15']['values']['delta_kWh'],(30+10+60)*8760)
    mutated=rows(root/'changed.csv');assert len(mutated)>=131 and all(v['result']=='PASS'for v in mutated)
    prior=rows(root/'regression.csv');assert len(prior)==12 and all(r['status']=='PASS'for r in prior)
    item('calls',len(x)+len(mutated)+len(prior),'manual spot checks, no edits to first official receipt and all changed calls')
    ids={v['source_id']for v in rows(O/'audit/sources.csv')}
    pts=R0('parameters')
    assert len(pts)==len({x['parameter_id'] for x in pts})
    assert all(x['approved']=='false' and x['grade']!='validated_candidate' for x in pts)
    for fn in ('parameters','models','equipment','coverage','psu'):
        for r in R0(fn):assert set(r['source_ids'].split('|'))<=ids,(fn,r['source_ids'])
    for r in R0('models'):assert not any(r[x] for x in ['mae_W','bias_W','worst_abs_W'])
    for fn in ('quarter','host_quarter'):
        for r in R0(fn):assert not any(r.get(x)for x in ['N_W','R_proxy_W','NG_us','NGC_proxy_us'])
    assert len(R0('slots'))==1196 and len(rows(O/'audit/measurement.csv'))==276
    item('boundaries',len(pts),'candidate IDs, source and grade links, null preservation and non-approval')
def run():
    budgets();branches();papers();eagle();plans();audit()
    table('tests/independent.csv',ok)
    print([(u['test'],u['instances']) for u in ok])
if __name__=='__main__':run()
