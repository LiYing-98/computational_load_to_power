"""Blind to the primary analysis functions. Second reading of printed tables recorded as integers."""
from verify_base import *

def sources():
    # Hodak et al., Tables 1 and 3–7 and final distributed paragraph. Units: min, 0.01 kWh.
    audit=A('sr670');t=T('external_intervals')
    measures=[(282,627,406),(286,593,414),(285,615,406),(283,627,406),(276,630,405),
     (334,612,424),(282,629,406),(284,643,402),(285,638,404),
     (282,627,406),(292,571,360),(342,550,334),(817,857,428),
     (282,627,406),(286,607,390),(295,569,358),(316,561,347),(318,525,321),(354,555,326),
     (282,627,406),(339,690,444),(398,742,465),(455,784,489),(166,667,429)]
    test('HD.count',len(t)==len(measures)==len(audit)==24)
    vals={};reread=[]
    for i,(minutes,n,g)in enumerate(measures):
        a=audit[i];s=t[i];dt=D(60*minutes);q=(n-g)*36000/dt;ident=a['setting']
        include=i not in (9,13,19,23)
        fields('HD.input',a,dict(minute=minutes,AC_kWh=D(n)/100,G_kWh=D(g)/100,nodes=2 if i==23 else 1))
        fields('HD.derived',s,dict(AC_eq_W=n*36000/dt,G_eq_W=g*36000/dt,gap_W=q,gap_kWh=D(n-g)/100,
                rounding_lo_W=(n-g-1)*36000/(dt+30),rounding_hi_W=(n-g+1)*36000/(dt-30),included=include))
        if include:vals[ident]=(a['group'],q,dt,n*36000/dt)
        reread.append(dict(arm=a['group'],key=ident,seconds=dt,AC_J=36000*n,G_J=36000*g,diff_W=q,included=bit(include)))
    out['tests/hd_readback.csv']=reread
    for i,(n,e)in enumerate([(1331,627),(862,406),(1231,571),(1231,583),(1211,571),(1211,583)]):
        energy=D(e)/100
        # A direct check in joules, including all rounding extremes.
        lo=D(2*n-1)*2815*3;hi=D(2*n+1)*2825*3
        intersects=lo<=e*36000+18000 and hi>=e*36000-18000
        fields('HD.rounding',T('paper_conflicts')[i],dict(published_W=n,published_kWh=energy,
            implied_kWh=D(16920*n)/3600000,round_min=lo/3600000,round_max=hi/3600000,intersects=intersects))
        test('HD.rounding',intersects==(i<2))
    for r in T('external_stats'):
        z=[x for x in vals.values()if r['arm']=='unique_single'or x[0]==r['arm']]
        p=[x[1]for x in z];w=[x[2]for x in z]
        fields('HD.diagnostic',r,dict(n=len(z),mean_W=avg(p),min_W=min(p),median_W=median(p),max_W=max(p),
             minutes=sum(w)/60,weighted_W=weighted(p,w),n_eval=0))
    deletion=defaultdict(list)
    for z in T('external_diagnostic'):
        m=z['omitted'];arm,val,dt,n=vals[m];how=z['rule']
        other=[v for key,v in vals.items() if key!=m and (z['block']=='other_settings' or arm!=v[0])]
        p=[x[1]for x in other];w=[x[2]for x in other]
        ref=avg(p) if how=='mean'else median(p) if how=='median'else weighted(p,w)
        diff=ref-val;deletion[z['block'],how].append((diff,abs(diff)*100/n))
        fields('HD.diagnostic',z,dict(n_ref=len(other),difference_W=diff,delta_kWh=diff*dt/3600000,share_reported_AC_pct=abs(diff)*100/n))
    for s in T('external_sensitivity'):
        z=deletion[s['block'],s['rule']]
        fields('HD.diagnostic',s,dict(mean_abs_W=avg(abs(x)for x,p in z),mean_abs_share_N_pct=avg(p for x,p in z),
                mean_difference_W=avg(x for x,p in z),max_abs_W=max(abs(x)for x,p in z),n=20,n_eval=0))

    # Kim et al., Tables 1 and 3. Tenths of watts. Empty tuple means no reported concurrent GPU entry.
    walls=[(3724,3670,3651,3618),(1752,1731,1720,1711),(3709,3634,3622,3621),
            (1666,1654,1647,1649),(2935,2996,2986,2925),(2970,3000,2982,2962),(1700,1708,1700,1711),
            (2408,2937,2953,2977),(3859,3806,3791,3803),(2959,2882,2944,2946)]
    groups=[(2237,),(),(2292,422),(),(1466,),(1532,),(),(993,),(562,2278),(1551,)]
    ranges=[106,41,88,19,71,38,11,569,68,76];kim=[]
    for i,(row,z)in enumerate(zip(A('titan'),T('mixed_literature'),strict=True)):
        w,g=walls[i],groups[i];v=chr(65+i)
        test('KIM.input',row['combination']==z['combination']==v)
        for r,ac in zip([1,2,3,5],w):near('KIM.input',D(row[f'wall_{r}_1_W'])*10,ac)
        av=[D(row[f'workload{j}_G_W'])*10 for j in (1,2)if row[f'workload{j}_G_W']]
        test('KIM.input',av==list(g))
        calc=D(max(w)-min(w))/10
        fields('KIM.derived',z,dict(unassigned_W=D(w[0]-sum(g))/10 if g else None,item_sum_W=D(sum(g))/10 if g else None,
            B_W=None,max_minus_min_W=calc))
        kim.append(dict(group=v,printed_span_W=D(ranges[i])/10,from_rounded_W=calc,delta_W=calc-D(ranges[i])/10,
             can_round=bit(abs(calc-D(ranges[i])/10)<=D('.15')),scope='按0.1 W显示精度，不能当准确度'))
    out['tests/kim_readback.csv']=kim

    # Second check of active and idle VIN in milliwatts and Latif absolute watts.
    pairs=[(314693,46967,50255),(511645,55354,169563+14416+11060+14637),
          (665957,67363,156733+159318+10967+14873),(905241,81370,135377+138517+133840+137662),
          (561049,99713,171163+14324+11058+14670),(741187,135506,156899+159284+11096+14960),
          (915957,163343,112283+115304+111088+115475)]
    lat=[(3503,5051,3658,6135),(3505,4975,3653,6193),(3556,5052,3717,6296),(3742,5333,3912,6550),
         (3671,5344,3844,6440),(3268,5890,3383,5975),(2320,4053,2351,4444),(4295,5867,4529,7375)]
    r=T('table_recheck');test('VIN.S02',len(r)==len(pairs)+2*len(lat)==len(A('measured_paper')))
    for i,(n,c,g)in enumerate(pairs):
        fields('VIN.S02',r[i],dict(reported_N=D(n)/1000,reported_G=D(g)/1000,table_B=D(n-g)/1000,table_R=D(n-c-g)/1000,usable=False))
    for i,(g,n,h,m)in enumerate(lat):
        fields('VIN.S02',r[7+2*i],dict(host='CML',reported_N=n,reported_G=g,table_B=n-g,table_R=None,usable=False))
        fields('VIN.S02',r[8+2*i],dict(host='CMA',reported_N=m,reported_G=h,table_B=m-h,table_R=None,usable=False))
        fields('VIN.S02',T('paired_table')[i],dict(delta_N=m-n,delta_G=h-g,delta_B=(m-h)-(n-g)))
    lab=key(T('labels'),'source_id','observation')
    test('scope.labels',Counter(r['source_id']for r in lab.values())=={'NR312':46,'VIN':7,'S02':16,'HD':22,'KIM':10,'BZ':11})
    # Bouza et al., Tables 10/11/14/15, in mWh; time in minutes and seconds as printed.
    values=[(0,57,13000,7200),(0,45,2241,1097),(0,57,1404,660),
        (120,0,2100000,1090000),(73,0,830000,640000),(109,0,400000,240000),
        (25,54,391000,205000),(16,29,280300,152000),(10,30,320000,224000),
        (14,10,206000,134000),(13,47,206000,133000)]
    for v,(minute,sec,n,g)in zip(T('bouza_diagnostic'),values,strict=True):
        t=minute*60+sec
        fields('BZ.Wh',v,dict(nominal_s=t,wattmeter_J=D(n)*36/10,tool_gpu_J=D(g)*36/10,table_gap_W=D(n-g)*36/(10*t),physical_B_W=None))
        near('BZ.Wh',lab['BZ',v['setting']]['paper_gap_W'],D(n-g)*36/(10*t))
    fields('scope.labels',lab['HD','default_mean'],dict(paper_gap_W=1331-862,paper_R_arithmetic_W=1331-862-183))
    for v in lab.values():
        fields('scope.labels',v,dict(eligible_label=False,B_W=None,R_W=None,R_proxy_W=None,N_W=None,C_W=None))
        test('scope.labels',bool(v['reason']) and bool(v['family']))

def contrasts():
    runs=key(A('prior_runs'),'run_id');jobs=key(A('history_jobs'),'run_id')
    tab=key(A('split'),'run_id');h=group(A('host_q'),'run_id','host_alias')
    hosts=defaultdict(set);p={}
    for (rid,hh),items in h.items():
        hosts[rid].add(hh)
        ww=[D(z['GC_proxy_us'])for z in items]
        p[rid,hh]=[weighted([D(z[x])for z in items],ww)for x in ('G_W','C_proxy_W')]
    for job in jobs:
        previous=[j for j in jobs if jobs[j]['scheduler_end_utc']<jobs[job]['scheduler_start_utc']]
        fields('scope.split',tab[job],dict(ended_before=len(previous),ended_disjoint=sum(hosts[j].isdisjoint(hosts[job])for j in previous),
             n_fit=0,n_eval=0,verified_readable=0))
    for left,right in itertools.combinations(jobs,2):
        if (not hosts[left].isdisjoint(hosts[right]) or jobs[left]['scheduler_start_utc']==jobs[right]['scheduler_start_utc'] or
            runs[left]['configuration']==runs[right]['configuration']=='SD-01'):
            test('scope.split',tab[left]['overlap_group']==tab[right]['overlap_group'])
    pairs={}
    for left,right in itertools.combinations(sorted(runs,key=lambda k:(runs[k]['configuration'],k)),2):
        a,b=runs[left],runs[right]
        cmp=a['configuration']==b['configuration']
        for l,r in itertools.product(hosts[left],hosts[right]):
            if cmp and l!=r:which='same_profile_other_code'
            elif l==r and not cmp and a['business']==b['business']:which='same_code_change_scale'
            elif l==r and not cmp and a['job_nodes']==b['job_nodes']:which='same_code_change_workload'
            else:continue
            pairs[left,right,l,r]=(which,p[right,r][0]-p[left,l][0],p[right,r][1]-p[left,l][1])
    seen=key(T('host_contrasts'),'a','b','code_a','code_b')
    test('scope.pair_keys',seen.keys()==pairs.keys())
    for k,(name,dg,dc)in pairs.items():
        fields('scope.pairs',seen[k],dict(contrast=name,delta_G=dg,delta_Cp=dc,delta_K=dg+dc))
    for z in T('contrasts'):
        ds=[abs(a+b)for n,a,b in pairs.values()if n==z['contrast']]
        fields('scope.contrasts',z,dict(pairs=len(ds),median_abs_dK_W=median(ds)if ds else None,B_pairs=0,Rp_pairs=0))

def components(frozen):
    # Reread manufacturer power points independently from Slingshot p13/14 and 7450 Rev B Table 4.
    # Columns: idle, seq R, seq W, rand R, rand W. Tenths of watts.
    pp={'S38':[50,105,125,81,103],'S76':[50,121,150,121,121],'S15a':[50,121,150,121,121],'S15b':[50,121,166,121,121]}
    mode=['idle','seq_read','seq_write','random_read','random_write'];nic={'typical':18,'max':35}
    options={'K384':{'S38':1},'K768':{'S38':1},'K1536':{'S38':4,'S76':2,'S15a':1,'S15b':1}}
    inp=key(A('module_points'),'key');bundles=key(T('bundles'),'branch_id')
    fields('parts.input',inp['NIC'],dict(typical=18,max=35,sku='R4K46A'))
    combos={}
    for branch,devices in options.items():
        for disk,count in devices.items():
            for i,k in enumerate(mode):
                w=D(pp[disk][i])/10;near('parts.input',inp[disk][k],w)
                for usage,v in nic.items():
                    id0='.'.join((branch,disk,k,usage));u=2*v+w*count;combos[id0]=u
                    fields('parts.bundle',bundles[id0],dict(nic_count=2,nic_W=2*v,drive_count=count,drive_W=count*w,
                           U0_W=u,grade='C',actual_node=False,bound_only=usage=='max',bridge_W=None,X_W=None))
    test('parts.bundle',combos.keys()==bundles.keys())
    for v in T('dimm_options'):
        test('parts.memory',int(v['count'])*int(v['GB_each'])==int(v['nominal_GB']) and v['confirmed']=='false'and not v['watts'])
    reg=key(T('registry'),'parameter_id')
    test('parts.registry',len(reg)==len(frozen)*(len(combos)+3))
    for cfg in frozen:
        for t in ('B','R','Rp'):
            fields('parts.registry',reg[cfg+'_'+t],dict(approved=False,default=False,value=None,low=None,high=None,grade='UNSET'))
        for k,v in combos.items():
            fields('parts.registry',reg[cfg+'_'+k],dict(approved=False,default=False,value=v,grade='C',target='U0',model='M2'))
    prior=key(A('prior47'),'parameter_id');mapping=key(T('prior_map'),'prior_id')
    test('scope.model',len(prior)==47 and prior.keys()==mapping.keys() and all(r['approved']=='false'for r in list(prior.values())+list(mapping.values())))
    m=key(T('models'),'configuration','model')
    test('scope.model',len(m)==36)
    for (cfg,name),r in m.items():
        fields('scope.model',r,dict(grade='C'if name=='M2'else 'UNSET',n_eval=0,n_train=0,mae_W=None,bias_W=None,mape_N_pct=None,peak_under_W=None,
             labels=0,rejection_pct=100,missed_windows=None,energy_bias_kWh=None))
    test('scope.model',len(T('transfer'))==12 and all(r['n_independent_pairs']=='0' for r in T('transfer')))
    for r in T('error_budget'):
        e={'M0':40,'M3':30,'M1':43,'M2':D(4000)/96}[r['model']]
        fields('scope.error',r,dict(propagated_W=e,remaining_AC_W=D(r['pct'])*30-e))
    return combos
