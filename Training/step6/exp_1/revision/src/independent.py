"""A separate calculation path. Host rows instead of job means, float fsum, bisect and numerical inversion.
No prototype, scales, power, review or reference-answer imports. Compare to production and control totals only after derivation.
"""
from base import *
import bisect
fs=math.fsum
def lines():
    d=defaultdict(list)
    for x in rows(E/'audit/psu_points.csv'):
        r=int(x['rail_V'])
        d['Delta',r].append((float(x['out_W']),float(x['eff_pct'])/100))
        d['Delta_nominal',r].append((30*int(x['load_pct']),float(x['eff_pct'])/100))
    for x in rows(B/'config/source_points.csv'):
        if x['source']=='H665':d['HPE',int(x['rail_V'])].append((3000*int(x['pct'])/100,float(x['eff_pct'])/100))
    assert len(d)==6 and all(len(a)==4 and a==sorted(a)for a in d.values())
    return d
def simulate(curve,model,g,c,u,n=1):
    ac=[]
    for v,p,r in [(12,fs([c,u])/n,n),(54,g/(n*2),n*2)]:
        pts=curve[model,v];x,y=zip(*pts)
        if p<x[0] or p>min(3000,x[-1]):return None
        j=min(3,max(bisect.bisect_left(x,p),1))
        a,b=x[j-1:j+1]
        eta=((b-p)*y[j-1]+(p-a)*y[j])/(b-a)
        ac.append(p*r/eta)
    return fs(ac)
def capacity(curve,g,c):
    records=[];detail=[];cross={}
    for m,z,h,res in itertools.product(['Delta','Delta_nominal','HPE'],[1,2],range(9,12),[0,40]):
        edge=curve[m,12]
        # Represent the numerical bracket by the actual per-supply load. No clipping of an unsupported case.
        left=edge[0][0];right=min(3000,edge[-1][0])
        def f(x):
            v=simulate(curve,m,g,c,x*z-c,z)
            if v is None:raise ValueError((x,z,c,m))
            return (v+res)*h-30000
        initial=left*z-c
        if f(left)>0:limit=None
        elif f(right)<=0:limit=right*z-c
        else:
            for _ in range(85):
                mid=(left+right)/2
                if f(mid)>0:right=mid
                else:left=mid
            limit=left*z-c
        records.append(dict(model=m,count12=z,n=h,reserve_W=res,lower_W=initial,upper_W=edge[-1][0]*z-c,
             cut_W=limit,method='per-supply numerical bisection'))
        cross[m,z,h,res]=limit
    for m in ['Delta','HPE','Delta_nominal']:
        for n in [1,2]:
            for u in [100.,150.,175.,362.218098650908]:
                p=simulate(curve,m,g,c,u,n)
                detail.append(dict(model=m,count12=n,U_W=u,G_W=g,C_proxy_W=c,input_W=p,ten_kW=p/100 if p else None))
    return records,detail,cross
def terminal():
    states=defaultdict(list);labels=0;elig={};jobdetail=[]
    host=get('host_quarter.csv')
    for x in host:
        key=x['run_id'],int(x['i'])
        good=int(x['nominal_us'])==900000000 and int(x['GC_proxy_us'])>=855000000
        if key in elig:assert elig[key]==good
        elig[key]=good
    for j in get('jobs.csv'):
        key=j['run_id'];ids={i for (r,i),yes in elig.items()if yes and r==key}
        aligned={k//4 for k in ids if k%4==0 and all(k+a in ids for a in range(4))}
        qualified=j['eligible_energy']=='True'and bool(j['raw_Wh']or j['consumed_energy_raw_J'])and j['all_inlets']=='True'
        labels+=int(qualified)
        z=dict(run_id=key,state=j['state'],business=j['business'],m=int(j['hosts']),q=len(ids),h=len(aligned),qualified=qualified)
        states[j['business'],j['state']].append(z);jobdetail.append(z)
    cancel=states['LoRA','CANCELLED']
    return jobdetail,dict(lora_cancelled=len(cancel),lora_cancelled_q=sum(x['q']for x in cancel),
            lora_cancelled_h=sum(x['h']for x in cancel),ac_labels_original=labels)
def measure(curves,minimum):
    source=get('host_quarter.csv')
    sd={j['run_id']for j in get('jobs.csv')if j['business']=='SD'and int(j['hosts'])==1}
    data={};agg=[];details=[];hourly=[]
    for row in source:
        key=row['run_id']
        if key not in sd:continue
        i=int(row['start_us'])//900000000
        assert i==int(row['i'])and int(row['nodes'])==1
        if int(row['nominal_us'])<900000000 or int(row['GC_proxy_us'])<855000000:continue
        assert (key,i)not in data
        data[key,i]=int(row['GC_proxy_us'])*1e-6,float(row['G_W']),float(row['C_proxy_W'])
    def reduce(vs):
        vs=list(vs);sec=fs(v[0]for v in vs)
        return (sec,*[fs(x[0]*x[j]for x in vs)/sec for j in (1,2)])
    for run in sorted(sd):
        for i in range(6):
            n=reduce(data[run,t]for t in range(4*i,4*i+4))
            hourly.append(((run,i),n))
    H=dict(hourly);Q={x:v for x,v in data.items()if x[1]<24}
    facts=dict(sd_n=len(sd),q_count=len(Q),h_count=len(H))
    for sample,scale,pool in [('front6','q',Q),('front6','h',H),('after1','q',{k:v for k,v in Q.items()if k[1]>=4}),
                          ('after1','h',{k:v for k,v in H.items()if k[1]>=1}),('all_candidates','q',data)]:
        avg={r:reduce(v for (t,i),v in pool.items()if r==t)for r in sd}
        outputs=defaultdict(list)
        for (run,i),(s,g,c) in sorted(pool.items()):
            cst=g+c;info={f'R{t}':cst+t for t in (200,210,230,240,250)}
            info.update(flat_G=avg[run][1]+c+240,flat_C=avg[run][2]+g+240)
            for name,fam,u,k in [('Delta_150','Delta',150,1),('HPE_150','HPE',150,1),('Delta_min','Delta',minimum,1),
                               ('Delta6_150','Delta',150,2),('HPE6_150','HPE',150,2)]:
                info[name]=simulate(curves,fam,g,c,u,k)
            for k,val in info.items():
                x=dict(sample=sample,scale=scale,run_id=run,i=i,mode=k,s=s,G_W=g,C_proxy_W=c,input_W=val,
                       over=val>3000 if val is not None else None,conditional_kWh=val*s/3600000 if val else None)
                outputs[k].append(x);details.append(x)
        for mode,v in outputs.items():
            group=[x for x in v if x['input_W']is not None];hits=[x for x in group if x['over']]
            energy=fs(x['conditional_kWh'] for x in group)if group else None
            peak=max((x['input_W']for x in group),default=None)
            summary=dict(sample=sample,scale=scale,mode=mode,n=len(v),valid=len(group),unknown=len(v)-len(group),over=len(hits),
                      peak_W=peak,covered_kWh=energy,over_window_s=fs(x['s']for x in hits),min_headroom_W=min(3000-x['G_W']-x['C_proxy_W']for x in v))
            agg.append(summary)
            if sample=='front6':
                if mode=='R240':
                    facts['r240_'+scale+'_over']=len(hits);facts['r240_'+scale+'_energy']=energy;facts['r240_'+scale+'_headroom']=summary['min_headroom_W']
                if mode=='Delta_min':
                    facts['delta_min_valid_'+scale]=len(group)
                    if scale=='q':facts['delta_min_over_q']=len(hits)
                if mode in ('Delta_150','HPE_150'):facts[mode[0].lower()+'_u150_'+scale+'_over']=len(hits)
                if scale=='q'and mode in ('flat_G','flat_C'):facts['r240_'+mode.lower()]=len(hits)
            if sample=='after1'and scale=='q'and mode=='R240':facts['r240_after1h']=len(hits)
    return facts,details,agg
def checknum(a,b,eps=1e-7):
    if a is None or b=='':
        assert a is None and b==''
        return 0
    if type(a)is bool:assert b==str(a);return 0
    if type(a)is int:assert int(b)==a;return 0
    diff=abs(a-float(b));assert diff<eps,(a,b,diff)
    return diff
def main():
    # Published SD ledger gives component values without calling the new prototype or using total power tables.
    ledger=read(E/'plans/responses/SD.json')['original']['ledger'][0]['parts_W']
    g,c=ledger['G'],ledger['C_proxy']
    curves=lines()
    minload=float(D('301.89')-D(str(c)))
    fact,details,sums=measure(curves,minload)
    cap,grid,lookup=capacity(curves,g,c)
    jobs,counts=terminal();fact.update(counts)
    for tag,m in [('d','Delta'),('h','HPE')]:
        fact[tag+'_u150_ac']=next(r['input_W']for r in grid if r['model']==m and r['count12']==1 and r['U_W']==150)
        fact[tag+'_cut']=lookup[m,1,10,0];fact[tag+'_cut40']=lookup[m,1,10,40]
    # Data have now been generated independently. Only now open the first-pass and reviewer references.
    index={(r['run_id'],r['scale'],r['mode'],int(r['i'])):r for r in rows(at('results/windows.csv'))}
    power_diffs=[]
    for r in details:
        if r['sample']=='front6':
            q=index.pop((r['run_id'],r['scale'],r['mode'],r['i']))
            checknum(r['s'],q['s']);checknum(r['over'],q['over']);checknum(r['conditional_kWh'],q['energy_kWh'])
            d=checknum(r['input_W'],q['estimate_W']);power_diffs.append(d)
            r['abs_diff_W']=d if r['input_W']is not None else None
            r['agreement']='supported' if r['input_W']is not None else 'both_unknown'
    assert not index
    first={(r['sample'],r['scale'],r['mode']):r for r in rows(at('results/scales.csv'))}
    for r in sums:
        z=first.pop((r['sample'],r['scale'],r['mode']))
        for col in ['n','valid','unknown','over','peak_W','covered_kWh','over_window_s','min_headroom_W']:checknum(r[col],z[col])
    assert not first
    first={(r['model'],int(r['count12']),int(r['n']),int(r['reserve_W'])):r for r in rows(at('results/cuts.csv'))}
    for r in cap:
        a=first.pop(tuple(r[k]for k in ('model','count12','n','reserve_W')))
        for src,dst in [('lower_W','supported_from_W'),('upper_W','supported_to_W'),('cut_W','U_limit_W')]:checknum(r[src],a[dst])
        r['abs_diff_W']=abs(r['cut_W']-float(a['U_limit_W'])) if r['cut_W'] is not None else None
    assert not first
    pmap={(r['model'],r['count12'],r['U_W']):r for r in grid}
    for v in rows(at('results/capacity_grid.csv')):
        if v['model'].startswith('fixed'):p=(g+c+float(v['U_W']))/(int(v['model'][-2:])/100)
        else:p=pmap[v['model'],int(v['count12']),float(v['U_W'])]['input_W']
        checknum(p,v['input_W'])
        if p is not None:
            effective=p+int(v['allowance_ac_W'])
            checknum(effective*int(v['hosts'])<=30000,v['within']);checknum(math.floor(30000/effective),v['max_single_jobs'])
        else:assert not v['within']and not v['max_single_jobs']
    m=countmap(rows(at('results/runs.csv')),'run_id')
    for t in jobs:
        r=m.pop(t['run_id'])
        assert t['state']==r['state']and t['business']==r['business']
        for a,b in [('m','job_nodes'),('q','job_q'),('h','job_h'),('qualified','eligible_ac')]:checknum(t[a],r[b])
    assert not m
    for n,d in [('windows',details),('scales',sums),('cuts',cap),('grid',grid),('jobs',jobs)]:write('tests/independent_'+n+'.csv',d)
    k=kit()
    cand=[r for r in rows(B/'config/source_points.csv')if r['source']=='H665']
    for r in rows(k/'inputs/hpe_reference.csv'):
        v,=[x for x in cand if r['part_number']==x['part']and r['load_pct']==x['pct']]
        assert D(v['eff_pct'])==D(r['efficiency_pct']) and v['rail_V']==r['rail_candidate_V'] and v['declared_dc_W']==r['nominal_dc_W']
    refs=rows(k/'inputs/checkpoints.csv');assert len(fact)==len(refs)==29
    rechecks=[];diffs=[]
    for r in refs:
        t=r['metric'];delta=abs(D(str(fact[t]))-D(r['expected']))
        source='jobs' if t.startswith(('lora','ac_labels'))else 'cuts' if '_cut'in t else 'grid'if t.endswith('_ac')else 'scales'
        notes={'jobs':'作业终态与逐主机刻钟去重','cuts':'按单只直流输出二分，1+2，n=10','grid':'单机 U=150 W，1+2','scales':'主机行重建，逐点明细见 independent_windows.csv'}
        rechecks.append(dict(metric=t,unit=r['unit'],actual=fact[t],evidence='tests/independent_'+source+'.csv',
                           note=r['meaning']+'。'+notes[source]))
        diffs.append(dict(metric=t,actual=fact[t],reference=r['expected'],abs_difference=delta,tolerance=r['abs_tol'],pass_check=delta<=D(r['abs_tol'])))
    write('results/recheck.csv',rechecks);write('tests/reference_comparison.csv',diffs)
    assert all(r['pass_check']for r in diffs)
    out=dict(checks=len(diffs),numeric_references='PASS',same_primary_window_rows=len(power_diffs),all_window_scenarios=len(details),
             maximum_delta_W=max(power_diffs),summary_rows=len(sums),capacity_conditions=192,inverse_cases=len(cap),H665_rows=len(cand),jobs=len(jobs),
             max_cut_delta_W=max(x['abs_diff_W']or 0 for x in cap),method='separate host sums, bisect brackets, numerical inverse')
    save('tests/independent.json',out);print(out)
if __name__=='__main__':main()
