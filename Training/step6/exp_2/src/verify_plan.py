"""Second implementation of plan valuation. Read requests, independently evaluate, then compare stdout."""
from verify_base import *
from verify_capacity import supply,limits
def price(s,g,c,options):
    if s is None:return None
    m=s['model']
    if m=='M3':return g+s['B_W']
    if m=='M0':return g+c+s['Rp_W']
    if m=='M1':return c+s['a_W']+(1+s['b'])*g
    assert m=='M2'
    extra=s['U_W'] if 'U_W'in s else options[s['bundle_id']]+s['X_W']
    extra+=s['bridge_W']
    if 'eta'in s:return (g+c+extra)/s['eta']
    p=supply(s['family'],g,c,extra,s['count12'])
    return None if p is None else p+s['other_ac_W']

def profile(req,r,frozen,combos,windows):
    if ('configuration'not in req or req.get('active_per_host',4)!=4 or req.get('state','active')!='active'
        or req.get('exclusive',True)is not True):
        test('plan.incomplete',r['status']=='partial'and r.get('hosts')is None and not r.get('capacity')and not r.get('scenario'))
        return
    cfg=req['configuration'];g,c,m=frozen[cfg];n=req.get('jobs');n=m*n if n else None
    s=req.get('scenario');p=price(s,g,c,combos);d=req.get('duration_s')
    fields('plan.real',r,dict(known_W=g+c,G_W=g,Cp_W=c,hosts=n,hosts_per_job=m,
         known_batch_kW=n*(g+c)/1000 if n else None,known_kWh=n*(g+c)*d/3600000 if n and d else None,
         scenario_batch_kW=p*n/1000 if p and n else None,scenario_kWh=p*n*d/3600000 if p and d and n else None,
         grade='C'if p else 'UNSET',status='scenario'if p else 'partial'))
    test('plan.scope',('NO_COMPLETED_RUN'in r['history_warnings'])==(cfg in ('LoRA-02','LoRA-08')))
    if s:
        near('plan.real',r['scenario']['node_W'],p)
        if p is not None:fields('plan.real',r['scenario'],dict(Rp_cond_W=p-g-c,B_cond_W=p-g,approved=False))
        if s['model']=='M3':test('plan.scope',not r['scenario']['cpu_added'])
    if n and 'budget_W'in req:
        H=D(req['budget_W']);h=D(req.get('reserve_W',0));L=H/n-h
        fields('plan.quota',r['frozen_limits'],dict(equal_limit_net_W=L,B_fill_W=floor(L-g) if g<=L else None,
            Rp_fill_W=floor(L-g-c) if g+c<=L else None))
        if p:
            j=int(H//((p+h)*m))
            fields('plan.capacity',r['capacity'],dict(node_W=p,total_W=n*p,energy_kWh=p*n*d/3600000 if d else None,
                 within=n*(p+h)<=H,max_jobs=j,max_hosts=j*m,margin_W=H-n*(p+h),budgeted_W=n*(p+h)))
            test('plan.capacity',j*m*(p+h)<=H<(j+1)*m*(p+h))
        else:test('plan.scope','capacity'not in r)
        if s and 'family'in s:
            a,b=limits(s['family'],s['count12'],g,c,L-s['other_ac_W'])
            shift=s['bridge_W']+combos.get(s.get('bundle_id'),0)
            l=ceil(max(0,a-shift))if a is not None else None;u=floor(b-shift)if b is not None else None
            ok=l is not None and u is not None and l<=u
            fields('plan.quota',r['dc_range'],dict(available=ok,low_W=l if ok else None,high_W=u if ok else None))
        if req.get('compare_history'):
            test('plan.history',len(r['history'])==len(windows)-1)
            for entry in r['history']:
                scale=entry['scale'];w=windows[scale]
                top=max(t[2]for t in w);k=max(t[2]+t[3]for t in w)
                fields('plan.history',entry,dict(samples=len(w),G_peak_W=top,K_peak_W=k,
                    B_bound_W=floor(L-top)if L>=top else None,Rp_bound_W=floor(L-k)if L>=k else None))
                if s is None:continue
                points=[price(s,a,b,combos)for _,_,a,b,t in w]
                useful=[p for p in points if p is not None];complete=len(points)==len(useful)
                pk=max(useful)if complete else None
                fields('plan.history',entry,dict(supported=len(useful),unknown_windows=len(points)-len(useful),
                    fit_all=pk<=L if complete else None,peak_W=pk,over_supported=sum(p>L for p in useful)if useful else None,
                    capacity_jobs=int(H//(pk+h))if complete else None,
                    historical_energy_kWh=sum(v*wi[4]for v,wi in zip(points,w))/3600000 if complete and scale!='rolling'else None))

def schedule(x,r,fw,combos):
    # Independent intersection by midpoints, no active-set updates.
    one=x['start_s'];last=x['end_s'];grid=x['grid_s'];all_rows=x['deployments']
    a=set([one,last]);jobs=key(x['jobs'],'job')
    for obj in x['jobs']+all_rows:a.update([obj['start_s'],obj['end_s']])
    a.update(i for i in range(grid,int(last)+1,grid)if one<i<last)
    cuts=sorted(a);test('plan.coverage',len(cuts)==len(r['slices'])+1)
    expected=known=missing=priced=bad=knJ=acJ=D(0);peak=[];totals=[];checkunit=[];day=defaultdict(lambda:defaultdict(D))
    isfull={j:True for j in jobs}
    for l,b,parts in zip(cuts,cuts[1:],r['slices']):
        mid=(D(l)+b)/2;t=D(b)-l
        on=[j for j,z in jobs.items()if z['start_s']<=mid<z['end_s']]
        mapped={v['host']:v for v in all_rows if v['start_s']<=mid<v['end_s']}
        valid={};active=0;dc=[];ac=[];records=key(parts['physical'],'host');test('plan.coverage',records.keys()==mapped.keys())
        for j in on:
            desc=jobs[j];g,c,m=fw[desc['configuration']];active+=m
            relevant=[v for v in mapped.values()if v['job']==j]
            unsupported=sum(not(v['state']=='active'and sorted(v['active'])==[0,1,2,3]and v['exclusive']is True)for v in relevant)
            bad+=unsupported*t;missing+=(m-len(relevant))*t
            complete=len(relevant)==m and not unsupported;isfull[j]&=complete
            k=g+c if complete else None
            p=price(desc.get('scenario'),g,c,combos) if complete else None
            if complete:dc+=[k]*m
            if p is not None:ac+=[p]*m
            for o in relevant:
                fields('plan.physical',records[o['host']],dict(known_W=k,known_kWh=k*t/3600000 if k else None,scenario_W=p,
                      scenario_kWh=p*t/3600000 if p else None,counted_as_full=complete))
        expected+=t*active;known+=t*len(dc);priced+=t*len(ac)
        knJ+=sum(dc)*t;acJ+=sum(ac)*t
        d=day[l//86400];d['known']+=sum(dc)*t;d['ac']+=sum(ac)*t;d['hosts']+=active*t
        amount=sum(ac)if len(ac)==active and active else None
        fields('plan.slices',parts,dict(start_s=l,end_s=b,expected_hosts=active,known_subtotal_W=sum(dc)if dc else None,
               scenario_subtotal_W=sum(ac)if ac else None,planned_scope_W=amount))
        if amount is not None:
            peak.append(amount);expected_W=amount+x['reserve_W']*active
            totals.append(expected_W<=x['budget_W']);checkunit.append(max(ac)+x['reserve_W']<=x['per_host_limit_W'])
            fields('plan.slices',parts,dict(margin_W=x['budget_W']-expected_W,within_batch=totals[-1],within_per_host=checkunit[-1]))
        else:test('plan.slices',all(parts[k]is None for k in ('margin_W','within_batch','within_per_host')))
    for z,k in zip(r['days'],sorted(day),strict=True):
        v=day[k]
        fields('plan.days',z,dict(known_covered_kWh=v['known']/3600000 if v['known']else None,scenario_covered_kWh=v['ac']/3600000 if v['ac']else None,
                                 expected_node_s=v['hosts']))
    total=len(x['inventory'])*(last-one);ok=expected==priced
    verdict=lambda xs:False if False in xs else True if xs and ok else None
    fields('plan.coverage',r,dict(inventory_node_s=total,expected_node_s=expected,known_node_s=known,missing_node_s=missing,scenario_node_s=priced,
        unsupported_node_s=bad,outside_jobs_node_s=total-expected,unknown_inventory_node_s=total-priced,
        unknown_scenario_node_s=expected-priced,unknown_known_node_s=expected-known,recorded_node_s=expected-missing,
        partial_job_support_node_s=expected-known-bad-missing,known_covered_kWh=knJ/3600000 if known else None,
        scenario_covered_kWh=acJ/3600000 if priced else None,scenario_plan_kWh=acJ/3600000 if ok else None,
        known_plan_kWh=knJ/3600000 if known==expected else None,full_active_jobs=sum(isfull.values()),
        scenario_plan_peak_W=max(peak)if ok else None,scenario_inventory_kWh=acJ/3600000 if ok and total==expected else None,
        within_batch=verdict(totals),within_per_host=verdict(checkunit)))

def plans(fw,options,w,intervals):
    index=key(readtab('examples/index.csv'),'case_id');rs=key(T('plans'),'case_id')
    test('plan.records',len(index)==145 and index.keys()==rs.keys())
    files=key(readtab('tests/replay.csv'),'case_id');test('plan.records',files.keys()==index.keys())
    ans={}
    for name,i in index.items():
        req=i['request'];path=i['response']
        r=ri(path);ans[name]=r
        test('plan.records',i['exit_code']=='0'and i['stderr_bytes']=='0' and sha(path)==i['response_sha256']and sha(req)==i['request_sha256']
              and files[name]['passed']=='True' and path==rs[name]['evidence']and rs[name]['status']==r['status']==i['status'])
        test('plan.scope',all(r[k]is False for k in ('verified','synthetic','approved')))
        if r['status']=='reject':
            test('plan.rejection',bool(r['reason']) and not any(type(z) in (D,int) for z in r.values()))
            continue
        x=ri(req)
        test('plan.scope',r['measured_W']is None and r['validated_W']is None and r['normal_completion']is None)
        k=x.get('kind','profile')
        if k=='profile':profile(x,r,fw,options,w)
        if k=='schedule':schedule(x,r,fw,options)
        if k=='bias':
            sec=x['occupied_node_s']if 'occupied_node_s'in x else x['hours']*3600*x['hosts']
            fields('plan.annual',r,dict(occupied_node_s=sec,bias_MWh=D(sec)*x['signed_error_W']/3600000000,
                   simultaneous_bias_kW=D(x['hosts'])*x['signed_error_W']/1000))
        if k=='meter':
            v=x['record'];b=v['N_W']-v['G_W'];z=v.get('C_domain')
            fields('plan.declared',r['declaration'],dict(B_W=b,R_W=b-v['C_W']if z=='package'else None,
               R_proxy_W=b-v['C_W']if z=='proxy'else None))
        if k=='envelope':
            for seg in r['bounds']:
                a,b=intervals[seg['scale'],x['jobs'],x.get('reserve_W',0),x['family'],x['count12']]
                for opt in seg['options']:
                    u=options[opt['parameter_id'].split('_',1)[1]]
                    left=a-u if a is not None else None;right=b-u if b is not None else None
                    if 'bridge_W'in x and right is not None:
                        if right<0:left=right=None
                        else:left=max(0,left)
                    fields('plan.bounds',opt,dict(U0_W=u,low_W=left,high_W=right,nonempty=left is not None))
    def q15(id0):return next(r for r in ans[id0]['history'] if r['scale']=='q15')
    def p(id0):return ans[id0]['scenario']['node_W']
    pairs=[]
    def case(what,cond,detail):
        pairs.append(dict(check=what,outcome='PASS'if cond else 'FAIL',scope=detail));test('plan.mutations',cond,what)
    case('cent',q15('adj_lower')['fit_all']and not q15('adj_upper')['fit_all'],'HPE X=40.03/40.04，前六小时刻钟翻转')
    case('minute_phase',not next(z for z in ans['adj_lower']['history']if z['scale']=='all_q')['fit_all'],'同一条件扩大至全部完整刻钟不再满足')
    case('signed_bridge',p('bridge_same')==p('idle_10_0')==p('direct_u'),'U0+40+0 与 U0+45−5 及直接给81一致')
    case('loss',abs(p('aux')-p('idle_10_0')-5)<D('1e-9'),'未计辅助交流5 W只加一次')
    case('decimal',ans['precise_288_8084549983685']['capacity']['within']and not ans['precise_288_808454998368500001']['capacity']['within'],'恰好30kW与超出每台1e−18 W')
    case('reserve',ans['larger_10_0']['scenario_kWh']==ans['larger_10_40']['scenario_kWh']and
         ans['larger_10_0']['capacity']['max_jobs']!=ans['larger_10_40']['capacity']['max_jobs'],'预留改变容量不改变运行电量')
    case('constant',p('anchor_10_0')==p('same_M3'),'冻结点合并代理只加一次')
    case('migration',len(ans['run_migration']['moves'])==1 and len(ans['run_migration']['days'])==2 and
         ans['run_migration']['expected_node_s']==2000 and ans['run_migration']['unknown_inventory_node_s']==2000,'换机不多计，库存未分配另报')
    case('double',ans['dedup']['scenario_plan_kWh']==ans['mixed_0']['scenario_plan_kWh']and ans['dedup']['duplicate_rows_ignored']==1,'完全重复行不重计')
    case('mixed',len({ans['mixed_'+z]['scenario_plan_kWh'] for z in ['0','450','900']})==1 and
        ans['mixed_900']['within_batch'] and not ans['mixed_0']['within_batch']and not ans['mixed_900']['within_per_host'],'混排只改时点，能量守恒，分机与整批不同')
    case('missing',ans['old_LoRA_one_named']['missing_node_s']==900 and ans['old_LoRA_staggered']['missing_node_s']==450 and
       ans['old_LoRA_staggered']['known_plan_kWh']is None,'缺机只计已有完整映射的时段')
    case('midnight',ans['run_midnight_real']['unknown_scenario_node_s']==D('67.25')and ans['run_midnight_real']['scenario_plan_kWh']is None,'跨日未定驻留不补零')
    case('outside',ans['outside']['scenario']['status']=='out_of_curve'and p('outside')is None,'曲线外拒绝整机估计')
    case('calendar',ans['annual_full']['bias_MWh']==438 and ans['annual_partial']['bias_MWh']==D('109.5')and ans['bias_neg']['bias_MWh']==D('-109.5'),'年度与实际占用，偏差可为负')
    case('nonapproval',all(r.get('approved')is False for r in ans.values()),'情景或声明不批准')
    for name in ['decl_mismatch','decl_PDU','decl_window','decl_incomplete','wrong_proxy','double_cpu','double_eta','negative_X',
                 'collision','duplicate_slot','bad_time','duplicate_key','nan','bad_working','wrong_memory','not_equal','nominal']:
        case(name,ans[name]['status']=='reject',ans[name].get('reason'))
    out['tests/mutations.csv']=pairs
    for z in T('plans_comparison'):
        v=ans[z['case_id']]
        if z['old_known_kW']:near('plan.legacy',v.get('known_batch_kW',v.get('known_avg_covered_over_horizon_kW')),z['old_known_kW'])
        if z['old_known_kWh']:near('plan.legacy',v.get('known_kWh',v.get('known_covered_kWh')),z['old_known_kWh'])
        if z['prior_scenario_node_W']:near('plan.legacy',v['scenario']['node_W'],z['prior_scenario_node_W'])
